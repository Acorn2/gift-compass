"""Turn audited plans into a portable recommendation, gallery and private card editor."""

from __future__ import annotations

import base64
from html import escape
import json
from pathlib import Path
import re

from model_report import research_html, _item_name, _bullets
from selection import key
from plan_contract import verified_ref

UI = Path(__file__).with_name("picks")
PRICE = {"listed": "公开标价快照", "historical": "历史参考价", "presale": "预售价快照"}


def image_uri(root: Path | None, name: str) -> str:
    if root is None or root.is_symlink() or Path(name).name != name:
        raise ValueError("实物图须位于推荐 JSON 同级的 assets 目录")
    path = root / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError(f"请检查本地实物图 {name}，单张最大 8 MiB")
    raw = path.read_bytes()
    if raw.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND" in raw[-16:]:
        fmt = "png"
    elif raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"):
        fmt = "jpeg"
    elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        fmt = "webp"
    else:
        raise ValueError(f"无效的实物图 {name}，仅接受 JPEG、PNG 或 WebP")
    return "data:image/" + fmt + ";base64," + base64.b64encode(raw).decode("ascii")


def money(amount: int | float) -> str:
    return f"¥{amount:,}"


def sources(row: dict, lookup: dict) -> list:
    result = []
    for ref in row.get("refs", []):
        src = lookup[ref]
        roles = []
        if ref == row["price_ref"]:
            roles.append("价格")
        roles += [f"图{i}" for i, link in enumerate(row["image_refs"], 1) if link == ref]
        title = " / ".join(roles or ["依据"]) + " · " + src["publisher"] + " · " + src["title"]
        url = ""
        if src.get("reader_link_status") == "verified" and src.get("kind") != "product":
            url = verified_ref(src["source"], ref) or ""
        result.append([title, url])
    return result


def gift(row: dict, option: dict, lookup: dict) -> dict:
    parts = option.get("items", [])
    base = row.get("price_yuan", option.get("total_budget_yuan"))
    total = option.get("total_budget_yuan", base)
    checks = option.get("conditions", []) + option.get("risks", [])
    details = [f'{_item_name(p)} · {p["quantity"]} · {p["role"]} {money(p["budget_yuan"])}' for p in parts]
    name = row.get("name") or option["name"]
    return {
        "name": name, "brand": row.get("brand", ""), "model": row.get("model", ""),
        "category": row.get("category", "礼物方向"), "family": key(row.get("family", name)),
        "hook": row.get("hook") or option["name"], "note": row.get("note", ""),
        "why": option.get("why_fit") or row["why"], "give": row.get("give") or option["preparation"][-1],
        "condition": option.get("best_for") or row["condition"],
        "check": " ".join(dict.fromkeys(([row["risk"]] if row else []) + checks)),
        "prep": option.get("preparation", []), "details": details,
        "amount": base, "price": money(base), "sum": money(total),
        "budget": " ＋ ".join(p["name"] + " " + money(p["budget_yuan"]) for p in parts) or name,
        "type": PRICE[row["price_kind"]] if row else "规划预算",
        "date": "记录于 " + row["price_date"] if row else "", "refs": sources(row, lookup),
        "photos": [p["file"] for p in row.get("photos", [])],
    }


def reading(gifts: list, meta: dict, assets: Path | None) -> str:
    """Also serves as the photo store, so the document embeds each image only once."""
    articles = []
    for index, g in enumerate(gifts):
        photos = "".join(f'<img src="{image_uri(assets, name)}" alt="{escape(g["name"])}">' for name in g["photos"])
        refs = "".join(f'<li><a href="{escape(url)}" rel="noreferrer">{escape(title)}</a></li>'
                       if url else f'<li>{escape(title)}</li>' for title, url in g["refs"])
        label = ("我的首选", "备选一", "备选二")[index] if index < 3 else "灵感"
        articles.append(
            f'<article><h2>{label} · {escape(g["name"])}</h2><div id="photos-{index}">{photos}</div>'
            f'<p>{escape(g["brand"])} {escape(g["model"])} · {g["price"]} {g["type"]} {escape(g["date"])}</p>'
            f'<p>{escape(g["condition"])}</p><p>{escape(g["why"])}</p><p>{escape(g["give"])}</p>'
            f'<p>{escape(g["check"])}</p>{_bullets(g["details"] + g["prep"])}<strong>预计 {g["sum"]}</strong><ul>{refs}</ul></article>')
    context = " · ".join(filter(None, (meta["context"], meta["status"])))
    return (f'<div id="reading" class="wrap"><p>{escape(context)}</p>'
            f'<h1>{escape(meta["headline"])}</h1><p>{escape(meta["reason"])}</p>{"".join(articles)}</div>')


def render_picks(plan: dict, assets: Path | None = None) -> str:
    req = plan["request"]
    birthday = "生日" in req.get("occasion", "")
    candidates = {row["id"]: row for row in plan.get("selection", {}).get("eligible", [])}
    lookup = {r["ref"]: r for r in plan.get("research", {}).get("examples", [])}
    gifts = [gift(candidates.pop(option.get("candidate_id"), {}), option, lookup)
             for option in [plan["primary"], *plan["alternatives"]]]
    gifts.extend(gift(row, {}, lookup) for row in candidates.values())
    cap = plan.get("budget_cap_yuan")
    budget = money(cap) if cap is not None else req.get("budget_range", "待确认")
    context = " · ".join(x for x in [req["recipient_relation"], req.get("occasion"), "预算 " + budget] if x)
    provisional = plan["decision_status"] == "provisional"
    status = "暂定方案 · 核对习惯后再准备" if provisional else ""
    if plan.get("research_coverage", {}).get("status") == "incomplete":
        status = "图文参考未达标 · 暂定方案"
    if any(not g["photos"] for g in gifts) and lookup:
        status = " · ".join(filter(None, [status, "部分方向缺少实物图或价格依据"]))
    if not lookup:
        status = " · ".join(filter(None, [status, "没有已核验的外部资料"]))
    meta = {"birthday": birthday, "context": context, "status": status, "headline": plan["headline"],
            "reason": plan["decision"]["why_primary"], "message": plan["card_message"]}
    evidence, logs, coverage, synthesis = research_html(plan)
    gap = plan.get("selection", {}).get("gap")
    advice = _bullets(plan["needs_confirmation"] + plan["avoid"])
    audit = (f'<div id="audit" class="wrap"><h2>准备与判断依据</h2>{advice}'
             f'<p>{escape(gap) if gap else ""}</p>{coverage}{synthesis}{evidence}<h3>检索记录</h3>{logs}</div>')
    static = reading(gifts, meta, assets)
    for g in gifts:
        del g["photos"]
    payload = json.dumps({"meta": meta, "gifts": gifts}, ensure_ascii=False).replace("<", "\\u003c")
    fragments = {
        "style": (UI / "report.css").read_text(encoding="utf-8"),
        "script": (UI / "report.js").read_text(encoding="utf-8"),
        "reading": static, "audit": audit, "data": payload,
        "checklist": "复制待核对清单" if provisional else "复制准备清单",
        "stamp": "HAPPY BIRTHDAY" if birthday else "WITH LOVE",
    }
    template = (UI / "report.html").read_text(encoding="utf-8")
    return re.sub(r"@@(\w+)@@", lambda m: fragments[m[1]], template)
