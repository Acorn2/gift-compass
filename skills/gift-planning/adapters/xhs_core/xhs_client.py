"""Allowlisted Streamable HTTP MCP client and single-attempt search."""
from __future__ import annotations

import json
import re
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .execution import time_limit
from .storage import read_private_json

MAX_RESPONSE_BYTES = 16 * 1024 * 1024
TOOLS = frozenset({"check_login_status", "search_feeds", "get_feed_detail"})
STOP_STATES = frozenset({"risk_control", "auth_required", "mcp_rate_limited", "image_rate_limited"})
MESSAGES = {
    "detail_failure_limit": "连续两篇详情读取失败，本轮已停止，保留已完成的结果。",
    "task_timeout": "本轮请求总时限已到，已停止后续请求。",
    "candidate_expired": "候选访问数据不足，仅保留历史线索，未重新搜索。",
    "image_context_expired": "图片访问数据已过期，未补搜或重读详情。",
    "account_state": "账号状态或历史文件权限异常，已停止请求",
    "invalid_endpoint": "仅允许本机 HTTP /mcp 端点和明确端口",
    "account_busy": "账号正在处理其他任务，等待已超时",
    "mcp_auth_failed": "MCP 端点认证失败，请检查该服务的接入配置",
    "mcp_access_denied": "MCP 端点拒绝访问",
    "mcp_rate_limited": "MCP 端点限制请求，本次任务已停止",
    "image_access_denied": "图片资源拒绝访问，请核对链接有效期",
    "image_rate_limited": "图片服务限制请求，本次下载已停止",
    "empty_detail": "没有取得正文或图片，标题只能作为线索。",
    "note_unavailable": "笔记已删除或不存在",
    "risk_control": "小红书要求人工验证或限制访问，本次已停止",
    "auth_required": "小红书需要登录，请由用户运行 setup.py login 扫码",
    "timeout": "小红书报告页面等待超时",
    "request_timeout": "单次网络请求超过时间限制，已停止",
    "filter_unavailable": "小红书筛选控件不可用",
    "filter_unconfirmed": "无法确认筛选结果，严格模式未接收本次候选",
    "runtime_unavailable": "MCP 服务无法连接或传输未完成，请检查运行状态",
    "invalid_response": "MCP 返回格式无法识别",
    "contract_mismatch": "MCP 缺少所需的只读工具 check_login_status、search_feeds 或 get_feed_detail",
    "provider_error": "MCP 报告请求失败",
}


class XhsError(RuntimeError):
    def __init__(self, status, signal=None):
        super().__init__(MESSAGES.get(status, MESSAGES["provider_error"]))
        self.status = status
        self.signal = signal or status
        self.operation = "account"
        self.at = None
        self.paused = False
        self.external = False
        self.mirrored = False


def validate_endpoint(raw):
    try:
        parsed = urlsplit(raw)
        if (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
                and parsed.port and parsed.path == "/mcp" and parsed.username is None
                and parsed.password is None and not parsed.query and not parsed.fragment
                and not any(c.isspace() for c in raw)):
            return
    except ValueError:
        pass
    raise XhsError("invalid_endpoint")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def failure_kind(message, default="provider_error"):
    text = str(message).lower()
    for kind, terms in (
        ("risk_control", ("captcha", "risk_control", "risk control", "verification_required",
                          "security verification",
                          "验证码", "验证页面", "设备验证", "安全验证", "风控", "滑块",
                          "请求频繁", "操作频繁", "访问频繁", "异常访问", "访问受限", "限制访问",
                          "请求过于频繁", "操作过于频繁", "访问过于频繁")),
        ("auth_required", ("auth_required", "login_required", "login required", "not logged in",
                           "not authenticated", "login expired", "cookie expired", "未登录", "没有登录",
                           "请登录", "请先登录", "登录过期", "登录已过期", "登录失效", "登录已失效")),
        ("mcp_rate_limited", ("quota", "rate_limit", "rate limit", "too many requests", "限流", "频率限制")),
        ("note_unavailable", ("该笔记已被删除", "该内容因违规已被删除", "笔记不存在", "内容不存在", "note_not_found")),
        ("filter_unavailable", ("filter_unavailable", "筛选面板里没有", "读取筛选面板失败", "里没有选项「",
                                "悬停筛选按钮失败", "点击筛选选项", "筛选控件")),
        ("timeout", ("timeout", "timed out", "deadline exceeded", "超时")),
    ):
        if any(term in text for term in terms):
            return kind
        if kind == "mcp_rate_limited" and re.search(r"""(?:\bhttp[ /]+|\b(?:status(?:_code)?|code)["']?\s*:\s*)429\b""", text):
            return kind
    return default


SIGNALS = {
    "access_frequency": ("access_frequency", "操作频繁", "请求频繁", "访问频繁", "请求过于频繁", "访问过于频繁", "操作过于频繁"),
    "access_restricted": ("access_restricted", "限制访问", "访问受限", "异常访问"),
    "device_verification": ("device_verification", "设备验证"),
    "security_verification": ("security_verification", "安全验证", "security verification"),
    "captcha_visible": ("captcha_visible", "captcha", "验证码", "滑块"),
}


def failure(message, default="provider_error"):
    text = str(message).lower()
    if text.strip() == "429":
        return XhsError("mcp_rate_limited", "http_429")
    # Old servers collapse different challenges into the same ambiguous phrase.
    if "需要验证码或设备验证" not in text:
        for signal, terms in SIGNALS.items():
            if any(term in text for term in terms):
                return XhsError("risk_control", signal)
    kind = failure_kind(message, default)
    return XhsError(kind, "http_429" if kind == "mcp_rate_limited" and "429" in text else None)


def parse_response(response, request_id):
    if response.headers.get("Content-Type", "").split(";", 1)[0].strip() != "text/event-stream":
        body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise XhsError("invalid_response")
        value = json.loads(body)
        if isinstance(value, dict) and value.get("id") == request_id:
            return value
        raise XhsError("invalid_response")

    fields = []
    remaining = MAX_RESPONSE_BYTES
    while remaining > 0:
        line = response.readline(remaining + 1)
        remaining -= len(line)
        if not line or remaining < 0:
            break
        if line.startswith(b"data:"):
            fields.append(line[5:].lstrip().rstrip(b"\r\n"))
        elif not line.strip() and fields:
            value = json.loads(b"\n".join(fields))
            if isinstance(value, dict) and value.get("id") == request_id:
                return value
            fields.clear()
    raise XhsError("invalid_response")


class MCPClient:
    def __init__(self, endpoint, timeout=110, transport=None, *, auth_file=None):
        self.endpoint = endpoint
        self.auth_file = auth_file
        self.transport = transport
        self.timeout = timeout
        self.session = None
        self.protocol = None
        self.counter = 0
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def _exchange(self, method, params=None, notification=False):
        validate_endpoint(self.endpoint)
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notification:
            self.counter += 1
            message["id"] = self.counter
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
                   "User-Agent": "xiaohongshu-search/1.0"}
        if self.auth_file is not None:
            try:
                auth = read_private_json(self.auth_file)
            except ValueError:
                raise XhsError("mcp_auth_failed") from None
            if (not isinstance(auth, dict) or auth.get("endpoint") != self.endpoint
                    or not isinstance(auth.get("key"), str) or not re.fullmatch(r"[a-f0-9]{64}", auth["key"])):
                raise XhsError("mcp_auth_failed")
            headers["Authorization"] = "Bearer " + auth["key"]
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.protocol:
            headers["MCP-Protocol-Version"] = self.protocol
        request = Request(self.endpoint, data=json.dumps(message).encode(), headers=headers, method="POST")
        try:
            with time_limit(self.timeout, XhsError("request_timeout")), self.opener.open(request, timeout=self.timeout) as response:
                self.session = response.headers.get("Mcp-Session-Id") or self.session
                if notification:
                    return None
                payload = parse_response(response, self.counter)
        except HTTPError as error:
            with error:
                kind = {401: "mcp_auth_failed", 403: "mcp_access_denied", 429: "mcp_rate_limited"}.get(
                    error.code, "runtime_unavailable" if error.code >= 500 else "provider_error")
            raise XhsError(kind, "http_429" if error.code == 429 else None) from None
        except (URLError, OSError, HTTPException) as error:
            if isinstance(getattr(error, "reason", error), TimeoutError):
                raise XhsError("request_timeout") from None
            raise XhsError("runtime_unavailable") from None
        except (ValueError, RecursionError):
            raise XhsError("invalid_response") from None
        if "error" in payload:
            raise failure(payload["error"])
        result = payload.get("result")
        if not isinstance(result, dict):
            raise XhsError("invalid_response")
        return result

    def _initialize(self):
        if self.protocol is None:
            result = self._exchange("initialize", {
                "protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "xiaohongshu-search", "version": "1.0"},
            })
            protocol = result.get("protocolVersion")
            if not isinstance(protocol, str) or not protocol:
                raise XhsError("invalid_response")
            self.protocol = protocol
            self._exchange("notifications/initialized", notification=True)

    def probe(self):
        if self.transport is not None:
            if not TOOLS <= set(self.transport.list_tools()):
                raise XhsError("contract_mismatch")
            return
        self._initialize()
        result = self._exchange("tools/list", {})
        tools = result.get("tools")
        if not isinstance(tools, list):
            raise XhsError("invalid_response")
        names = {item["name"] for item in tools if isinstance(item, dict) and isinstance(item.get("name"), str)}
        if not TOOLS <= names:
            raise XhsError("contract_mismatch")
        return {"status": "ready", "protocol_version": self.protocol, "required_tools_available": True}

    def call(self, tool, arguments):
        if tool not in TOOLS:
            raise XhsError("contract_mismatch")
        if self.transport is None:
            self._initialize()
            result = self._exchange("tools/call", {"name": tool, "arguments": arguments})
        else:
            try:
                result = self.transport.call_tool(tool, arguments)
            except XhsError:
                raise
            except RuntimeError as error:
                raise failure(error) from None
        if not isinstance(result, dict):
            raise XhsError("invalid_response")
        content = result.get("content", [])
        texts = [block["text"] for block in content if isinstance(block, dict)
                 and block.get("type") == "text" and isinstance(block.get("text"), str)] if isinstance(content, list) else []
        text = "\n".join(texts).strip()
        if result.get("isError"):
            raise failure(result)
        value = result.get("structuredContent")
        if value is None and not isinstance(result.get("content"), list):
            value = result
        if value is None:
            try:
                value = json.loads(text)
            except ValueError:
                value = {"text": text}
        if not isinstance(value, dict):
            raise XhsError("invalid_response")
        for envelope in (value, value.get("data")):
            if not isinstance(envelope, dict):
                continue
            if envelope.get("success") is False or envelope.get("error"):
                raise failure(envelope)
            if tool != "check_login_status" and envelope.get("code") in (429, "429"):
                raise XhsError("mcp_rate_limited", "http_429")
            if tool != "check_login_status" and not envelope.keys() & {
                    "data", "feeds", "items", "notes", "results", "note", "id", "desc", "body", "content", "imageList"}:
                error = failure({k: envelope.get(k) for k in ("status", "message", "code", "text")})
                if error.status != "provider_error":
                    raise error
        return value

    def require_login(self):
        response = self.call("check_login_status", {})
        session = response.get("data", response)
        if isinstance(session, dict):
            logged_in = next((session[key] for key in ("logged_in", "loggedIn", "is_logged_in", "isLogin", "login") if key in session), None)
            message = session.get("text") or session.get("message") or session.get("status")
            # The pinned server prints the account name on the second line.
            line = message.strip().splitlines()[0] if isinstance(message, str) and message.strip() else ""
            error = failure(line, "invalid_response")
            if error.status != "invalid_response":
                raise error
            if logged_in is False:
                raise XhsError("auth_required")
            if logged_in is True or "已登录" in line or "logged in" in line.lower():
                return
        raise XhsError("invalid_response")

    def search(self, keyword, filters):
        arguments = {"keyword": keyword}
        if filters:
            arguments["filters"] = filters
        data = self.call("search_feeds", arguments)
        data = data.get("data", data)
        if isinstance(data, dict):
            if filters and data.get("filter_confirmation") == "unconfirmed":
                raise XhsError("filter_unconfirmed")
            data = next((data[k] for k in ("feeds", "items", "notes", "results") if k in data), None)
        if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
            raise XhsError("invalid_response")
        return data

    def detail(self, note_id, token):
        data = self.call("get_feed_detail", {"feed_id": note_id, "xsec_token": token, "load_all_comments": False})
        body = data.get("data", data)
        note = body.get("note", body) if isinstance(body, dict) else None
        if not isinstance(note, dict) or any(note.get(k) and note[k] != note_id for k in ("noteId", "id", "note_id")):
            raise XhsError("invalid_response")
        return note
