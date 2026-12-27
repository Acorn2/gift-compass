from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch


SETUP_PATH = Path(__file__).resolve().parents[1] / "tools" / "xiaohongshu-mcp" / "setup.py"
SPEC = importlib.util.spec_from_file_location("gift_xiaohongshu_setup", SETUP_PATH)
assert SPEC and SPEC.loader
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


class XiaohongshuSetupTest(unittest.TestCase):
    def test_check_login_requires_running_service(self) -> None:
        with patch.object(setup, "_research_adapter") as factory:
            factory.return_value.service_available.return_value = False
            result = setup.check_login(Namespace())
        self.assertEqual(result["status"], "service_unavailable")
        self.assertIsNone(result["login_valid"])
        factory.return_value.check_source_status.assert_not_called()

    def test_check_login_uses_live_upstream_status(self) -> None:
        cases = [
            ({"status": "ready"}, "ready", True),
            ({"status": "blocked_by_user"}, "login_required", False),
            ({"status": "degraded", "reason": "工具不可用"}, "degraded", None),
            ({"status": "rate_limited", "reason": "需要人工验证"}, "rate_limited", None),
        ]
        for upstream, expected_status, expected_valid in cases:
            with self.subTest(upstream=upstream["status"]):
                with patch.object(setup, "_research_adapter") as factory:
                    factory.return_value.service_available.return_value = True
                    factory.return_value.check_source_status.return_value = upstream
                    result = setup.check_login(Namespace())
                    factory.return_value.check_source_status.assert_called_once()
                self.assertEqual(result["status"], expected_status)
                self.assertEqual(result["login_valid"], expected_valid)

    def test_diagnostics_is_local_and_resume_requires_explicit_recheck(self):
        with patch.object(setup, "_research_adapter") as factory:
            adapter = factory.return_value
            adapter.runtime.diagnostics.return_value = {"status": "no_pause"}
            args = setup.parser().parse_args(["diagnostics"])
            self.assertEqual(args.handler(args), {"status": "no_pause"})
            adapter.service_available.assert_not_called()
            adapter.check_source_status.assert_not_called()
            args = setup.parser().parse_args(["resume-account"])
            args.handler(args)
            adapter.check_source_status.assert_called_once_with(recheck=True)

    def test_installer_uses_local_overlay_and_verified_official_login(self):
        with (patch.object(setup, "_asset_path", return_value=Path("/fixture/server")),
              patch.object(setup.build_runtime, "build") as build,
              patch.object(setup.build_runtime, "download") as download):
            setup._download("server")
            build.assert_called_once_with(Path("/fixture/server"), setup.DATA_ROOT)
            download.assert_not_called()
        with patch.object(setup.build_runtime, "download") as download, patch.object(Path, "chmod"):
            setup._download("login")
            url, digest, destination = download.call_args.args
            self.assertTrue(url.endswith("/" + destination.name))
            self.assertEqual("sha256:" + digest, setup.LOCK["assets"][destination.name])
        self.assertEqual(len(setup.build_runtime.repair_fingerprint()), 64)

    def test_repaired_server_has_own_path_and_old_process_can_be_stopped(self):
        with patch.object(setup, "_asset_name", side_effect=lambda kind: kind):
            self.assertEqual(setup._asset_path("login"), setup.RELEASE_DIR / "login")
            self.assertEqual(setup._asset_path("server").parent.name,
                             setup.VERSION + "-" + setup.LOCK["local_repair"]["version"])
            with patch.object(setup, "_alive", return_value=True), patch.object(setup.subprocess, "run") as ps:
                ps.return_value = Namespace(stdout=str(setup.RELEASE_DIR / "server") + " -headless=true", returncode=0)
                self.assertFalse(setup._managed_process_matches(123))
                self.assertTrue(setup._managed_process_matches(123, allow_legacy=True))

    def test_check_login_command_is_available(self) -> None:
        args = setup.parser().parse_args(["check-login"])
        self.assertIs(args.handler, setup.check_login)

    def test_start_reuses_only_current_managed_service(self) -> None:
        connected = {"status": "ready"}
        with (
            patch.object(setup, "_health", return_value=True),
            patch.object(setup, "_read_pid", return_value=123),
            patch.object(setup, "_managed_process_matches", side_effect=[True, False]),
            patch.object(setup, "status", return_value=connected),
            patch.object(setup, "_verified", side_effect=AssertionError("unexpected install check")),
        ):
            self.assertEqual(setup.start(Namespace()), connected)
            with self.assertRaises(setup.SetupError):
                setup.start(Namespace())

    def test_managed_key_is_private_and_never_in_cli_or_status(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / "state"
            auth = state / "service-auth.json"
            with (patch.multiple(setup, STATE_DIR=state, AUTH_FILE=auth,
                                 PID_FILE=state / "service.pid", COOKIE_FILE=state / "cookies.json"),
                  patch.object(setup, "_health", side_effect=[False, True]),
                  patch.object(setup, "_verified", return_value=True),
                  patch.object(setup, "_managed_process_matches", return_value=False),
                  patch.object(setup, "status", return_value={"status": "ready"}),
                  patch.object(setup.subprocess, "Popen") as launch,
                  patch.object(setup, "_alive", return_value=False)):
                launch.return_value.poll.return_value = None
                launch.return_value.pid = 123
                result = setup.start(Namespace(timeout=5))
                key = launch.call_args.kwargs["env"]["AUTH_TOKEN"]
                self.assertEqual(len(key), 64)
                self.assertNotIn(key, str(launch.call_args.args) + str(result))
                self.assertEqual(auth.stat().st_mode & 0o777, 0o600)
                self.assertEqual(json.loads(auth.read_text()), {"endpoint": setup.BASE_URL + "/mcp", "key": key})
                setup.stop(Namespace())
                self.assertFalse(auth.exists())

    def test_v5_runtime_is_recognized_only_for_stop(self):
        old = setup.RELEASE_DIR.with_name(setup.VERSION + "-search-ready-v5-gift")
        with (patch.object(setup, "_asset_name", return_value="server"),
              patch.object(setup, "_alive", return_value=True),
              patch.object(setup.subprocess, "run") as ps):
            ps.return_value = Namespace(stdout=str(old / "server") + " -headless=true", returncode=0)
            self.assertFalse(setup._managed_process_matches(123))
            self.assertTrue(setup._managed_process_matches(123, allow_legacy=True))

    def test_stop_refuses_pid_from_another_process(self) -> None:
        with (
            patch.object(setup, "_read_pid", return_value=12345),
            patch.object(setup, "_alive", return_value=True),
            patch.object(setup, "_managed_process_matches", return_value=False),
            patch.object(setup.os, "kill") as kill,
        ):
            with self.assertRaises(setup.SetupError):
                setup.stop(Namespace())
            kill.assert_not_called()

    def test_start_timeout_terminates_process_and_cleans_state(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / "state"
            auth = state / "service-auth.json"
            pid_file = state / "service.pid"
            with (patch.multiple(setup, STATE_DIR=state, AUTH_FILE=auth,
                                 PID_FILE=pid_file, COOKIE_FILE=state / "cookies.json"),
                  patch.object(setup, "_health", return_value=False),
                  patch.object(setup, "_verified", return_value=True),
                  patch.object(setup, "_managed_process_matches", return_value=False),
                  patch.object(setup.time, "monotonic", side_effect=[0.0, 10.0]),
                  patch.object(setup.subprocess, "Popen") as launch):
                proc = launch.return_value
                proc.pid = 456
                proc.poll.return_value = None
                with self.assertRaises(setup.SetupError):
                    setup.start(Namespace(timeout=5))
                proc.terminate.assert_called_once()
                proc.wait.assert_called_once()
                self.assertFalse(pid_file.exists())
                self.assertFalse(auth.exists())


if __name__ == "__main__":
    unittest.main()
