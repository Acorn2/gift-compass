#!/usr/bin/env python3
"""Keep the model's first answer separate from later, auditable research."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from audit_recommendation import audit_model_plan
from plan_contract import WEB_RESEARCH_SOURCES, request_fingerprint
from prepare_brief import prepare
from research_sources import liwushuo_queries, smzdm_queries, xiaohongshu_queries


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _check_initial(initial_brief: dict[str, Any], draft: dict[str, Any]) -> None:
    if initial_brief.get("evidence") or any(
        not isinstance(status, dict) or status.get("status") != "blocked_by_user"
        for source, status in initial_brief.get("source_status", {}).items()
        if source not in {"user_context", "default_rules"}
    ):
        raise ValueError("initial brief must be prepared offline, before external research")
    result = audit_model_plan(draft, initial_brief)
    errors = [error for error in result["errors"] if not (
        error.startswith("primary.items[") and error.endswith("is required when a brand is requested")
    )]
    if errors:
        raise ValueError("initial recommendation failed audit: " + "; ".join(errors))


def make_agenda(initial_brief: dict[str, Any], draft: dict[str, Any] | None = None, *, xiaohongshu_available: bool,
                keyword_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    if draft is None:
        from research_discovery import make_discovery_agenda
        return make_discovery_agenda(initial_brief, xiaohongshu_available=xiaohongshu_available, keyword_plan=keyword_plan)
    _check_initial(initial_brief, draft)
    request = initial_brief["request"]
    broad = xiaohongshu_queries(request)[0]
    searches = [
        {"source": "smzdm", "query": [f"site:post.smzdm.com {q}" for q in smzdm_queries(request)[:2]]},
        {"source": "liwushuo", "query": [f"site:m.liwushuo.com/posts {q}" for q in liwushuo_queries(request)[:2]]},
        {"source": "zhihu", "query": [f"site:zhihu.com {broad}"]},
        {"source": "official", "query": [f"site:gov.cn {broad} 礼仪 习俗", f"{broad} 官方资料"]},
    ]
    if xiaohongshu_available:
        searches.append({"source": "xiaohongshu", "query": xiaohongshu_queries(request)[:2]})
    for entry in searches:
        entry["filters"] = {"read_only": True, "limit": 3, "comment_limit": 0}
    agenda = {
        "version": 1,
        "request_fingerprint": request_fingerprint(request),
        "draft_fingerprint": _digest(draft),
        "required_sources": list(WEB_RESEARCH_SOURCES),
        "source_queries": searches,
        "xiaohongshu_enabled": xiaohongshu_available,
    }
    agenda["agenda_id"] = _digest(agenda)
    return agenda


def merge_research(
    initial_brief: dict[str, Any], draft: dict[str, Any] | None, agenda: dict[str, Any],
    research: dict[str, Any], *, xiaohongshu_adapter: Any | None = None,
) -> dict[str, Any]:
    if isinstance(agenda, dict) and agenda.get("version") in {2, 3}:
        from research_discovery import merge_discovery
        return merge_discovery(initial_brief, agenda, research)
    _check_initial(initial_brief, draft)
    if not isinstance(agenda, dict) or not isinstance(research, dict):
        raise ValueError("agenda and research must be JSON objects")
    expected_agenda = make_agenda(initial_brief, draft, xiaohongshu_available=agenda.get("xiaohongshu_enabled") is True)
    if agenda != expected_agenda or research.get("agenda_id") != agenda["agenda_id"]:
        raise ValueError("research does not match this request, first answer, and agenda")
    try:
        timestamp = datetime.fromisoformat(str(research["retrieved_at"]).replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("timezone required")
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("research needs a timezone-aware retrieved_at") from exc
    statuses = research.get("source_status")
    queries = research.get("queries")
    evidence = research.get("evidence")
    if not isinstance(statuses, dict) or not isinstance(queries, list) or not isinstance(evidence, dict):
        raise ValueError("research needs source_status, queries, and evidence")
    planned = {row["source"]: row["query"] for row in agenda["source_queries"]}
    for source in WEB_RESEARCH_SOURCES:
        status = statuses.get(source)
        if not isinstance(status, dict) or status.get("status") not in {"ready", "degraded", "unavailable", "rate_limited", "blocked_by_user"}:
            raise ValueError(f"{source} needs an explicit search outcome")
        if not isinstance(status.get("reason"), str) or not status["reason"].strip():
            raise ValueError(f"{source} needs a concrete search result or failure reason")
        if status.get("attempted") is not True:
            if status.get("status") != "unavailable" or not str(status.get("reason") or "").strip():
                raise ValueError(f"{source} must be searched or explain why the search tool was unavailable")
        logged = [row for row in queries if isinstance(row, dict) and row.get("source") == source]
        if (
            len(logged) != 1 or not isinstance(logged[0].get("query"), list)
            or any(not isinstance(query, str) or not query.strip() for query in logged[0]["query"])
            or not set(planned[source]).intersection(logged[0]["query"])
        ):
            raise ValueError(f"{source} needs its planned query in the actual search log")
        if not isinstance(evidence.get(source), list):
            raise ValueError(f"{source} needs an evidence list, even when empty")
        for row in evidence[source]:
            if not isinstance(row, dict) or row.get("query") not in logged[0]["query"]:
                raise ValueError(f"{source} evidence must cite a logged query")
    if any(source not in WEB_RESEARCH_SOURCES for source in statuses):
        raise ValueError("web research contains an unexpected source")
    combined_statuses = {source: dict(statuses[source]) for source in WEB_RESEARCH_SOURCES}
    combined_evidence = {source: list(evidence[source]) for source in WEB_RESEARCH_SOURCES}
    combined_queries = [row for source in WEB_RESEARCH_SOURCES for row in queries if isinstance(row, dict) and row.get("source") == source]
    if agenda["xiaohongshu_enabled"]:
        if xiaohongshu_adapter is None:
            from adapters.xiaohongshu_mcp import XiaohongshuMcpAdapter
            xiaohongshu_adapter = XiaohongshuMcpAdapter()
        xhs_queries = planned["xiaohongshu"]
        try:
            available = xiaohongshu_adapter.service_available()
            if available:
                status, rows = xiaohongshu_adapter.collect_queries(xhs_queries, limit=5)
                combined_statuses["xiaohongshu"] = {"attempted": True, **status}
                combined_evidence["xiaohongshu"] = rows
        except (OSError, RuntimeError, ValueError, TimeoutError):
            available = True
            combined_statuses["xiaohongshu"] = {
                "status": "degraded", "reason": "本机小红书 MCP 读取失败。", "attempted": True,
            }
            combined_evidence["xiaohongshu"] = []
        if not available:
            combined_statuses["xiaohongshu"] = {
                "status": "unavailable", "reason": "研究阶段本机小红书 MCP 已不可用。", "attempted": False,
            }
            combined_evidence["xiaohongshu"] = []
        combined_queries.append(next(row for row in agenda["source_queries"] if row["source"] == "xiaohongshu"))
    final_brief = prepare(initial_brief["request"], supplied_research_plan={
        "retrieved_at": research["retrieved_at"],
        "source_status": combined_statuses,
        "queries": combined_queries,
        "evidence": combined_evidence,
    })
    final_brief["research_round"] = {
        "agenda_id": agenda["agenda_id"],
        "draft_fingerprint": agenda["draft_fingerprint"],
        "initial_recommendation": draft,
        "required_sources": list(WEB_RESEARCH_SOURCES),
    }
    return final_brief


def _write_private(path: Path, value: dict[str, Any]) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    path.chmod(0o600)


def _project_xiaohongshu_configured() -> bool:
    """Configuration is not availability: a stopped configured MCP still needs a gap record."""
    path = Path(__file__).resolve().parents[3] / ".mcp.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
        server = config.get("mcpServers", {}).get("gift-xiaohongshu")
        return isinstance(server, dict) and server.get("disabled") is not True
    except (OSError, ValueError, AttributeError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="先发现礼物方向，再合并公开网页与小红书研究。")
    parser.add_argument("stage", choices=("plan", "merge"))
    parser.add_argument("initial_brief", type=Path)
    parser.add_argument("--draft", type=Path, help="仅用于兼容旧版初稿研究流程")
    parser.add_argument("--keyword-plan", type=Path, help="AI 从本轮用户输入提炼的共享搜索关键词计划")
    parser.add_argument("--require-xiaohongshu", action="store_true", help="宿主已接入小红书 MCP，即使本机探测失败也要求记录覆盖缺口")
    parser.add_argument("--legacy-discovery", action="store_true", help="显式生成历史 v2 议程，不用于新规划")
    parser.add_argument("--agenda", type=Path)
    parser.add_argument("--research", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        initial = json.loads(args.initial_brief.read_text(encoding="utf-8"))
        draft = json.loads(args.draft.read_text(encoding="utf-8")) if args.draft else None
        if args.stage == "plan":
            if not args.draft and not args.keyword_plan and not args.legacy_discovery:
                parser.error("new planning requires --keyword-plan extracted by the AI host")
            if args.keyword_plan and (args.draft or args.legacy_discovery):
                parser.error("--keyword-plan cannot be combined with legacy planning")
            from adapters.xiaohongshu_mcp import XiaohongshuMcpAdapter
            keyword_plan = json.loads(args.keyword_plan.read_text(encoding="utf-8")) if args.keyword_plan else None
            if args.keyword_plan and (not isinstance(keyword_plan, dict) or keyword_plan.get("version") != 2):
                parser.error("new planning requires keyword-plan version 2 and mode from brief.strategy")
            result = make_agenda(initial, draft, xiaohongshu_available=args.require_xiaohongshu or _project_xiaohongshu_configured() or XiaohongshuMcpAdapter().service_available(), keyword_plan=keyword_plan)
        else:
            if args.agenda is None or args.research is None:
                parser.error("merge requires --agenda and --research")
            agenda = json.loads(args.agenda.read_text(encoding="utf-8"))
            research = json.loads(args.research.read_text(encoding="utf-8"))
            result = merge_research(initial, draft, agenda, research)
        _write_private(args.output, result)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({"output": str(args.output), "stage": args.stage}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
