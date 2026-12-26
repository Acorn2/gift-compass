"""Deterministic gates for the host's ordered, evidence-backed gift shortlist."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from plan_contract import MAX_EVIDENCE_CHARS, budget_cap_yuan, verified_ref


def key(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def strategy(request: dict) -> dict:
    fields = []
    for field in ("known_preferences", "recipient_profile", "gift_ideas", "style_preference"):
        values = request.get(field, [])
        if isinstance(values, str):
            values = [values]
        if any(key(v) not in {"", "无", "未知", "不清楚", "暂无", "不了解", "无特殊喜好", "无特殊偏好", "无偏好"}
               and not (field == "style_preference" and re.fullmatch(
                   r"(?:具体|请|给出|提供|需要|要|推荐|和|及|品牌|型号|规格|实物|图片|价格|出处)+", key(v)))
               for v in values):
            fields.append(field)
    return {
        "mode": "personalized" if fields else "open",
        "signals": fields,
        "exclude": request.get("previous_gifts", []) + request.get("excluded_gifts", [])
                   + [re.sub(r"^(?:不喜欢|不需要|不想要|不要送|不要|别送|不送)", "", v) for v in request.get("avoidances", [])],
        "discovery": (
            "从已知习惯拆出具体使用时刻、未满足的需求和互补方向。已送过的物品只用于排除。"
            if fields else
            "从场合出发，分别找拆开就能体验、日后能用或能留下纪念的实物。不要替对方猜爱好。"
        ),
    }


def check_keywords(plan: dict, request: dict) -> None:
    profile = strategy(request)
    if plan.get("mode") != profile["mode"]:
        raise ValueError("keyword mode must match brief.strategy.mode")
    initial = [k for k in plan["keywords"] if k["stage"] == "discovery"]
    if len({key(k["query"]) for k in initial}) < 2:
        raise ValueError("use at least two distinct discovery queries")
    if any(k["question_id"] != "discover" or k.get("brand") or k.get("model")
           or re.search(r"site:|https?://|[a-zA-Z]+[- ]?\d+|\d{2,}[a-zA-Z]+", k["query"], re.I)
           or set(k["input_fields"]) & {"previous_gifts", "excluded_gifts", "avoidances"}
           or conflicts(k["query"], profile["exclude"]) for k in initial):
        raise ValueError("discovery must be open, without model numbers, sites or exclusions")
    if profile["signals"] and not any(set(k["input_fields"]) & set(profile["signals"]) for k in initial):
        raise ValueError("personalized discovery needs a real preference or habit")
    if not profile["signals"] and not any(set(k["input_fields"]) & {"recipient_relation", "occasion", "gift_purpose"} for k in initial):
        raise ValueError("open discovery needs a relation, occasion or purpose")


def conflicts(name: str, blocked: list[str]) -> bool:
    return any(key(term) and key(term) in key(name) for term in blocked)


def required(row: dict, field: str) -> str:
    value = row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"candidate requires {field}")
    return value.strip()


def matches_price(quote: str, amount: float) -> bool:
    # A model number or a year in the same excerpt is not a price.
    pattern = r"(?:[¥￥]|人民币)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*元"
    return any(Decimal(a or b) == Decimal(str(amount)) for a, b in re.findall(pattern, quote.replace(",", "")))


def screen(request: dict, record: dict) -> dict:
    """Keep model priority. Never promote raw search hits or guess missing prices."""
    profile = strategy(request)
    cap = budget_cap_yuan(request.get("budget_range"))
    evidence = {}
    for source, rows in record["evidence"].items():
        for row in rows:
            evidence[row["detail_query_id"]] = (verified_ref(source, row["content_ref"]), row)
    reads = {q["id"]: q for q in record["queries"] if q["operation"] == "read"}
    candidates = record.get("candidates")
    if not isinstance(record.get("selection_gap", ""), str):
        raise ValueError("selection_gap must be a string")
    discovery = [q["query"] for q in record["queries"] if q["stage"] == "discovery"]
    if not isinstance(candidates, list) or (not candidates and evidence and not record.get("selection_gap")):
        raise ValueError("record candidates or explain selection_gap")
    accepted, rejected = [], []
    ids, seen = set(), set()
    for row in candidates:
        if not isinstance(row, dict):
            raise ValueError("candidate must be an object")
        cid = required(row, "id")
        if cid in ids:
            raise ValueError("duplicate candidate id")
        ids.add(cid)
        name = required(row, "name")
        family = required(row, "family")
        brand, model = row.get("brand", ""), row.get("model", "")
        if not isinstance(brand, str) or not isinstance(model, str):
            raise ValueError("brand and model must be strings")
        if any(key(term) and key(term) in key(query) for query in discovery for term in (brand, model) if term):
            raise ValueError("discovery cannot preselect a candidate brand or model")
        identity = key(brand + model) if model else key(name)
        reason = row.get("reject_reason")
        if reason is not None:
            reason = required(row, "reject_reason")
        elif conflicts(" ".join((family, name, brand, model)), profile["exclude"]):
            reason = "已送过或明确排除"
        elif not identity or identity in seen:
            reason = "同款重复或缺少可辨识名称"
        elif type(row.get("price_yuan")) not in (int, float) or not 0 < row["price_yuan"] < float("inf"):
            reason = "缺少可核实的价格"
        elif cap is not None and row["price_yuan"] > cap:
            reason = "超过预算上限"
        elif not row.get("photos") or not row.get("read_ids"):
            reason = "缺少实物图或已读出处"
        if reason:
            rejected.append({"id": cid, "name": name, "reason": reason})
            continue

        refs = row["read_ids"]
        if not isinstance(refs, list) or any(not isinstance(r, str) or r not in evidence for r in refs):
            raise ValueError(f"{cid}: cite verified original reads")
        if brand or model:
            if not brand.strip() or not model.strip() or not any(evidence[r][1]["kind"] in {"official", "product"} for r in refs):
                raise ValueError(f"{cid}: brand and model need official evidence")
        price = row.get("price_read_id")
        if price not in refs or row.get("price_kind") not in ("listed", "historical", "presale"):
            raise ValueError(f"{cid}: cite price source and kind")
        source = evidence[price][1]
        quote = required(row, "price_excerpt")
        if (quote not in source["summary"][:MAX_EVIDENCE_CHARS] or not matches_price(quote, row["price_yuan"])
                or (row["price_kind"] == "listed" and source["kind"] not in {"official", "product"})):
            raise ValueError(f"{cid}: price must match its retained excerpt and source")
        if not isinstance(row["photos"], list):
            raise ValueError("photos must be an array")
        for photo in row["photos"]:
            if (not isinstance(photo, dict) or photo.get("read_id") not in refs
                    or evidence[photo["read_id"]][1]["kind"] not in {"official", "editorial", "product"}
                    or not re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:jpe?g|png|webp)", required(photo, "file"), re.I)):
                raise ValueError("photos need local image basenames and a reviewed public source")
        if profile["signals"]:
            anchor = required(row, "anchor")
            if not any(anchor in value for f in profile["signals"] for value in
                       (request[f] if isinstance(request[f], list) else [request[f]])):
                raise ValueError(f"{cid}: anchor must come from the user's context")
        elif row.get("anchor"):
            raise ValueError("open discovery cannot assume a recipient preference")
        for field in ("category", "hook", "why", "give", "risk", "note", "condition"):
            required(row, field)
        if len(row["note"]) > 35 or re.search(r"[¥￥]|\d+\s*元|https?://", name + row["note"]):
            raise ValueError("share names and short notes must omit prices and links")
        seen.add(identity)
        accepted.append({**row, "refs": [evidence[r][0] for r in refs],
                         "price_ref": evidence[price][0],
                         "price_date": (reads[price].get("retrieved_at") or reads[price]["checked_at"])[:10],
                         "image_refs": [evidence[p["read_id"]][0] for p in row["photos"]]})
    return {"eligible": accepted, "excluded": rejected, "gap": record.get("selection_gap", "")}


def audit_choices(plan: dict, pool: dict) -> None:
    available = {r["id"]: r for r in pool["eligible"]}
    families = set()
    used = {r["ref"] for r in plan["decision"]["evidence_review"] if r["decision"] == "used"}
    if re.search(r"[¥￥]|\d+\s*元|https?://", plan.get("card_message", "")):
        raise ValueError("card message must omit prices and links")
    distinct = {key(r["family"]) for r in available.values()}
    for option in [plan["primary"], *plan["alternatives"]]:
        cid = option.get("candidate_id")
        if not cid and plan["decision_status"] == "provisional" and families == distinct:
            if any(item.get("brand") or item.get("series") for item in option["items"]):
                raise ValueError("unverified directions cannot specify brands")
            continue
        if not isinstance(cid, str) or cid not in available:
            raise ValueError("select only eligible candidate IDs")
        row = available[cid]
        if key(row["family"]) in families:
            raise ValueError("choose three different gift families")
        families.add(key(row["family"]))
        if not option.get("items"):
            raise ValueError("chosen gift needs an allocated item")
        item = option["items"][0]
        if item["name"] != row["name"] or item["budget_yuan"] < row["price_yuan"]:
            raise ValueError("first item must match the candidate and cover the reference price")
        if any(item.get(k) and item[k] != row.get(field) for k, field in (("brand", "brand"), ("series", "model"))):
            raise ValueError("primary item brand or series does not match the verified model")
        if not used.intersection(row["refs"]):
            raise ValueError("a recommended gift needs a used evidence review")
