#!/usr/bin/env python3
"""Create a source research plan without contacting any external platform."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from preflight import validate_request

ADAPTERS_ROOT = Path(__file__).resolve().parents[1]
if str(ADAPTERS_ROOT) not in sys.path:
    sys.path.insert(0, str(ADAPTERS_ROOT))


SOURCE_STATUS = "not_configured"
SOURCE_ROLES = {
    "xiaohongshu": "案例、包装、仪式感和避雷",
    "smzdm": "公开文章中的送礼准备经验与避坑线索",
    "liwushuo": "公开送礼攻略中的礼物类型、适合条件和避坑线索",
    "zhihu": "正式程度、关系边界、长期体验和争议",
    "weibo": "节日当期趋势和热点",
    "official": "节日日期、公开礼仪和地方习俗事实",
    "douban": "书影音、音乐、展览和审美兴趣",
    "bilibili": "数码、运动、手作、动漫、模型、户外和 DIY 兴趣",
}


def choose_sources(request: dict[str, Any], *, auto_xiaohongshu: bool = False) -> list[str]:
    """Return only explicitly requested external sources.

    The default path is user context plus offline rules. Keywords in a request
    must not silently trigger platform research.
    """
    explicit = list(request.get("research_requested") or [])
    if auto_xiaohongshu and "xiaohongshu" not in explicit:
        explicit.append("xiaohongshu")
    return list(dict.fromkeys(explicit))


def build_query(request: dict[str, Any], source: str) -> str:
    relation = request.get("recipient_relation", "收礼人")
    occasion = request.get("occasion", "送礼场合")
    budget = request.get("budget_range", "预算未说明")
    templates = {
        "xiaohongshu": f"{relation} {occasion} 送礼案例 包装 避雷 {budget}",
        "smzdm": smzdm_queries(request)[0],
        "liwushuo": liwushuo_queries(request)[0],
        "zhihu": f"{relation} {occasion} 送礼是否得体 关系边界 {budget}",
        "weibo": f"{occasion} 近期礼物趋势 仪式感",
        "official": f"{occasion} 公开礼仪 地区习俗 注意事项",
        "douban": f"{request.get('recipient_profile', '收礼人')} 兴趣 书影音 展览 礼物方向",
        "bilibili": f"{request.get('recipient_profile', '收礼人')} 兴趣 深度体验 礼物方向",
    }
    return templates[source]


def xiaohongshu_queries(request: dict[str, Any]) -> list[str]:
    """Send broad categories, never the recipient profile or free-form private details."""
    def category(value: Any, choices: tuple[str, ...], fallback: str) -> str:
        source = str(value or "")
        return next((word for word in choices if word in source), fallback)

    relation_text = str(request.get("recipient_relation") or "")
    style = " ".join(str(value) for value in request.get("style_preference", []))
    if any(value in relation_text for value in ("女朋友父母", "男朋友父母", "伴侣父母", "对方父母", "女朋友家", "男朋友家")):
        queries = ["见家长 上门拜访 送礼 礼数"]
        if "烟酒茶" in style or ("分别" in style and any(value in style for value in ("叔叔", "阿姨", "父母"))):
            queries.append("见家长 烟酒茶 分别送礼")
        return queries

    relation = category(relation_text, ("父母", "伴侣", "朋友", "同事", "长辈", "老师", "家人"), "送礼")
    occasion = category(request.get("occasion"), ("生日", "纪念日", "见家长", "乔迁", "婚礼", "春节", "探望", "拜访"), "送礼")
    purpose = category(request.get("gift_purpose"), ("感谢", "道歉", "安慰", "鼓励", "祝福"), "")
    queries = [" ".join(part for part in (relation, occasion, purpose, "送礼 避雷") if part)]
    interests = ("摄影", "阅读", "运动", "跑步", "旅行", "音乐", "手作", "绘画", "烘焙", "咖啡", "游戏", "露营", "徒步", "动漫", "电影")
    preference_text = " ".join(request.get("known_preferences") or [])
    interest = category(preference_text, interests, "")
    if interest:
        queries.append(f"{interest} {occasion} 礼物 体验")
    return queries


def smzdm_queries(request: dict[str, Any]) -> list[str]:
    """Build category-only terms without sending private recipient details."""
    queries = xiaohongshu_queries(request)
    return [queries[0].replace("送礼 避雷", "送礼 经验 避坑"), *queries[1:]]


def liwushuo_queries(request: dict[str, Any]) -> list[str]:
    """Search public gift guides with broad categories, not personal details."""
    queries = xiaohongshu_queries(request)
    return [queries[0].replace("送礼 避雷", "礼物 推荐 清单"),
            *[query.replace("礼物 体验", "礼物 推荐") for query in queries[1:]]]


def build_plan(request: dict[str, Any], *, auto_xiaohongshu: bool = False) -> dict[str, Any]:
    validation = validate_request(request)
    if not validation["valid"]:
        raise ValueError("; ".join(validation["errors"]))
    sources = choose_sources(request, auto_xiaohongshu=auto_xiaohongshu)
    source_status = {
        "user_context": {
            "status": "ready",
            "role": "用户提供的关系、场合、预算、偏好、时间和禁忌",
            "reason": "默认主输入，不需要外部连接器。",
        },
        "default_rules": {
            "status": "ready",
            "role": "离线场景、风险和输出规则",
            "reason": "默认启用，不依赖网络或平台账号。",
        },
    }
    source_status.update(
        {
            source: {
                "status": SOURCE_STATUS,
                "role": SOURCE_ROLES[source],
                "reason": (
                    "由宿主按需检索公开文章并核对详情；独立脚本没有自动网页来源。"
                    if source in {"smzdm", "liwushuo"} else
                    "没有配置宿主来源适配器；主流程应继续使用用户信息完成规划。"
                ),
            }
            for source in sources
        }
    )
    return {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "network_called": False,
        "default_mode": {
            "enabled": True,
            "name": "用户信息 + 内置规则",
            "message": "没有明确研究需求时，不调用外部来源；先用用户信息和默认规则完成规划。",
        },
        "requested_sources": sources,
        "source_status": source_status,
        "queries": [
            {
                "source": source,
                "query": (
                    xiaohongshu_queries(request) if source == "xiaohongshu" else
                    [f"site:post.smzdm.com {query}" for query in smzdm_queries(request)]
                    if source == "smzdm" else
                    [f"site:m.liwushuo.com/posts {query}" for query in liwushuo_queries(request)]
                    if source == "liwushuo" else build_query(request, source)
                ),
                "filters": {
                    "read_only": True,
                    "limit": 5,
                    "comment_limit": 0,
                },
            }
            for source in sources
        ],
        "fallback": {
            "enabled": True,
            "message": "来源不可用时继续使用用户信息和内置规则，并降低受影响结论的置信度。",
        },
    }


def execute_plan(request: dict[str, Any], plan: dict[str, Any], *, adapter: Any | None = None, smzdm_adapter: Any | None = None) -> dict[str, Any]:
    """Execute only explicitly requested adapters and preserve graceful fallback."""
    selected = set(plan["requested_sources"])
    if not selected.intersection({"xiaohongshu", "smzdm"}):
        return plan

    plan["evidence"] = {}
    if "xiaohongshu" in selected:
        if adapter is None:
            from adapters.xiaohongshu_mcp import XiaohongshuMcpAdapter

            adapter = XiaohongshuMcpAdapter()
        status, evidence = adapter.collect_queries(xiaohongshu_queries(request), limit=5)
        plan["network_called"] = plan.get("network_called", False) or status.get("network_called", True)
        plan["source_status"]["xiaohongshu"] = status
        plan["evidence"]["xiaohongshu"] = evidence
    if "smzdm" in selected:
        if smzdm_adapter is None:
            from adapters.smzdm_openapi import SmzdmOpenApiAdapter

            smzdm_adapter = SmzdmOpenApiAdapter()
        if smzdm_adapter.configured():
            plan["network_called"] = True
        status, evidence = smzdm_adapter.collect_queries(smzdm_queries(request), limit=5)
        plan["source_status"]["smzdm"] = status
        plan["evidence"]["smzdm"] = evidence
    if any(plan["source_status"][source]["status"] not in {"ready", "degraded"} for source in selected.intersection({"xiaohongshu", "smzdm"})):
        plan["fallback"]["message"] = "部分来源不可用，继续使用用户信息和内置规则；不要把未核验线索写成事实。"
    return plan


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("request", type=Path)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="执行用户明确请求的只读来源适配器；默认只生成离线研究计划。",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with args.request.open(encoding="utf-8") as handle:
        request = json.load(handle)
    try:
        plan = build_plan(request)
    except ValueError as exc:
        parser.error(str(exc))
    if args.execute:
        plan = execute_plan(request, plan)
    encoded = json.dumps(plan, ensure_ascii=False, indent=2)
    if args.output:
        from adapters.xhs_core.storage import write_text
        write_text(args.output, encoded + "\n")
    print(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
