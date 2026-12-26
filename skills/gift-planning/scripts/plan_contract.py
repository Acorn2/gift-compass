"""Deterministic boundaries for model-authored gift plans."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse


SOURCE_HOSTS = {
    "xiaohongshu": ("www.xiaohongshu.com", "/explore/"),
    "smzdm": ("post.smzdm.com", "/p/"),
    "liwushuo": ("m.liwushuo.com", "/posts/"),
}
WEB_RESEARCH_SOURCES = ("smzdm", "liwushuo", "zhihu", "official")
MAX_EVIDENCE_CHARS = 8000
FACT_FIELDS = (
    "recipient_relation", "occasion", "gift_purpose", "budget_range", "time_available",
    "location_context", "recipient_profile", "known_preferences", "avoidances", "style_preference",
    "gift_ideas", "previous_gifts", "excluded_gifts",
)


def request_fingerprint(request: dict[str, Any]) -> str:
    encoded = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def budget_cap_yuan(value: Any) -> int | None:
    """Read a stated upper bound; never turn a vague budget into a hard cap."""
    if not isinstance(value, str):
        return None
    normalized = value.replace(",", "").replace("，", "")
    amounts = [int(match) for match in re.findall(r"(\d{2,7})\s*(?:元|块)?", normalized)]
    exact = re.fullmatch(r"\s*(?:预算\s*)?[¥￥]?([0-9]{1,7})\s*(?:元|块)?\s*", normalized)
    if exact:
        return int(exact[1])
    if not amounts:
        return None
    if re.search(r"以内|以下|不超过|最多|上限|至多|不高于|<=|≤", normalized):
        return amounts[-1]
    if len(amounts) >= 2 and re.search(r"[-—~～至到]", normalized):
        return max(amounts[:2])
    return None


def verified_ref(source: str, value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    if source in SOURCE_HOSTS:
        host, prefix = SOURCE_HOSTS[source]
        if parsed.hostname != host or not parsed.path.startswith(prefix):
            return None
        suffix = parsed.path[len(prefix):].strip("/")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", suffix):
            return None
        return f"https://{host}{prefix}{suffix}"
    if source == "zhihu":
        if parsed.hostname == "www.zhihu.com" and re.fullmatch(r"/(?:question/\d+(?:/answer/\d+)?|p/\d+)/?", parsed.path):
            return f"https://www.zhihu.com{parsed.path.rstrip('/')}"
        if parsed.hostname == "zhuanlan.zhihu.com" and re.fullmatch(r"/p/\d+/?", parsed.path):
            return f"https://zhuanlan.zhihu.com{parsed.path.rstrip('/')}"
        return None
    if source not in {"official", "web"}:
        return None
    host = parsed.hostname.lower()
    try:
        ipaddress.ip_address(host)
        return None
    except ValueError:
        pass
    if "." not in host or host.endswith((".local", ".internal", ".test", ".example")):
        return None
    query = ""
    if source == "web":
        # Preserve content IDs so distinct query-based articles are not merged
        # into one reference, while removing tracking and credential parameters.
        query = urlencode(sorted((key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.lower().startswith("utm_") and key.lower() not in {
                "spm", "share_id", "xsec_token", "xsec_source", "token", "access_token", "session", "auth", "signature",
            }))
    return parsed._replace(query=query, fragment="").geturl()


def verified_evidence(research_plan: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    evidence = research_plan.get("evidence", {})
    if not isinstance(evidence, dict):
        return records
    for source in evidence:
        if source not in {*SOURCE_HOSTS, "zhihu", "official", "web"}:
            continue
        rows = evidence.get(source, [])
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or row.get("detail_status") != "verified":
                continue
            ref = verified_ref(source, row.get("content_ref"))
            if not ref or ref in seen:
                continue
            seen.add(ref)
            summary = str(row.get("summary") or "").strip()
            if not summary:
                continue
            if source in {"official", "web"} and not str(row.get("publisher") or "").strip():
                continue
            records.append({
                "source": source,
                "ref": ref,
                "title": str(row.get("title") or "公开案例").strip()[:200],
                "query": str(row.get("query") or "").strip(),
                "summary": summary[:MAX_EVIDENCE_CHARS],
                "content_truncated": bool(row.get("content_truncated")) or len(summary) > MAX_EVIDENCE_CHARS,
                "reader_link_status": "unverified" if source == "xiaohongshu" else "verified",
                "publisher": str(row.get("publisher") or "").strip()[:120],
                "signals": [str(signal) for signal in row.get("signals", []) if isinstance(signal, str)][:8],
                "published_at": row.get("published_at"),
                "retrieved_at": row.get("retrieved_at"),
                "kind": row.get("kind", "official" if source == "official" else "community"),
                "origin_url": row.get("origin_url", ref),
                "independence_key": row.get("independence_key", str(row.get("publisher") or ref)),
                **({"media_type": row.get("media_type"), "image_count": row.get("image_count"),
                    "visual_review": row.get("visual_review"), "relevance": row.get("relevance")}
                   if "visual_review" in row else {}),
            })
    return records
