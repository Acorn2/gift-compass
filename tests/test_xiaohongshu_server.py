from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = ROOT / "tools" / "xiaohongshu-mcp" / "readonly_server.py"
SPEC = importlib.util.spec_from_file_location("gift_xiaohongshu_server", SERVER_PATH)
assert SPEC and SPEC.loader
server = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(server)


class XiaohongshuReadOnlyServerTest(unittest.TestCase):
    def test_tool_discovery_does_not_check_login(self) -> None:
        def fail_if_connected():
            raise AssertionError("unexpected MCP connection")

        for request in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ):
            response = server.handle_request(request, adapter_factory=fail_if_connected)
            self.assertIn("result", response)

    def test_stdio_exposes_only_gift_research(self) -> None:
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ]
        result = subprocess.run(
            [sys.executable, str(SERVER_PATH)],
            input="\n".join(json.dumps(message) for message in messages) + "\n",
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        responses = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([response["id"] for response in responses], [1, 2])
        self.assertEqual(
            [tool["name"] for tool in responses[1]["result"]["tools"]],
            ["search_gift_examples", "read_gift_example", "read_gift_images", "research_gift_examples"],
        )
        self.assertTrue(all(tool.get("annotations", {}).get("readOnlyHint") is True for tool in responses[1]["result"]["tools"]))
        ping = server.handle_request({"jsonrpc": "2.0", "id": 9, "method": "ping", "params": {}})
        self.assertEqual(ping, {"jsonrpc": "2.0", "id": 9, "result": {}})

    def test_tool_returns_only_normalized_evidence(self) -> None:
        class FakeAdapter:
            def collect_evidence(self, query: str, *, limit: int):
                self.query = query
                self.limit = limit
                return {"status": "ready"}, [{"title": "送礼案例", "summary": "简短摘要"}]

        adapter = FakeAdapter()
        response = server.handle_request(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                "name": "research_gift_examples",
                "arguments": {"query": "见家长 送礼", "limit": 2},
            }},
            adapter_factory=lambda: adapter,
        )
        self.assertEqual(adapter.limit, 2)
        self.assertEqual(response["result"]["structuredContent"]["evidence"][0]["title"], "送礼案例")
        self.assertNotIn("comments", json.dumps(response, ensure_ascii=False))

    def test_write_tool_is_not_available(self) -> None:
        response = server.handle_request(
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
                "name": "publish_content", "arguments": {},
            }}
        )
        self.assertEqual(response["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
