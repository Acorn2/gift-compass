#!/usr/bin/env python3
"""Install and manage the project-local pinned xiaohongshu-mcp runtime."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
import platform
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, build_opener


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_runtime

sys.path.insert(0, str(PROJECT_ROOT / "skills/gift-planning"))
from adapters.xhs_core.xhs_client import NoRedirect
from adapters.xhs_core.storage import atomic_write, write_json

LOCK = build_runtime.load_lock()
VERSION = LOCK["version"]
REPOSITORY = LOCK["repository"].removesuffix(".git")
RELEASE_BASE_URL = f"{REPOSITORY}/releases/download/{VERSION}"
DEFAULT_BASE_URL = "http://127.0.0.1:18060"
BASE_URL = os.environ.get("GIFT_XIAOHONGSHU_MCP_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
DATA_ROOT = Path(
    os.environ.get(
        "GIFT_COMPASS_XIAOHONGSHU_MCP_HOME",
        str(PROJECT_ROOT / ".runtime" / "xiaohongshu-mcp"),
    )
).expanduser().resolve()
RELEASE_DIR = DATA_ROOT / "releases" / VERSION
STATE_DIR = DATA_ROOT / "state"
COOKIE_FILE = STATE_DIR / "cookies.json"
PID_FILE = STATE_DIR / "service.pid"
AUTH_FILE = STATE_DIR / "service-auth.json"


class SetupError(RuntimeError):
    """The pinned runtime could not be installed or managed safely."""


def output(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _asset_name(kind: str) -> str:
    system = platform.system()
    machine = "amd64" if platform.machine() in {"x86_64", "AMD64"} else platform.machine()
    prefix = "xiaohongshu-mcp" if kind == "server" else "xiaohongshu-login"
    asset = f"{prefix}-{system.lower()}-{machine}"
    if asset not in LOCK["assets"]:
        raise SetupError(f"{VERSION} 没有当前平台 {system}/{platform.machine()} 的预编译发布包")
    return asset


def _asset_path(kind: str) -> Path:
    if kind == "server":
        return RELEASE_DIR.with_name(f"{VERSION}-{LOCK['local_repair']['version']}") / _asset_name(kind)
    return RELEASE_DIR / _asset_name(kind)


def _verified(kind: str) -> bool:
    path = _asset_path(kind)
    if kind == "server":
        return build_runtime.verified_build(path)
    return path.is_file() and os.access(path, os.X_OK) and build_runtime.sha256(path) == LOCK["assets"][path.name].removeprefix("sha256:")


def _download(kind: str) -> None:
    destination = _asset_path(kind)
    if kind == "server":
        build_runtime.build(destination, DATA_ROOT)
    else:
        digest = LOCK["assets"][destination.name].removeprefix("sha256:")
        build_runtime.download(f"{RELEASE_BASE_URL}/{destination.name}", digest, destination)
        destination.chmod(0o755)


def _secure_state() -> None:
    if STATE_DIR.is_symlink():
        raise SetupError("运行状态目录不能是符号链接")
    STATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    STATE_DIR.chmod(0o700)
    for path in (COOKIE_FILE, PID_FILE):
        if path.is_symlink():
            raise SetupError("运行状态文件不能是符号链接")
        if path.is_file():
            try:
                path.chmod(0o600)
            except OSError:
                pass


@contextmanager
def _lifecycle_lock():
    _secure_state()
    lock_path = STATE_DIR / "lifecycle.lock"
    if lock_path.is_symlink():
        raise SetupError("生命周期锁文件不能是符号链接")
    import fcntl
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "rb") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _health(timeout: float = 2.0) -> bool:
    try:
        _host_port()
        with build_opener(ProxyHandler({}), NoRedirect()).open(f"{BASE_URL}/health", timeout=timeout) as response:
            return response.status == 200
    except (SetupError, HTTPError, URLError, OSError):
        return False


def _read_pid() -> int | None:
    try:
        return int(PID_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _alive(pid: int | None) -> bool:
    if pid is None or pid <= 1:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _managed_process_matches(pid: int | None, *, allow_legacy: bool = False) -> bool:
    if not _alive(pid):
        return False
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            capture_output=True,
            text=True,
            check=False,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    command = result.stdout.strip()
    binaries = [_asset_path("server")]
    if allow_legacy:
        binaries.append(RELEASE_DIR / _asset_name("server"))
        binaries.append(RELEASE_DIR.with_name(f"{VERSION}-search-ready-v5-gift") / _asset_name("server"))
    return result.returncode == 0 and any(
        command == str(binary) or command.startswith(f"{binary} ") for binary in binaries
    )


def _host_port() -> tuple[str, str]:
    parsed = urlparse(BASE_URL)
    try:
        port = parsed.port
    except ValueError as exc:
        raise SetupError("GIFT_XIAOHONGSHU_MCP_BASE_URL 端口无效") from exc
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or not port
        or parsed.path not in {"", "/"}
        or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment
        or any(c.isspace() for c in BASE_URL)
    ):
        raise SetupError("GIFT_XIAOHONGSHU_MCP_BASE_URL 只允许本机 loopback HTTP 和明确端口")
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    if host == "localhost":
        host = "127.0.0.1"
    return host, str(port)


def install(_: argparse.Namespace) -> dict[str, Any]:
    _host_port()
    downloaded: list[str] = []
    for kind in ("server", "login"):
        if not _verified(kind):
            _download(kind)
            downloaded.append(kind)
    _secure_state()
    return {
        "status": "installed",
        "provider": LOCK["name"],
        "version": VERSION,
        "commit": LOCK["commit"],
        "downloaded": downloaded,
        "repair": LOCK["local_repair"]["version"],
        "endpoint": f"{BASE_URL}/mcp",
        "data_root": str(DATA_ROOT),
    }


def status(_: argparse.Namespace) -> dict[str, Any]:
    _host_port()
    _secure_state()
    pid = _read_pid()
    healthy = _health()
    managed = _managed_process_matches(pid)
    if healthy:
        service_status = "ready" if managed else "connected_external"
    else:
        service_status = "installed" if _verified("server") else "not_installed"
    adapter = _research_adapter()
    return {
        "status": service_status,
        "research_service": {
            "account": adapter.runtime.diagnostics(),
            "healthy": adapter.service_available(),
            "login_checked": False,
        },
        "provider": LOCK["name"],
        "version": VERSION,
        "commit": LOCK["commit"],
        "repair": LOCK["local_repair"]["version"],
        "assets_verified": {
            "server": _verified("server"),
            "login": _verified("login"),
        },
        "service": {
            "healthy": healthy,
            "managed_pid": pid,
            "managed_process_alive": _alive(pid),
            "managed_process_matches": managed,
            "ownership": "managed" if healthy and managed else "external" if healthy else None,
            "endpoint": f"{BASE_URL}/mcp",
        },
        "cookie_file_present": COOKIE_FILE.is_file(),
        "data_root": str(DATA_ROOT),
    }


def _research_adapter() -> Any:
    from adapters.xiaohongshu_mcp import XiaohongshuMcpAdapter

    return XiaohongshuMcpAdapter()


def check_login(_: argparse.Namespace) -> dict[str, Any]:
    adapter = _research_adapter()
    if not adapter.service_available():
        return {
            "status": "service_unavailable",
            "login_valid": None,
            "reason": "请检查配置的本机 MCP 服务。",
        }
    source_status = adapter.check_source_status()
    state = source_status["status"]
    details = {k: v for k, v in source_status.items() if k in {"code", "operation", "signal", "paused_at", "previous_pause"}}
    if state == "ready":
        return {"status": "ready", "login_valid": True}
    if state == "blocked_by_user":
        return {
            **details,
            "status": "login_required",
            "login_valid": False,
            "reason": source_status.get("reason", "请在原服务中由本人完成登录。"),
        }
    return {
        **details,
        "status": state,
        "login_valid": None,
        "reason": source_status.get("reason", "无法确认小红书登录态。"),
    }


def start(args: argparse.Namespace) -> dict[str, Any]:
    host, port = _host_port()
    if _health():
        if not _managed_process_matches(_read_pid()):
            raise SetupError("端口已有旧版或外部服务，请先停止原服务。外部服务请显式配置 GIFT_XIAOHONGSHU_MCP_URL")
        return status(args)
    if _managed_process_matches(_read_pid(), allow_legacy=True):
        raise SetupError("已有本项目服务尚未就绪或端口已改变，请先检查 status")
    if not _verified("server"):
        raise SetupError("尚未安装或发布包校验失败；先运行 setup.py install")
    _secure_state()
    environment = os.environ.copy()
    environment["COOKIES_PATH"] = str(COOKIE_FILE)
    environment["AUTH_TOKEN"] = secrets.token_hex(32)
    process = subprocess.Popen(
        [str(_asset_path("server")), "-headless=true", f"-port={host}:{port}"],
        cwd=STATE_DIR,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        umask=0o077,
    )
    ready = False
    try:
        atomic_write(PID_FILE, f"{process.pid}\n".encode("utf-8"))
        write_json(AUTH_FILE, {"endpoint": f"{BASE_URL}/mcp", "key": environment["AUTH_TOKEN"]})
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise SetupError(f"xiaohongshu-mcp 启动失败（exit {process.returncode}）")
            if _health():
                result = status(args)
                ready = True
                return result
            time.sleep(0.5)
        raise SetupError(f"服务在 {args.timeout} 秒内未就绪，请检查端口与本机浏览器")
    finally:
        if not ready:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            PID_FILE.unlink(missing_ok=True)
            AUTH_FILE.unlink(missing_ok=True)


def stop(_: argparse.Namespace) -> dict[str, Any]:
    pid = _read_pid()
    if not _alive(pid):
        PID_FILE.unlink(missing_ok=True)
        AUTH_FILE.unlink(missing_ok=True)
        return {"status": "stopped", "managed_process_found": False}
    if not _managed_process_matches(pid, allow_legacy=True):
        raise SetupError("PID 文件指向非本安装器启动的服务，已拒绝停止该进程")
    assert pid is not None
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and _alive(pid):
        time.sleep(0.2)
    if _alive(pid):
        raise SetupError(f"进程 {pid} 未在 10 秒内停止")
    PID_FILE.unlink(missing_ok=True)
    AUTH_FILE.unlink(missing_ok=True)
    return {"status": "stopped", "managed_process_found": True, "pid": pid}


def login(_: argparse.Namespace) -> dict[str, Any]:
    _host_port()
    if not _verified("login"):
        raise SetupError("尚未安装或发布包校验失败；先运行 setup.py install")
    if _health():
        raise SetupError("请先停止当前 MCP 服务，再运行登录工具")
    _secure_state()
    environment = os.environ.copy()
    environment["COOKIES_PATH"] = str(COOKIE_FILE)
    completed = subprocess.run([str(_asset_path("login"))], cwd=STATE_DIR, env=environment, check=False,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, umask=0o077)
    if completed.returncode != 0:
        raise SetupError(f"登录工具退出码为 {completed.returncode}")
    _secure_state()
    return {"status": "login_completed", "cookie_file_present": COOKIE_FILE.is_file()}


def diagnostics(_: argparse.Namespace) -> dict[str, Any]:
    return _research_adapter().runtime.diagnostics()


def resume_account(_: argparse.Namespace) -> dict[str, Any]:
    return _research_adapter().check_source_status(recheck=True)


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(description=__doc__)
    subparsers = command.add_subparsers(dest="command", required=True)
    subparsers.add_parser("install").set_defaults(handler=install)
    subparsers.add_parser("status").set_defaults(handler=status)
    subparsers.add_parser("check-login").set_defaults(handler=check_login)
    start_parser = subparsers.add_parser("start")
    start_parser.add_argument("--timeout", type=int, default=300, choices=range(5, 601), metavar="5-600")
    start_parser.set_defaults(handler=start)
    subparsers.add_parser("stop").set_defaults(handler=stop)
    subparsers.add_parser("login").set_defaults(handler=login)
    subparsers.add_parser("diagnostics").set_defaults(handler=diagnostics)
    subparsers.add_parser("resume-account").set_defaults(handler=resume_account)
    return command


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command in {"install", "start", "stop", "login"}:
            with _lifecycle_lock():
                result = args.handler(args)
        else:
            result = args.handler(args)
        output(result)
        return 1 if args.command in {"check-login", "resume-account"} and result["status"] != "ready" else 0
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        output({"status": "error", "message": str(error)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
