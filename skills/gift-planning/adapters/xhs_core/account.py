"""Serialize local network workers sharing one account state directory."""
from __future__ import annotations

import os
import stat
import time
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone

from .storage import read_private_json, write_json
from .xhs_client import SIGNALS, STOP_STATES, TOOLS, XhsError


def acquire_account(lock):
    import fcntl

    try:
        seconds = int(os.environ.get("XHS_ACCOUNT_WAIT_SECONDS", "5"))
        if not 0 <= seconds <= 300:
            raise ValueError
    except ValueError:
        raise ValueError("XHS_ACCOUNT_WAIT_SECONDS 需要为 0 到 300 的整数") from None
    deadline = time.monotonic() + seconds
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise XhsError("account_busy") from None
            time.sleep(min(0.1, remaining))


def paused_error(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    record = read_private_json(path)
    if not isinstance(record, dict) or record.get("status") not in STOP_STATES:
        raise ValueError
    status = record["status"]
    signal = record.get("signal", status)
    operation = record.get("operation", "account")
    if signal not in {*SIGNALS, *STOP_STATES, "http_429"} or operation not in {*TOOLS, "account", "read_images"}:
        raise ValueError
    error = XhsError(status, signal)
    error.operation = operation
    if record.get("at"):
        error.at = datetime.fromisoformat(record["at"]).isoformat()
    error.mirrored = record.get("owner") == "gift-compass"
    error.paused = True
    return error


def _lock(stack, directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError
    descriptor = os.open(directory / "research.lock", os.O_NOFOLLOW | os.O_CREAT | os.O_RDWR, 0o600)
    lock = stack.enter_context(os.fdopen(descriptor, "rb"))
    info = os.fstat(lock.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise ValueError
    acquire_account(lock)


def pause_state(home, shared):
    local = paused_error(home / "state/research-pause.json")
    if shared is not None and shared != home:
        peer = paused_error(shared / "state/research-pause.json")
        if peer:
            # Only a matching mirror of our own pause may be resumed here.
            peer.external = not (local and local.at and local.at == peer.at and peer.mirrored)
            if peer.external:
                return peer
    return local


@contextmanager
def account_access(home, *, shared=None, recheck=False):
    """Serialize both runtimes. Share only a lock and a compatible stop marker."""
    local = home / "state/research-pause.json"
    mirror = shared / "state/research-pause.json" if shared and shared != home else None
    try:
        with ExitStack() as stack:
            for root in sorted({home, shared} - {None}):
                _lock(stack, root / "state")
            previous = pause_state(home, shared)
            if previous and previous.external and recheck:
                raise previous
            try:
                yield None if recheck else previous
            except XhsError as error:
                if error.status in STOP_STATES and not error.paused:
                    error.at = datetime.now(timezone.utc).isoformat()
                    record = {"status": error.status, "operation": error.operation,
                              "signal": error.signal, "at": error.at}
                    write_json(local, record)
                    if mirror:
                        # The reference CLI understands just two pause statuses.
                        status = "auth_required" if error.status == "auth_required" else "risk_control"
                        write_json(mirror, {**record, "status": status, "owner": "gift-compass"})
                raise
            else:
                if recheck and previous:
                    if mirror:
                        peer = paused_error(mirror)
                        if peer and peer.mirrored and peer.at == previous.at:
                            mirror.unlink()
                    local.unlink()
    except (ValueError, OSError, TypeError, ImportError):
        raise XhsError("account_state") from None
