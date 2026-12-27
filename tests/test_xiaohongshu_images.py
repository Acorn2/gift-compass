from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/gift-planning/adapters'))
from xiaohongshu_mcp import XiaohongshuMcpAdapter
from xhs_images import image_url, prepare_images, NoRedirect
from tests.test_xiaohongshu_server import server


class XiaohongshuImagesTest(unittest.TestCase):
    def adapter(self):
        class Client:
            def list_tools(self):
                return {'check_login_status', 'search_feeds', 'get_feed_detail'}
            def call_tool(self, name, arguments=None):
                if name == 'check_login_status':
                    return {'is_logged_in': True}
                if name == 'search_feeds':
                    return {'feeds': [{'id': 'note1', 'xsecToken': 'fixture-secret',
                        'noteCard': {'displayTitle': '图文礼物', 'user': {'nickname': '作者', 'userId': 'author1'}}}]}
                return {'data': {'note': {'id': 'note1', 'desc': '图中列出搭配与包装说明，请一起查看。',
                    'imageList': [{'urlDefault': f'https://sns-img.xhscdn.com/image-{i}?fixture-signature=private'} for i in (1, 2)]}}}
        return XiaohongshuMcpAdapter(client=Client())

    def test_detail_reports_images_as_pending_without_signed_links(self):
        adapter = self.adapter()
        _, candidates = adapter.discover('礼物图文')
        _, rows = adapter.read_candidate(candidates[0]['candidate_id'])
        row = rows[0]
        self.assertEqual(row['image_count'], 2)
        self.assertEqual(row['media_type'], 'image')
        self.assertEqual(row['visual_review']['status'], 'pending')
        self.assertNotIn('fixture-secret', json.dumps(row))
        self.assertNotIn('xhscdn', json.dumps(row))

    def test_image_files_are_private_and_download_is_not_visual_review(self):
        adapter = self.adapter()
        _, candidates = adapter.discover('礼物图文')
        _, rows = adapter.read_candidate(candidates[0]['candidate_id'])
        with tempfile.TemporaryDirectory() as directory, patch('xhs_images.fetch_image', return_value=(b'fixture-image', 'png')):
            result = adapter.read_images(rows[0]['content_ref'], [1, 2], root=Path(directory))
            self.assertEqual(result['status'], 'ready_for_reading')
            self.assertFalse(result['text_extracted'])
            self.assertEqual(rows[0]['visual_review']['status'], 'pending')
            self.assertNotIn('fixture-signature', json.dumps(result))
            self.assertNotIn('xhscdn', json.dumps(result))
            for item in result['images']:
                path = Path(item['local_path'])
                self.assertTrue(path.is_file())
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(list(Path(directory).rglob('*.json')), [])

    def test_image_fetch_errors_do_not_expose_signed_url(self):
        rows = [{'urlDefault': 'https://sns-img.xhscdn.com/image?fixture-secret=private'}]
        with tempfile.TemporaryDirectory() as directory, patch('xhs_images.fetch_image', side_effect=RuntimeError(rows[0]['urlDefault'])):
            result = prepare_images(rows, [1], Path(directory))
            self.assertEqual(result[0]['status'], 'unavailable')
            self.assertNotIn('fixture-secret', json.dumps(result))

    def test_expired_image_handles_do_not_download(self):
        adapter = self.adapter()
        with patch('time.monotonic', return_value=100):
            _, candidates = adapter.discover('礼物图文')
            _, rows = adapter.read_candidate(candidates[0]['candidate_id'])
        with patch('time.monotonic', return_value=701), patch('xhs_images.fetch_image') as fetch:
            result = adapter.read_images(rows[0]['content_ref'], [1])
        self.assertEqual(result['status'], 'unavailable')
        fetch.assert_not_called()

    def test_non_cdn_urls_and_redirects_are_rejected(self):
        for url in ('https://127.0.0.1/file', 'https://evil-xhscdn.com/file', 'https://sns-img.xhscdn.com:443/file',
                    'https://user:password@sns-img.xhscdn.com/file', 'file:///tmp/photo'):
            self.assertIsNone(image_url({'urlDefault': url}))
        self.assertEqual(image_url({'urlDefault': 'http://sns-img.xhscdn.com/photo'}), 'https://sns-img.xhscdn.com/photo')
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, None, None, 'https://outside.invalid/'))

    def test_image_index_bounds_are_enforced(self):
        for indices in ([], [1, 1], [3], [True], [1, 2, 3, 4], [{}]):
            with self.subTest(indices=indices), tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
                prepare_images([{}, {}], indices, Path(directory))

    def test_mcp_exposes_image_preparation_without_a_write_tool(self):
        class Adapter:
            def read_images(self, ref, indices):
                return {'status': 'ready_for_reading', 'images': [{'image_index': indices[0], 'local_path': '/fixture.png'}], 'text_extracted': False}
        response = server.handle_request({'id': 1, 'method': 'tools/call', 'params': {
            'name': 'read_gift_images', 'arguments': {'content_ref': 'https://www.xiaohongshu.com/explore/note1', 'indices': [1]}}}, adapter_factory=Adapter)
        self.assertFalse(response['result']['structuredContent']['text_extracted'])
        invalid = server.handle_request({'id': 2, 'method': 'tools/call', 'params': {
            'name': 'read_gift_images', 'arguments': {'content_ref': 'x', 'indices': [True]}}})
        self.assertEqual(invalid['error']['code'], -32602)

    def test_ssl_context_falls_back_across_platform_ca_bundles(self):
        import xhs_images

        class FakeContext:
            def __init__(self):
                self.loaded = []
            def get_ca_certs(self):
                return []
            def load_verify_locations(self, *, cafile=None):
                self.loaded.append(cafile)

        fake = FakeContext()
        with tempfile.TemporaryDirectory() as directory:
            linux_ca = Path(directory) / 'ca-certificates.crt'
            linux_ca.write_text('fixture')
            with patch.dict('os.environ', {}, clear=False), \
                 patch.object(xhs_images.ssl, 'create_default_context', return_value=fake), \
                 patch.object(xhs_images, 'CA_BUNDLE_CANDIDATES', (str(Path(directory) / 'missing.pem'), str(linux_ca))):
                xhs_images._ssl_context()
        self.assertEqual(fake.loaded, [str(linux_ca)])


if __name__ == '__main__':
    unittest.main()
