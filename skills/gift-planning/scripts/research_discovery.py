"""Question-led public research; gift decisions remain the AI host's job."""

from __future__ import annotations

import copy
from datetime import datetime
import re
from typing import Any

from plan_contract import request_fingerprint, verified_ref
from selection import check_keywords, screen, strategy
from prepare_brief import prepare
from research_sources import xiaohongshu_queries

CHANNELS = ("web", "xiaohongshu")
STAGES = {"discovery", "detail", "verification"}
KINDS = {"official", "editorial", "community", "product"}


def _timestamp(value: Any) -> None:
    try:
        if datetime.fromisoformat(str(value).replace("Z", "+00:00")).tzinfo is None:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("research needs a timezone-aware checked_at") from None


def validate_keyword_plan(plan: Any, request: dict[str, Any]) -> None:
    if not isinstance(plan, dict) or plan.get("version") not in (1, 2) or plan.get("request_fingerprint") != request_fingerprint(request):
        raise ValueError("AI keyword plan must match this request")
    keywords = plan.get("keywords")
    if not isinstance(keywords, list) or not keywords:
        raise ValueError("AI must extract search keywords before research")
    ids: set[str] = set()
    for entry in keywords:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"] or entry["id"] in ids:
            raise ValueError("keyword IDs must be nonempty and unique")
        ids.add(entry["id"])
        if entry.get("stage") not in STAGES or entry.get("question_id") not in {"discover", "fit", "prepare"}:
            raise ValueError("keyword must identify its research stage and question")
        query = entry.get("query")
        if not isinstance(query, str) or not query.strip() or len(query) > 80:
            raise ValueError("use short nonempty AI-extracted search keywords")
        if re.search(r"\d{5,}|[\w.+-]+@[\w.-]+|(?:住址|身份证|手机号|门牌|小区)", query):
            raise ValueError("search keywords must not expose private contact or address information")
        fields = entry.get("input_fields")
        if not isinstance(fields, list) or not fields or any(not isinstance(field, str) or field not in request or not request[field] for field in fields):
            raise ValueError("keyword must trace to actual user input fields")
        if not isinstance(entry.get("rationale"), str) or not entry["rationale"].strip():
            raise ValueError("AI keyword needs a concrete extraction rationale")
        if entry.get("channels") != list(CHANNELS):
            raise ValueError("AI keywords must be shared by web and xiaohongshu")
    if plan["version"] == 2:
        check_keywords(plan, request)
    if not any(entry["stage"] == "discovery" for entry in keywords):
        raise ValueError("keyword plan needs open discovery")


def make_discovery_agenda(initial: dict[str, Any], *, xiaohongshu_available: bool,
                          keyword_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    from research_round import _digest
    request = initial.get("request", {})
    expected = prepare(request, offline=True)
    if "strategy" not in initial and (not keyword_plan or keyword_plan.get("version") == 1):
        expected.pop("strategy")  # Historical briefs created before scenario routing.
    if {k: v for k, v in initial.items() if k != "retrieved_at"} != {k: v for k, v in expected.items() if k != "retrieved_at"}:
        raise ValueError("initial brief must be prepared offline, before external research")
    if keyword_plan is not None:
        validate_keyword_plan(keyword_plan, request)
        terms = [entry["query"] for entry in keyword_plan["keywords"]
                 if keyword_plan["version"] == 1 or entry["stage"] == "discovery"]
    else:
        # Historical v2 only. New CLI plans require an AI keyword plan.
        terms = [q.replace("送礼 避雷", "礼物 推荐").replace("送礼 礼数", "礼物 推荐")
                 for q in xiaohongshu_queries(request)[:2]]
    agenda = {
        "version": 3 if keyword_plan is not None else 2,
        "request_fingerprint": request_fingerprint(request),
        "required_sources": ["web"],
        "xiaohongshu_enabled": xiaohongshu_available,
        "questions": [
            {"id": "discover", "question": "有哪些符合这个关系和场合、值得比较的礼物方向？"},
            {"id": "fit", "question": "候选的使用条件、踩雷点与用户已知偏好是否相符？"},
            {"id": "prepare", "question": "数量、规格、准备时间和携带条件能否满足本次安排？"},
        ],
        "source_queries": [
            {"source": source, "stage": "discovery", "question_id": "discover", "query": terms,
             "filters": {"read_only": True, "limit": 8, "comment_limit": 0}}
            for source in CHANNELS
        ],
    }
    if keyword_plan is not None:
        agenda["keyword_plan"] = copy.deepcopy(keyword_plan)
        agenda["reference_policy"] = {"min_xiaohongshu_image_notes": 10, "xiaohongshu_share_gt_percent": 60}
    if keyword_plan and keyword_plan["version"] == 2:
        guide = strategy(request)
        agenda["mode"] = guide["mode"]
        agenda["signals"] = guide["signals"]
        agenda["questions"][0]["question"] = guide["discovery"]
        agenda["questions"][2]["question"] += "核实实物图、型号和价格出处，排除重复与超预算选项。"
        agenda["follow_up"] = [k["id"] for k in keyword_plan["keywords"] if k["stage"] != "discovery"]
    agenda["agenda_id"] = _digest(agenda)
    return agenda


def validate_discovery_research(agenda: dict[str, Any], research: dict[str, Any]) -> None:
    if not isinstance(research, dict) or research.get("agenda_id") != agenda.get("agenda_id"):
        raise ValueError("research does not match this request and agenda")
    _timestamp(research.get("retrieved_at"))
    statuses, queries, evidence = (research.get(key) for key in ("source_status", "queries", "evidence"))
    if not isinstance(statuses, dict) or not isinstance(queries, list) or not isinstance(evidence, dict):
        raise ValueError("research needs source_status, queries, and evidence")
    if set(statuses) != set(CHANNELS) or set(evidence) != set(CHANNELS):
        raise ValueError("record outcomes and evidence lists for web and xiaohongshu")
    question_ids = {q["id"] for q in agenda["questions"]}
    keywords = {entry["id"]: entry for entry in agenda.get("keyword_plan", {}).get("keywords", [])}
    ids: set[str] = set()
    for row in queries:
        if not isinstance(row, dict) or row.get("source") not in CHANNELS:
            raise ValueError("query needs an actual research channel")
        if not isinstance(row.get("id"), str) or not row["id"] or row["id"] in ids:
            raise ValueError("query IDs must be nonempty and unique")
        ids.add(row["id"])
        if row.get("stage") not in STAGES or row.get("question_id") not in question_ids:
            raise ValueError("query must identify its stage and research question")
        if row.get("status") not in {"success", "no_results", "failed"}:
            raise ValueError("query needs an actual execution outcome")
        for field in ("query", "tool", "outcome"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"query needs {field}")
        if row["status"] != "success" and not str(row.get("reason") or "").strip():
            raise ValueError("failed or empty queries need a reason")
        _timestamp(row.get("checked_at"))
        if agenda.get("version") == 3:
            if row.get("cache_hit") is True:
                _timestamp(row.get("retrieved_at"))
                if row.get("network_called") is not False or row["status"] == "failed":
                    raise ValueError("historical results cannot be reported as a fresh request or failure")
            keyword = keywords.get(row.get("keyword_id"))
            if not keyword or row.get("operation") not in {"search", "read"}:
                raise ValueError("actual queries must trace to an AI keyword and operation")
            if re.search(r"\s+\+\s+", row["tool"]):
                raise ValueError("record each actual tool call separately")
            if row["operation"] == "search" and (row["query"] != keyword["query"] or row["stage"] != keyword["stage"] or row["question_id"] != keyword["question_id"]):
                raise ValueError("actual search must use its AI-extracted keyword")
            if row["operation"] == "read" and (row["stage"] != "detail" or not verified_ref(row["source"], row["query"])):
                raise ValueError("read calls must identify the public original page")
    if "mode" in agenda:
        by_id = {q["id"]: i for i, q in enumerate(queries)}
        executed = {q["keyword_id"] for q in queries if q["operation"] == "search" and q["stage"] == "discovery"}
        if len(executed) < 2 and any(isinstance(s, dict) and s.get("status") == "ready" for s in statuses.values()):
            raise ValueError("execute complementary discovery queries before selecting gifts")
        if agenda["mode"] == "personalized" and executed and not any(
                set(keywords[k]["input_fields"]) & set(agenda["signals"]) for k in executed
        ) and any(q["status"] == "success" for q in queries):
            raise ValueError("personalized research must execute a context-based query")
    for source in CHANNELS:
        status = statuses[source]
        if not isinstance(status, dict) or not str(status.get("reason") or "").strip():
            raise ValueError(f"{source} needs a concrete outcome or unavailable reason")
        if status.get("status") not in {"ready", "degraded", "unavailable", "not_configured", "blocked_by_user", "rate_limited"}:
            raise ValueError(f"{source} needs an explicit status")
        actual = [q for q in queries if q["source"] == source]
        if agenda.get("version") == 3 and actual and (actual[0].get("operation") != "search" or actual[0]["stage"] != "discovery"):
            raise ValueError("execute open discovery before narrowing or reading candidates")
        if status.get("attempted") is True:
            if not actual:
                raise ValueError(f"{source} attempted research needs actual queries")
            if not any(q["stage"] == "discovery" and q.get("operation", "search") == "search" for q in actual):
                raise ValueError(f"{source} needs open discovery before narrowing candidates")
        elif status.get("attempted") is not False or actual or status["status"] not in {"unavailable", "not_configured", "blocked_by_user"}:
            raise ValueError(f"{source} cannot claim research without an actual attempt")
        if not isinstance(evidence[source], list):
            raise ValueError(f"{source} needs an evidence list")
        for item in evidence[source]:
            if not isinstance(item, dict):
                raise ValueError("evidence must be objects")
            query = next((q for q in actual if q["id"] == item.get("query_id")), None)
            if not query or query["status"] != "success" or item.get("query") != query["query"]:
                raise ValueError("evidence must cite its actual successful query")
            if item.get("detail_status") != "verified" or not str(item.get("summary") or "").strip():
                raise ValueError("search snippets cannot enter decision evidence")
            if not verified_ref(source, item.get("content_ref")):
                raise ValueError("evidence needs a public HTTPS original page")
            if item.get("kind") not in KINDS:
                raise ValueError("evidence must distinguish original source kind from channel")
            for field in ("publisher", "independence_key"):
                if not isinstance(item.get(field), str) or not item[field].strip():
                    raise ValueError(f"evidence needs original {field}")
            if source == "xiaohongshu" and item["kind"] != "community":
                raise ValueError("Xiaohongshu examples cannot certify official facts")
            origin = item.get("origin_url", item["content_ref"])
            if not verified_ref("web", origin):
                raise ValueError("origin_url needs a public HTTPS original page")
            if agenda.get("version") == 3:
                detail = next((q for q in actual if q["id"] == item.get("detail_query_id")), None)
                if not detail or detail.get("operation") != "read" or detail["status"] != "success" or verified_ref(source, detail["query"]) != verified_ref(source, item["content_ref"]):
                    raise ValueError("evidence needs its separate successful original-page read call")
                if "mode" in agenda and (query["operation"] != "search" or by_id[query["id"]] >= by_id[detail["id"]]
                        or query["keyword_id"] != detail["keyword_id"]):
                    raise ValueError("original read must follow its matching keyword search")
                if not isinstance(item.get("relevance"), str) or len(item["relevance"].strip()) < 10:
                    raise ValueError("reference must explain its relevance to this gift decision")
        if status.get("attempted") is False and evidence[source]:
            raise ValueError("unattempted sources cannot contain evidence")
    if agenda.get("version") == 3:
        reference_coverage(agenda, research)


def reference_coverage(agenda: dict[str, Any], research: dict[str, Any]) -> dict[str, Any]:
    """Count original sources, never titles, downloads, duplicates or unread images."""
    sources: dict[str, str] = {}
    xhs_notes: set[str] = set()
    xhs_failed = research["source_status"]["xiaohongshu"].get("status") in {"unavailable", "blocked_by_user", "rate_limited"}
    for channel in CHANNELS:
        for item in research["evidence"][channel]:
            ref = verified_ref(channel, item["content_ref"])
            origin = verified_ref("web", item.get("origin_url", ref))
            if channel == "xiaohongshu" and verified_ref("xiaohongshu", origin) != ref:
                raise ValueError("an Xiaohongshu reference must be an original note, not a repost")
            if channel == "xiaohongshu":
                review = item.get("visual_review", {})
                if not isinstance(review, dict):
                    raise ValueError("Xiaohongshu references need a visual review record")
                count = item.get("image_count")
                image_note = item.get("media_type") == "image" and type(count) is int and count >= 1
                if not image_note and not xhs_failed:
                    raise ValueError("Xiaohongshu references must be image notes with an actual image count")
                indices = review.get("reviewed_indices") if isinstance(review, dict) else None
                reviewed = image_note and not (review.get("status") != "reviewed" or not isinstance(indices, list)
                        or any(type(index) is not int for index in indices)
                        or sorted(indices) != list(range(1, count + 1))
                        or not isinstance(review.get("summary"), str) or len(review["summary"].strip()) < 10
                        or not isinstance(review.get("tool"), str) or not review["tool"].strip())
                if not reviewed and (not xhs_failed or review.get("status") not in {"pending", "unavailable"}):
                    raise ValueError("read every note image and record concrete visual findings; downloads do not count")
                if reviewed:
                    _timestamp(review.get("checked_at"))
                    xhs_notes.add(ref)
            if origin not in sources or channel == "xiaohongshu":
                sources[origin] = channel
    n = len(xhs_notes)
    total = len(sources)
    met = n >= 10 and n * 100 > total * 60
    status = research["source_status"]["xiaohongshu"]
    required = agenda.get("xiaohongshu_enabled") is True or status.get("attempted") is True or n > 0
    if required and not met and status.get("status") not in {"unavailable", "blocked_by_user", "rate_limited"}:
        raise ValueError(f"Xiaohongshu coverage requires at least 10 fully read image notes and share >60% (got {n}/{total})")
    if required and not met:
        failure = status.get("failure")
        if not isinstance(failure, dict) or any(not isinstance(failure.get(field), str) or not failure[field].strip() for field in ("tool", "operation", "reason")):
            raise ValueError("quota exceptions need an actual tool/login/rate-limit failure record, not a lack-of-notes excuse")
        _timestamp(failure.get("checked_at"))
    return {"status": "complete" if met else "incomplete" if required else "not_required",
            "xiaohongshu_image_notes": n, "unique_references": total,
            "xiaohongshu_share_percent": round(n / total * 100, 2) if total else 0,
            "required": required, "reason": "" if met else status.get("reason", "小红书参考门槛未满足")}


def merge_discovery(initial: dict[str, Any], agenda: dict[str, Any], research: dict[str, Any]) -> dict[str, Any]:
    expected = make_discovery_agenda(initial, xiaohongshu_available=agenda.get("xiaohongshu_enabled") is True,
                                     keyword_plan=agenda.get("keyword_plan") if agenda.get("version") == 3 else None)
    if agenda != expected:
        raise ValueError("research does not match this request and agenda")
    validate_discovery_research(agenda, research)
    brief = prepare(initial["request"], supplied_research_plan=research)
    brief["research_round"] = {"version": agenda["version"], "agenda": copy.deepcopy(agenda), "record": copy.deepcopy(research), "required_sources": ["web"]}
    if agenda["version"] == 3:
        brief["research_coverage"] = reference_coverage(agenda, research)
    if "mode" in agenda:
        brief["selection"] = screen(initial["request"], research)
    return brief
