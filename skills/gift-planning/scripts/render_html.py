#!/usr/bin/env python3
"""Render a self-contained, decision-first gift report."""

from __future__ import annotations

import argparse
import json
import os
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from model_report import render_model_plan


STYLE = """
:root{color-scheme:light;--bg:#ebe9e1;--paper:#faf9f5;--ink:#20342e;--muted:#576b63;--line:#d4d9ce;--orange:#d45130;--orange-light:#fbede5;--green:#344d40;--green-light:#e8eee4}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;color:var(--ink);background:radial-gradient(circle at 88% 5%,#f4d4ba 0,transparent 24rem),radial-gradient(circle at 5% 52%,#dce5d5 0,transparent 33rem),var(--bg);font:1rem/1.55 'PingFang SC','Noto Sans CJK SC',sans-serif}button,input{font:inherit}a{color:var(--green);text-underline-offset:.18em}a:hover{color:var(--orange)}
.page{width:min(100% - 1.25rem,72rem);margin:auto;padding:1rem 0 3rem}.mast{display:flex;align-items:center;justify-content:space-between;gap:1rem;margin-bottom:1.6rem;padding:.25rem .1rem .85rem;border-bottom:1px solid #60736866}.brand{display:flex;align-items:center;gap:.6rem;font-size:.78rem;font-weight:800;letter-spacing:.13em}.brand-mark{display:grid;place-items:center;width:2.2rem;height:2.2rem;background:var(--green);color:var(--paper);border-radius:50%;font:1.45rem/1 Georgia,serif;letter-spacing:0}.mast-note{color:var(--muted);font-size:.77rem;letter-spacing:.08em}
.hero{display:grid;gap:1rem;align-items:center;margin-bottom:1.5rem;animation:reveal .65s both}.eyebrow,.kicker{margin:0;color:var(--orange);font-size:.75rem;font-weight:800;letter-spacing:.14em}.hero h1{max-width:16ch;margin:.45rem 0 .8rem;font:600 clamp(2.45rem,8vw,5.1rem)/1.12 'Songti SC','Noto Serif CJK SC',serif;letter-spacing:-.06em;text-wrap:balance}.context{max-width:56ch;margin:0;color:var(--muted);font-size:.9rem}.context span+span::before{content:' / ';color:#89998c}.hero-emblem{display:none}
.decision-grid{display:grid;gap:.9rem;align-items:stretch}.main-card,.why-card,.compare-card,.fold{box-shadow:0 1.1rem 2.6rem #27392c0d}.main-card{overflow:hidden;border:1px solid #cbd3c6;border-radius:1.2rem;background:var(--paper);animation:reveal .75s .08s both}.card-top{display:flex;align-items:end;justify-content:space-between;gap:.8rem;padding:1.2rem 1.2rem 1rem}.card-top h2{margin:.2rem 0 0;font:600 clamp(1.55rem,4vw,2.15rem)/1.25 'Songti SC','Noto Serif CJK SC',serif}.count-label{flex:none;padding:.35rem .65rem;border-radius:99rem;background:var(--green-light);color:var(--green);font-size:.76rem;font-weight:700}.idea{margin:0;padding:0 1.2rem 1.2rem}.pick-table{width:100%;border-collapse:collapse;table-layout:fixed}.pick-table thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}.pick-table tbody{display:block}.pick-table tr{display:grid;grid-template-columns:2.9rem minmax(0,1fr) auto;align-items:center;min-height:4.6rem;margin:0 .8rem;padding:.35rem .4rem;border-top:1px solid var(--line);transition:background .25s,opacity .25s}.pick-table tr:hover{background:#f0f3ec}.pick-table tr.is-checked{opacity:.5}.pick-table tr.is-checked .pick-name{text-decoration:line-through;text-decoration-color:var(--orange)}.pick-table td{min-width:0}.pick-table td:last-child{text-align:right}.check-hit{display:grid;place-items:center;width:2.75rem;height:2.75rem;cursor:pointer}.check-hit input{appearance:none;width:1.35rem;height:1.35rem;margin:0;border:1.5px solid #789082;border-radius:.35rem;background:white;cursor:pointer;transition:background .2s,border .2s,transform .2s}.check-hit input:hover{transform:scale(1.1)}.check-hit input:checked{border-color:var(--green);background:var(--green)}.check-hit input:checked::after{content:'✓';display:block;color:white;text-align:center;font-size:.95rem;line-height:1.15rem}.check-hit input:focus-visible{outline:3px solid var(--orange);outline-offset:3px}.pick-name{display:block;font-weight:700;line-height:1.32}.pick-name label{cursor:pointer}.role{display:block;margin-top:.2rem;color:var(--muted);font-size:.76rem}.quantity{font-size:.92rem;font-weight:800;white-space:nowrap;font-variant-numeric:tabular-nums}.progress{display:flex;align-items:center;gap:.75rem;padding:1rem 1.2rem;background:#eef1e9}.progress-track{flex:1;height:.36rem;overflow:hidden;border-radius:99rem;background:#cbd6ca}.progress-fill{display:block;width:0;height:100%;border-radius:99rem;background:var(--orange);transition:width .35s ease}.progress-copy{white-space:nowrap;color:var(--muted);font-size:.77rem;font-variant-numeric:tabular-nums}.stop{display:flex;gap:.65rem;align-items:flex-start;margin:0;padding:1rem 1.2rem;background:var(--green);color:#f8f6ed;font-size:.92rem}.stop::before{content:'↳';color:#ffa785;font:700 1.25rem/1 sans-serif}
.why-card{position:relative;overflow:hidden;display:flex;flex-direction:column;justify-content:space-between;min-height:12rem;padding:1.3rem;border-radius:1.2rem;background:var(--orange-light);border:1px solid #ecc9b5;animation:reveal .75s .17s both}.why-card::after{content:'✳';position:absolute;right:-.2rem;top:-2.2rem;color:#edc6b2;font:7.5rem/1 Georgia,serif;opacity:.55;pointer-events:none}.why-card h2{position:relative;margin:.4rem 0 .65rem;font:600 1.5rem/1.25 'Songti SC','Noto Serif CJK SC',serif}.why-card p:last-child{position:relative;max-width:36ch;margin:0;color:#46564c;font-size:.94rem}.section{margin-top:2rem;animation:reveal .75s .28s both}.section-heading{display:flex;align-items:center;gap:.8rem;margin:0 0 .8rem}.section-heading .dot{display:grid;place-items:center;flex:none;width:1.7rem;height:1.7rem;border:1px solid var(--orange);border-radius:50%;color:var(--orange);font:700 .75rem/1 Georgia,serif}.section-heading h2{margin:0;font:600 1.5rem/1.25 'Songti SC','Noto Serif CJK SC',serif}.section-heading::after{content:'';height:1px;flex:1;background:#aeb9ab}
.compare-card{overflow:hidden;border:1px solid #cbd3c6;border-radius:1.1rem;background:var(--paper)}.compare-table{width:100%;border-collapse:collapse;text-align:left}.compare-table thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}.compare-table tbody,.compare-table tr,.compare-table td{display:block}.compare-table tr{padding:1rem 1.15rem}.compare-table tr+tr{border-top:1px solid var(--line)}.compare-table td+td{margin-top:.3rem}.compare-table .alt-name{font-weight:800}.compare-table .alt-name::before{content:'↗';display:inline-block;margin-right:.5rem;color:var(--orange)}.compare-table .alt-plan{color:var(--ink)}.compare-table .alt-when{color:var(--muted);font-size:.88rem}
.secondary{display:grid;gap:.7rem;margin-top:1.1rem}.fold{overflow:hidden;border:1px solid #cbd3c6;border-radius:.9rem;background:#f8f8f3}.fold summary{display:flex;align-items:center;justify-content:space-between;gap:.8rem;min-height:3.5rem;padding:.75rem 1.1rem;cursor:pointer;font-weight:700;list-style:none}.fold summary::-webkit-details-marker{display:none}.fold summary::after{content:'+';display:grid;place-items:center;flex:none;width:1.5rem;height:1.5rem;border:1px solid #91a195;border-radius:50%;color:var(--green);font-size:1rem;font-weight:400;transition:transform .25s,background .25s}.fold[open] summary::after{transform:rotate(45deg);background:var(--green-light)}.fold summary:focus-visible{outline:3px solid var(--orange);outline-offset:-3px}.fold-body{padding:0 1.1rem 1.15rem;color:var(--muted);font-size:.92rem}.fold-body p{max-width:70ch;margin:.5rem 0}.fold-body ul,.fold-body ol{margin:.25rem 0 0;padding-left:1.35rem}.fold-body li+li{margin-top:.55rem}.fold-body strong{color:var(--ink)}.source-list{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.65rem}.source-list a{display:inline-block;padding:.55rem .75rem;border:1px solid var(--line);border-radius:.5rem;background:white;text-decoration:none;font-size:.86rem}footer{display:flex;justify-content:space-between;gap:.8rem;margin-top:2rem;padding-top:.7rem;border-top:1px solid #aeb9ab;color:var(--muted);font-size:.75rem;letter-spacing:.07em}
@media(min-width:768px){.page{width:min(100% - 3rem,72rem);padding-top:1.5rem}.hero{grid-template-columns:minmax(0,1fr) 10rem;margin-bottom:2rem}.hero-emblem{position:relative;display:grid;place-items:center;width:9.4rem;height:9.4rem;justify-self:end;border:1px solid #869984;border-radius:50%;font:600 4.2rem/1 Georgia,serif;color:var(--green)}.hero-emblem::before{content:'';position:absolute;inset:.5rem;border:1px dashed #91a692;border-radius:50%;animation:orbit 38s linear infinite}.hero-emblem::after{content:'ITEMS';position:absolute;bottom:1.45rem;font:700 .58rem/1 sans-serif;letter-spacing:.2em}.decision-grid{grid-template-columns:minmax(0,1.55fr) minmax(16rem,.8fr);gap:1rem}.why-card{min-height:100%}.secondary{grid-template-columns:1fr 1fr}.compare-table thead{position:static;width:auto;height:auto;overflow:visible;clip-path:none;white-space:normal;background:var(--green);color:#f8f6ed;font-size:.76rem;letter-spacing:.08em}.compare-table th{padding:.75rem 1rem}.compare-table th:first-child{width:24%}.compare-table th:nth-child(2){width:38%}.compare-table tbody{display:table-row-group}.compare-table tr{display:table-row;padding:0}.compare-table td{display:table-cell;vertical-align:top;padding:1.15rem 1rem}.compare-table td+td{margin:0}.compare-table tr:hover{background:#f0f3ec}}
@media(min-width:1024px){.page{padding-top:2rem}.mast{margin-bottom:2rem}.hero{grid-template-columns:minmax(0,1fr) 12rem}.hero-emblem{width:11rem;height:11rem}.main-card .card-top{padding:1.4rem 1.6rem 1.1rem}.pick-table tr{margin:0 1.1rem;padding:.35rem .55rem}.progress,.stop{padding-left:1.6rem;padding-right:1.6rem}.why-card{padding:1.7rem}}
.hero h1{font-size:clamp(2.45rem,7vw,4.4rem)}.pick-table{width:calc(100% - 1.6rem);margin:0 .8rem}.pick-check-col{width:3rem}.pick-qty-col{width:4.6rem}.pick-table tbody{display:table-row-group}.pick-table tr{display:table-row;height:4.6rem}.pick-table td{padding:.55rem .35rem;border-top:1px solid var(--line)}
@media(min-width:768px){.hero:not(.has-items){grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}
@media print{body{background:#fff}.page{width:100%;padding:0}.hero-emblem{display:none}.decision-grid{grid-template-columns:1fr 1fr}.main-card,.why-card,.compare-card,.fold{box-shadow:none;break-inside:avoid}.secondary{display:none}.progress{display:none}.stop,.compare-table thead{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
@keyframes reveal{from{opacity:0;transform:translateY(1rem)}to{opacity:1;transform:translateY(0)}}@keyframes orbit{to{transform:rotate(360deg)}}
@media(max-width:767px){.pick-table td.quantity{display:none}.mobile-qty{display:inline;color:var(--orange);font-weight:800}}@media(min-width:768px){.mobile-qty{display:none}}
"""


SCRIPT = """
const checks = Array.from(document.querySelectorAll('.pick-table input[type="checkbox"]'));
const copy = document.querySelector('.progress-copy');
const fill = document.querySelector('.progress-fill');
function updateProgress() {
  const done = checks.filter(input => input.checked).length;
  checks.forEach(input => input.closest('tr').classList.toggle('is-checked', input.checked));
  if (copy) copy.textContent = `已核对 ${done} / ${checks.length}`;
  if (fill) fill.style.width = `${checks.length ? done / checks.length * 100 : 0}%`;
}
checks.forEach(input => input.addEventListener('change', updateProgress));
updateProgress();
"""


def _s(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _source_link(ref: str, number: int) -> str:
    parsed = urlparse(ref)
    if parsed.scheme != "https":
        return ""
    if parsed.hostname == "www.xiaohongshu.com" and parsed.path.startswith("/explore/"):
        label = "公开笔记"
    elif parsed.hostname == "post.smzdm.com" and parsed.path.startswith("/p/"):
        label = "什么值得买文章"
    elif parsed.hostname == "m.liwushuo.com" and parsed.path.startswith("/posts/"):
        label = "礼物说攻略"
    else:
        return ""
    return f'<a href="{_s(ref)}" target="_blank" rel="noopener noreferrer">{label} {number} ↗</a>'


def _fold(title: str, body: str) -> str:
    return f'<details class="fold"><summary>{_s(title)}</summary><div class="fold-body">{body}</div></details>'


def render_html(recommendation: dict[str, Any], *, assets: Path | None = None) -> str:
    if recommendation.get("version") == 2:
        if recommendation.get("research_round", {}).get("version") in {1, 2}:
            return render_model_plan(recommendation)
        from picks_report import render_picks
        return render_picks(recommendation, assets)
    request = recommendation.get("request", {})
    directions = recommendation.get("directions", [])
    first = directions[0] if directions else {}
    action_plan = recommendation.get("action_plan")
    items = [item for item in action_plan.get("items", []) if isinstance(item, dict)] if isinstance(action_plan, dict) else []
    requires_confirmation = bool(action_plan.get("requires_confirmation")) if isinstance(action_plan, dict) else False
    headline = recommendation.get("headline") or f'首选：{first.get("name", "礼物方向")}'
    emblem = f'<div class="hero-emblem" aria-hidden="true">{len(items):02d}</div>' if items else ""
    context = "".join(
        f'<span>{_s(value)}</span>'
        for value in (request.get("recipient_relation"), request.get("occasion")) if value
    )

    if items:
        rows = "".join(
            '<tr><td>'
            + f'<label class="check-hit" for="pick-{index}"><input id="pick-{index}" type="checkbox" aria-label="核对：{_s(item.get("name", ""))}"></label>'
            + '</td><td>'
            + f'<span class="pick-name"><label for="pick-{index}">{_s(item.get("name", ""))}</label><span class="mobile-qty"> · {_s(item.get("quantity", ""))}</span></span>'
            + f'<span class="role">{_s(item.get("role", ""))}</span>'
            + f'</td><td class="quantity">{_s(item.get("quantity", ""))}</td></tr>'
            for index, item in enumerate(items, start=1)
        )
        picked = (
            f'<table class="pick-table"><colgroup><col class="pick-check-col"><col><col class="pick-qty-col"></colgroup><thead><tr><th>核对</th><th>礼物</th><th>数量</th></tr></thead><tbody>{rows}</tbody></table>'
            + f'<div class="progress"><span class="progress-track"><span class="progress-fill"></span></span><span class="progress-copy" aria-live="polite">已核对 0 / {len(items)}</span></div>'
        )
        count = sum(item.get("role") != "已定" for item in items)
        count_label = "待确认" if requires_confirmation else f'新增 {count} 件' if count < len(items) else f'共 {len(items)} 件'
        main_title = f'先确认这 {len(items)} 件' if requires_confirmation else f'照着拿这 {len(items)} 件'
    else:
        picked = f'<p class="idea">{_s(first.get("core_idea", ""))}</p>'
        count_label = "首选方案"
        main_title = first.get("name", "这次的首选")

    stop = action_plan.get("stop_rule", "") if isinstance(action_plan, dict) else ""
    stop_html = f'<p class="stop">{_s(stop)}</p>' if stop else ""
    decision = (
        '<section class="main-card" aria-label="首选方案">'
        f'<div class="card-top"><div><p class="kicker">{("先确认再准备" if requires_confirmation else "直接照着准备")}</p><h2>{_s(main_title)}</h2></div><span class="count-label">{_s(count_label)}</span></div>'
        + picked + stop_html + '</section>'
    )

    alternatives = [direction for direction in directions[1:] if isinstance(direction, dict)]
    alt_rows = "".join(
        '<tr>'
        + f'<td class="alt-name">{_s(direction.get("name", ""))}</td>'
        + f'<td class="alt-plan">{_s(direction.get("core_idea", ""))}</td>'
        + f'<td class="alt-when">{_s(direction.get("best_for", ""))}</td>'
        + '</tr>'
        for direction in alternatives
    )
    compare_html = (
        '<section class="section" aria-labelledby="compare-title"><div class="section-heading"><span class="dot">02</span><h2 id="compare-title">情况变了，照这张表换</h2></div>'
        '<div class="compare-card"><table class="compare-table"><thead><tr><th>遇到什么情况</th><th>改成哪一组</th><th>什么时候选</th></tr></thead>'
        f'<tbody>{alt_rows}</tbody></table></div></section>'
    ) if alternatives else ""

    preparation = first.get("preparation", [])
    prep_list = "".join(f'<li>{_s(step)}</li>' for step in preparation if step)
    prep_html = _fold(f'需要细看时再展开 · 准备要点 {len(preparation)} 条', f'<ol>{prep_list}</ol>') if prep_list else ""
    notes = list(dict.fromkeys(list(first.get("risks", []))[:2] + list(recommendation.get("avoid", []))[:1]))
    note_list = "".join(f'<li>{_s(note)}</li>' for note in notes if note)
    adjustments = recommendation.get("needs_confirmation", [])
    adjust = f'<p>{_s(adjustments[0])}</p>' if isinstance(adjustments, list) and adjustments else ""
    notes_html = _fold("边界与替换条件", f'<ul>{note_list}</ul>{adjust}') if note_list or adjust else ""

    research = recommendation.get("research", {})
    statuses = recommendation.get("source_status", {})
    source_lines = []
    for key, label in (("xiaohongshu", "小红书"), ("smzdm", "什么值得买"), ("liwushuo", "礼物说")):
        status = statuses.get(key)
        if isinstance(status, dict):
            source_lines.append(f'<p><strong>{label}：</strong>{_s(status.get("reason", "本次未使用。"))}</p>')
    if not source_lines:
        source_lines.append('<p>本次依据你提供的信息与保守规划规则，没有使用外部案例。</p>')
    external_statuses = [
        statuses[key].get("status") for key in ("xiaohongshu", "smzdm", "liwushuo")
        if isinstance(statuses.get(key), dict)
    ]
    if "ready" in external_statuses:
        source_title = "依据与来源状态 · 有已核验案例"
    elif any(status in {"unavailable", "degraded", "rate_limited"} for status in external_statuses):
        source_title = "依据与来源状态 · 公开案例不可用"
    else:
        source_title = "依据与来源状态 · 仅用已知信息"
    links = "".join(
        _source_link(item.get("ref", ""), index)
        for index, item in enumerate(research.get("examples", []), start=1) if isinstance(item, dict)
    )
    source_html = _fold(source_title, "".join(source_lines) + (f'<div class="source-list">{links}</div>' if links else ""))
    message = recommendation.get("card_message", "")
    message_html = _fold("到家时怎么说", f'<p>{_s(message)}</p>') if message else ""

    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light">'
        '<title>礼物决定 · Gift Compass</title><style>' + STYLE + '</style></head><body>'
        '<main class="page"><header class="mast"><div class="brand"><span class="brand-mark" aria-hidden="true">✦</span><span>GIFT COMPASS</span></div><span class="mast-note">一页礼物决定</span></header>'
        '<section class="hero' + (' has-items' if items else '') + '"><div><p class="eyebrow">本次推荐 / 一眼看懂</p><h1>' + _s(headline) + '</h1>'
        f'<p class="context">{context}</p></div>{emblem}</section>'
        '<div class="decision-grid">' + decision
        + '<aside class="why-card"><div><p class="kicker">WHY THIS WORKS</p><h2>为什么是这组</h2></div>'
        + f'<p>{_s(first.get("why_fit", ""))}</p></aside></div>'
        + compare_html
        + '<div class="secondary">' + prep_html + notes_html + source_html + message_html + '</div>'
        + '<footer><span>GIFT COMPASS</span><span>带着清单去准备，就够了。</span></footer>'
        + '<script>' + SCRIPT + '</script></main></body></html>'
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("recommendation", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.recommendation.read_text(encoding="utf-8"))
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(render_html(data, assets=args.recommendation.parent / "assets"))
    args.output.chmod(0o600)
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
