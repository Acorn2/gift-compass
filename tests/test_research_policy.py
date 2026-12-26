from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/gift-planning/scripts'))
from prepare_brief import prepare
from research_round import make_agenda, merge_research
from plan_contract import request_fingerprint
from plan_gift import finalize
from render_html import render_html


class ResearchPolicyTest(unittest.TestCase):
    def setUp(self):
        self.request = json.loads((ROOT / 'tests/fixtures/friend-birthday.json').read_text())
        self.initial = prepare(self.request, offline=True)
        self.keyword_plan = {'version': 1, 'request_fingerprint': request_fingerprint(self.request), 'keywords': [
            {'id': 'interest', 'question_id': 'discover', 'stage': 'discovery', 'query': '摄影朋友生日礼物',
             'rationale': '用户提供朋友生日和摄影兴趣，先发现方向。', 'input_fields': ['occasion', 'known_preferences'],
             'channels': ['web', 'xiaohongshu']}]}
        self.agenda = make_agenda(self.initial, xiaohongshu_available=True, keyword_plan=self.keyword_plan)

    def research(self, xhs_count=10, web_count=6):
        now = '2026-10-13T12:00:00+08:00'
        term = self.keyword_plan['keywords'][0]['query']
        r = {'agenda_id': self.agenda['agenda_id'], 'retrieved_at': now, 'source_status': {
            source: {'status': 'ready', 'attempted': True, 'reason': '协议夹具，非真实研究'} for source in ('web', 'xiaohongshu')},
            'queries': [], 'evidence': {'web': [], 'xiaohongshu': []}}
        for channel, count in (('web', web_count), ('xiaohongshu', xhs_count)):
            r['queries'].append({'id': f'{channel}-search', 'source': channel, 'query': term,
                'keyword_id': 'interest', 'operation': 'search', 'question_id': 'discover', 'stage': 'discovery',
                'tool': 'fixture.search', 'checked_at': now, 'status': 'success', 'outcome': '夹具发现候选，逐条读原文。'})
            for index in range(count):
                url = f'https://www.xiaohongshu.com/explore/note{index}' if channel == 'xiaohongshu' else f'https://www.example.org/article{index}'
                read_id = f'{channel}-read-{index}'
                r['queries'].append({'id': read_id, 'source': channel, 'query': url, 'keyword_id': 'interest',
                    'operation': 'read', 'question_id': 'fit', 'stage': 'detail', 'tool': 'fixture.read',
                    'checked_at': now, 'status': 'success', 'outcome': '夹具已读原文，不声明真实平台执行。'})
                item = {'query_id': f'{channel}-search', 'detail_query_id': read_id, 'query': term,
                    'content_ref': url, 'origin_url': url, 'detail_status': 'verified',
                    'kind': 'community' if channel == 'xiaohongshu' else 'editorial', 'publisher': f'夹具作者{index}',
                    'independence_key': f'{channel}-author{index}', 'title': '协议夹具',
                    'summary': '制作照片册之前先确认照片使用权限和印刷完成时间。',
                    'relevance': '此夹具用于验证照片权限与制作时间如何关联本次准备。'}
                if channel == 'xiaohongshu':
                    item.update(media_type='image', image_count=2, visual_review={'status': 'reviewed',
                        'reviewed_indices': [1, 2], 'summary': '夹具图一含排版说明，图二含准备步骤；不是实际看图结果。',
                        'checked_at': now, 'tool': 'fixture.vision'})
                r['evidence'][channel].append(item)
        return r

    def final_plan(self, brief):
        plan = json.loads((ROOT / 'tests/samples/model-plan-friend-birthday.json').read_text())
        plan['decision']['research_synthesis'] = '协议夹具用于验证来源覆盖和准备条件，不能表示实际查询或真实收礼人偏好已得到验证。'
        plan['decision']['evidence_review'] = [{'ref': row['ref'], 'decision': 'considered',
            'basis_excerpt': row['summary'], 'effect': '夹具正文提示照片权限和制作时间，不能证明收礼人喜好。'} for row in brief['evidence']]
        return plan

    def test_ten_notes_six_pages_pass_and_survive_final_report(self):
        brief = merge_research(self.initial, None, self.agenda, self.research())
        self.assertEqual(brief['research_coverage']['xiaohongshu_share_percent'], 62.5)
        self.assertEqual(brief['research_coverage']['xiaohongshu_image_notes'], 10)
        report = render_html(finalize(brief, self.final_plan(brief)))
        self.assertIn('图文参考覆盖达标', report)
        self.assertIn('夹具图一含排版说明', report)

    def test_history_keeps_original_time_and_cannot_claim_fresh_request(self):
        r = self.research()
        call = next(row for row in r["queries"] if row["source"] == "xiaohongshu")
        call.update(cache_hit=True, network_called=False, retrieved_at=r["retrieved_at"])
        merge_research(self.initial, None, self.agenda, r)
        call["network_called"] = True
        with self.assertRaisesRegex(ValueError, "historical results"):
            merge_research(self.initial, None, self.agenda, r)
        call.update(network_called=False, retrieved_at=None)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            merge_research(self.initial, None, self.agenda, r)

    def test_nine_notes_even_with_high_share_fail(self):
        with self.assertRaisesRegex(ValueError, 'at least 10'):
            merge_research(self.initial, None, self.agenda, self.research(9, 1))

    def test_exactly_sixty_percent_and_ten_plus_seven_fail(self):
        for counts in ((12, 8), (10, 7)):
            with self.subTest(counts=counts), self.assertRaisesRegex(ValueError, 'share >60%'):
                merge_research(self.initial, None, self.agenda, self.research(*counts))

    def test_more_notes_can_support_more_web_pages(self):
        brief = merge_research(self.initial, None, self.agenda, self.research(13, 8))
        self.assertEqual(brief['research_coverage']['status'], 'complete')

    def test_distinct_query_based_web_articles_cannot_inflate_xhs_share(self):
        r = self.research(10, 7)
        for index, item in enumerate(r['evidence']['web']):
            url = f'https://www.example.org/article?id={index}&utm_source=fixture'
            item.update(content_ref=url, origin_url=url)
            next(q for q in r['queries'] if q['id'] == item['detail_query_id'])['query'] = url
        with self.assertRaisesRegex(ValueError, 'share >60%'):
            merge_research(self.initial, None, self.agenda, r)

    def test_duplicate_note_cannot_fill_quota(self):
        r = self.research(9, 1)
        r['evidence']['xiaohongshu'].append(copy.deepcopy(r['evidence']['xiaohongshu'][0]))
        with self.assertRaisesRegex(ValueError, 'at least 10'):
            merge_research(self.initial, None, self.agenda, r)

    def test_body_only_cover_only_and_download_only_are_not_image_review(self):
        for change in ({'status': 'pending'}, {'reviewed_indices': [1]}, {'status': 'ready_for_reading'}):
            r = self.research()
            r['evidence']['xiaohongshu'][0]['visual_review'].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'read every note image'):
                merge_research(self.initial, None, self.agenda, r)

    def test_text_or_video_note_cannot_fill_image_note_quota(self):
        for media_type in ('text', 'video'):
            r = self.research()
            r['evidence']['xiaohongshu'][0]['media_type'] = media_type
            with self.assertRaisesRegex(ValueError, 'image notes'):
                merge_research(self.initial, None, self.agenda, r)

    def test_actual_calls_need_ai_keyword_and_separate_page_read(self):
        for mutation in ('query', 'keyword_id', 'detail_query_id'):
            r = self.research()
            if mutation == 'detail_query_id':
                r['evidence']['web'][0][mutation] = 'web-search'
            else:
                r['queries'][0][mutation] = '未提炼的查询'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                merge_research(self.initial, None, self.agenda, r)

    def test_discovery_must_precede_read_calls(self):
        r = self.research()
        r['queries'][0], r['queries'][1] = r['queries'][1], r['queries'][0]
        with self.assertRaisesRegex(ValueError, 'execute open discovery'):
            merge_research(self.initial, None, self.agenda, r)

    def test_keyword_extraction_is_not_a_fixed_interest_dictionary(self):
        request = {**self.request, 'known_preferences': ['陶艺', '植物拓染']}
        keywords = copy.deepcopy(self.keyword_plan)
        keywords['request_fingerprint'] = request_fingerprint(request)
        keywords['keywords'][0]['query'] = '植物拓染爱好者生日礼物'
        agenda = make_agenda(prepare(request, offline=True), xiaohongshu_available=True, keyword_plan=keywords)
        self.assertEqual([q['query'] for q in agenda['source_queries']], [['植物拓染爱好者生日礼物']] * 2)

    def test_stale_private_or_single_channel_keyword_plan_is_rejected(self):
        for field, value in (('query', '手机号13800138000'), ('channels', ['xiaohongshu']), ('input_fields', ['made_up'])):
            p = copy.deepcopy(self.keyword_plan)
            p['keywords'][0][field] = value
            with self.assertRaises(ValueError):
                make_agenda(self.initial, xiaohongshu_available=True, keyword_plan=p)
        p = copy.deepcopy(self.keyword_plan); p['request_fingerprint'] = 'old'
        with self.assertRaises(ValueError):
            make_agenda(self.initial, xiaohongshu_available=True, keyword_plan=p)

    def test_outage_preserves_web_but_cannot_claim_complete(self):
        r = self.research(0, 1)
        r['source_status']['xiaohongshu'] = {'status': 'unavailable', 'attempted': False, 'reason': '真实 MCP 连接失败',
            'failure': {'tool': 'fixture.mcp', 'operation': 'check_source_status', 'checked_at': r['retrieved_at'], 'reason': '连接超时夹具'}}
        r['queries'] = [q for q in r['queries'] if q['source'] != 'xiaohongshu']
        brief = merge_research(self.initial, None, self.agenda, r)
        self.assertEqual(brief['research_coverage']['status'], 'incomplete')
        plan = self.final_plan(brief)
        plan['decision_status'] = 'ready'
        with self.assertRaisesRegex(ValueError, 'provisional'):
            finalize(brief, plan)
        plan['decision_status'] = 'provisional'
        self.assertIn('图文参考未达标', render_html(finalize(brief, plan)))

    def test_source_false_flag_cannot_skip_quota_after_successful_xhs_calls(self):
        agenda = make_agenda(self.initial, xiaohongshu_available=False, keyword_plan=self.keyword_plan)
        r = self.research(9, 1); r['agenda_id'] = agenda['agenda_id']
        with self.assertRaisesRegex(ValueError, 'at least 10'):
            merge_research(self.initial, None, agenda, r)

    def test_declaring_unavailable_without_actual_failure_cannot_skip_quota(self):
        r = self.research(9, 1)
        r['source_status']['xiaohongshu'].update(status='unavailable', reason='篇数不够')
        with self.assertRaisesRegex(ValueError, 'actual tool'):
            merge_research(self.initial, None, self.agenda, r)

    def test_real_image_failure_preserves_body_without_counting_full_notes(self):
        r = self.research()
        r['source_status']['xiaohongshu'].update(status='unavailable', reason='图片读取工具失败夹具',
            failure={'tool': 'fixture.images', 'operation': 'read_images', 'checked_at': r['retrieved_at'], 'reason': '图片读取失败夹具'})
        for item in r['evidence']['xiaohongshu']:
            item['visual_review'] = {'status': 'unavailable', 'reviewed_indices': [], 'summary': ''}
        brief = merge_research(self.initial, None, self.agenda, r)
        self.assertEqual(len(brief['evidence']), 16)
        self.assertEqual(brief['research_coverage']['xiaohongshu_image_notes'], 0)
        self.assertEqual(brief['research_coverage']['status'], 'incomplete')
        report = render_html(finalize(brief, self.final_plan(brief)))
        self.assertIn('图文参考未达标', report)
        self.assertNotIn('图文读取：已查看', report)

    def test_coverage_tampering_is_rejected(self):
        brief = merge_research(self.initial, None, self.agenda, self.research())
        plan = self.final_plan(brief)
        brief['research_coverage']['xiaohongshu_image_notes'] = 99
        with self.assertRaisesRegex(ValueError, 'coverage was changed'):
            finalize(brief, plan)

    def test_image_led_note_can_use_visual_findings_without_forging_body_quote(self):
        r = self.research()
        item = r['evidence']['xiaohongshu'][0]
        item['summary'] = '看图'
        brief = merge_research(self.initial, None, self.agenda, r)
        plan = self.final_plan(brief)
        review = next(row for row in plan['decision']['evidence_review'] if row['ref'] == item['content_ref'])
        review.update(basis_source='image_observation', basis_excerpt=item['visual_review']['summary'])
        report = render_html(finalize(brief, plan))
        self.assertIn('图中观察（非原文引语）', report)
        review['basis_excerpt'] = '图中未记录过的信息不能冒充已经看过的内容。'
        with self.assertRaisesRegex(ValueError, 'retained visual findings'):
            finalize(brief, plan)

    def test_new_cli_requires_keyword_plan_without_probing_network(self):
        with tempfile.TemporaryDirectory() as directory:
            initial = Path(directory) / 'initial.json'
            initial.write_text(json.dumps(self.initial))
            result = subprocess.run([sys.executable, str(ROOT / 'skills/gift-planning/scripts/research_round.py'),
                'plan', str(initial), '--output', str(Path(directory) / 'agenda.json')], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('requires --keyword-plan', result.stderr)


if __name__ == '__main__':
    unittest.main()
