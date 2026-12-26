#!/usr/bin/env python3
"""Audit a structured recommendation for MVP boundary and shape violations."""

from __future__ import annotations

import json
import hashlib
import re
import sys
from pathlib import Path
from typing import Any

from selection import audit_choices, screen, strategy, conflicts
from plan_contract import FACT_FIELDS, WEB_RESEARCH_SOURCES, budget_cap_yuan, request_fingerprint


FORBIDDEN_PATTERNS = (
    r"https?://",
    r"购买链接",
    r"下单",
    r"付款",
    r"店铺",
    r"库存",
    r"配送",
    r"售后",
    r"促销",
    r"优惠券",
    r"淘宝",
    r"京东",
)


def flatten(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(flatten(item) for item in value.values())
    if isinstance(value, list):
        return " ".join(flatten(item) for item in value)
    return str(value)


def audit_model_plan(plan: Any, brief: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check observable quality constraints; semantic fit remains an AI/human judgment."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(plan, dict) or plan.get("version") != 2:
        return {"valid": False, "errors": ["plan.version must be 2"], "warnings": []}
    request = plan.get("request")
    if not isinstance(request, dict):
        errors.append("plan.request must be an object")
        request = {}
    if brief is not None and request != brief.get("request"):
        errors.append("plan.request must match the prepared brief exactly")
    if brief is not None:
        brief_request = brief.get("request")
        if not isinstance(brief_request, dict) or brief.get("request_fingerprint") != request_fingerprint(brief_request):
            errors.append("brief request fingerprint does not match")
        expected_facts = [
            {"field": field, "value": brief_request[field], "source": "user"}
            for field in FACT_FIELDS if isinstance(brief_request, dict) and brief_request.get(field)
        ]
        if brief.get("facts") != expected_facts:
            errors.append("brief facts do not match its request")
        if brief.get("budget_cap_yuan") != budget_cap_yuan(request.get("budget_range")):
            errors.append("brief budget must match request")
    if not isinstance(plan.get("headline"), str) or not plan["headline"].strip():
        errors.append("headline is required")
    if plan.get("decision_status") not in {"ready", "provisional"}:
        errors.append("decision_status must be ready or provisional")
    if brief and not request.get("known_preferences") and any(word in str(request.get("occasion", "")) for word in ("第一次", "首次", "初次")):
        if plan.get("decision_status") != "provisional":
            errors.append("first formal meeting with unknown recipient preferences must be marked provisional")
    cap = brief.get("budget_cap_yuan") if brief else budget_cap_yuan(request.get("budget_range"))
    options = [plan.get("primary"), *(plan.get("alternatives") if isinstance(plan.get("alternatives"), list) else [])]
    if len(options) != 3:
        errors.append("provide one primary plan and exactly two alternatives")
    names: list[str] = []
    signatures: list[set[str]] = []
    excluded = strategy(request)["exclude"]
    for index, option in enumerate(options[:3], start=1):
        label = f"option {index}"
        if not isinstance(option, dict):
            errors.append(f"{label} must be an object")
            continue
        name = option.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{label}.name is required")
        else:
            names.append(name.strip())
        for key in ("why_fit", "best_for"):
            if not isinstance(option.get(key), str) or len(option[key].strip()) < 12:
                errors.append(f"{label}.{key} needs a concrete explanation")
        for key in ("preparation", "risks", "conditions"):
            value = option.get(key)
            if not isinstance(value, list) or not value or any(not isinstance(v, str) or not v.strip() for v in value):
                errors.append(f"{label}.{key} needs at least one non-empty item")
        items = option.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{label}.items must be a non-empty list")
            continue
        total = 0
        signature: set[str] = set()
        for item_index, item in enumerate(items, start=1):
            item_label = f"{label}.items[{item_index}]"
            if not isinstance(item, dict):
                errors.append(f"{item_label} must be an object")
                continue
            for key in ("name", "quantity", "role"):
                if not isinstance(item.get(key), str) or not item[key].strip():
                    errors.append(f"{item_label}.{key} is required")
            item_name = str(item.get("name", "")).strip()
            if any(vague in item_name for vague in ("合适的", "某种", "某类", "特色食材", "家庭共用品", "待定")) or item_name in {"礼物", "主礼", "礼盒", "食品", "干货"}:
                errors.append(f"{item_label}.name is too vague to act on")
            if conflicts(item_name, excluded):
                errors.append(f"{item_label} repeats a previous or excluded gift")
            signature.add(item_name)
            amount = item.get("budget_yuan")
            if type(amount) is not int or amount < 0:
                errors.append(f"{item_label}.budget_yuan must be a non-negative integer")
            else:
                total += amount
        signatures.append(signature)
        planned_total = option.get("total_budget_yuan")
        if type(planned_total) is not int or planned_total != total:
            errors.append(f"{label}.total_budget_yuan must equal the sum of item allocations")
        elif cap is not None and planned_total > cap:
            errors.append(f"{label} exceeds the user's budget cap of {cap} yuan")
    if len(names) != len(set(names)):
        errors.append("primary and alternatives need distinct names")
    if signatures and len({frozenset(items) for items in signatures}) != len(signatures):
        errors.append("alternatives must change the actual gift combination")

    relation = str(request.get("recipient_relation", ""))
    occasion = str(request.get("occasion", ""))
    style = " ".join(str(value) for value in request.get("style_preference", []))
    if any(value in style for value in ("品牌", "型号")) and isinstance(options[0], dict):
        for index, item in enumerate(options[0].get("items", []), start=1):
            if not isinstance(item, dict) or not re.search(r"白酒|红茶|茶叶", str(item.get("name", ""))):
                continue
            for key in ("brand", "series", "specification"):
                if not isinstance(item.get(key), str) or not item[key].strip():
                    errors.append(f"primary.items[{index}].{key} is required when a brand is requested")
    if (
        any(value in relation for value in ("女朋友父母", "男朋友父母", "伴侣父母", "对方父母"))
        and any(value in occasion for value in ("上门", "拜访", "见家长"))
        and not any(value in style for value in ("只送共同礼", "只送全家礼"))
        and isinstance(options[0], dict)
    ):
        primary_items = options[0].get("items")
        if isinstance(primary_items, list):
            father = {index for index, item in enumerate(primary_items) if isinstance(item, dict) and re.search(r"叔叔|父亲|爸爸", str(item.get("role", "")))}
            mother = {index for index, item in enumerate(primary_items) if isinstance(item, dict) and re.search(r"阿姨|母亲|妈妈", str(item.get("role", "")))}
            if not any(first != second for first in father for second in mother):
                errors.append("parent home visit needs separate primary gifts for both parents")

    # A model can write a plausible explanation while silently treating an
    # unconfirmed habit as a fact. Keep this gate narrow and observable.
    known = " ".join(str(value) for value in request.get("known_preferences", [])).lower()
    avoidances = " ".join(str(value) for value in request.get("avoidances", [])).lower()
    requested_categories = f"{style} {request.get('gift_purpose', '')}"
    primary = plan.get("primary")
    if isinstance(primary, dict) and isinstance(primary.get("items"), list):
        for item in primary["items"]:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", ""))
            for category, pattern, confirmation, request_pattern, question_pattern in (
                ("alcohol", r"酒|白酒|红酒|葡萄酒", r"确认.*(饮酒|喝酒)|平时.*(饮酒|喝酒)", r"酒", r"饮酒|喝酒|收酒"),
                ("tea", r"茶叶|茶礼|茶具|红茶|绿茶|普洱|大红袍|乌龙茶", r"确认.*(饮茶|喝茶)|平时.*(饮茶|喝茶)", r"茶", r"饮茶|喝茶|收茶"),
                ("tobacco", r"香烟|烟草|雪茄", r"确认.*(抽烟|吸烟)|平时.*(抽烟|吸烟)", r"烟", r"抽烟|吸烟|收烟"),
                ("supplement", r"阿胶|西洋参|保健品|滋补品", r"确认.*(需要|食用)|平时.*(食用|服用)", r"滋补|保健", r"需要|食用|服用"),
            ):
                if re.search(pattern, name) and not re.search(confirmation, known):
                    if category == "supplement" or not re.search(request_pattern, requested_categories):
                        errors.append(f"primary relies on unconfirmed {category} habit")
                    else:
                        if plan.get("decision_status") != "provisional":
                            errors.append(f"unconfirmed {category} primary must be provisional")
                        conditions = primary.get("conditions") if isinstance(primary.get("conditions"), list) else []
                        questions = plan.get("needs_confirmation") if isinstance(plan.get("needs_confirmation"), list) else []
                        confirmation_text = " ".join(str(value) for value in conditions + questions)
                        if not re.search(question_pattern, confirmation_text):
                            errors.append(f"unconfirmed {category} primary needs an explicit confirmation condition")
            for category, pattern, markers in (
                ("food", r"水果|糕点|坚果|食材|食品|点心|蜂蜜|干货", ("食品", "食物")),
                ("alcohol", r"酒|白酒|红酒|葡萄酒", ("酒", "酒精")),
                ("perfume", r"香水", ("香水",)),
            ):
                if any(marker in avoidances for marker in markers) and re.search(pattern, name):
                    errors.append(f"primary conflicts with stated {category} avoidance")

    decision = plan.get("decision")
    if not isinstance(decision, dict) or not isinstance(decision.get("why_primary"), str) or len(decision["why_primary"].strip()) < 20:
        errors.append("decision.why_primary needs a comparative reason")
    research_round = brief.get("research_round") if isinstance(brief, dict) else None
    if isinstance(research_round, dict) and research_round.get("version") in {2, 3}:
        from research_discovery import make_discovery_agenda, validate_discovery_research, reference_coverage
        from plan_contract import verified_evidence
        from prepare_brief import prepare
        try:
            agenda = research_round.get("agenda", {})
            record = research_round.get("record", {})
            expected_agenda = make_discovery_agenda(
                prepare(brief["request"], offline=True),
                xiaohongshu_available=agenda.get("xiaohongshu_enabled") is True,
                keyword_plan=agenda.get("keyword_plan") if research_round.get("version") == 3 else None,
            )
            if agenda != expected_agenda:
                raise ValueError("research agenda does not match this request")
            validate_discovery_research(agenda, record)
            if brief.get("evidence") != verified_evidence(record) or brief.get("source_queries") != record["queries"]:
                raise ValueError("brief research was changed after merge")
            if brief.get("source_status") != prepare(brief["request"], supplied_research_plan=record)["source_status"]:
                raise ValueError("brief source outcomes were changed after merge")
            if "mode" in expected_agenda:
                pool = screen(request, record)
                if brief.get("selection") != pool or brief.get("strategy") != strategy(request):
                    raise ValueError("selection or strategy was changed after merge")
                audit_choices(plan, pool)
            if research_round.get("version") == 3:
                coverage = reference_coverage(agenda, record)
                if brief.get("research_coverage") != coverage:
                    raise ValueError("research coverage was changed after merge")
                if coverage["status"] == "incomplete" and plan.get("decision_status") != "provisional":
                    errors.append("incomplete Xiaohongshu image-note coverage can only produce a provisional report")
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            errors.append(str(exc))
        if not isinstance(decision, dict) or not isinstance(decision.get("research_synthesis"), str) or len(decision["research_synthesis"].strip()) < 20:
            errors.append("final decision needs concrete research synthesis and remaining limitations")
        if not brief.get("evidence") and plan.get("decision_status") != "provisional":
            errors.append("research without readable evidence can only produce a provisional plan")
    elif research_round is not None:
        if not isinstance(research_round, dict):
            research_round = {}
        initial = research_round.get("initial_recommendation")
        if not isinstance(initial, dict):
            errors.append("research round needs the model's first answer")
        else:
            encoded = json.dumps(initial, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if research_round.get("draft_fingerprint") != hashlib.sha256(encoded.encode("utf-8")).hexdigest():
                errors.append("research round first-answer fingerprint does not match")
        if research_round.get("required_sources") != list(WEB_RESEARCH_SOURCES):
            errors.append("research round is missing required web sources")
        for source in WEB_RESEARCH_SOURCES:
            status = brief.get("source_status", {}).get(source)
            if not isinstance(status, dict) or status.get("status") not in {"ready", "degraded", "unavailable", "rate_limited", "blocked_by_user"}:
                errors.append(f"research round has no outcome for {source}")
                continue
            if status.get("attempted") is not True and not (
                status.get("status") == "unavailable" and isinstance(status.get("reason"), str) and status["reason"].strip()
            ):
                errors.append(f"research round did not record an attempt for {source}")
            if not any(
                isinstance(entry, dict) and entry.get("source") == source and entry.get("query")
                for entry in brief.get("source_queries", [])
            ):
                errors.append(f"research round has no query log for {source}")
        if not isinstance(decision, dict) or not isinstance(decision.get("research_synthesis"), str) or len(decision["research_synthesis"].strip()) < 20:
            errors.append("final decision needs a concrete comparison with the first answer and the research")
    evidence_review = decision.get("evidence_review") if isinstance(decision, dict) else None
    expected = {row["ref"] for row in brief.get("evidence", [])} if brief else set()
    evidence_by_ref = {row["ref"]: row for row in brief.get("evidence", [])} if brief else {}
    if brief is not None:
        source_queries: dict[str, set[str]] = {}
        for entry in brief.get("source_queries", []):
            if not isinstance(entry, dict) or not isinstance(entry.get("source"), str):
                continue
            queries = entry.get("query")
            if isinstance(queries, str):
                queries = [queries]
            if isinstance(queries, list):
                source_queries.setdefault(entry["source"], set()).update(
                    query for query in queries if isinstance(query, str) and query.strip()
                )
        for row in brief.get("evidence", []):
            source = row.get("source")
            if row.get("query") and row.get("query") not in source_queries.get(source, set()):
                errors.append(f"{source} evidence query is not recorded in brief.source_queries")
            if row.get("content_truncated"):
                warnings.append("At least one evidence excerpt is truncated; check the full note before relying on it")
    if not isinstance(evidence_review, list):
        errors.append("decision.evidence_review must be an array")
    if brief is not None:
        if isinstance(evidence_review, list):
            reviewed: set[str] = set()
            for row in evidence_review:
                if not isinstance(row, dict) or row.get("ref") not in expected or row.get("decision") not in {"used", "considered"} or not isinstance(row.get("effect"), str) or not row["effect"].strip():
                    errors.append("evidence review needs a verified ref, decision, and concrete effect")
                    continue
                reviewed.add(row["ref"])
                excerpt = row.get("basis_excerpt")
                basis_source = row.get("basis_source", "text")
                basis_content = str(evidence_by_ref[row["ref"]].get("summary", ""))
                if basis_source == "image_observation":
                    visual = evidence_by_ref[row["ref"]].get("visual_review", {})
                    if not isinstance(visual, dict) or visual.get("status") != "reviewed":
                        errors.append("image observation needs an actually reviewed image record")
                        basis_content = ""
                    else:
                        basis_content = str(visual.get("summary", ""))
                elif basis_source != "text":
                    errors.append("evidence review basis_source must be text or image_observation")
                if (
                    not isinstance(excerpt, str) or not 10 <= len(excerpt.strip()) <= 120
                    or excerpt.strip() not in basis_content
                ):
                    errors.append("evidence review basis_excerpt must quote 10-120 characters from the retained note body"
                                  if basis_source == "text" else "image observation basis_excerpt must match 10-120 characters of retained visual findings")
            if reviewed != expected:
                errors.append("review every verified evidence record exactly once")
            if len(evidence_review) != len(expected):
                errors.append("evidence review contains duplicates")
    for key in ("avoid", "needs_confirmation"):
        if not isinstance(plan.get(key), list):
            errors.append(f"{key} must be an array")
    if not isinstance(plan.get("card_message"), str) or not plan["card_message"].strip():
        errors.append("card_message is required")
    visible = {key: value for key, value in plan.items() if key not in {"request", "source_status", "research"}}
    if isinstance(visible.get("decision"), dict):
        visible["decision"] = {
            **visible["decision"],
            "evidence_review": [
                {key: value for key, value in row.items() if key != "ref"}
                for row in visible["decision"].get("evidence_review", []) if isinstance(row, dict)
            ],
        }
    if brief and "selection" in brief and not errors:
        if not isinstance(research_round, dict) or "mode" not in research_round.get("agenda", {}):
            errors.append("selection needs an audited research agenda")
        visible["candidates"] = [{k: r.get(k) for k in ("name", "brand", "model", "hook", "why", "give", "risk", "condition", "category", "note")}
                                  for r in brief["selection"]["eligible"]]
    for pattern in FORBIDDEN_PATTERNS:
        if re.search(pattern, flatten(visible), flags=re.IGNORECASE):
            errors.append(f"plan contains out-of-scope purchase term: {pattern}")
    if brief and not brief.get("evidence"):
        warnings.append("No verified external evidence; do not imply that community research supports the choice")
    return {"valid": not errors, "errors": errors, "warnings": warnings}


def audit(recommendation: Any) -> dict[str, Any]:
    if isinstance(recommendation, dict) and recommendation.get("version") == 2:
        return audit_model_plan(recommendation)
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(recommendation, dict):
        return {"valid": False, "errors": ["recommendation must be a JSON object"], "warnings": []}

    directions = recommendation.get("directions")
    if not isinstance(directions, list) or not 3 <= len(directions) <= 5:
        errors.append("directions must contain 3 to 5 items")
        directions = []

    names: list[str] = []
    for index, direction in enumerate(directions, start=1):
        if not isinstance(direction, dict):
            errors.append(f"direction {index} must be an object")
            continue
        name = direction.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"direction {index} needs a name")
        else:
            names.append(name.strip())
        for field in ("core_idea", "why_fit", "best_for", "preparation", "risks", "confidence"):
            if not direction.get(field):
                errors.append(f"direction {index} is missing {field}")
        if direction.get("confidence") == "high":
            warnings.append(f"direction {index} claims high confidence; verify it is based on user or official evidence")

    if len(names) != len(set(names)):
        errors.append("direction names must be distinct")
    ranking = recommendation.get("ranking")
    if isinstance(ranking, list) and names:
        ranked_names = [item.split("：", 1)[0].strip() for item in ranking if isinstance(item, str)]
        if ranked_names != names:
            errors.append("ranking must list the current direction names in order")
    scanned_directions = [
        {
            key: value
            for key, value in direction.items()
            if key not in {"rule_ids", "rule_fit", "community_refs"}
        }
        for direction in directions
        if isinstance(direction, dict)
    ]
    scanned_fields = {
        "headline": recommendation.get("headline"),
        "directions": scanned_directions,
        "action_plan": recommendation.get("action_plan"),
        "ranking": recommendation.get("ranking"),
        "card_message": recommendation.get("card_message"),
        "needs_confirmation": recommendation.get("needs_confirmation"),
    }
    for pattern in FORBIDDEN_PATTERNS:
        if re.search(pattern, flatten(scanned_fields), flags=re.IGNORECASE):
            errors.append(f"recommendation contains out-of-scope purchase term: {pattern}")
    action_plan = recommendation.get("action_plan")
    if action_plan is not None:
        items = action_plan.get("items") if isinstance(action_plan, dict) else None
        if isinstance(action_plan, dict) and "requires_confirmation" in action_plan and not isinstance(action_plan["requires_confirmation"], bool):
            errors.append("action_plan.requires_confirmation must be a boolean")
        if not isinstance(items, list) or not items:
            errors.append("action_plan.items must be a non-empty array")
        elif any(
            not isinstance(item, dict)
            or any(not isinstance(item.get(key), str) or not item[key].strip() for key in ("name", "quantity", "role"))
            for item in items
        ):
            errors.append("action_plan.items need name, quantity, and role")
    if re.search(r"https?://", flatten(recommendation.get("avoid", [])), flags=re.IGNORECASE):
        errors.append("avoid must not contain a purchase or external URL")

    for field in ("ranking", "avoid", "needs_confirmation"):
        if not isinstance(recommendation.get(field), list) or not recommendation[field]:
            errors.append(f"{field} must be a non-empty array")
    if not isinstance(recommendation.get("card_message"), str) or not recommendation["card_message"].strip():
        errors.append("card_message must be a non-empty string")
    if not recommendation.get("assumptions"):
        warnings.append("assumptions is empty; state defaults when the request is incomplete")

    return {"valid": not errors, "errors": errors, "warnings": warnings}


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: audit_recommendation.py RECOMMENDATION.json", file=sys.stderr)
        return 2
    try:
        with Path(sys.argv[1]).open(encoding="utf-8") as handle:
            recommendation = json.load(handle)
        result = audit(recommendation)
    except (OSError, json.JSONDecodeError) as exc:
        result = {"valid": False, "errors": [str(exc)], "warnings": []}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
