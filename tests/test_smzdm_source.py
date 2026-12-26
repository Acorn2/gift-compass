from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "gift-planning" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "gift-planning"))

from adapters.smzdm_openapi import SmzdmOpenApiAdapter, sign_parameters
from prepare_brief import prepare
from research_sources import build_plan, smzdm_queries


class SmzdmSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.request = json.loads((ROOT / "tests/fixtures/friend-birthday.json").read_text(encoding="utf-8"))

        class NoXiaohongshu:
            def service_available(self):
                return False

        self.no_xiaohongshu = NoXiaohongshu()

    def test_official_signature_example(self) -> None:
        parameters = {"timestamp": "1480411125", "app_key": "123456789", "order_status": "1", "page_size": "10", "page": "1"}
        self.assertEqual(sign_parameters(parameters, "88888888"), "27C4D45CE6F51B71493FC2B9AA80DB23")

    def test_queries_omit_private_profile_and_budget(self) -> None:
        self.request["recipient_profile"] = "姓名地址"
        self.request["known_preferences"] = ["摄影，住在秘密地址"]
        self.request["budget_range"] = "私人预算"
        queries = smzdm_queries(self.request)
        self.assertEqual(queries, ["朋友 生日 祝福 送礼 经验 避坑", "摄影 生日 礼物 体验"])
        self.assertNotIn("秘密地址", str(queries))
        self.request["research_requested"] = ["smzdm"]
        self.assertTrue(all(query.startswith("site:post.smzdm.com ") for query in build_plan(self.request)["queries"][0]["query"]))

    def test_adapter_does_not_store_products(self) -> None:
        class Adapter(SmzdmOpenApiAdapter):
            def __init__(self):
                super().__init__(app_key="test", app_secret="test")

            def _get(self, path, parameters):
                if path.endswith("/search/list"):
                    return {"status": True, "data": {"rows": [{"article_id": "abc123", "article_url": "https://post.smzdm.com/p/abc123/"}]}}
                return {"error_code": 0, "data": {
                    "article_url_pc": "https://post.smzdm.com/p/abc123/?track=1",
                    "content": "<p>提前确认兴趣，包装附卡片。</p><p>品牌X 199元 去购买</p>",
                    "publishtime": "2026-09-20 12:00:00",
                }}

        status, evidence = Adapter().collect_queries(["送礼 经验"], limit=5)
        self.assertEqual(status["status"], "ready")
        self.assertEqual(evidence[0]["content_ref"], "https://post.smzdm.com/p/abc123/")
        self.assertNotIn("品牌X", json.dumps(evidence, ensure_ascii=False))

    def test_explicit_openapi_enters_brief(self) -> None:
        class Adapter:
            def configured(self):
                return True

            def collect_queries(self, queries, *, limit):
                return {"status": "ready", "reason": "已读取文章"}, [{
                    "content_ref": "https://post.smzdm.com/p/abc123/", "summary": "确认包装和使用习惯",
                    "signals": ["包装"], "detail_status": "verified",
                }]

        self.request["research_requested"] = ["smzdm"]
        brief = prepare(self.request, adapter=self.no_xiaohongshu, smzdm_adapter=Adapter())
        self.assertEqual(brief["source_status"]["smzdm"]["status"], "ready")
        self.assertEqual(brief["evidence"][0]["ref"], "https://post.smzdm.com/p/abc123")
        offline = prepare(self.request, offline=True, adapter=self.no_xiaohongshu, smzdm_adapter=Adapter())
        self.assertEqual(offline["source_status"]["smzdm"]["status"], "blocked_by_user")

    def test_configured_openapi_is_not_used_by_default(self) -> None:
        class Adapter:
            def configured(self):
                return True

            def collect_queries(self, queries, *, limit):
                raise AssertionError("什么值得买不能自动检索")

        brief = prepare(self.request, adapter=self.no_xiaohongshu, smzdm_adapter=Adapter())
        self.assertNotIn("smzdm", brief["source_status"])

    def test_supplied_article_does_not_call_network(self) -> None:
        class NoNetwork:
            def service_available(self):
                raise AssertionError("导入研究结果时不检查 MCP")

        supplied = {
            "retrieved_at": "2026-09-27T00:00:00+00:00",
            "source_status": {"smzdm": {"status": "ready"}},
            "evidence": {"smzdm": [
                {"content_ref": "https://post.smzdm.com/p/abc123/", "detail_status": "search_only"},
                {"content_ref": "https://post.smzdm.com/p/def456/?tracking=1", "detail_status": "verified", "summary": "文章提醒提前核对包装和预算。", "signals": ["预算", "包装"]},
            ]},
        }
        brief = prepare(self.request, adapter=NoNetwork(), supplied_research_plan=supplied)
        self.assertEqual([row["ref"] for row in brief["evidence"]], ["https://post.smzdm.com/p/def456"])
        with self.assertRaises(ValueError):
            prepare(self.request, offline=True, supplied_research_plan=supplied)
        with self.assertRaises(ValueError):
            prepare(self.request, supplied_research_plan={**supplied, "retrieved_at": "unknown"})
        search_only = {**supplied, "evidence": {"smzdm": supplied["evidence"]["smzdm"][:1]}}
        self.assertEqual(prepare(self.request, supplied_research_plan=search_only)["source_status"]["smzdm"]["status"], "degraded")

    def test_detail_from_other_host_is_discarded(self) -> None:
        class Adapter(SmzdmOpenApiAdapter):
            def __init__(self):
                super().__init__(app_key="test", app_secret="test")

            def _get(self, path, parameters):
                if path.endswith("/search/list"):
                    return {"status": True, "data": {"rows": [{"article_id": "abc123"}]}}
                return {"error_code": 0, "data": {"article_url_pc": "https://shop.example/p/abc123/", "content": "送礼包装经验"}}

        status, evidence = Adapter().collect_queries(["送礼经验"], limit=5)
        self.assertEqual(status["status"], "degraded")
        self.assertEqual(evidence, [])


if __name__ == "__main__":
    unittest.main()
