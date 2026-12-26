"""Render the model-authored decision as a self-contained gift planning page."""

from __future__ import annotations

from html import escape
from typing import Any

from model_report_style import STYLE


def _s(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


SCRIPT = """
document.documentElement.classList.add('enhanced');
const checks = [...document.querySelectorAll('.check')];
const progress = document.getElementById('progress-text');
function updateChecks(){
  let done=0;
  checks.forEach(input=>{const row=input.closest('.item');row.classList.toggle('is-done',input.checked);if(input.checked)done++});
  if(progress)progress.textContent=`准备进度 ${done} / ${checks.length}`;
}
checks.forEach(input=>input.addEventListener('change',updateChecks));updateChecks();
const copy=document.getElementById('copy-list');
if(copy)copy.addEventListener('click',async()=>{
  const original=copy.textContent;
  try{await navigator.clipboard.writeText(copy.dataset.list);copy.textContent='已复制清单 ✓'}
  catch{copy.textContent='复制失败，请手动选择清单'}
  setTimeout(()=>copy.textContent=original,2300);
});
document.getElementById('print-report').addEventListener('click',()=>window.print());
let printDetails=[];
window.addEventListener('beforeprint',()=>{printDetails=[...document.querySelectorAll('details')].map(d=>[d,d.open]);printDetails.forEach(pair=>pair[0].open=true)});
window.addEventListener('afterprint',()=>printDetails.forEach(pair=>pair[0].open=pair[1]));
"""

ILLUSTRATION = '''<svg viewBox="0 0 440 320" role="img" aria-label="礼盒、信笺与植物的手账装饰插画">
<defs><filter id="paper-wash"><feTurbulence type="fractalNoise" baseFrequency=".035" numOctaves="3" seed="7"/><feColorMatrix type="saturate" values="0"/><feComponentTransfer><feFuncA type="linear" slope=".08"/></feComponentTransfer><feBlend in="SourceGraphic" mode="multiply"/></filter></defs>
<g filter="url(#paper-wash)"><ellipse cx="229" cy="264" rx="149" ry="22" fill="#b6bda8" opacity=".28"/>
<g transform="rotate(-9 139 180)"><rect x="63" y="108" width="143" height="161" rx="4" fill="#fffaf0" stroke="#bbb59e"/><path d="M86 143h91m-91 17h70m-70 60h82m-82 17h58" stroke="#c3bfae" stroke-width="2"/><path d="M111 190c-24-19 1-32 8-15 8-17 33-4 9 15l-9 8z" fill="#b77c63" opacity=".65"/></g>
<g transform="rotate(5 267 206)"><rect x="177" y="157" width="153" height="109" rx="4" fill="#d0d9bc" stroke="#778269" stroke-width="2"/><rect x="165" y="142" width="177" height="29" rx="3" fill="#dfe5cc" stroke="#778269" stroke-width="2"/><path d="M246 143v122h24V143" fill="#d5a588"/><path d="M254 141c-67-4-60-69-20-43 12 8 21 25 20 43zm7 0c64-5 59-64 21-43-12 8-20 26-21 43z" fill="#e0b79b" stroke="#a76d51" stroke-width="2"/></g>
<path d="M353 263c-12-54-4-113 27-153" fill="none" stroke="#75816a" stroke-width="3"/><g fill="#9cab87"><ellipse cx="367" cy="144" rx="10" ry="23" transform="rotate(31 367 144)"/><ellipse cx="348" cy="177" rx="11" ry="24" transform="rotate(-32 348 177)"/><ellipse cx="369" cy="206" rx="10" ry="24" transform="rotate(46 369 206)"/></g>
</g></svg>'''


def _bullets(values: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{_s(value)}</li>" for value in values) + "</ul>" if values else ""


def _item_name(item: dict[str, Any]) -> str:
    return " · ".join(str(item[key]) for key in ("name", "brand", "series", "specification") if item.get(key))


def _alt(option: dict[str, Any], index: int) -> str:
    items = "".join(
        f'<div class="alt-item"><span>{_s(_item_name(item))} · {_s(item["quantity"])}<small class="item-role">{_s(item["role"])}</small></span><span>¥{_s(item["budget_yuan"])}</span></div>'
        for item in option["items"]
    )
    details = "".join([
        f'<p><strong>适用情况：</strong>{_s(option["best_for"])}</p>',
        '<p><strong>准备：</strong></p>', _bullets(option["preparation"]),
        '<p><strong>需要确认：</strong></p>', _bullets(option["conditions"]),
        '<p><strong>留意：</strong></p>', _bullets(option["risks"]),
    ])
    return "".join([
        f'<article class="alt-card"><span class="alt-mark" aria-hidden="true">0{index + 1}</span>',
        f'<span class="alt-label">备选 0{index} / ALTERNATIVE</span>',
        f'<h3>{_s(option["name"])}</h3><p class="alt-desc">{_s(option["why_fit"])}</p>',
        f'<div class="alt-items">{items}</div><div class="alt-foot">',
        f'<div class="alt-price"><small>预算分配合计</small>¥{_s(option["total_budget_yuan"])}</div>',
        '</div>',
        f'<details><summary>查看准备条件</summary><div class="alt-more">{details}</div></details><div class="print-only alt-more">{details}</div></article>',
    ])


def research_html(plan: dict[str, Any]) -> tuple[str, str, str, str]:
    decision = plan["decision"]
    evidence = []
    source_by_ref = {
        row.get("ref"): row for row in plan.get("research", {}).get("examples", [])
        if isinstance(row, dict) and isinstance(row.get("ref"), str)
    }
    for row in decision.get("evidence_review", []):
        source = source_by_ref.get(row.get("ref"))
        if source:
            review_label = "已参考" if row["decision"] == "used" else "已审阅"
            excerpt = str(row.get("basis_excerpt", "")).replace("\n", " ")
            excerpt_label = "图中观察（非原文引语）" if row.get("basis_source") == "image_observation" else "正文摘录"
            query = source.get("query") or "未保留检索词"
            source_label = {
                "web": "公开网页",
                "xiaohongshu": "公开笔记", "smzdm": "什么值得买文章", "liwushuo": "礼物说攻略",
                "zhihu": "知乎内容", "official": "官方资料",
            }.get(source.get("source"), "公开资料")
            link_state = "公开网页链接未核验" if source.get("reader_link_status") == "unverified" else "已核对网页详情"
            publisher = f' · {_s(source["publisher"])}' if source.get("publisher") else ""
            visual = source.get("visual_review", {})
            visual_html = (
                f'<br>图文读取：已查看 {_s(source.get("image_count"))} 张图片<br>图中信息：{_s(visual.get("summary"))}'
                if isinstance(visual, dict) and visual.get("status") == "reviewed" else ""
            )
            title = _s(source.get("title", "公开案例"))
            if source.get("reader_link_status") == "verified" and source.get("kind") != "product":
                title = f'<a href="{_s(source["ref"])}" target="_blank" rel="noopener noreferrer">{title} ↗</a>'
            evidence.append(
                f'<li><strong>{_s(source_label)} {len(evidence) + 1} · {title}</strong>{publisher}'
                f'<br>检索词：{_s(query)} · {_s(link_state)}'
                f'<br>{excerpt_label}：{_s(excerpt)}'
                f'{visual_html}'
                f'<br>{review_label}：{_s(row["effect"])}</li>'
            )
    evidence_html = ('<ul>' + "".join(evidence) + '</ul>') if evidence else '<p class="empty">本次没有可核验的外部资料；方案依据用户提供的信息和明确标注的假设。</p>'
    source_notes = []
    source_labels = {"web": "公开网页", "smzdm": "什么值得买", "liwushuo": "礼物说", "zhihu": "知乎", "official": "官方资料", "xiaohongshu": "小红书"}
    for entry in plan.get("source_queries", []):
        if not isinstance(entry, dict):
            continue
        if entry.get("operation") == "read":
            continue
        queries = entry.get("query", [])
        if isinstance(queries, str):
            queries = [queries]
        if isinstance(queries, list):
            source_state = plan.get("source_status", {}).get(entry.get("source"), {})
            attempted = source_state.get("attempted") if isinstance(source_state, dict) else None
            prefix = "实际检索词" if attempted is True else "计划检索词（未执行）" if attempted is False else "检索词"
            terms = "；".join(str(query) for query in queries if isinstance(query, str) and query.strip())
            if terms:
                source_notes.append(f'<li>{_s(source_labels.get(entry.get("source"), entry.get("source", "来源")))}{prefix}：{_s(terms)}</li>')
    if source_notes:
        source_notes.insert(0, '<li>本轮检索词及执行状态：</li>')
    for source, label in source_labels.items():
        source_status = plan.get("source_status", {}).get(source)
        if isinstance(source_status, dict):
            state = {"ready": "已读取", "degraded": "资料有限", "unavailable": "不可用", "not_configured": "未配置", "blocked_by_user": "未启用或需登录", "rate_limited": "暂时限流"}.get(source_status.get("status"), "状态未知")
            source_notes.append(f'<li>{_s(label)}：{_s(state)}；{_s(source_status.get("reason", ""))}</li>')
    source_html = '<ul>' + "".join(source_notes) + '</ul>' if source_notes else '<p class="empty">未提供外部来源状态。</p>'
    coverage = plan.get("research_coverage")
    coverage_html = ""
    if isinstance(coverage, dict):
        label = {"complete": "图文参考覆盖达标", "incomplete": "图文参考未达标 · 暂定研究", "not_required": "本次未启用小红书参考"}.get(coverage.get("status"), "研究覆盖待确认")
        coverage_html = (
            f'<p><strong>{_s(label)}</strong><br>小红书完整图文 {_s(coverage.get("xiaohongshu_image_notes"))} 篇 / '
            f'去重参考 {_s(coverage.get("unique_references"))} 项 · 占比 {_s(coverage.get("xiaohongshu_share_percent"))}%'
            f'<br>{_s(coverage.get("reason", ""))}</p>'
        )
    first_name = plan.get("research_round", {}).get("initial_primary") if isinstance(plan.get("research_round"), dict) else None
    synthesis = decision.get("research_synthesis")
    synthesis_html = (
        f'<p><strong>检索前初稿：</strong>{_s(first_name)}<br><strong>综合检索后：</strong>{_s(synthesis)}</p>'
        if first_name and synthesis else ""
    )
    if synthesis and not first_name:
        synthesis_html = f'<p><strong>研究后的取舍：</strong>{_s(synthesis)}</p>'
    return evidence_html, source_html, coverage_html, synthesis_html


def render_model_plan(plan: dict[str, Any]) -> str:
    request = plan["request"]
    primary = plan["primary"]
    decision = plan["decision"]
    cap = plan.get("budget_cap_yuan")
    spent = primary["total_budget_yuan"]
    budget_pct = min(100, round(spent / cap * 100)) if isinstance(cap, (int, float)) and cap > 0 else 0
    budget_label = f"预算上限 ¥{cap}" if cap is not None else str(request.get("budget_range") or "预算待确认")
    context = [request.get("recipient_relation"), request.get("occasion"), budget_label]
    meta = "".join(f'<span>{_s(value)}</span>' for value in context if value)
    provisional = plan.get("decision_status") == "provisional"
    status = "关键条件待确认 · 暂定方案" if provisional else "方案已就绪 · 可开始准备"
    primary_heading = "核对习惯后再准备" if provisional else "就准备这一套"
    items = "".join(
        '<li class="item">'
        f'<input class="check" type="checkbox" aria-label="已准备 {_s(item["name"])}">'
        f'<div><span class="item-num">0{index} / ITEM</span><span class="item-name">{_s(_item_name(item))}</span><span class="item-role">{_s(item["role"])}</span></div>'
        f'<div class="item-side"><strong>¥{_s(item["budget_yuan"])}</strong><span>{_s(item["quantity"])}</span></div></li>'
        for index, item in enumerate(primary["items"], start=1)
    )
    copy_text = "\n".join(f'{_item_name(item)} · {item["quantity"]}（预算 ¥{item["budget_yuan"]}）' for item in primary["items"])
    if provisional:
        confirmation = next(iter(plan.get("needs_confirmation", [])), "先确认收礼人的实际习惯。")
        copy_text = f"暂定清单；准备前先确认：{confirmation}\n" + copy_text
    copy_text += f'\n计划总额 ¥{spent}'
    copy_label = "复制待核对清单 ↗" if provisional else "复制准备清单 ↗"
    alternatives = "".join(_alt(option, index) for index, option in enumerate(plan["alternatives"], start=1))
    evidence_html, source_html, coverage_html, synthesis_html = research_html(plan)
    confirmations = _bullets(plan.get("needs_confirmation", [])) or '<p>没有额外待确认项。</p>'
    avoid = _bullets(plan.get("avoid", [])) or '<p>没有额外限制。</p>'
    prep = '<ol class="prep-timeline">' + ''.join(f'<li><span>{_s(step)}</span></li>' for step in primary["preparation"]) + '</ol>'
    conditions = _bullets(primary["conditions"])
    risks = _bullets(primary["risks"])
    return "".join([
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta name="theme-color" content="#f4f0e5"><title>礼物手账 · Gift Compass</title><style>', STYLE, '</style></head><body><main class="shell">',
        '<header class="topbar"><div class="brand"><span class="brand-icon" aria-hidden="true">✳</span>GIFT COMPASS <span class="brand-cn">礼物手账</span></div><button id="print-report" class="print-btn js-only" type="button">保存 PDF</button></header>',
        '<section class="hero" aria-labelledby="report-title"><div><span class="eyebrow">', _s(status), '</span><h1 id="report-title">', _s(primary["name"]), '</h1>',
        '<p class="hero-line">', _s(plan["headline"]), '</p><div class="meta">', meta, '</div></div>',
        '<figure class="hero-visual">', ILLUSTRATION, '<figcaption>一点心意，认真准备。<small>装饰插画 · 不代表实际礼物</small></figcaption></figure></section>',
        '<input class="view-radio" type="radio" name="report-view" id="view-plan" checked><input class="view-radio" type="radio" name="report-view" id="view-ready"><input class="view-radio" type="radio" name="report-view" id="view-evidence">',
        '<nav class="view-switcher" aria-label="报告视图"><label for="view-plan">选一份心意</label><label for="view-ready">怎么准备</label><label for="view-evidence">判断依据</label></nav>',
        '<div class="report-panel panel-plan"><section class="decision" aria-label="首选组合"><article class="primary"><div class="primary-head"><div><span class="section-index">01 / 首选组合</span><h2>', _s(primary_heading), '</h2></div><div class="price-big">¥', _s(spent), '<small>计划总额</small></div></div>',
        '<ul class="item-list">', items, '</ul><div class="primary-bottom"><div class="budget-track" role="progressbar" aria-label="预算使用比例" aria-valuenow="', _s(budget_pct), '" aria-valuemin="0" aria-valuemax="100"><b style="width:', _s(budget_pct), '%"></b></div><span class="budget-copy">', _s(budget_label), ' · 已分配 ', _s(budget_pct), '%</span><button class="copy-btn js-only" id="copy-list" type="button" data-list="', _s(copy_text), '">', _s(copy_label), '</button></div></article>',
        '<aside class="decision-note"><div><span class="section-index">为什么是它</span><h3>', _s(primary["why_fit"]), '</h3></div><div><p class="fit">适用前提：', _s(primary["best_for"]), '</p><div class="primary-conditions"><strong>准备前要确认</strong>', conditions, risks, '</div><p class="progress-text" id="progress-text">准备进度 0 / ', _s(len(primary["items"])), '</p><p class="progress-text">勾选只在本次打开时有效。</p></div></aside></section>',
        '<section aria-labelledby="alts-title"><div class="section-title"><div><span class="section-index">02 / 其他表达</span><h2 id="alts-title">如果换一种心意</h2></div><p>三套选一套，按条件切换</p></div><div class="alt-grid">', alternatives, '</div></section></div>',
        '<section class="report-panel panel-ready" aria-labelledby="details-title"><div class="section-title"><div><span class="section-index">03 / 准备安排</span><h2 id="details-title">把心意准备妥当</h2></div><p>清单勾选只在本次打开时有效</p></div><div class="detail-grid"><article class="detail-card"><h3>首选怎么准备</h3>', prep,
        '<h3 style="margin-top:24px">准备前确认</h3>', confirmations,
        '<div class="warning"><strong>注意边界</strong>', conditions, risks, avoid, '</div></article>',
        '<article class="quote-card"><div><span class="section-index">A WORD FOR THEM</span><h3>送出时怎么说</h3><blockquote>“', _s(plan["card_message"]), '”</blockquote></div><small>可以按你平时说话的方式修改。</small></article></div>',
        '</section><section class="report-panel panel-evidence" aria-label="判断依据"><div class="section-title"><div><span class="section-index">04 / 选择与依据</span><h2>为什么选这一份</h2></div></div><article class="source-card">', coverage_html, '<h3>首选与备选的取舍</h3><p>', _s(decision["why_primary"]), '</p>', synthesis_html, '<h3>外部资料怎样影响选择</h3>', evidence_html, '<details><summary>查看检索记录及来源状态</summary>', source_html, '</details><div class="print-only">', source_html, '</div></article></section>',
        '<footer class="footer"><span>GIFT COMPASS · 礼物决策报告</span><span>数量和金额是规划分配，不是实时售价。</span></footer></main><script>', SCRIPT, '</script></body></html>',
    ])
