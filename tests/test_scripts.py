from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "gift-planning" / "scripts"
FIXTURES = ROOT / "tests" / "fixtures"
ADAPTERS = ROOT / "skills" / "gift-planning" / "adapters"
sys.path.insert(0, str(ADAPTERS))

from xiaohongshu_mcp import XiaohongshuMcpAdapter


class GiftPlanningScriptsTest(unittest.TestCase):
    def run_script(
        self,
        name: str,
        *args: str,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command_env = os.environ.copy()
        runtime = tempfile.TemporaryDirectory()
        self.addCleanup(runtime.cleanup)
        command_env["GIFT_COMPASS_XIAOHONGSHU_MCP_HOME"] = runtime.name
        command_env["GIFT_XHS_ACCOUNT_HOME"] = runtime.name
        if env:
            command_env.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPTS / name), *args],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            env=command_env,
        )

    def test_all_fixed_scenarios_pass_request_preflight(self) -> None:
        fixtures = sorted(FIXTURES.glob("*.json"))
        self.assertEqual(len(fixtures), 10)
        for fixture in fixtures:
            result = self.run_script("preflight.py", str(fixture))
            self.assertEqual(result.returncode, 0, fixture.name + result.stdout + result.stderr)

    def test_all_fixed_scenarios_prepare_without_fake_recommendations(self) -> None:
        fixtures = sorted(FIXTURES.glob("*.json"))
        self.assertEqual(len(fixtures), 10)
        for fixture in fixtures:
            with tempfile.TemporaryDirectory() as directory:
                brief = Path(directory) / "brief.json"
                result = self.run_script("prepare_brief.py", str(fixture), "--output", str(brief), "--offline")
                self.assertEqual(result.returncode, 0, fixture.name + result.stderr)
                data = json.loads(brief.read_text(encoding="utf-8"))
                self.assertEqual(data["version"], 2)
                self.assertEqual(data["request"]["recipient_relation"], json.loads(fixture.read_text(encoding="utf-8"))["recipient_relation"])
                self.assertEqual(data["evidence"], [])

    def test_renderer_refuses_request_without_model_decision(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            brief = Path(directory) / "brief.json"
            html = Path(directory) / "result.html"
            prepared = self.run_script("prepare_brief.py", str(FIXTURES / "friend-birthday.json"), "--output", str(brief), "--offline")
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            result = self.run_script("plan_gift.py", str(brief), "--output", str(html))
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(html.exists())
            result = self.run_script("plan_gift.py", str(brief), "--recommendation", str(ROOT / "tests/samples/model-plan-friend-birthday.json"), "--output", str(html))
            self.assertEqual(result.returncode, 0, result.stderr)
            rendered = html.read_text(encoding="utf-8")
            self.assertIn("共同照片小册", rendered)
            self.assertIn("预算分配", rendered)
            self.assertIn("两套备选", rendered)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_research_plan_is_private_when_replacing_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "plan.json"
            out.touch(mode=0o644)
            result = self.run_script("research_sources.py", str(FIXTURES / "parents-visit.json"),
                                     "--output", str(out))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(out.read_text()), json.loads(result.stdout))

    def test_research_plan_is_explicitly_offline(self) -> None:
        result = self.run_script("research_sources.py", str(FIXTURES / "parents-visit.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertFalse(plan["network_called"])
        self.assertEqual(plan["requested_sources"], [])

    def test_execute_without_xiaohongshu_does_not_check_login(self) -> None:
        result = self.run_script("research_sources.py", str(FIXTURES / "parents-visit.json"), "--execute", env={"GIFT_XIAOHONGSHU_MCP_URL": "http://127.0.0.1:1/mcp"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["network_called"])

    def test_external_research_requires_explicit_request(self) -> None:
        request = json.loads((FIXTURES / "friend-birthday.json").read_text(encoding="utf-8"))
        request["research_requested"] = ["xiaohongshu", "official"]
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as handle:
            json.dump(request, handle, ensure_ascii=False)
            handle.flush()
            result = self.run_script("research_sources.py", handle.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["requested_sources"], ["xiaohongshu", "official"])
        self.assertEqual(plan["source_status"]["official"]["status"], "not_configured")
        self.assertEqual(len(plan["queries"]), 2)

    def test_xiaohongshu_execute_degrades_without_mcp_service(self) -> None:
        request = json.loads((FIXTURES / "friend-birthday.json").read_text(encoding="utf-8"))
        request["research_requested"] = ["xiaohongshu"]
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as handle:
            json.dump(request, handle, ensure_ascii=False)
            handle.flush()
            result = self.run_script(
                "research_sources.py",
                handle.name,
                "--execute",
                env={"GIFT_XIAOHONGSHU_MCP_URL": "http://127.0.0.1:1/mcp"},
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertTrue(plan["network_called"])
        self.assertIn(plan["source_status"]["xiaohongshu"]["status"], {"not_configured", "degraded", "unavailable"})
        self.assertEqual(plan["evidence"]["xiaohongshu"], [])

    def test_xiaohongshu_adapter_normalizes_read_only_evidence(self) -> None:
        class FakeClient:
            def list_tools(self) -> set[str]:
                return {"check_login_status", "search_feeds", "get_feed_detail"}

            def call_tool(self, name: str, arguments: dict | None = None) -> dict:
                if name == "check_login_status":
                    return {"is_logged_in": True}
                if name == "search_feeds":
                    self.search_arguments = arguments
                    return {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(
                                    {
                                        "items": [
                                            {
                                                "id": "note-1",
                                                "xsec_token": "secret-token",
                                                "title": "见家长送礼包装分享",
                                                "desc": "重点是包装和低压力表达",
                                                "url": "https://www.xiaohongshu.com/explore/note-1",
                                            }
                                        ]
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        ]
                    }
                if name == "get_feed_detail":
                    self.detail_arguments = arguments
                    return {"content": [{"type": "text", "text": '{"content":"详情摘要"}'}]}
                raise AssertionError(name)

        client = FakeClient()
        status, evidence = XiaohongshuMcpAdapter(client=client).collect_evidence("见家长 送礼")
        self.assertEqual(status["status"], "ready")
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["source_id"], "note-1")
        self.assertEqual(evidence[0]["evidence_kind"], "community_experience")
        self.assertEqual(evidence[0]["confidence"], "low")
        self.assertNotIn("xsec_token", json.dumps(evidence, ensure_ascii=False))
        self.assertEqual(client.detail_arguments["load_all_comments"], False)
        self.assertEqual(client.search_arguments, {"keyword": "见家长 送礼"})

    def test_xiaohongshu_adapter_reads_upstream_note_shape(self) -> None:
        class FakeClient:
            def list_tools(self) -> set[str]:
                return {"check_login_status", "search_feeds", "get_feed_detail"}

            def call_tool(self, name: str, arguments: dict | None = None) -> dict:
                if name == "check_login_status":
                    return {"content": [{"type": "text", "text": "✅ 已登录"}]}
                if name == "search_feeds":
                    return {
                        "content": [{"type": "text", "text": json.dumps({
                            "feeds": [{
                                "id": "note-1",
                                "xsecToken": "temporary-token",
                                "sourceUrl": "https://www.xiaohongshu.com/explore/note-1?xsec_token=temporary-token",
                                "noteCard": {"displayTitle": "见家长送礼实测"},
                            }]
                        }, ensure_ascii=False)}]
                    }
                if name == "get_feed_detail":
                    self.detail_arguments = arguments
                    return {"structuredContent": {"data": {"note": {
                        "noteId": "note-1",
                        "title": "见家长送礼实测",
                        "desc": "包装简单，提前确认家庭习惯。",
                        "time": 1789855200000,
                    }}}}
                raise AssertionError(name)

        client = FakeClient()
        status, evidence = XiaohongshuMcpAdapter(client=client).collect_evidence("见家长 送礼")
        self.assertEqual(status["status"], "ready")
        self.assertEqual(evidence[0]["title"], "见家长送礼实测")
        self.assertEqual(evidence[0]["summary"], "包装简单，提前确认家庭习惯。")
        self.assertEqual(evidence[0]["content_ref"], "https://www.xiaohongshu.com/explore/note-1")
        self.assertTrue(evidence[0]["published_at"].startswith("2026-"))
        self.assertEqual(client.detail_arguments["xsec_token"], "temporary-token")
        self.assertNotIn("temporary-token", json.dumps(evidence, ensure_ascii=False))

    def test_xiaohongshu_adapter_does_not_assume_unknown_login(self) -> None:
        class FakeClient:
            def list_tools(self) -> set[str]:
                return {"check_login_status", "search_feeds", "get_feed_detail"}

            def call_tool(self, name: str, arguments: dict | None = None) -> dict:
                self.assertion = name
                return {"content": [{"type": "text", "text": "状态暂不可用"}]}

        client = FakeClient()
        status, evidence = XiaohongshuMcpAdapter(client=client).collect_evidence("送礼")
        self.assertEqual(status["status"], "degraded")
        self.assertEqual(evidence, [])
        self.assertEqual(client.assertion, "check_login_status")

    def test_xiaohongshu_adapter_rejects_missing_tools(self) -> None:
        class FakeClient:
            def list_tools(self) -> set[str]:
                return {"check_login_status", "search_feeds"}

            def call_tool(self, name: str, arguments: dict | None = None) -> dict:
                raise AssertionError(f"unexpected call: {name}")

        status, evidence = XiaohongshuMcpAdapter(client=FakeClient()).collect_evidence("送礼")
        self.assertEqual(status["status"], "degraded")
        self.assertIn("get_feed_detail", status["reason"])
        self.assertEqual(evidence, [])

    def test_xiaohongshu_adapter_degrades_on_tool_error(self) -> None:
        class FakeClient:
            def list_tools(self) -> set[str]:
                return {"check_login_status", "search_feeds", "get_feed_detail"}

            def call_tool(self, name: str, arguments: dict | None = None) -> dict:
                if name == "check_login_status":
                    return {"is_logged_in": True}
                return {"isError": True, "content": [{"type": "text", "text": "搜索失败"}]}

        status, evidence = XiaohongshuMcpAdapter(client=FakeClient()).collect_evidence("送礼")
        self.assertEqual(status["status"], "degraded")
        self.assertEqual(evidence, [])

    def test_xiaohongshu_mcp_is_registered_for_plugin_hosts(self) -> None:
        expected = {
            "command": "python3",
            "args": ["./tools/xiaohongshu-mcp/readonly_server.py"],
            "cwd": ".",
        }
        servers = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual(servers, {"gift-xiaohongshu": expected})
        for manifest in (ROOT / "plugin.json", ROOT / ".codex-plugin/plugin.json"):
            self.assertEqual(json.loads(manifest.read_text(encoding="utf-8"))["mcpServers"], "./.mcp.json")

    def test_audit_rejects_purchase_scope(self) -> None:
        bad = {
            "assumptions": [],
            "directions": [
                {
                    "name": f"方向 {index}",
                    "core_idea": "idea",
                    "why_fit": "fit",
                    "best_for": "person",
                    "preparation": ["prepare"],
                    "risks": ["risk"],
                    "confidence": "low",
                }
                for index in range(1, 4)
            ],
            "ranking": ["a", "b", "c"],
            "avoid": ["avoid"],
            "card_message": "message",
            "needs_confirmation": ["confirm"],
            "source_status": {},
        }
        bad["directions"][0]["core_idea"] = "请点击购买链接下单"
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as handle:
            json.dump(bad, handle, ensure_ascii=False)
            handle.flush()
            result = self.run_script("audit_recommendation.py", handle.name)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("valid", result.stdout)


if __name__ == "__main__":
    unittest.main()
