"""No account or network access. Exercise both sides of the stop protocol."""
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.test_xiaohongshu_runtime import Client, XiaohongshuMcpAdapter, XhsRuntime
from xhs_core.storage import write_json
from xhs_core.xhs_client import XhsError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/xiaohongshu-mcp"))
from readonly_server import handle_request

RUN = "a" * 64


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.home = root / "gift"
        self.shared = root / ".xiaohongshu-search"
        self.peer = self.shared / "state/research-pause.json"
        self.peer.parent.mkdir(mode=0o700, parents=True)
        self.local = self.home / "state/research-pause.json"
        env = patch.dict(os.environ, {"HOME": str(root), "GIFT_XHS_ACCOUNT_HOME": str(self.shared),
                         "XHS_ACCOUNT_WAIT_SECONDS": "0"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.client = Client()

    def worker(self):
        return XiaohongshuMcpAdapter(home=self.home, client=self.client, account_home=self.shared)

    def test_auto_detect_and_honor_existing_peer_pause_before_even_login(self):
        with patch.dict(os.environ, GIFT_XHS_ACCOUNT_HOME=""):
            self.assertEqual(XhsRuntime().shared, self.shared)
            self.assertIsNone(XhsRuntime(home=self.home).shared)
        write_json(self.peer, {"status": "risk_control"})
        original = self.peer.read_bytes()
        worker = self.worker()
        self.assertTrue(worker.runtime.diagnostics()["shared_pause"])
        for result in (worker.discover("礼物", refresh=True)[0], worker.check_source_status(recheck=True)):
            self.assertEqual(result["code"], "risk_control")
            self.assertTrue(result["shared_pause"])
            self.assertFalse(result["network_called"])
        self.assertFalse(self.local.exists())
        self.assertEqual(self.peer.read_bytes(), original)
        self.assertEqual(self.client.calls, [])

    def test_busy_peer_blocks_without_writing_pause(self):
        with (self.peer.parent / "research.lock").open("wb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.worker().discover("生日")[0]["code"], "account_busy")
            self.assertEqual(self.client.calls, [])
        self.assertEqual(self.worker().discover("生日")[0]["status"], "ready")
        self.assertFalse(self.peer.exists())

    def test_mirror_and_recheck_only_matching_own_pause(self):
        self.client.search = RuntimeError("HTTP 429")
        worker = self.worker()
        self.assertEqual(worker.discover("生日")[0]["code"], "rate_limit")
        self.assertEqual(json.loads(self.peer.read_text())["status"], "risk_control")
        self.assertEqual(json.loads(self.local.read_text())["status"], "mcp_rate_limited")
        self.assertEqual(self.peer.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.worker().discover("其他", run_id=RUN)[0]["code"], "rate_limit")
        self.assertEqual(self.client.calls, ["check_login_status", "search_feeds"])
        self.assertEqual(worker.check_source_status(recheck=True)["status"], "ready")
        self.assertFalse(self.peer.exists())
        self.assertFalse(self.local.exists())
        worker.discover("生日")
        write_json(self.peer, {"status": "auth_required"})
        before = list(self.client.calls)
        self.assertTrue(worker.check_source_status(recheck=True)["shared_pause"])
        self.assertEqual(self.client.calls, before)
        self.assertTrue(self.local.exists())
        self.assertTrue(self.peer.exists())

    def test_partial_image_reuse_without_silent_detail_or_search(self):
        self.client.detail["data"]["note"]["imageList"] = [
            {"urlDefault": f"https://sns-img.xhscdn.com/photo{i}"} for i in (1, 2)]
        old = self.worker()
        _, cards = old.discover("生日", run_id=RUN)
        _, notes = old.read_candidate(cards[0]["candidate_id"], run_id=RUN)
        ref = notes[0]["content_ref"]
        with patch("xhs_images.fetch_image", return_value=(b"sample", "jpg")) as fetch:
            old.read_images(ref, [1], run_id=RUN)
            before = list(self.client.calls)
            new = self.worker()
            _, cards = new.discover("生日", run_id=RUN)
            new.read_candidate(cards[0]["candidate_id"], run_id=RUN)
            status = new.read_images(ref, [1, 2], run_id=RUN)
            self.assertEqual(status["code"], "image_context_expired")
            self.assertEqual(status["missing_indices"], [2])
            self.assertTrue(status["images"][0]["cache_hit"])
            self.assertFalse(status["network_called"])
            self.assertEqual(self.client.calls, before)
            fetch.assert_called_once()
            _, cards = new.discover("生日", run_id=RUN, refresh=True)
            for _ in range(2):
                new.read_candidate(cards[0]["candidate_id"], run_id=RUN, refresh_images=True)
            status = new.read_images(ref, [1, 2], run_id=RUN)
            self.assertEqual(status["calls"], {"read_images": 1})
            self.assertEqual(status["run_calls"], {"check_login_status": 2, "search_feeds": 2,
                                                   "get_feed_detail": 2, "read_images": 2})
            self.assertEqual(fetch.call_count, 2)

    def test_two_failed_details_stop_this_run_across_workers_before_network(self):
        self.client.detail = RuntimeError("note_not_found")
        with patch("time.monotonic", return_value=42), patch("time.sleep") as sleep:
            for i in range(2):
                worker = self.worker()
                self.client.search["feeds"][0]["id"] = f"id{i}"
                _, cards = worker.discover(f"关键词{i}", run_id=RUN)
                result, _ = worker.read_candidate(cards[0]["candidate_id"], run_id=RUN)
                self.assertEqual(result["detail_failures"], i + 1)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [3.0, 2.0])
        self.assertEqual(result["code"], "detail_failure_limit")
        self.assertEqual(result["last_error"], "note_unavailable")
        before = list(self.client.calls)
        status, _ = self.worker().discover("待补", run_id=RUN, refresh=True)
        self.assertEqual(status["stop_reason"], "detail_failure_limit")
        self.assertEqual(status["run_calls"]["get_feed_detail"], 2)
        self.assertEqual(self.client.calls, before)
        self.assertFalse(self.peer.exists())
        self.assertFalse(self.local.exists())
        progress = next((self.home / "state/progress").glob("*.json"))
        self.assertNotRegex(progress.read_text(), "关键词|private|id0|id1|note1|xsec")
        self.assertEqual(progress.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.home / "state/last-search.json").stat().st_mode & 0o777, 0o600)

    def test_success_resets_failures_cache_does_not_count_or_sleep(self):
        worker = self.worker()
        success = self.client.detail
        with patch("time.monotonic", return_value=100), patch("time.sleep") as sleep:
            for i, reply in enumerate((RuntimeError("note_not_found"), success, RuntimeError("note_not_found"))):
                self.client.search["feeds"][0]["id"] = f"id{i}"
                self.client.detail = reply
                _, cards = worker.discover(str(i))
                status, _ = worker.read_candidate(cards[0]["candidate_id"])
                self.assertEqual(status["detail_failures"], 0 if i == 1 else 1)
                if i == 1:
                    cached_search, _ = worker.discover(str(i))
                    self.assertFalse(cached_search["network_called"])
                    cached, _ = worker.read_candidate(cards[0]["candidate_id"])
                    self.assertFalse(cached["network_called"])
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [3.0, 2.0, 3.0, 2.0])
            self.assertEqual(self.client.calls.count("check_login_status"), 1)

    def test_image_limit_stops_at_first_error_and_preserves_first_file(self):
        self.client.detail["data"]["note"]["imageList"] = [
            {"urlDefault": f"https://sns-img.xhscdn.com/photo{i}"} for i in range(3)]
        worker = self.worker()
        _, cards = worker.discover("礼物")
        _, notes = worker.read_candidate(cards[0]["candidate_id"])
        ref = notes[0]["content_ref"]
        with patch("xhs_images.fetch_image", side_effect=[(b"sample", "jpg"), XhsError("image_rate_limited")]) as fetch:
            result = worker.read_images(ref, [1, 2, 3])
            self.assertEqual(result["code"], "image_rate_limited")
            self.assertEqual(result["calls"], {"read_images": 2})
            self.assertEqual(result["missing_indices"], [2, 3])
            self.assertEqual(result["images"][0]["image_index"], 1)
            self.assertFalse(worker.read_images(ref, [2])["network_called"])
            self.assertEqual(fetch.call_count, 2)
        self.assertEqual(json.loads(self.peer.read_text())["status"], "risk_control")

    def test_ten_notes_thirty_images_replay_without_new_requests_or_fake_reviews(self):
        self.client.search["feeds"] = [
            {"id": f"note{i}", "title": f"笔记{i}", "xsecToken": f"temp-{i}"} for i in range(10)]
        self.client.detail["data"]["note"]["imageList"] = [
            {"urlDefault": f"https://sns-img.xhscdn.com/photo{i}"} for i in range(3)]
        with patch("xhs_images.fetch_image", return_value=(b"fixture", "jpg")) as fetch, patch("time.sleep"):
            for replay in (False, True):
                worker = self.worker()
                status, cards = worker.discover("生日", limit=10, run_id=RUN)
                self.assertEqual(len(cards), 10)
                self.assertEqual(status["cache_hit"], replay)
                for card in cards:
                    status, notes = worker.read_candidate(card["candidate_id"], run_id=RUN)
                    self.assertEqual(status["cache_hit"], replay)
                    note = notes[0]
                    status = worker.read_images(note["content_ref"], [1, 2, 3], run_id=RUN)
                    self.assertEqual(status["cache_hit"], replay)
                    self.assertEqual(note["visual_review"]["status"], "pending")
                self.assertEqual(status["run_calls"], {"check_login_status": 1, "search_feeds": 1,
                                                       "get_feed_detail": 10, "read_images": 30})
                self.assertEqual(len(self.client.calls), 12)
                self.assertEqual(fetch.call_count, 30)

    def test_image_timeout_stops_current_run_without_account_pause(self):
        self.client.detail["data"]["note"]["imageList"] = [
            {"urlDefault": f"https://sns-img.xhscdn.com/photo{i}"} for i in range(2)]
        worker = self.worker()
        _, cards = worker.discover("礼物", run_id=RUN)
        _, notes = worker.read_candidate(cards[0]["candidate_id"], run_id=RUN)
        with patch("xhs_images.fetch_image", side_effect=TimeoutError) as fetch:
            result = worker.read_images(notes[0]["content_ref"], [1, 2], run_id=RUN)
            self.assertEqual(result["stop_reason"], "request_timeout")
            self.assertEqual(result["missing_indices"], [1, 2])
            fetch.assert_called_once()
        self.assertFalse(self.worker().discover("更多", run_id=RUN)[0]["network_called"])
        self.assertFalse(self.peer.exists())
        self.assertFalse(self.local.exists())

    def test_probe_timeout_stops_run_without_counting_a_login(self):
        worker = self.worker()
        with patch.object(self.client, "list_tools", side_effect=XhsError("request_timeout")) as probe:
            for _ in range(2):
                status, _ = worker.discover("礼物", run_id=RUN)
                self.assertEqual(status["stop_reason"], "request_timeout")
                self.assertEqual(status["calls"], {})
                self.assertEqual(status["run_probes"], 1)
            probe.assert_called_once()
        self.assertFalse(self.client.calls)

    def test_mcp_uses_same_run_and_rejects_wrong_options(self):
        adapter = self.worker()
        def call(name, **args):
            return handle_request({"id": 1, "method": "tools/call",
                                   "params": {"name": name, "arguments": args}}, lambda: adapter)
        for args in ({"run_id": "invalid"}, {"refresh": 1}, {"refresh_images": True}, {"recheck": True}):
            self.assertEqual(call("search_gift_examples", query="关键词", **args)["error"]["code"], -32602)
        self.assertFalse(self.client.calls)
        search = call("search_gift_examples", query="关键词", run_id=RUN)["result"]["structuredContent"]
        detail = call("read_gift_example", candidate_id=search["candidates"][0]["candidate_id"],
                      run_id=RUN)["result"]["structuredContent"]
        result = call("read_gift_images", content_ref=detail["evidence"][0]["content_ref"], indices=[1],
                      run_id=RUN)["result"]["structuredContent"]
        self.assertEqual(result["run_calls"], {"check_login_status": 1, "search_feeds": 1, "get_feed_detail": 1})
        self.assertFalse(result["network_called"])
