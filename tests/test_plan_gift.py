from __future__ import annotations

import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "gift-planning" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "gift-planning"))

from adapters.xiaohongshu_mcp import XiaohongshuMcpAdapter
from audit_recommendation import audit_model_plan
from plan_gift import finalize
from prepare_brief import prepare
from render_html import render_html
from research_sources import xiaohongshu_queries


class GiftPlanWorkflowTest(unittest.TestCase):
    def setUp(self) -> None:
        self.request = json.loads((ROOT / "tests/fixtures/friend-birthday.json").read_text(encoding="utf-8"))
        self.plan = json.loads((ROOT / "tests/samples/model-plan-friend-birthday.json").read_text(encoding="utf-8"))

    def test_auto_research_reaches_brief_and_requires_evidence_review(self) -> None:
        class Adapter:
            def service_available(self):
                return True

            def collect_queries(self, queries, *, limit):
                self.queries = queries
                return {"status": "ready", "reason": "已读取详情"}, [{
                    "content_ref": "https://www.xiaohongshu.com/explore/note-1?tracking=1",
                    "title": "朋友生日礼物记录",
                    "query": queries[0],
                    "published_at": "2026-09-20T00:00:00+00:00",
                    "summary": "有人将共同照片整理成小册，先确认隐私边界。",
                    "signals": ["纪念"],
                    "detail_status": "verified",
                }]

        adapter = Adapter()
        brief = prepare(self.request, adapter=adapter)
        self.assertEqual(len(adapter.queries), 2)
        self.assertEqual(brief["evidence"][0]["ref"], "https://www.xiaohongshu.com/explore/note-1")
        self.assertEqual(brief["evidence"][0]["query"], adapter.queries[0])
        self.assertEqual(brief["source_queries"][0]["query"], adapter.queries)
        self.assertFalse(audit_model_plan(self.plan, brief)["valid"])
        plan = copy.deepcopy(self.plan)
        plan["decision"]["evidence_review"] = [{
            "ref": brief["evidence"][0]["ref"], "decision": "used",
            "basis_excerpt": "有人将共同照片整理成小册，先确认隐私边界。",
            "effect": "提醒照片小册只在私下交付，并先确认照片使用边界。",
        }]
        with self.assertRaisesRegex(ValueError, "auditable public research round"):
            finalize(brief, plan)

        plan["decision"]["evidence_review"][0]["decision"] = "considered"
        self.assertTrue(audit_model_plan(plan, brief)["valid"])
        plan["decision"]["evidence_review"][0]["decision"] = "rejected"
        self.assertFalse(audit_model_plan(plan, brief)["valid"])
        plan["decision"]["evidence_review"][0]["decision"] = "used"
        plan["decision"]["evidence_review"][0]["basis_excerpt"] = "笔记里并不存在的原句。"
        self.assertIn("evidence review basis_excerpt must quote 10-120 characters from the retained note body", audit_model_plan(plan, brief)["errors"])
        plan["decision"]["evidence_review"][0]["basis_excerpt"] = "有人将共同照片整理成小册，先确认隐私边界。"
        brief["source_queries"] = []
        self.assertIn("xiaohongshu evidence query is not recorded in brief.source_queries", audit_model_plan(plan, brief)["errors"])

    def test_unavailable_or_search_only_source_is_not_evidence(self) -> None:
        class Unavailable:
            def service_available(self):
                return False

            def collect_queries(self, *args, **kwargs):
                raise AssertionError("unavailable service must not be queried")

        brief = prepare(self.request, adapter=Unavailable())
        self.assertEqual(brief["evidence"], [])
        self.assertTrue(audit_model_plan(self.plan, brief)["valid"])

        class SearchOnly:
            def service_available(self):
                return True

            def collect_queries(self, queries, *, limit):
                return {"status": "ready"}, [{
                    "content_ref": "https://www.xiaohongshu.com/explore/unknown",
                    "detail_status": "search_only", "summary": "摘要不能当正文",
                }]

        brief = prepare(self.request, adapter=SearchOnly())
        self.assertEqual(brief["evidence"], [])
        self.assertEqual(brief["source_status"]["xiaohongshu"]["status"], "degraded")

    def test_host_can_target_a_research_gap_without_private_profile(self) -> None:
        class Adapter:
            def service_available(self):
                return True

            def collect_queries(self, queries, *, limit):
                self.queries = queries
                return {"status": "ready"}, [{
                    "content_ref": "https://www.xiaohongshu.com/explore/abc123",
                    "detail_status": "verified", "summary": "案例强调确认口味",
                }]

        adapter = Adapter()
        brief = prepare(self.request, adapter=adapter, targeted_xiaohongshu_queries=["朋友 摄影礼物 避免重复器材"])
        self.assertEqual(adapter.queries, ["朋友 摄影礼物 避免重复器材"])
        self.assertEqual(brief["source_queries"][0]["query"], adapter.queries)
        self.assertEqual(len(brief["evidence"]), 1)
        with self.assertRaises(ValueError):
            prepare(self.request, offline=True, targeted_xiaohongshu_queries=["朋友 摄影礼物"])
        with self.assertRaises(ValueError):
            prepare(self.request, adapter=adapter, targeted_xiaohongshu_queries=["朋友住址是某小区，怎么送礼"])

    def test_audit_rejects_vague_overbudget_duplicate_and_unverified_claims(self) -> None:
        brief = prepare(self.request, offline=True)
        self.assertTrue(audit_model_plan(self.plan, brief)["valid"])
        bad = copy.deepcopy(self.plan)
        bad["primary"]["items"][0]["name"] = "合适的礼物"
        bad["primary"]["items"][0]["budget_yuan"] = 500
        bad["primary"]["total_budget_yuan"] = 520
        self.assertFalse(audit_model_plan(bad, brief)["valid"])
        bad = copy.deepcopy(self.plan)
        bad["alternatives"][0]["items"] = copy.deepcopy(bad["primary"]["items"])
        bad["alternatives"][0]["total_budget_yuan"] = 260
        self.assertFalse(audit_model_plan(bad, brief)["valid"])
        bad = copy.deepcopy(self.plan)
        bad["decision"]["evidence_review"] = [{
            "ref": "https://www.xiaohongshu.com/explore/fake", "decision": "used", "effect": "虚构证据"
        }]
        self.assertFalse(audit_model_plan(bad, brief)["valid"])

    def test_audit_rejects_unknown_habit_as_primary_gift(self) -> None:
        request = copy.deepcopy(self.request)
        request.pop("known_preferences")
        request["avoidances"] = []
        brief = prepare(request, offline=True)
        plan = copy.deepcopy(self.plan)
        plan["request"] = request
        plan["primary"]["items"][0]["name"] = "精品红茶礼盒"
        self.assertIn("primary relies on unconfirmed tea habit", audit_model_plan(plan, brief)["errors"])
        plan["primary"]["items"][0]["name"] = "西洋参滋补礼盒"
        self.assertIn("primary relies on unconfirmed supplement habit", audit_model_plan(plan, brief)["errors"])

    def test_first_formal_unknown_preferences_cannot_claim_ready(self) -> None:
        request = {"recipient_relation": "女朋友父母", "occasion": "第一次正式见面", "budget_range": "2500元以内"}
        brief = prepare(request, offline=True)
        plan = copy.deepcopy(self.plan)
        plan["request"] = request
        plan["decision_status"] = "ready"
        self.assertIn("first formal meeting with unknown recipient preferences must be marked provisional", audit_model_plan(plan, brief)["errors"])

    def test_parent_home_visit_needs_two_gifts_and_user_requested_ritual_can_be_provisional(self) -> None:
        request = {
            "recipient_relation": "女朋友父母",
            "occasion": "上门拜访",
            "budget_range": "上限2500元",
            "style_preference": ["按烟酒茶礼数准备", "给叔叔阿姨分别准备"],
        }
        brief = prepare(request, offline=True)
        plan = copy.deepcopy(self.plan)
        plan["request"] = request
        plan["decision_status"] = "provisional"
        plan["primary"]["items"][0].update(name="500毫升白酒", role="送给叔叔的主礼")
        plan["primary"]["items"][1].update(name="红茶礼盒", role="送给阿姨的主礼")
        plan["primary"]["conditions"] = ["先确认叔叔是否饮酒、阿姨是否饮茶；习惯不符就替换对应礼物。"]
        self.assertTrue(audit_model_plan(plan, brief)["valid"])
        provisional_html = render_html(finalize(brief, plan))
        self.assertIn("核对习惯后再准备", provisional_html)
        self.assertIn("复制待核对清单", provisional_html)

        plan["primary"]["items"][1]["role"] = "全家分享的配礼"
        self.assertIn("parent home visit needs separate primary gifts for both parents", audit_model_plan(plan, brief)["errors"])
        plan["primary"]["items"][1]["role"] = "送给阿姨的主礼"
        plan["decision_status"] = "ready"
        self.assertIn("unconfirmed alcohol primary must be provisional", audit_model_plan(plan, brief)["errors"])

    def test_parent_home_visit_query_uses_composite_relation_and_ritual(self) -> None:
        request = {
            "recipient_relation": "女朋友父母", "occasion": "上门拜访",
            "style_preference": ["按烟酒茶等登门礼数准备", "给叔叔阿姨分别准备"],
        }
        queries = xiaohongshu_queries(request)
        self.assertEqual(queries[0], "见家长 上门拜访 送礼 礼数")
        self.assertEqual(queries[1], "见家长 烟酒茶 分别送礼")
        self.assertNotIn("朋友 拜访", " ".join(queries))

    def test_explicit_brand_request_needs_structured_brand_and_specification(self) -> None:
        request = {
            "recipient_relation": "女朋友父母", "occasion": "上门拜访",
            "budget_range": "上限2500元", "style_preference": ["按烟酒茶准备", "白酒和红茶写明品牌型号"],
        }
        brief = prepare(request, offline=True)
        plan = copy.deepcopy(self.plan)
        plan["request"] = request
        plan["decision_status"] = "provisional"
        plan["primary"]["items"][0].update(name="500毫升白酒", role="给叔叔的主礼")
        plan["primary"]["items"][1].update(name="红茶礼盒", role="给阿姨的主礼")
        plan["primary"]["conditions"] = ["先确认叔叔是否饮酒、阿姨是否饮茶。"]
        errors = audit_model_plan(plan, brief)["errors"]
        self.assertIn("primary.items[1].brand is required when a brand is requested", errors)
        self.assertIn("primary.items[2].specification is required when a brand is requested", errors)

    def test_brief_keeps_relevant_note_body_and_audit_rejects_stale_request(self) -> None:
        class Adapter:
            def service_available(self):
                return True

            def collect_queries(self, queries, *, limit):
                body = "给叔叔准备茶礼。" + "细节。" * 100 + "给阿姨准备独立礼物。"
                return {"status": "ready", "reason": "已读取详情"}, [{
                    "content_ref": "https://www.xiaohongshu.com/explore/note-2",
                    "title": "给父母分别准备礼物", "query": queries[0],
                    "summary": body, "detail_status": "verified", "signals": [],
                }]

        request = {"recipient_relation": "女朋友父母", "occasion": "上门拜访", "budget_range": "上限2500元"}
        brief = prepare(request, adapter=Adapter())
        self.assertIn("给阿姨准备独立礼物", brief["evidence"][0]["summary"])
        self.assertFalse(brief["evidence"][0]["content_truncated"])
        plan = copy.deepcopy(self.plan)
        plan["request"] = copy.deepcopy(request)
        plan["decision"]["evidence_review"] = [{
            "ref": brief["evidence"][0]["ref"], "decision": "considered",
            "basis_excerpt": "给阿姨准备独立礼物。", "effect": "笔记分别准备礼物。",
        }]
        plan["request"]["style_preference"] = ["补充的新要求"]
        brief["request"]["style_preference"] = ["补充的新要求"]
        self.assertIn("brief request fingerprint does not match", audit_model_plan(plan, brief)["errors"])

    def test_primary_cannot_include_explicitly_avoided_category(self) -> None:
        request = copy.deepcopy(self.request)
        request["avoidances"] = ["不送香水"]
        brief = prepare(request, offline=True)
        plan = copy.deepcopy(self.plan)
        plan["request"] = request
        plan["primary"]["items"][0]["name"] = "香水套装"
        self.assertIn("primary conflicts with stated perfume avoidance", audit_model_plan(plan, brief)["errors"])

    def test_html_escapes_user_context(self) -> None:
        request = copy.deepcopy(self.request)
        request["recipient_profile"] = "<script>alert(1)</script>"
        plan = copy.deepcopy(self.plan)
        plan["request"] = request
        plan["headline"] = "<script>alert(1)</script>"
        brief = prepare(request, offline=True)
        html = render_html(finalize(brief, plan))
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_queries_use_categories_not_private_profile(self) -> None:
        self.request["recipient_profile"] = "收礼人姓名和地址不应发送"
        self.request["known_preferences"] = ["摄影，也住在某个具体地址"]
        self.assertEqual(xiaohongshu_queries(self.request), ["朋友 生日 祝福 送礼 避雷", "摄影 生日 礼物 体验"])

    def test_adapter_searches_both_query_categories(self) -> None:
        class Client:
            def __init__(self):
                self.searches = []

            def list_tools(self):
                return {"check_login_status", "search_feeds", "get_feed_detail"}

            def call_tool(self, name, arguments=None):
                if name == "check_login_status":
                    return {"is_logged_in": True}
                if name == "search_feeds":
                    self.searches.append(arguments)
                    return {"items": [{"id": f"note-{len(self.searches)}", "xsec_token": "temporary", "title": "送礼体验"}]}
                return {"data": {"note": {"title": "送礼体验", "desc": "准备时先确认对方意愿"}}}

        client = Client()
        status, evidence = XiaohongshuMcpAdapter(client=client).collect_queries(["关系场合", "兴趣偏好"], limit=5)
        self.assertEqual(status["status"], "ready")
        self.assertEqual([item["keyword"] for item in client.searches], ["关系场合", "兴趣偏好"])
        self.assertEqual(len(evidence), 2)

    def test_title_only_xiaohongshu_detail_is_not_verified(self) -> None:
        class Client:
            def list_tools(self):
                return {"check_login_status", "search_feeds", "get_feed_detail"}

            def call_tool(self, name, arguments=None):
                if name == "check_login_status":
                    return {"is_logged_in": True}
                if name == "search_feeds":
                    return {"items": [{"id": "note-1", "xsec_token": "temporary", "title": "只有标题"}]}
                return {"data": {"note": {"title": "只有标题"}}}

        status, evidence = XiaohongshuMcpAdapter(client=Client()).collect_queries(["见家长 送礼"], limit=1)
        self.assertEqual(status["status"], "degraded")
        self.assertEqual(evidence[0]["detail_status"], "search_only")

    def test_setup_refuses_non_loopback_bind(self) -> None:
        path = ROOT / "tools" / "xiaohongshu-mcp" / "setup.py"
        spec = importlib.util.spec_from_file_location("gift_setup_for_bind_test", path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module, "BASE_URL", "http://0.0.0.0:18060"):
            with self.assertRaises(module.SetupError):
                module._host_port()


if __name__ == "__main__":
    unittest.main()
