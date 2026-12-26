"""No platform traffic. Only fixtures and an ephemeral loopback server."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/gift-planning/adapters"))
from xiaohongshu_mcp import XiaohongshuMcpAdapter
from xhs_core.xhs_client import TOOLS
from tests.test_xiaohongshu_runtime import Client


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.client = Client()

    def worker(self):
        return XiaohongshuMcpAdapter(client=self.client, home=self.home)

    def test_equivalent_query_different_filters_and_shared_note(self):
        worker = self.worker()
        worker.collect_queries(["  礼物　Ａ ", "礼物 a", "礼物  A", "礼物 b"])
        self.assertEqual(self.client.calls, ["check_login_status", "search_feeds", "get_feed_detail", "search_feeds"])
        _, rows = self.worker().collect_evidence("礼物 a", filters={"note_type": "图文"})
        self.assertTrue(rows[0]["cache_hit"])
        self.assertEqual(self.client.calls.count("search_feeds"), 3)
        self.assertEqual(self.client.calls.count("get_feed_detail"), 1)

    def test_scope_and_ttl(self):
        with patch("time.time", return_value=time.time()) as now:
            self.worker().collect_evidence("礼物")
            now.return_value += 1801
            status, rows = self.worker().collect_evidence("礼物")
            self.assertTrue(rows[0]["cache_hit"])
            self.assertEqual(status["calls"], {"check_login_status": 1, "search_feeds": 1})
            now.return_value += 86401
            self.worker().collect_evidence("礼物")
            self.assertEqual(self.client.calls.count("get_feed_detail"), 2)
            (self.home / "state/cookies.json").touch()
            self.worker().collect_evidence("礼物")
            self.assertEqual(self.client.calls.count("get_feed_detail"), 3)

    def test_only_explicit_refresh_renews_two_unopened_cards_and_no_credentials_in_history(self):
        self.client.search["feeds"].append({"id": "note2", "xsec_token": "fixture-credential", "title": "另一篇"})
        self.client.detail["data"]["note"]["desc"] = "介绍 fixture-credential https://fake.invalid/?signature=hidden"
        self.worker().discover("only-search")
        worker = self.worker()
        status, cards = worker.discover("only-search")
        self.assertFalse(status["network_called"])
        for card in cards:
            status, rows = worker.read_candidate(card["candidate_id"])
            self.assertEqual((status["code"], status["network_called"], rows), ("candidate_expired", False, []))
        self.assertEqual(self.client.calls, ["check_login_status", "search_feeds"])
        _, cards = worker.discover("only-search", refresh=True)
        self.assertFalse(worker.discover("only-search", refresh=True)[0]["network_called"])
        for card in cards:
            self.assertEqual(worker.read_candidate(card["candidate_id"])[0]["status"], "ready")
        self.assertEqual(self.client.calls.count("search_feeds"), 2)
        for path in (self.home / "state/history").glob("*.json"):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotRegex(path.read_text(), "private|fixture-credential|signature|xsec|only-search")

    def test_malformed_history_cannot_supply_a_candidate(self):
        self.worker().discover("礼物")
        path = next((self.home / "state/history").glob("*.json"))
        record = json.loads(path.read_text())
        record["value"] = [{"id": "malformed"}]
        path.write_text(json.dumps(record))
        status, rows = self.worker().discover("礼物")
        self.assertTrue(status["network_called"])
        self.assertEqual(rows[0]["title"], "设备验证")

    def test_mismatched_detail_not_cached(self):
        self.client.detail["data"]["note"]["noteId"] = "wrong"
        status, rows = self.worker().collect_evidence("礼物")
        self.assertEqual((status["code"], rows), ("invalid_response", []))
        self.assertEqual(len(list((self.home / "state/history").glob("*.json"))), 1)

    def test_empty_is_cached_briefly_but_error_is_never_empty(self):
        with patch("time.time", return_value=time.time()) as now:
            self.client.search = {"feeds": []}
            self.worker().discover("礼物")
            status, _ = self.worker().discover("礼物")
            self.assertEqual((status["code"], status["network_called"]), ("no_results", False))
            now.return_value += 121
            self.client.search = RuntimeError("timeout")
            status, _ = self.worker().discover("礼物")
            self.assertEqual(status["signal"], "timeout")
            self.assertEqual(self.client.calls.count("search_feeds"), 2)
            self.assertEqual(self.worker().runtime.diagnostics(), {"status": "no_pause"})

    def test_pause_reuse_diagnostics_and_explicit_recheck(self):
        self.client.detail["data"]["note"]["imageList"] = [{"urlDefault": "https://sns-img.xhscdn.com/photo?signature=hidden"}]
        worker = self.worker()
        _, cards = worker.discover("礼物")
        _, rows = worker.read_candidate(cards[0]["candidate_id"])
        ref = rows[0]["content_ref"]
        with patch("xhs_images.fetch_image", return_value=(b"fixture", "jpg")) as fetch:
            worker.read_images(ref, [1])
            self.client.search = RuntimeError("verification_required: access_frequency private")
            status, _ = worker.discover("新搜索")
            self.assertEqual((status["status"], status["signal"]), ("rate_limited", "access_frequency"))
            before = list(self.client.calls)
            worker = self.worker()
            status, cards = worker.discover("礼物")
            self.assertFalse(status["network_called"])
            self.assertEqual(status["pause"]["operation"], "search_feeds")
            _, history = worker.read_candidate(cards[0]["candidate_id"])
            self.assertEqual(history[0]["retrieved_at"], rows[0]["retrieved_at"])
            self.assertEqual(history[0]["visual_review"]["status"], "pending")
            self.assertTrue(worker.read_images(ref, [1])["images"][0]["cache_hit"])
            fetch.assert_called_once()
            self.assertEqual(worker.discover("不存在")[0]["signal"], "access_frequency")
            self.assertEqual(self.client.calls, before)
            self.assertNotIn("private", (self.home / "state/research-pause.json").read_text())
            self.client.login = RuntimeError("timed out")
            self.assertFalse(worker.check_source_status(recheck=True)["status"] == "ready")
            self.assertEqual(worker.runtime.diagnostics()["signal"], "access_frequency")
            self.client.login = {"logged_in": True}
            self.assertEqual(worker.check_source_status(recheck=True)["status"], "ready")
            self.assertEqual(worker.runtime.diagnostics(), {"status": "no_pause"})

    def test_error_signals_do_not_infer_frequency(self):
        for message, signal in [
            ("verification_required: 小红书需要验证码或设备验证", "risk_control"),
            ("verification_required: captcha_visible", "captcha_visible"),
            ("verification_required: device_verification", "device_verification"),
            ("verification_required: access_restricted", "access_restricted"),
            ("HTTP 429", "http_429"),
        ]:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as home:
                self.client.search = RuntimeError(message)
                worker = XiaohongshuMcpAdapter(client=self.client, home=home)
                status, _ = worker.collect_queries(["一", "二"])
                self.assertEqual(status["calls"]["search_feeds"], 1)
                self.assertEqual(worker.runtime.diagnostics()["signal"], signal)
                self.assertFalse(worker.discover("三")[0]["network_called"])


class StdioTests(unittest.TestCase):
    def test_two_processes_one_lookup_over_streamable_http(self):
        calls = []
        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if msg["method"] == "notifications/initialized":
                    self.send_response(202)
                    self.end_headers()
                    return
                if msg["method"] == "initialize":
                    result = {"protocolVersion": "2025-03-26"}
                elif msg["method"] == "tools/list":
                    result = {"tools": [{"name": name} for name in TOOLS]}
                else:
                    name = msg["params"]["name"]
                    calls.append(name)
                    if name == "search_feeds":
                        time.sleep(0.3)
                    data = {"check_login_status": {"logged_in": True},
                            "search_feeds": {"feeds": [{"id": "n1", "xsecToken": "only-in-memory"}]},
                            "get_feed_detail": {"data": {"note": {"noteId": "n1", "desc": "正文"}}}}[name]
                    result = {"content": [{"type": "text", "text": json.dumps(data)}]}
                response = {"jsonrpc": "2.0", "id": msg["id"], "result": result}
                body = ("event: message\ndata: " + json.dumps(response) + "\n\n").encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        with tempfile.TemporaryDirectory() as home, ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def run(query):
                request = {"method": "tools/call", "id": 1, "params": {
                    "name": "research_gift_examples", "arguments": {"query": query}}}
                result = subprocess.run([sys.executable, "-B", str(ROOT / "tools/xiaohongshu-mcp/readonly_server.py")],
                    input=json.dumps(request) + "\n", text=True, capture_output=True, check=True, timeout=10,
                    cwd=home, env={**os.environ, "HOME": home, "GIFT_COMPASS_XIAOHONGSHU_MCP_HOME": home,
                                   "GIFT_XIAOHONGSHU_MCP_URL": f"http://127.0.0.1:{server.server_port}/mcp",
                                   "XHS_ACCOUNT_WAIT_SECONDS": "5", "GIFT_XHS_ACCOUNT_HOME": home})
                self.assertNotIn("only-in-memory", result.stdout + result.stderr)
                return json.loads(result.stdout)["result"]["structuredContent"]
            try:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(run, ["生日  礼物", "生日 礼物"]))
            finally:
                server.shutdown()
                thread.join()
            self.assertEqual(calls, ["check_login_status", "search_feeds", "get_feed_detail"])
            self.assertEqual(sorted(r["source_status"]["network_called"] for r in results), [False, True])
            self.assertEqual(results[0]["evidence"][0]["retrieved_at"], results[1]["evidence"][0]["retrieved_at"])
