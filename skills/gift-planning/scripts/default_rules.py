#!/usr/bin/env python3
"""Built-in, offline rules for conservative gift planning."""

from __future__ import annotations

from typing import Any


RULE_DEFINITIONS = (
    {
        "id": "baseline",
        "label": "基础规划",
        "priority": 100,
        "keywords": (),
        "preferred_direction": "实用升级",
        "checks": (
            "用户自述优先于平台热度和模型常识。",
            "默认输出三个有明显差异的方向。",
            "默认不输出品牌；用户明确要求时核对官方规格，不输出店铺、链接、库存或购买步骤。",
        ),
        "preparation": (),
        "risks": (
            "确认对方是否已经拥有类似物品，以及是否接受这种表达方式。",
        ),
        "confirmation": (
            "对方最近明确想要、已经拥有和不喜欢的内容。",
        ),
    },
    {
        "id": "formal_family",
        "label": "正式或家庭场合",
        "priority": 10,
        "keywords": ("见家长", "第一次去", "对方家", "女方家", "男方家", "女朋友家", "男朋友家", "女朋友的父母", "男朋友的父母", "女朋友父母", "男朋友父母", "登门", "拜访", "婚礼", "订婚", "乔迁", "寿宴"),
        "preferred_direction": "稳妥礼仪组合",
        "checks": (
            "根据已知家庭人数和习惯，优先给出低压力、方便分享、不过度私人化的组合。",
            "未知预算时控制新增礼物的件数，不暂停推荐。",
        ),
        "preparation": (
            "先提出一套可执行的家庭分享组合；若已知饮食或健康限制，再替换相应部分。",
        ),
        "risks": (
            "不要把单个平台案例写成统一礼俗；部分家庭或地区可能有不同边界。",
            "不凭年龄推荐保健品；食品、酒类等方向要尊重已知限制。",
        ),
        "confirmation": (
            "若家里有已知过敏、饮食限制或特别忌讳，再调整分享品类。",
        ),
    },
    {
        "id": "low_budget",
        "label": "低预算或低压力",
        "priority": 20,
        "keywords": ("低预算", "预算有限", "不超过100", "不超过200", "不想太贵", "不希望太贵"),
        "preferred_direction": "低预算个性化",
        "checks": (
            "把诚意放在匹配度、共同回忆和表达细节上，不把价格当作诚意代理。",
        ),
        "preparation": (
            "优先设计可伸缩的组合，把手写卡片、回忆和小型体验作为核心。",
        ),
        "risks": (
            "避免为了显得正式而加入不必要的高价或多件物品。",
        ),
        "confirmation": (),
    },
    {
        "id": "known_interest",
        "label": "兴趣已明确",
        "priority": 30,
        "keywords": (),
        "preferred_direction": "兴趣加深",
        "checks": (
            "只使用用户明确提供的兴趣，不根据性别、职业或年龄标签猜测。",
        ),
        "preparation": (
            "先确认对方已经拥有的相关物品、使用习惯和升级意愿，避免重复。",
        ),
        "risks": (
            "不要把热门或昂贵的兴趣相关物品直接当成适合对方的选择。",
        ),
        "confirmation": (
            "对方已经拥有的相关物品，以及近期是否仍在投入这项兴趣。",
        ),
    },
    {
        "id": "emotional_support",
        "label": "感谢、道歉或情绪支持",
        "priority": 40,
        "keywords": ("感谢", "道歉", "安慰", "鼓励", "探望", "陪伴", "关心"),
        "preferred_direction": "情绪支持",
        "checks": (
            "礼物服务于沟通和陪伴，不把礼物当作替代道歉或安慰本身。",
        ),
        "preparation": (
            "准备一段具体、真诚且不要求对方当场回应的文字。",
        ),
        "risks": (
            "避免过度昂贵、公开展示或让对方承担回礼压力。",
        ),
        "confirmation": (
            "对方当前是否愿意接受礼物或共同活动，而不是只想被安静陪伴。",
        ),
    },
    {
        "id": "experience_preference",
        "label": "偏好共同体验",
        "priority": 50,
        "keywords": ("体验型", "共同回忆", "一起", "陪伴", "仪式感"),
        "preferred_direction": "共同回忆与体验",
        "checks": (
            "共同体验必须尊重对方的时间、体力、隐私和参与意愿。",
        ),
        "preparation": (
            "提前确认时间和参与意愿，准备一个不需要当场表演情绪的备用方案。",
        ),
        "risks": (
            "不要把惊喜建立在对方必须配合或公开表达的前提上。",
        ),
        "confirmation": (
            "对方是否愿意在指定时间参与，以及是否接受公开或高仪式感安排。",
        ),
    },
    {
        "id": "sensitive_avoidance",
        "label": "敏感品类限制",
        "priority": 15,
        "keywords": (),
        "preferred_direction": None,
        "checks": (
            "食品、酒、香水、护肤和健康相关内容必须以用户明确确认的限制为准。",
        ),
        "preparation": (),
        "risks": (
            "不要对过敏、饮食、健康或宗教相关内容做未经确认的假设。",
        ),
        "confirmation": (
            "食品、酒、香水、护肤、健康和宗教方面的限制。",
        ),
    },
)


def _request_text(request: dict[str, Any]) -> str:
    values = [
        request.get("recipient_relation", ""),
        request.get("occasion", ""),
        request.get("gift_purpose", ""),
        request.get("budget_range", ""),
        request.get("recipient_profile", ""),
        request.get("avoidances", ""),
        request.get("style_preference", ""),
    ]
    return " ".join("、".join(value) if isinstance(value, list) else str(value) for value in values).lower()


def _has_known_preferences(request: dict[str, Any]) -> bool:
    values = request.get("known_preferences") or []
    return bool(values) and any(str(value).strip() and "尚未确认" not in str(value) for value in values)


def _has_sensitive_avoidances(request: dict[str, Any]) -> bool:
    text = " ".join(str(value) for value in request.get("avoidances") or []).lower()
    return any(word in text for word in ("食品", "酒", "香水", "护肤", "过敏", "健康", "宗教", "饮食"))


def match_rules(request: dict[str, Any]) -> dict[str, Any]:
    text = _request_text(request)
    matched: list[dict[str, Any]] = []

    for definition in RULE_DEFINITIONS:
        rule_id = definition["id"]
        if rule_id == "baseline":
            is_match = True
        elif rule_id == "known_interest":
            is_match = _has_known_preferences(request)
        elif rule_id == "sensitive_avoidance":
            is_match = _has_sensitive_avoidances(request)
        else:
            is_match = any(keyword.lower() in text for keyword in definition["keywords"])
        if is_match:
            matched.append(dict(definition))

    matched.sort(key=lambda rule: rule["priority"])
    primary = next(
        (rule for rule in matched if rule.get("preferred_direction")),
        next(rule for rule in matched if rule["id"] == "baseline"),
    )
    checks = _unique(item for rule in matched for item in rule["checks"])
    preparation = _unique(item for rule in matched for item in rule["preparation"])
    risks = _unique(item for rule in matched for item in rule["risks"])
    confirmation = _unique(item for rule in matched for item in rule["confirmation"])

    return {
        "rule_ids": [rule["id"] for rule in matched],
        "labels": [rule["label"] for rule in matched],
        "primary_direction": primary["preferred_direction"],
        "checks": checks,
        "preparation": preparation,
        "risks": risks,
        "confirmation": confirmation,
    }


def _unique(values: Any) -> list[str]:
    return list(dict.fromkeys(str(value) for value in values if str(value).strip()))
