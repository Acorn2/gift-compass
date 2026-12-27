#!/usr/bin/env python3
"""Expose only gift-planning evidence research from the local Xiaohongshu MCP."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SKILL_ROOT = PROJECT_ROOT / "skills" / "gift-planning"
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

TOOL_NAME = "research_gift_examples"
TOOL = {
    "name": TOOL_NAME,
    "description": "Read a few public Xiaohongshu gift examples and return brief evidence without comments or purchase links.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "minLength": 1},
            "limit": {"type": "integer", "minimum": 1, "maximum": 5},
        },
        "required": ["query"],
        "additionalProperties": False,
    },
}
SEARCH_TOOL = {
    "name": "search_gift_examples", "description": "Discover public gift note titles and authors; select relevant candidates before reading bodies.",
    "inputSchema": {"type": "object", "properties": {
        "query": {"type": "string", "minLength": 1}, "limit": {"type": "integer", "minimum": 1, "maximum": 10}},
        "required": ["query"], "additionalProperties": False},
}
READ_TOOL = {
    "name": "read_gift_example", "description": "Read the selected candidate body and image count within ten minutes. Images remain pending until read_gift_images and actual host vision; no comments or signed URLs.",
    "inputSchema": {"type": "object", "properties": {"candidate_id": {"type": "string", "minLength": 1}},
                    "required": ["candidate_id"], "additionalProperties": False},
}
IMAGE_TOOL = {
    "name": "read_gift_images", "description": "Prepare 1-3 selected note images as local files for the host to view. Does not extract or review image content.",
    "inputSchema": {"type": "object", "properties": {
        "content_ref": {"type": "string", "minLength": 1},
        "indices": {"type": "array", "minItems": 1, "maxItems": 3, "uniqueItems": True,
                    "items": {"type": "integer", "minimum": 1}}},
        "required": ["content_ref", "indices"], "additionalProperties": False},
}
RUN_ID = r"^[a-f0-9]{64}$"
for tool in (SEARCH_TOOL, READ_TOOL, IMAGE_TOOL, TOOL):
    tool["annotations"] = {"readOnlyHint": True}
    tool["inputSchema"]["properties"]["run_id"] = {
        "type": "string", "pattern": RUN_ID,
        "description": "Use the same initial agenda_id throughout one research run, including resume.",
    }
SEARCH_TOOL["inputSchema"]["properties"]["refresh"] = {
    "type": "boolean", "default": False,
    "description": "Only after explicit approval to renew expired access to cached candidates. Never retry a pause.",
}
READ_TOOL["inputSchema"]["properties"]["refresh_images"] = {
    "type": "boolean", "default": False,
    "description": "Only after explicit approval to reread a note with expired image access. Never retries search.",
}
_session_adapter: Any | None = None


def _adapter_factory() -> Any:
    global _session_adapter
    from adapters.xiaohongshu_mcp import XiaohongshuMcpAdapter

    if _session_adapter is None:
        _session_adapter = XiaohongshuMcpAdapter()
    return _session_adapter


def handle_request(
    request: dict[str, Any],
    adapter_factory: Callable[[], Any] = _adapter_factory,
) -> dict[str, Any] | None:
    method = request.get("method")
    request_id = request.get("id")
    if request_id is None:
        return None
    params = request.get("params") or {}
    if not isinstance(params, dict):
        return _error(request_id, -32602, "invalid params")
    if method == "ping":
        return _response(request_id, {})
    if method == "initialize":
        return _response(request_id, {
            "protocolVersion": params.get("protocolVersion", "2025-03-26"),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "gift-xiaohongshu-readonly", "version": "0.1.0"},
        })
    if method == "tools/list":
        return _response(request_id, {"tools": [SEARCH_TOOL, READ_TOOL, IMAGE_TOOL, TOOL]})
    if method != "tools/call":
        return _error(request_id, -32601, "method not found")

    name = params.get("name")
    if name not in {TOOL_NAME, SEARCH_TOOL["name"], READ_TOOL["name"], IMAGE_TOOL["name"]}:
        return _error(request_id, -32601, "tool not found")
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        return _error(request_id, -32602, "invalid arguments")
    arguments = arguments.copy()
    options = {}
    if "run_id" in arguments:
        run_id = arguments.pop("run_id")
        if not isinstance(run_id, str) or not re.fullmatch(RUN_ID, run_id):
            return _error(request_id, -32602, "invalid run_id")
        options["run_id"] = run_id
    flag = {SEARCH_TOOL["name"]: "refresh", READ_TOOL["name"]: "refresh_images"}.get(name)
    if flag and flag in arguments:
        if type(arguments[flag]) is not bool:
            return _error(request_id, -32602, "invalid refresh flag")
        options[flag] = arguments.pop(flag)
    if name == IMAGE_TOOL["name"]:
        indices = arguments.get("indices")
        ref = arguments.get("content_ref")
        if (set(arguments) != {"content_ref", "indices"} or not isinstance(ref, str) or not ref.strip()
                or not isinstance(indices, list) or not 1 <= len(indices) <= 3
                or any(type(index) is not int or index < 1 for index in indices) or len(set(indices)) != len(indices)):
            return _error(request_id, -32602, "content_ref and indices must match the tool schema")
        payload = adapter_factory().read_images(ref, indices, **options)
        return _response(request_id, {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "structuredContent": payload})
    if name == READ_TOOL["name"]:
        candidate_id = arguments.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id.strip() or set(arguments) != {"candidate_id"}:
            return _error(request_id, -32602, "candidate_id must match the tool schema")
        status, evidence = adapter_factory().read_candidate(candidate_id, **options)
        payload = {"source_status": status, "evidence": evidence}
        return _response(request_id, {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "structuredContent": payload})
    query = arguments.get("query")
    limit = arguments.get("limit", 5)
    if (
        not isinstance(query, str) or not query.strip()
        or type(limit) is not int or not 1 <= limit <= (10 if name == SEARCH_TOOL["name"] else 5)
        or set(arguments) - {"query", "limit"}
    ):
        return _error(request_id, -32602, "query and limit must match the tool schema")

    adapter = adapter_factory()
    if name == SEARCH_TOOL["name"]:
        status, candidates = adapter.discover(query.strip(), limit=limit, **options)
        payload = {"source_status": status, "candidates": candidates}
    else:
        status, evidence = adapter.collect_evidence(query.strip(), limit=limit, **options)
        payload = {"source_status": status, "evidence": evidence}
    return _response(request_id, {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
    })


def _response(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def main() -> None:
    for line in sys.stdin:
        try:
            request = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(request, dict):
            continue
        try:
            response = handle_request(request)
        except Exception:
            request_id = request.get("id")
            response = _error(request_id, -32603, "read-only source failed") if request_id is not None else None
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
