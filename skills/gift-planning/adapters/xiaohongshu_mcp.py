"""Gift evidence and session handles over the vendored read-only search core."""
from __future__ import annotations

import math
import os
import secrets
import tempfile
import weakref
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__:
    from . import xhs_images
    from .xhs_core.history import normalize
    from .xhs_core.research import Research, recall, remember
    from .xhs_core.xhs_client import XhsError, validate_endpoint
    from .xhs_runtime import XhsRuntime, diagnosis
else:
    import xhs_images
    from xhs_core.history import normalize
    from xhs_core.research import Research, recall, remember
    from xhs_core.xhs_client import XhsError, validate_endpoint
    from xhs_runtime import XhsRuntime, diagnosis


def _status(batch, error=None):
    calls = [op for op in batch.calls if op != "probe"] if batch else []
    hits = batch.hits if batch else 0
    status = {"status": "ready", "role": "小红书案例、包装、仪式感和避雷",
              "attempted": "search_feeds" in calls or bool(batch and batch.cached_searches),
              "network_called": bool(batch and batch.calls),
              "cache_hits": hits, "calls": {name: calls.count(name) for name in sorted(set(calls))},
              "reason": "复用历史结果，未发起请求。" if not calls and hits else "只读检索完成。"}
    if batch:
        progress = batch.progress.data
        status.update(run_calls={k: v for k, v in progress["calls"].items() if k != "probe"},
                      probes=batch.calls.count("probe"), run_probes=progress["calls"].get("probe", 0),
                      detail_failures=progress["failures"],
                      stop_reason=progress["stop"], last_error=progress["last_error"])
    if error:
        if batch and progress["stop"] == "detail_failure_limit" and error.status in {progress["last_error"], "detail_failure_limit"}:
            error = XhsError("detail_failure_limit", progress["last_error"])
            error.operation = "get_feed_detail"
        status.update(diagnosis(error))
        status["status"] = {
            "auth_required": "blocked_by_user",
            "risk_control": "rate_limited" if error.signal == "access_frequency" else "unavailable",
            "mcp_rate_limited": "rate_limited", "image_rate_limited": "rate_limited",
            "account_state": "unavailable", "account_busy": "unavailable",
            "runtime_unavailable": "unavailable", "request_timeout": "unavailable", "timeout": "unavailable",
        }.get(error.status, "degraded")
        if batch and progress["stop"] and not error.paused:
            status["status"] = "unavailable"
        if error.paused:
            status["reason"] = "此前已暂停，本次未重试。" + status["reason"]
    elif batch and batch.pause:
        status.update(pause=diagnosis(batch.pause))
    return status


def _evidence(query, item, note, stamp, hit):
    title = (note or {}).get("title") or item["title"]
    summary = (note or {}).get("desc") or title
    ref = "https://www.xiaohongshu.com/explore/" + item["id"]
    return {
        "source_id": item["id"], "source_type": "community", "query": query, "content_ref": ref,
        "detail_status": "verified" if note else "search_only", "title": title,
        "published_at": _published_at((note or {}).get("time")), "retrieved_at": stamp,
        "cache_hit": hit, "summary": summary[:8000], "content_truncated": len(summary) > 8000,
        "signals": _signals(f"{title} {summary}"), "evidence_kind": "community_experience",
        "confidence": "low", "needs_recheck": [
            "这是单个平台社区经验，不代表普遍礼俗或收礼人的真实偏好。",
            "执行前仍需根据用户提供的关系、预算和禁忌确认。",
        ],
    }


class XiaohongshuMcpAdapter:
    def __init__(self, endpoint=None, timeout=None, client=None, *, home=None, account_home=None):
        if client is not None and home is None:
            # Injected transports must never touch a real account.
            temporary = tempfile.TemporaryDirectory()
            weakref.finalize(self, temporary.cleanup)
            home = Path(temporary.name)
        self.runtime = XhsRuntime(endpoint, home, account_home=account_home)
        self.endpoint = self.runtime.endpoint
        self.session = Research(self.runtime, timeout or float(os.getenv("GIFT_XIAOHONGSHU_TIMEOUT", "110")), client)
        self._candidates = {}
        self._notes = {}

    def service_available(self):
        try:
            validate_endpoint(self.endpoint)
            with self.session.client.opener.open(self.endpoint.removesuffix("/mcp") + "/health", timeout=1.5) as response:
                return response.status == 200
        except (XhsError, OSError, ValueError):
            return False

    def check_source_status(self, *, recheck=False):
        batch = None
        try:
            with self.session.batch(recheck=recheck, run_id=secrets.token_hex(16)) as batch:
                batch.login()
                return {**_status(batch), "reason": "已确认登录态，未执行搜索。"}
        except XhsError as error:
            return _status(batch, error)

    def discover(self, query, *, limit=8, run_id=None, refresh=False):
        batch = None
        try:
            with self.session.batch(run_id=run_id) as batch:
                rows, stamp, hit = batch.search(query, refresh=refresh)
                cards = []
                for item in rows[:limit]:
                    handle = secrets.token_hex(12)
                    remember(self._candidates, handle, (batch.history.scope, query, item), 40)
                    cards.append({"candidate_id": handle, "title": item["title"], "publisher": item["publisher"],
                                  "content_ref": "https://www.xiaohongshu.com/explore/" + item["id"],
                                  "detail_status": "search_only", "retrieved_at": stamp, "cache_hit": hit})
                status = {**_status(batch), "cache_hit": hit, "retrieved_at": stamp}
                if not cards:
                    status.update(status="degraded", code="no_results", reason="未发现候选，未读取正文。")
                return status, cards
        except XhsError as error:
            return _status(batch, error), []

    def read_candidate(self, candidate_id, *, run_id=None, refresh_images=False):
        batch = None
        try:
            with self.session.batch(run_id=run_id) as batch:
                candidate = recall(self._candidates, candidate_id)
                if not candidate or candidate[0] != batch.history.scope:
                    raise batch.pause or XhsError("candidate_expired")
                scope, query, item = candidate
                note, stamp, hit = batch.detail(item, refresh_images=refresh_images)
                record = _evidence(query, item, note, stamp, hit)
                record.update(publisher=item["publisher"], kind="community", origin_url=record["content_ref"],
                              independence_key="xiaohongshu-author:" + item["author"],
                              image_count=note["image_count"], media_type=note["type"],
                              visual_review={"status": "pending", "reviewed_indices": [], "summary": ""})
                remember(self._notes, record["content_ref"], (scope, item, note), 40)
                return {**_status(batch), "cache_hit": hit, "retrieved_at": stamp}, [record]
        except XhsError as error:
            return _status(batch, error), []

    def read_images(self, content_ref, indices, *, root=None, run_id=None):
        batch = None
        files = {}
        try:
            with self.session.batch(run_id=run_id) as batch:
                selected = recall(self._notes, content_ref)
                if not selected or selected[0] != batch.history.scope:
                    return {**_status(batch, batch.pause or XhsError("image_context_expired")),
                            "status": "unavailable", "images": []}
                _, item, note = selected
                try:
                    xhs_images.validate_indices(note["image_count"], indices)
                except ValueError:
                    return {**_status(batch), "status": "unavailable", "code": "invalid_indices",
                            "reason": "图片序号无效，未下载。", "images": []}
                if root is None:
                    root = self.runtime.state / "images"
                    xhs_images.expire_images(root)
                directory = root / batch.history.key(item["id"], note["image_digest"])
                for index in indices:
                    path = xhs_images.local_image(directory, index)
                    if path:
                        batch.hits += 1
                        files[index] = {"image_index": index, "status": "ready_for_reading", "local_path": path, "cache_hit": True}
                missing = [index for index in indices if index not in files]
                if missing:
                    rows = batch.image_rows(item["id"], note)
                    for index in missing:
                        files[index] = xhs_images.prepare_images(
                            rows, [index], directory, request=batch.request)[0]
                unavailable = [i for i in indices if files[i]["status"] != "ready_for_reading"]
                ready = len(files) - len(unavailable)
                return {**_status(batch), "content_ref": content_ref, "text_extracted": False, "cache_hit": not missing,
                        "status": "ready_for_reading" if ready == len(files) else "partial" if ready else "unavailable",
                        "images": [files[index] for index in indices], "missing_indices": unavailable,
                        "next_step": "用宿主看图能力逐张查看 local_path，再记录 visual_review。下载成功不等于已查看。"}
        except XhsError as error:
            return {**_status(batch, error), "content_ref": content_ref, "text_extracted": False,
                    "images": [files[i] for i in indices if i in files],
                    "missing_indices": [i for i in indices if files.get(i, {}).get("status") != "ready_for_reading"]}

    def collect_evidence(self, query, *, limit=5, filters=None, run_id=None):
        return self.collect_queries([query], limit=limit, filters=filters, run_id=run_id)

    def collect_queries(self, queries, *, limit=5, filters=None, run_id=None):
        unique = {}
        for query in queries:
            if normalize(query):
                unique.setdefault(normalize(query), " ".join(query.split()))
        per_query = math.ceil(limit / len(unique)) if unique else 0
        batch = None
        evidence = []
        seen = set()
        try:
            with self.session.batch(run_id=run_id) as batch:
                for query in unique.values():
                    if len(evidence) >= limit:
                        break
                    items, stamp, hit = batch.search(query, filters)
                    added = 0
                    for item in items:
                        if added >= per_query or len(evidence) >= limit:
                            break
                        if item["id"] in seen:
                            continue
                        seen.add(item["id"])
                        try:
                            note, when, cached = batch.detail(item)
                        except XhsError as error:
                            if error.status in {"empty_detail", "candidate_expired"}:
                                evidence.append(_evidence(query, item, None, stamp, hit))
                            raise
                        evidence.append(_evidence(query, item, note, when, cached))
                        added += 1
                status = _status(batch)
                if not evidence:
                    status.update(status="degraded", code="no_results", reason="没有可读候选。")
                return status, evidence
        except XhsError as error:
            return _status(batch, error), evidence


def _published_at(value: Any) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 10_000_000_000 else value
        try:
            return datetime.fromtimestamp(seconds, timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    return str(value)


def _signals(text: str) -> list[str]:
    signal_words = (
        ("包装", "包装"),
        ("仪式感", "仪式感"),
        ("避雷", "避雷"),
        ("实用", "实用"),
        ("兴趣", "兴趣"),
        ("体验", "体验"),
        ("陪伴", "陪伴"),
        ("纪念", "纪念"),
        ("预算", "预算"),
        ("长辈", "家庭或长辈"),
        ("见家长", "正式家庭场合"),
    )
    return list(dict.fromkeys(label for word, label in signal_words if word in text))
