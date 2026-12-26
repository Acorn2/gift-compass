#!/usr/bin/env python3
"""Validate a gift-planning request with only the Python standard library."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REQUIRED = ("recipient_relation",)
ARRAY_FIELDS = ("gift_ideas", "previous_gifts", "excluded_gifts", "known_preferences", "avoidances", "style_preference", "research_requested")
RESEARCH_SOURCES = {"xiaohongshu", "smzdm", "liwushuo", "zhihu", "weibo", "official", "douban", "bilibili"}


def load_json(path: str) -> Any:
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def validate_request(request: Any) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(request, dict):
        return {"valid": False, "errors": ["request must be a JSON object"], "warnings": []}

    allowed = {
        "recipient_relation",
        "occasion",
        "gift_purpose",
        "budget_range",
        "time_available",
        "location_context",
        "recipient_profile",
        *ARRAY_FIELDS,
    }
    for key in sorted(set(request) - allowed):
        errors.append(f"unsupported field: {key}")

    for key in REQUIRED:
        value = request.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{key} is required and must be a non-empty string")

    for key in ("occasion", "gift_purpose", "budget_range", "time_available", "location_context", "recipient_profile"):
        if key in request and (not isinstance(request[key], str) or not request[key].strip()):
            errors.append(f"{key} must be a non-empty string")

    for key in ARRAY_FIELDS:
        if key not in request:
            continue
        value = request[key]
        if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
            errors.append(f"{key} must be an array of strings")

    sources = request.get("research_requested", [])
    for source in sources if isinstance(sources, list) else []:
        if isinstance(source, str) and source not in RESEARCH_SOURCES:
            errors.append(f"unsupported research source: {source}")

    return {"valid": not errors, "errors": errors, "warnings": warnings}


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: preflight.py REQUEST.json", file=sys.stderr)
        return 2
    try:
        result = validate_request(load_json(sys.argv[1]))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)], "warnings": []}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
