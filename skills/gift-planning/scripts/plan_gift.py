#!/usr/bin/env python3
"""Audit a model-authored gift decision against its brief, then render HTML.

The AI host writes the recommendation. This script never fabricates a gift list.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from audit_recommendation import audit_model_plan
from plan_contract import verified_ref
from render_html import render_html


def finalize(brief: dict[str, Any], recommendation: dict[str, Any]) -> dict[str, Any]:
    if brief.get("version") != 2:
        raise ValueError("brief.version must be 2; run prepare_brief.py first")
    if "research_round" not in brief and any(
        source not in {"user_context", "default_rules"}
        and (not isinstance(status, dict) or status.get("status") != "blocked_by_user")
        for source, status in brief.get("source_status", {}).items()
    ):
        raise ValueError("online report requires an auditable public research round")
    if not isinstance(recommendation, dict):
        raise ValueError("recommendation must be an object")
    result = audit_model_plan(recommendation, brief)
    if not result["valid"]:
        raise ValueError("推荐未通过审计：" + "; ".join(result["errors"]))
    normalized = dict(recommendation)
    # Presentation metadata belongs to the validated brief, never to free-form model output.
    for field in ("selection", "research_coverage", "research_round"):
        normalized.pop(field, None)
    if "selection" in brief:
        chosen = [opt.get("candidate_id") for opt in [recommendation["primary"], *recommendation["alternatives"]]]
        eligible = brief["selection"]["eligible"]
        selected = [r for r in eligible if r["id"] in chosen]
        others = [r for r in eligible if r["id"] not in chosen]
        normalized["selection"] = {"eligible": (selected + others)[:16], "gap": brief["selection"]["gap"]}
    normalized["budget_cap_yuan"] = brief.get("budget_cap_yuan")
    normalized["source_status"] = brief.get("source_status", {})
    normalized["source_queries"] = brief.get("source_queries", [])
    if "research_coverage" in brief:
        normalized["research_coverage"] = brief["research_coverage"]
    if isinstance(brief.get("research_round"), dict):
        first = brief["research_round"].get("initial_recommendation", {})
        normalized["research_round"] = {
            "version": brief["research_round"].get("version", 1),
            "initial_primary": first.get("primary", {}).get("name", "") if isinstance(first, dict) else "",
            "required_sources": brief["research_round"].get("required_sources", []),
        }
    normalized["research"] = {"examples": [
        {
            "source": row["source"],
            "ref": verified_ref(row["source"], row["ref"]),
            "title": row.get("title", "公开案例"),
            "query": row.get("query", ""),
            "summary": row.get("summary", ""),
            "content_truncated": row.get("content_truncated", False),
            "reader_link_status": row.get("reader_link_status", "unverified"),
            "publisher": row.get("publisher", ""),
            "kind": row.get("kind", "community"),
            "origin_url": row.get("origin_url", row["ref"]),
            "independence_key": row.get("independence_key", ""),
            **({"media_type": row.get("media_type"), "image_count": row.get("image_count"),
                "visual_review": row.get("visual_review"), "relevance": row.get("relevance")}
               if "visual_review" in row else {}),
        }
        for row in brief.get("evidence", []) if verified_ref(row.get("source", ""), row.get("ref"))
    ]}
    return normalized


def _write_private(path: Path, content: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(content)
    path.chmod(0o600)


def main() -> int:
    parser = argparse.ArgumentParser(description="审计 AI 宿主完成的礼物方案并生成单文件 HTML。")
    parser.add_argument("brief", type=Path, help="prepare_brief.py 生成的上下文文件")
    parser.add_argument("--recommendation", type=Path, required=True, help="AI 宿主生成的 v2 推荐 JSON")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--json-output", type=Path)
    args = parser.parse_args()
    try:
        brief = json.loads(args.brief.read_text(encoding="utf-8"))
        recommendation = json.loads(args.recommendation.read_text(encoding="utf-8"))
        result = finalize(brief, recommendation)
        _write_private(args.output, render_html(result, assets=args.recommendation.parent / "assets"))
        if args.json_output:
            _write_private(args.json_output, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({"html": str(args.output), "primary": result["primary"]["name"], "alternatives": len(result["alternatives"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
