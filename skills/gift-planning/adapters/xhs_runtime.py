"""Local MCP with optional cross-client locking. Login and history stay local."""
from __future__ import annotations

import os
from pathlib import Path

if __package__:
    from .xhs_core.account import account_access, pause_state
    from .xhs_core.xhs_client import XhsError, validate_endpoint
else:
    from xhs_core.account import account_access, pause_state
    from xhs_core.xhs_client import XhsError, validate_endpoint

DEFAULT_ENDPOINT = "http://127.0.0.1:18060/mcp"
DEFAULT_HOME = Path(__file__).resolve().parents[3] / ".runtime" / "xiaohongshu-mcp"


class XhsRuntime:
    def __init__(self, endpoint=None, home=None, *, account_home=None):
        base = os.getenv("GIFT_XIAOHONGSHU_MCP_BASE_URL", "").rstrip("/")
        external = endpoint or os.getenv("GIFT_XIAOHONGSHU_MCP_URL")
        self.endpoint = external or (base + "/mcp" if base else DEFAULT_ENDPOINT)
        self.home = Path(home or os.getenv("GIFT_COMPASS_XIAOHONGSHU_MCP_HOME") or DEFAULT_HOME).expanduser().resolve()
        self.state = self.home / "state"
        # Explicit external endpoints must never receive the managed service's key.
        self.auth_file = None if external else self.state / "service-auth.json"
        # A caller-supplied home (e.g. a fixture) is isolated unless explicitly paired.
        self._shared = account_home or (os.getenv("GIFT_XHS_ACCOUNT_HOME") if home is None else None)
        self._auto = home is None

    @property
    def shared(self):
        if self._shared:
            return Path(self._shared).expanduser().resolve()
        if self._auto:
            root = Path(os.getenv("XHS_SEARCH_HOME") or "~/.xiaohongshu-search").expanduser().resolve()
            if os.getenv("XHS_SEARCH_HOME") or (root / "state").exists():
                return root
        return None

    def access(self, *, recheck=False):
        validate_endpoint(self.endpoint)
        return account_access(self.home, shared=self.shared, recheck=recheck)

    def diagnostics(self):
        try:
            error = pause_state(self.home, self.shared)
        except (ValueError, OSError, TypeError):
            error = XhsError("account_state")
        return {"status": "paused", **diagnosis(error)} if error else {"status": "no_pause"}


SIGNAL_REASONS = {
    "access_frequency": "页面明确提示访问或操作频繁，已暂停。",
    "access_restricted": "页面提示访问受限，具体原因未知，已暂停。",
    "device_verification": "页面要求设备验证，已暂停。",
    "security_verification": "页面要求安全验证，已暂停。",
    "captcha_visible": "页面出现验证码，已暂停。",
    "risk_control": "收到验证或访问限制提示，无法确定具体原因，已暂停。",
    "http_429": "本机 MCP 返回 HTTP 429 或限流错误，已暂停。",
}


def diagnosis(error):
    code = {"mcp_rate_limited": "rate_limit", "runtime_unavailable": "transport",
            "timeout": "transport", "request_timeout": "transport"}.get(error.status, error.status)
    if error.external:
        return {"code": code, "signal": error.signal, "operation": error.operation,
                "reason": "共享账号已暂停，须在发起暂停的工具中由本人处理并复查。",
                "previous_pause": True, "shared_pause": True, "paused_at": error.at}
    return {"code": code, "signal": error.signal, "operation": error.operation,
            "reason": SIGNAL_REASONS.get(error.signal, str(error)), "paused_at": error.at, "previous_pause": error.paused}
