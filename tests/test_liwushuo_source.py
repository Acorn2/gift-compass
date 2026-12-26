from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "gift-planning" / "scripts"))

from prepare_brief import prepare
from research_sources import build_plan, liwushuo_queries


class LiwushuoSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.request = json.loads((ROOT / "tests/fixtures/friend-birthday.json").read_text(encoding="utf-8"))

    def test_search_plan_omits_private_profile(self) -> None:
        self.request["recipient_profile"] = "住在秘密地址"
        self.request["known_preferences"] = ["摄影，住在秘密地址"]
        self.request["research_requested"] = ["liwushuo"]
        self.assertEqual(liwushuo_queries(self.request), ["朋友 生日 祝福 礼物 推荐 清单", "摄影 生日 礼物 推荐"])
        queries = build_plan(self.request)["queries"][0]["query"]
        self.assertNotIn("秘密地址", str(queries))

    def test_only_verified_guide_with_allowed_host_enters_brief(self) -> None:
        supplied = {
            "retrieved_at": "2026-09-27T00:00:00+00:00",
            "source_status": {"liwushuo": {"status": "ready"}},
            "evidence": {"liwushuo": [
                {"content_ref": "https://m.liwushuo.com/posts/SEARCH1", "detail_status": "search_only"},
                {"content_ref": "https://m.liwushuo.com/posts/ABC123?utm_source=test", "detail_status": "verified", "summary": "文章讨论体验礼物", "signals": ["体验"]},
                {"content_ref": "https://m.liwushuo.com.evil.example/posts/FAKE", "detail_status": "verified"},
            ]},
        }
        brief = prepare(self.request, supplied_research_plan=supplied)
        self.assertEqual([row["ref"] for row in brief["evidence"]], ["https://m.liwushuo.com/posts/ABC123"])
        with self.assertRaises(ValueError):
            prepare(self.request, offline=True, supplied_research_plan=supplied)
        search_only = {**supplied, "evidence": {"liwushuo": supplied["evidence"]["liwushuo"][:1]}}
        self.assertEqual(prepare(self.request, supplied_research_plan=search_only)["source_status"]["liwushuo"]["status"], "degraded")


if __name__ == "__main__":
    unittest.main()
