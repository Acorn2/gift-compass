#!/usr/bin/env python3
"""Prepare facts and verified research for an AI host to make the gift decision."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from plan_contract import FACT_FIELDS, WEB_RESEARCH_SOURCES, budget_cap_yuan, request_fingerprint, verified_evidence
from selection import strategy
from preflight import validate_request
from research_sources import build_plan, execute_plan


def prepare(
    request: dict[str, Any], *, offline: bool = False,
    supplied_research_plan: dict[str, Any] | None = None,
    adapter: Any | None = None, smzdm_adapter: Any | None = None,
    targeted_xiaohongshu_queries: list[str] | None = None,
) -> dict[str, Any]:
    validation = validate_request(request)
    if not validation["valid"]:
        raise ValueError("; ".join(validation["errors"]))
    if offline and supplied_research_plan is not None:
        raise ValueError("--offline cannot be combined with --research-plan")
    if targeted_xiaohongshu_queries and (offline or supplied_research_plan is not None):
        raise ValueError("targeted Xiaohongshu queries need an online run without --research-plan")
    if targeted_xiaohongshu_queries and (
        len(targeted_xiaohongshu_queries) > 2
        or any(
            not isinstance(query, str) or not query.strip() or len(query) > 80
            or re.search(r"\d{5,}|[\w.+-]+@[\w.-]+|(?:地址|住址|身份证|手机号|小区|门牌)", query)
            for query in targeted_xiaohongshu_queries
        )
    ):
        raise ValueError("use one or two non-empty category-only Xiaohongshu queries under 80 characters")

    if supplied_research_plan is not None:
        if not isinstance(supplied_research_plan, dict):
            raise ValueError("research plan must be an object")
        retrieved_at = supplied_research_plan.get("retrieved_at")
        try:
            parsed = datetime.fromisoformat(str(retrieved_at).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("timezone required")
        except ValueError as exc:
            raise ValueError("research plan needs a timezone-aware retrieved_at") from exc
        statuses = supplied_research_plan.get("source_status")
        if not isinstance(statuses, dict) or not isinstance(supplied_research_plan.get("evidence"), dict):
            raise ValueError("research plan needs source_status and evidence objects")
        research_plan = {
            "source_status": statuses,
            "evidence": supplied_research_plan["evidence"],
            "retrieved_at": retrieved_at,
            "queries": supplied_research_plan.get("queries", []),
        }
    else:
        if not offline and adapter is None:
            from adapters.xiaohongshu_mcp import XiaohongshuMcpAdapter
            adapter = XiaohongshuMcpAdapter()
        available = bool(adapter and not offline and adapter.service_available())
        research_plan = build_plan(request, auto_xiaohongshu=available or bool(targeted_xiaohongshu_queries))
        executable = [source for source in research_plan["requested_sources"] if
                      (source == "xiaohongshu" and available) or source == "smzdm"]
        if executable and not offline:
            execution = {**research_plan, "requested_sources": executable}
            if targeted_xiaohongshu_queries and "xiaohongshu" in executable:
                non_xhs = {**execution, "requested_sources": [source for source in executable if source != "xiaohongshu"]}
                research_plan = execute_plan(request, non_xhs, adapter=adapter, smzdm_adapter=smzdm_adapter)
                status, rows = adapter.collect_queries(targeted_xiaohongshu_queries, limit=5)
                research_plan.setdefault("evidence", {})["xiaohongshu"] = rows
                research_plan["source_status"]["xiaohongshu"] = status
                research_plan["queries"] = [
                    row for row in research_plan.get("queries", [])
                    if isinstance(row, dict) and row.get("source") != "xiaohongshu"
                ] + [{
                    "source": "xiaohongshu",
                    "query": targeted_xiaohongshu_queries,
                    "filters": {"read_only": True, "limit": 5, "comment_limit": 0},
                }]
                research_plan["network_called"] = research_plan.get("network_called", False) or status.get("network_called", True)
            else:
                research_plan = execute_plan(request, execution, adapter=adapter, smzdm_adapter=smzdm_adapter)
        if offline:
            for source in research_plan["requested_sources"]:
                research_plan["source_status"][source] = {
                    "status": "blocked_by_user", "reason": "本次按用户要求离线规划。"
                }
        elif "xiaohongshu" in research_plan["requested_sources"] and not available:
            research_plan["source_status"]["xiaohongshu"] = {
                "status": "unavailable", "reason": "本机小红书 MCP 服务未运行。"
            }

    evidence = verified_evidence(research_plan)
    source_status = dict(research_plan.get("source_status", {}))
    for source, status in source_status.items():
        if isinstance(status, dict) and status.get("status") == "ready" and source in {"web", "xiaohongshu", *WEB_RESEARCH_SOURCES}:
            if not any(row["source"] == source for row in evidence):
                source_status[source] = {**status, "status": "degraded", "reason": "本轮没有可用于推荐的已核验详情。"}

    facts = [{"field": field, "value": request[field], "source": "user"}
             for field in FACT_FIELDS if request.get(field)]
    unknowns = [label for key, label in (
        ("known_preferences", "收礼人的具体喜好"),
        ("avoidances", "饮食、健康及其他禁忌"),
        ("time_available", "实际准备时间"),
    ) if not request.get(key)]
    return {
        "version": 2,
        "request": request,
        "request_fingerprint": request_fingerprint(request),
        "facts": facts,
        "strategy": strategy(request),
        "unknowns": unknowns,
        "budget_cap_yuan": budget_cap_yuan(request.get("budget_range")),
        "source_status": source_status,
        "source_queries": research_plan.get("queries", []),
        "evidence": evidence,
        "retrieved_at": research_plan.get("retrieved_at"),
    }


def _write_private(path: Path, content: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(content)
    path.chmod(0o600)


def main() -> int:
    parser = argparse.ArgumentParser(description="整理用户事实与已核验证据，供 AI 宿主作礼物决策。")
    parser.add_argument("request", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--research-plan", type=Path)
    parser.add_argument("--xiaohongshu-query", action="append", dest="xiaohongshu_queries", help="宿主选择的泛化、无个人信息检索词；最多两条")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
        supplied = json.loads(args.research_plan.read_text(encoding="utf-8")) if args.research_plan else None
        brief = prepare(request, offline=args.offline, supplied_research_plan=supplied,
                        targeted_xiaohongshu_queries=args.xiaohongshu_queries)
        _write_private(args.output, json.dumps(brief, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({"brief": str(args.output), "verified_evidence": len(brief["evidence"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
