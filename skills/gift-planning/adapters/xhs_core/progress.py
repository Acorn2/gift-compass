"""Private call counts and stop conditions. Access only under the account lock."""
from __future__ import annotations

import re
import time
from contextlib import contextmanager

from .history import digest
from .storage import read_private_json, write_json
from .xhs_client import MESSAGES, STOP_STATES, TOOLS, XhsError

DETAIL = "get_feed_detail"
SEARCH = "search_feeds"
DETAIL_MIN_INTERVAL = 2.0
SEARCH_MIN_INTERVAL = 3.0
OPERATIONS = TOOLS | {"read_images", "probe"}
TERMINAL = STOP_STATES | {"mcp_auth_failed", "mcp_access_denied", "image_access_denied",
                          "request_timeout", "task_timeout"}
RETENTION = 86400


class Progress:
    """The run ID survives MCP calls. No keywords, URLs, handles or author data."""

    def __init__(self, runtime, run_id):
        root = runtime.state / "progress"
        if root.is_symlink():
            raise ValueError("invalid progress directory")
        root.mkdir(mode=0o700, exist_ok=True)
        self.path = root / (digest([runtime.endpoint, run_id]) + ".json")
        self.last_detail = runtime.state / "last-detail.json"
        self.last_search = runtime.state / "last-search.json"
        self.data = {"calls": {}, "failures": 0, "stop": "", "last_error": ""}
        if self.path.exists() and time.time() - self.path.stat().st_mtime < RETENTION:
            record = read_private_json(self.path)
            if (not isinstance(record, dict) or not isinstance(record.get("calls"), dict)
                    or any(k not in OPERATIONS or type(v) is not int or v < 0 for k, v in record["calls"].items())
                    or type(record.get("failures")) is not int or record["failures"] not in (0, 1, 2)
                    or record.get("last_error") not in {*MESSAGES, ""}
                    or record.get("stop") not in TERMINAL | {"", "detail_failure_limit"}):
                raise ValueError("invalid progress")
            self.data = record
        else:
            for entry in root.iterdir():
                if (re.fullmatch(r"[a-f0-9]{64}\.json", entry.name) and not entry.is_symlink()
                        and entry.is_file() and time.time() - entry.stat().st_mtime > RETENTION):
                    entry.unlink()

    def check(self):
        if self.data["stop"]:
            raise XhsError(self.data["stop"])

    def _wait_interval(self, path, minimum):
        if path.exists():
            last = read_private_json(path)
            if type(last) not in (int, float):
                raise ValueError("invalid pacing timestamp")
            # Monotonic time is shared across local workers, but resets on reboot.
            elapsed = time.monotonic() - last
            if 0 <= elapsed < minimum:
                time.sleep(minimum - elapsed)

    @contextmanager
    def attempt(self, operation, calls):
        self.check()
        if operation == SEARCH:
            self._wait_interval(self.last_search, SEARCH_MIN_INTERVAL)
        elif operation == DETAIL:
            self._wait_interval(self.last_detail, DETAIL_MIN_INTERVAL)
        calls.append(operation)
        totals = self.data["calls"]
        totals[operation] = totals.get(operation, 0) + 1
        try:
            yield
        except XhsError as error:
            self.data["last_error"] = error.status
            if error.status in TERMINAL:
                # Account pauses have their own, explicit recovery protocol.
                if error.status not in STOP_STATES:
                    self.data["stop"] = error.status
            elif operation == DETAIL:
                self.data["failures"] += 1
                if self.data["failures"] >= 2:
                    self.data["stop"] = "detail_failure_limit"
            raise
        else:
            if operation == DETAIL:
                self.data["failures"] = 0
        finally:
            if operation == SEARCH:
                write_json(self.last_search, time.monotonic())
            elif operation == DETAIL:
                write_json(self.last_detail, time.monotonic())
            write_json(self.path, self.data)
