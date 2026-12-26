"""Read public gift-planning articles through the official 什么值得买 OpenAPI."""

from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen


BASE_URL = "https://openapi.smzdm.com"
SIGNALS = {
    "实用": ("实用", "日常", "需求"),
    "兴趣": ("兴趣", "爱好"),
    "家庭或长辈": ("长辈", "父母", "家人"),
    "正式家庭场合": ("见家长", "拜访", "乔迁"),
    "体验": ("体验", "活动", "课程"),
    "陪伴": ("陪伴", "一起", "共同"),
    "仪式感": ("仪式感", "惊喜"),
    "纪念": ("纪念", "回忆"),
    "包装": ("包装", "卡片"),
    "预算": ("预算", "花费"),
}


def sign_parameters(parameters: dict[str, str], secret: str) -> str:
    """Official signature: uppercase MD5 of secret + sorted key/value pairs + secret."""
    joined = "".join(key + value for key, value in sorted(parameters.items()) if value)
    return hashlib.md5((secret + joined + secret).encode("utf-8")).hexdigest().upper()


def _article_ref(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != "post.smzdm.com":
        return None
    if not re.fullmatch(r"/p/[a-zA-Z0-9]+/?", parsed.path):
        return None
    return f"https://post.smzdm.com{parsed.path.rstrip('/')}/"


class SmzdmOpenApiAdapter:
    def __init__(self, *, app_key: str | None = None, app_secret: str | None = None) -> None:
        self.app_key = app_key if app_key is not None else os.getenv("GIFT_SMZDM_APP_KEY", "")
        self.app_secret = app_secret if app_secret is not None else os.getenv("GIFT_SMZDM_APP_SECRET", "")

    def configured(self) -> bool:
        return bool(self.app_key and self.app_secret)

    def _get(self, path: str, parameters: dict[str, str]) -> dict[str, Any]:
        signed = {**parameters, "app_key": self.app_key, "timestamp": str(int(time.time()))}
        signed["sign"] = sign_parameters(signed, self.app_secret)
        url = BASE_URL + path + "?" + urlencode(signed)
        ca_file = os.getenv("GIFT_COMPASS_CA_FILE")
        context = ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()
        with urlopen(url, timeout=5, context=context) as response:
            if response.status != 200:
                raise OSError(f"OpenAPI HTTP {response.status}")
            payload = response.read(1_000_001)
        if len(payload) > 1_000_000:
            raise ValueError("OpenAPI response too large")
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("OpenAPI response is not an object")
        return data

    def collect_queries(self, queries: list[str], *, limit: int = 5) -> tuple[dict[str, str], list[dict[str, Any]]]:
        if not self.configured():
            return {"status": "not_configured", "role": "什么值得买公开文章的送礼经验", "reason": "未配置什么值得买开放平台凭据。"}, []
        evidence: list[dict[str, Any]] = []
        failed = False
        seen: set[str] = set()
        detail_attempts = 0
        max_results = min(max(limit, 1), 5)
        for query in queries[:2]:
            if detail_attempts >= max_results:
                break
            try:
                result = self._get("/v1/searchapi/search/list", {
                    "c": "new_faxian", "s": query[:100], "size": str(max_results),
                    "offset": "0", "request_from": "gift_compass",
                })
                if result.get("status") is not True:
                    raise ValueError("OpenAPI search returned an error")
                rows = result.get("data", {}).get("rows", [])
                if not isinstance(rows, list):
                    raise ValueError("OpenAPI search rows are invalid")
                for row in rows[:max_results]:
                    if detail_attempts >= max_results:
                        break
                    if not isinstance(row, dict):
                        continue
                    article_id = str(row.get("article_id") or "")
                    if not re.fullmatch(r"[a-zA-Z0-9]+", article_id) or article_id in seen:
                        continue
                    seen.add(article_id)
                    detail_attempts += 1
                    detail = self._get("/v1/article/detail/show", {"article_ids": article_id})
                    if str(detail.get("error_code")) != "0":
                        failed = True
                        continue
                    article = detail.get("data")
                    if isinstance(article, list):
                        article = article[0] if article else None
                    if not isinstance(article, dict) or str(article.get("is_delete", "0")) == "1":
                        continue
                    ref = _article_ref(article.get("article_url_pc"))
                    body = article.get("content")
                    if not ref or not isinstance(body, str) or not body.strip():
                        continue
                    # Keep only categorical signals; article HTML, products and prices never leave memory.
                    content = re.sub(r"<[^>]+>", " ", body)
                    signals = [name for name, words in SIGNALS.items() if any(word in content for word in words)]
                    if not signals:
                        continue
                    evidence.append({
                        "source_id": article_id,
                        "source_type": "community",
                        "query": query,
                        "content_ref": ref,
                        "detail_status": "verified",
                        "published_at": article.get("publishtime") or row.get("pubdate"),
                        "retrieved_at": datetime.now(timezone.utc).isoformat(),
                        "summary": "公开文章涉及" + "、".join(signals) + "；仅作准备经验线索。",
                        "signals": signals,
                        "evidence_kind": "community_experience",
                        "confidence": "low",
                    })
                    if len(evidence) >= max_results:
                        break
            except (OSError, ValueError, KeyError, TypeError):
                failed = True
            if len(evidence) >= max_results:
                break
        status = "degraded" if failed and evidence else "unavailable" if failed else "ready" if evidence else "degraded"
        reason = "已读取公开文章详情，仅提取送礼经验信号。" if evidence else "未取得可核验的公开文章，继续离线规划。"
        return {"status": status, "role": "什么值得买公开文章的送礼经验", "reason": reason}, evidence
