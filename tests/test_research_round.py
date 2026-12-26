from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "gift-planning" / "scripts"))

from audit_recommendation import audit_model_plan
from plan_gift import finalize
from prepare_brief import prepare
from render_html import render_html
from research_round import make_agenda, merge_research


class ResearchRoundTest(unittest.TestCase):
    def setUp(self) -> None:
        self.request = json.loads((ROOT / "tests/fixtures/friend-birthday.json").read_text(encoding="utf-8"))
        self.initial = prepare(self.request, offline=True)
        self.draft = json.loads((ROOT / "tests/samples/model-plan-friend-birthday.json").read_text(encoding="utf-8"))

    def _research(self, agenda: dict) -> dict:
        urls = {
            "smzdm": "https://post.smzdm.com/p/abc123/",
            "liwushuo": "https://m.liwushuo.com/posts/ABC123",
            "zhihu": "https://www.zhihu.com/question/123456/answer/789",
            "official": "https://www.mct.gov.cn/whzx/example.html",
        }
        research = {
            "agenda_id": agenda["agenda_id"],
            "retrieved_at": "2026-09-28T12:00:00+00:00",
            "source_status": {}, "queries": [], "evidence": {},
        }
        for entry in agenda["source_queries"]:
            source = entry["source"]
            if source == "xiaohongshu":
                continue
            query = entry["query"][0]
            research["source_status"][source] = {"status": "ready", "attempted": True, "reason": "已打开详情"}
            research["queries"].append({"source": source, "query": [query]})
            row = {
                "content_ref": urls[source], "detail_status": "verified", "query": query,
                "title": f"{source}相关公开资料", "summary": "准备礼物之前先确认对方的实际习惯和使用条件。",
            }
            if source == "official":
                row["publisher"] = "文化和旅游部"
            research["evidence"][source] = [row]
        return research

    def test_multisource_round_works_without_xiaohongshu(self) -> None:
        agenda = make_agenda(self.initial, self.draft, xiaohongshu_available=False)
        self.assertEqual([row["source"] for row in agenda["source_queries"]], ["smzdm", "liwushuo", "zhihu", "official"])
        final_brief = merge_research(self.initial, self.draft, agenda, self._research(agenda))
        self.assertEqual(len(final_brief["evidence"]), 4)
        self.assertNotIn("xiaohongshu", final_brief["source_status"])
        final = copy.deepcopy(self.draft)
        final["decision"]["research_synthesis"] = "初稿的主礼保留；四类资料只支持先核对使用条件，不能证明收礼人的实际偏好。"
        final["decision"]["evidence_review"] = [{
            "ref": row["ref"], "decision": "considered",
            "basis_excerpt": "准备礼物之前先确认对方的实际习惯和使用条件。",
            "effect": f"已核对 {row['source']} 的说法；只作为条件提醒。",
        } for row in final_brief["evidence"]]
        self.assertTrue(audit_model_plan(final, final_brief)["valid"])
        html = render_html(finalize(final_brief, final))
        self.assertIn("检索前初稿", html)
        self.assertIn("知乎", html)
        self.assertIn("官方资料", html)
        self.assertNotIn("{&#x27;status&#x27;", html)
        self.assertNotIn("小红书：", html)

    def test_research_round_rejects_missing_source_and_stale_draft(self) -> None:
        agenda = make_agenda(self.initial, self.draft, xiaohongshu_available=False)
        research = self._research(agenda)
        del research["source_status"]["zhihu"]
        with self.assertRaisesRegex(ValueError, "zhihu needs an explicit search outcome"):
            merge_research(self.initial, self.draft, agenda, research)
        changed = copy.deepcopy(self.draft)
        changed["headline"] = "另一份初稿"
        with self.assertRaisesRegex(ValueError, "does not match"):
            merge_research(self.initial, changed, agenda, self._research(agenda))

    def test_xiaohongshu_is_appended_after_web_research_when_available(self) -> None:
        class Adapter:
            def service_available(self):
                return True

            def collect_queries(self, queries, *, limit):
                self.queries = queries
                return {"status": "ready", "reason": "已读取笔记正文"}, [{
                    "content_ref": "https://www.xiaohongshu.com/explore/note123",
                    "detail_status": "verified", "query": queries[0],
                    "title": "分享送礼准备", "summary": "提前问清实际喜好再准备礼物。",
                }]

        agenda = make_agenda(self.initial, self.draft, xiaohongshu_available=True)
        adapter = Adapter()
        brief = merge_research(self.initial, self.draft, agenda, self._research(agenda), xiaohongshu_adapter=adapter)
        self.assertEqual([row["source"] for row in brief["source_queries"]][-1], "xiaohongshu")
        self.assertEqual(len(brief["evidence"]), 5)
        self.assertEqual(brief["source_status"]["xiaohongshu"]["status"], "ready")
        final = copy.deepcopy(self.draft)
        final["decision"]["research_synthesis"] = "初稿主礼保留；四类网页资料与小红书笔记只提示先核对实际偏好。"
        final["decision"]["evidence_review"] = [{
            "ref": row["ref"], "decision": "considered",
            "basis_excerpt": "提前问清实际喜好再准备礼物。" if row["source"] == "xiaohongshu" else "准备礼物之前先确认对方的实际习惯和使用条件。",
            "effect": "已核对正文，不能推断这位收礼人的偏好。",
        } for row in brief["evidence"]]
        html = render_html(finalize(brief, final))
        self.assertIn("公开笔记 5", html)
        self.assertIn("公开网页链接未核验", html)
        self.assertNotIn('<a href="https://www.xiaohongshu.com/explore/note123"', html)

    def test_final_plan_must_explain_research_and_ignores_bad_official_page(self) -> None:
        agenda = make_agenda(self.initial, self.draft, xiaohongshu_available=False)
        research = self._research(agenda)
        research["evidence"]["official"][0]["content_ref"] = "http://127.0.0.1/private"
        brief = merge_research(self.initial, self.draft, agenda, research)
        self.assertEqual(len(brief["evidence"]), 3)
        self.assertEqual(brief["source_status"]["official"]["status"], "degraded")
        errors = audit_model_plan(self.draft, brief)["errors"]
        self.assertIn("final decision needs a concrete comparison with the first answer and the research", errors)
        brief["source_status"]["zhihu"]["attempted"] = False
        self.assertIn("research round did not record an attempt for zhihu", audit_model_plan(self.draft, brief)["errors"])

    def test_xiaohongshu_outage_does_not_erase_web_research(self) -> None:
        class Unavailable:
            def service_available(self):
                return False

            def collect_queries(self, *args, **kwargs):
                raise AssertionError("unavailable MCP must not be queried")

        agenda = make_agenda(self.initial, self.draft, xiaohongshu_available=True)
        brief = merge_research(self.initial, self.draft, agenda, self._research(agenda), xiaohongshu_adapter=Unavailable())
        self.assertEqual(len(brief["evidence"]), 4)
        self.assertEqual(brief["source_status"]["xiaohongshu"]["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
