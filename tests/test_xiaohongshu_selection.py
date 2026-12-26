from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/gift-planning/adapters'))
from xiaohongshu_mcp import XiaohongshuMcpAdapter


class SelectionTest(unittest.TestCase):
    def setUp(self):
        class Client:
            def __init__(self):
                self.calls = []
            def list_tools(self):
                return {'check_login_status', 'search_feeds', 'get_feed_detail'}
            def call_tool(self, name, arguments=None):
                self.calls.append((name, arguments))
                if name == 'check_login_status':
                    return {'is_logged_in': True}
                if name == 'search_feeds':
                    return {'feeds': [
                        {'id': 'note1', 'xsecToken': 'private-token-1', 'noteCard': {'displayTitle': '偏题的第一篇', 'user': {'nickname': '甲', 'userId': 'author1'}}},
                        {'id': 'note2', 'xsecToken': 'private-token-2', 'noteCard': {'displayTitle': '相关的第二篇', 'user': {'nickname': '乙', 'userId': 'author2'}}},
                    ]}
                return {'data': {'note': {'id': arguments['feed_id'], 'title': '相关正文', 'desc': '照片册需要确认印刷时间和照片使用权限。'}}}
        self.client = Client()
        self.adapter = XiaohongshuMcpAdapter(client=self.client)

    def test_discovery_does_not_read_bodies_or_expose_tokens(self):
        status, candidates = self.adapter.discover('朋友生日礼物')
        self.assertEqual(status['status'], 'ready')
        self.assertEqual(len(candidates), 2)
        self.assertEqual(candidates[1]['publisher'], '乙')
        self.assertNotIn('private-token', json.dumps(candidates))
        self.assertNotIn('get_feed_detail', [name for name, _ in self.client.calls])
        _, evidence = self.adapter.read_candidate(candidates[1]['candidate_id'])
        self.assertEqual(evidence[0]['content_ref'], 'https://www.xiaohongshu.com/explore/note2')
        self.assertEqual(evidence[0]['independence_key'], 'xiaohongshu-author:author2')
        self.assertNotIn('private-token', json.dumps(evidence))
        detail_calls = [args for name, args in self.client.calls if name == 'get_feed_detail']
        self.assertEqual(detail_calls[0]['feed_id'], 'note2')
        self.assertFalse(detail_calls[0]['load_all_comments'])

    def test_expired_candidate_cannot_call_upstream_detail(self):
        with patch('time.monotonic', return_value=100):
            _, candidates = self.adapter.discover('生日礼物')
        with patch('time.monotonic', return_value=701):
            status, evidence = self.adapter.read_candidate(candidates[0]['candidate_id'])
        self.assertEqual(status['status'], 'degraded')
        self.assertEqual(evidence, [])
        self.assertNotIn('get_feed_detail', [name for name, _ in self.client.calls])

    def test_candidate_handles_do_not_cross_sessions(self):
        _, candidates = self.adapter.discover('生日礼物')
        status, evidence = XiaohongshuMcpAdapter(client=self.client).read_candidate(candidates[0]['candidate_id'])
        self.assertEqual(evidence, [])
        self.assertEqual(status['status'], 'degraded')

    def test_unlogged_session_does_not_search(self):
        self.adapter.runtime.state.mkdir(mode=0o700)
        pause = self.adapter.runtime.state / "research-pause.json"
        pause.write_text('{"status":"auth_required"}')
        pause.chmod(0o600)
        status, candidates = self.adapter.discover('生日礼物')
        self.assertEqual(candidates, [])
        self.assertEqual(self.client.calls, [])


if __name__ == '__main__':
    unittest.main()
