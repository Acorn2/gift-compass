from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/gift-planning/scripts'))
from prepare_brief import prepare
from research_round import make_agenda, merge_research
from plan_gift import finalize
from render_html import render_html


class DiscoveryResearchTest(unittest.TestCase):
    def setUp(self):
        self.request = json.loads((ROOT / 'tests/fixtures/friend-birthday.json').read_text())
        self.initial = prepare(self.request, offline=True)
        self.agenda = make_agenda(self.initial, xiaohongshu_available=False)
        self.plan = json.loads((ROOT / 'tests/samples/model-plan-friend-birthday.json').read_text())
        query = self.agenda['source_queries'][0]['query'][0]
        self.research = {
            'agenda_id': self.agenda['agenda_id'], 'retrieved_at': '2026-10-13T12:00:00+08:00',
            'source_status': {
                'web': {'status': 'ready', 'attempted': True, 'reason': '已读取原文'},
                'xiaohongshu': {'status': 'not_configured', 'attempted': False, 'reason': '无可用只读服务'},
            },
            'queries': [{'id': 'web-1', 'source': 'web', 'query': query, 'question_id': 'discover',
                         'stage': 'discovery', 'tool': 'fixture.search', 'status': 'success',
                         'checked_at': '2026-10-13T12:00:00+08:00', 'outcome': '发现照片册，继续核对时间与照片条件'}],
            'evidence': {'web': [{'query_id': 'web-1', 'query': query,
                'content_ref': 'https://www.example.org/gift-photo-book', 'detail_status': 'verified',
                'kind': 'community', 'publisher': '夹具作者', 'independence_key': 'fixture-author',
                'title': '夹具照片册体验', 'summary': '制作照片册之前先确认照片使用权限和印刷完成时间。'}], 'xiaohongshu': []},
        }

    def _final(self, research=None):
        brief = merge_research(self.initial, None, self.agenda, research or self.research)
        plan = copy.deepcopy(self.plan)
        plan['decision']['research_synthesis'] = '公开资料带出照片册方向，但是否有合适照片仍未知；先确认照片再决定准备，不把案例当作朋友的真实偏好。'
        plan['decision']['evidence_review'] = [{'ref': row['ref'], 'decision': 'used',
            'basis_excerpt': row['summary'], 'effect': '将照片使用权限与印刷时间加入准备核对，未证明朋友必然喜欢纸质照片。'} for row in brief['evidence']]
        return brief, plan

    def test_discovery_without_draft_or_fixed_websites(self):
        self.assertEqual(self.agenda['version'], 2)
        self.assertEqual(self.agenda['required_sources'], ['web'])
        for row in self.agenda['source_queries']:
            self.assertNotIn('site:', ' '.join(row['query']))
        brief, plan = self._final()
        report = render_html(finalize(brief, plan))
        self.assertIn('https://www.example.org/gift-photo-book', report)
        self.assertNotIn('检索前初稿', report)

    def test_discovery_does_not_export_private_context(self):
        self.request.update({'recipient_profile': '赵某，住址秘密小区8号', 'budget_range': '7777元以内'})
        self.request['known_preferences'] += ['秘密病史记录']
        agenda = make_agenda(prepare(self.request, offline=True), xiaohongshu_available=False)
        terms = json.dumps(agenda['source_queries'], ensure_ascii=False)
        for value in ('赵某', '秘密', '7777'):
            self.assertNotIn(value, terms)

    def test_public_web_remains_required_with_xiaohongshu(self):
        agenda = make_agenda(self.initial, xiaohongshu_available=True)
        self.assertEqual(agenda['required_sources'], ['web'])
        self.assertEqual([q['source'] for q in agenda['source_queries']], ['web', 'xiaohongshu'])

    def test_stale_agenda_and_request_rejected(self):
        changed = copy.deepcopy(self.agenda)
        changed['source_queries'][0]['query'] = ['未经绑定的词']
        with self.assertRaises(ValueError):
            merge_research(self.initial, None, changed, self.research)
        initial = prepare({**self.request, 'time_available': '明天'}, offline=True)
        with self.assertRaises(ValueError):
            merge_research(initial, None, self.agenda, self.research)

    def test_no_readable_sources_only_allow_provisional(self):
        research = copy.deepcopy(self.research)
        research['source_status']['web'] = {'status': 'unavailable', 'attempted': False, 'reason': '宿主没有搜索工具'}
        research['queries'] = []
        research['evidence']['web'] = []
        brief, plan = self._final(research)
        plan['decision_status'] = 'ready'
        with self.assertRaisesRegex(ValueError, 'provisional'):
            finalize(brief, plan)
        plan['decision_status'] = 'provisional'
        finalize(brief, plan)

    def test_query_failure_cannot_be_cited_as_evidence(self):
        research = copy.deepcopy(self.research)
        research['queries'][0].update({'status': 'failed', 'reason': '读取失败'})
        with self.assertRaisesRegex(ValueError, 'successful query'):
            merge_research(self.initial, None, self.agenda, research)

    def test_only_search_snippet_is_rejected(self):
        research = copy.deepcopy(self.research)
        research['evidence']['web'][0]['detail_status'] = 'search_only'
        with self.assertRaisesRegex(ValueError, 'snippets'):
            merge_research(self.initial, None, self.agenda, research)

    def test_cross_channel_or_unlogged_evidence_is_rejected(self):
        research = copy.deepcopy(self.research)
        research['evidence']['xiaohongshu'] = research['evidence']['web']
        with self.assertRaisesRegex(ValueError, 'successful query'):
            merge_research(self.initial, None, self.agenda, research)

    def test_brief_tampering_cannot_skip_research_audit(self):
        brief, plan = self._final()
        brief['evidence'][0]['summary'] += '改写研究'
        with self.assertRaisesRegex(ValueError, 'changed after merge'):
            finalize(brief, plan)
        brief, plan = self._final()
        brief['source_queries'][0]['query'] = '改写检索词'
        with self.assertRaises(ValueError):
            finalize(brief, plan)

    def test_independence_and_original_kind_survive_merge(self):
        brief, plan = self._final()
        self.assertEqual(brief['evidence'][0]['independence_key'], 'fixture-author')
        self.assertEqual(brief['evidence'][0]['kind'], 'community')
        final = finalize(brief, plan)
        self.assertEqual(final['research']['examples'][0]['independence_key'], 'fixture-author')

    def test_product_evidence_not_rendered_as_product_link(self):
        research = copy.deepcopy(self.research)
        research['evidence']['web'][0]['kind'] = 'product'
        brief, plan = self._final(research)
        report = render_html(finalize(brief, plan))
        self.assertNotIn('<a href="https://www.example.org/gift-photo-book"', report)


if __name__ == '__main__':
    unittest.main()
