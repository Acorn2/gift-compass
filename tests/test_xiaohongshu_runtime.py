from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/gift-planning/adapters"))
from xiaohongshu_mcp import XiaohongshuMcpAdapter
from xhs_core.research import LOGIN_TTL
from xhs_core.storage import write_json
from xhs_core.xhs_client import TOOLS as REQUIRED_TOOLS, XhsError
from xhs_runtime import DEFAULT_ENDPOINT, XhsRuntime


class Client:
    def __init__(self):
        self.calls = []
        self.login = {"content": [{"type": "text", "text": "✅ 已登录\n昵称：验证码"}]}
        self.search = {"feeds": [{"id": "note1", "xsecToken": "private", "title": "设备验证"}]}
        self.detail = {"data": {"note": {"desc": "验证码", "imageList": [{}]}}}

    def list_tools(self):
        return REQUIRED_TOOLS

    def call_tool(self, name, arguments=None):
        self.calls.append(name)
        reply = {"check_login_status": self.login, "search_feeds": self.search,
                 "get_feed_detail": self.detail}[name]
        if isinstance(reply, Exception):
            raise reply
        return reply


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.client = Client()
        self.adapter = XiaohongshuMcpAdapter(client=self.client)

    def test_login_once_until_expiry_and_no_false_pause_from_content(self):
        with patch("time.monotonic", return_value=10) as now:
            _, cards = self.adapter.discover("生日")
            now.return_value += 30
            self.adapter.discover("礼物")
            status, _ = self.adapter.read_candidate(cards[0]["candidate_id"])
            self.assertEqual(status["status"], "ready")
            self.assertEqual(self.client.calls, ["check_login_status", "search_feeds", "search_feeds", "get_feed_detail"])
            now.return_value += LOGIN_TTL
            self.adapter.discover("礼盒")
            self.assertEqual(self.client.calls.count("check_login_status"), 2)

    def test_detail_challenge_stops_search_detail_and_image_requests(self):
        _, cards = self.adapter.discover("生日")
        key = cards[0]["candidate_id"]
        _, rows = self.adapter.read_candidate(key)
        self.client.search["feeds"][0]["id"] = "note2"
        _, cards = self.adapter.discover("新候选")
        key = cards[0]["candidate_id"]
        self.client.detail = RuntimeError("verification_required: 设备验证 private")
        status, rows2 = self.adapter.read_candidate(key)
        self.assertEqual((status["code"], rows2), ("risk_control", []))
        self.assertNotIn("private", str(status))
        before = list(self.client.calls)
        self.assertEqual(self.adapter.discover("礼物")[0]["code"], "risk_control")
        self.assertEqual(self.adapter.read_candidate(key)[0]["code"], "risk_control")
        with patch("xhs_images.prepare_images") as download:
            self.assertEqual(self.adapter.read_images(rows[0]["content_ref"], [1])["code"], "risk_control")
            download.assert_not_called()
        self.assertEqual(self.client.calls, before)

    def test_batch_stops_at_first_challenge_instead_of_continuing(self):
        self.client.detail = {"isError": True, "content": [{"type": "text", "text": "verification_required"}]}
        status, rows = self.adapter.collect_queries(["生日", "礼物"])
        self.assertEqual((status["status"], status["signal"], rows), ("unavailable", "risk_control", []))
        self.assertEqual(self.client.calls, ["check_login_status", "search_feeds", "get_feed_detail"])

    def test_duplicate_results_do_not_trigger_duplicate_details(self):
        with patch("time.sleep") as sleep:
            _, rows = self.adapter.collect_queries(["生日", "礼物"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(self.client.calls.count("get_feed_detail"), 1)
        self.assertEqual(sleep.call_count, 1)

    def test_failed_responses_clear_ready_state_and_hide_raw_errors(self):
        for reply, code in [
            ({"structuredContent": {"success": False, "message": "login_required"}}, "auth_required"),
            ({"content": [{"type": "text", "text": "设备验证"}]}, "risk_control"),
            (RuntimeError("HTTP 429"), "rate_limit"),
            (RuntimeError("timed out"), "transport"),
        ]:
            with self.subTest(code=code):
                client = Client()
                client.search = reply
                adapter = XiaohongshuMcpAdapter(client=client)
                self.assertEqual(adapter.discover("生日")[0]["code"], code)
                self.assertEqual(adapter.session._logged_in_until, 0)
        self.client.search = RuntimeError("unexpected private upstream value")
        self.assertNotIn("private", str(self.adapter.discover("生日")))


class SharedRuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.state = self.home / "gift" / "state"
        self.state.mkdir(mode=0o700, parents=True)
        self.pause = self.state / "research-pause.json"
        self.env = patch.dict(os.environ, {"HOME": str(self.home), "GIFT_COMPASS_XIAOHONGSHU_MCP_HOME": str(self.state.parent), "XHS_ACCOUNT_WAIT_SECONDS": "0"}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client = Client()

    def adapter(self):
        return XiaohongshuMcpAdapter(client=self.client, home=self.state.parent)

    def test_managed_auth_is_private_endpoint_bound_and_not_forwarded(self):
        auth = self.state / "service-auth.json"
        client = XiaohongshuMcpAdapter().session.client
        with patch.object(client.opener, "open") as send:
            for entry in (None, {"endpoint": "http://localhost:1234/mcp", "key": "a" * 64},
                          {"endpoint": DEFAULT_ENDPOINT, "key": "bad"}):
                if entry:
                    write_json(auth, entry)
                with self.assertRaises(XhsError) as error:
                    client._exchange("notifications/initialized", notification=True)
                self.assertEqual(error.exception.status, "mcp_auth_failed")
            send.assert_not_called()
            write_json(auth, {"endpoint": DEFAULT_ENDPOINT, "key": "a" * 64})
            auth.chmod(0o644)
            with self.assertRaises(XhsError):
                client._exchange("notifications/initialized", notification=True)
            send.assert_not_called()
            auth.chmod(0o600)
            client._exchange("notifications/initialized", notification=True)
            self.assertEqual(send.call_args.args[0].get_header("Authorization"), "Bearer " + "a" * 64)
        with patch.dict(os.environ, GIFT_XIAOHONGSHU_MCP_URL=DEFAULT_ENDPOINT):
            external = XiaohongshuMcpAdapter().session.client
            with patch.object(external.opener, "open") as send:
                external._exchange("notifications/initialized", notification=True)
                self.assertIsNone(send.call_args.args[0].get_header("Authorization"))

    def test_standalone_even_when_another_runtime_exists(self):
        (self.home / ".xiaohongshu-search/state").mkdir(parents=True)
        with patch.dict(os.environ, XHS_SEARCH_PORT="18765", XHS_MCP_URL="http://localhost:18062/mcp"):
            self.assertEqual(XhsRuntime().endpoint, DEFAULT_ENDPOINT)
            self.assertEqual(XhsRuntime().state, self.state)
        with patch.dict(os.environ, GIFT_XIAOHONGSHU_MCP_BASE_URL="http://localhost:18888"):
            self.assertEqual(XhsRuntime().endpoint, "http://localhost:18888/mcp")
        with patch.dict(os.environ, GIFT_XIAOHONGSHU_MCP_URL="https://example.org/mcp"):
            self.assertEqual(self.adapter().discover("生日")[0]["status"], "degraded")
            self.assertFalse(self.client.calls)

    def test_shared_account_lock_excludes_second_worker(self):
        with XhsRuntime().access():
            status, _ = self.adapter().discover("生日")
            self.assertEqual(status["code"], "account_busy")
            self.assertFalse(self.client.calls)
        self.assertFalse(self.pause.exists())
        self.assertEqual(self.adapter().discover("生日")[0]["status"], "ready")

    def test_persist_safe_pause_and_stop_cached_worker(self):
        old = self.adapter()
        old.discover("生日")
        self.client.detail = RuntimeError("verification_required private")
        status, _ = old.collect_queries(["生日", "礼物"])
        self.assertEqual(status["code"], "risk_control")
        self.assertEqual(json.loads(self.pause.read_text())["status"], "risk_control")
        self.assertEqual(self.pause.stat().st_mode & 0o777, 0o600)
        before = list(self.client.calls)
        for worker in (old, self.adapter()):
            self.assertEqual(worker.discover("礼物")[0]["code"], "risk_control")
        self.assertEqual(self.client.calls, before)

    def test_nested_login_failure_persists_but_invalid_pause_fails_closed(self):
        self.client.login = {"structuredContent": {"data": {"logged_in": False}}}
        self.assertEqual(self.adapter().discover("生日")[0]["code"], "auth_required")
        self.assertEqual(json.loads(self.pause.read_text())["status"], "auth_required")
        self.pause.write_text("{}")
        self.assertEqual(self.adapter().discover("礼物")[0]["code"], "account_state")
        self.assertEqual(self.client.calls, ["check_login_status"])
