# 模型决策结果 v2

新关键词计划 version 2 还须遵循[候选绑定及缺口处理](selection.md)。在首选及两件备选的对象中用 candidate_id 指向对应的合格候选。旧数据或没有候选的离线规划可省略。

新主流程先发现与研究，再根据最终 brief 写 `recommendation.json`。旧 v1 研究仍兼容 `draft.json`；无需为新规划先写完整礼单。下例只描述字段，不是任何场景的礼物推荐：

```json
{
  "version": 2,
  "request": {"recipient_relation": "用户请求原文中的关系"},
  "headline": "一句话说清首选组合",
  "decision_status": "ready",
  "primary": {
    "name": "首选名称",
    "items": [
      {"name": "具体礼物类别", "quantity": "明确数量", "role": "送给谁及主礼/配礼", "budget_yuan": 500}
    ],
    "total_budget_yuan": 500,
    "why_fit": "具体说明与用户已知事实和场合的关系",
    "best_for": "这套方案成立时的家庭情况",
    "conditions": ["需要成立的前提，未知时直接写未知"],
    "preparation": ["有日期或顺序的可执行准备步骤"],
    "risks": ["真正影响选择的风险"]
  },
  "alternatives": [
    {"name": "备选一", "items": [], "total_budget_yuan": 0, "why_fit": "", "best_for": "", "conditions": [], "preparation": [], "risks": []},
    {"name": "备选二", "items": [], "total_budget_yuan": 0, "why_fit": "", "best_for": "", "conditions": [], "preparation": [], "risks": []}
  ],
  "decision": {
    "why_primary": "比较首选与两套备选后的真实理由，至少说明一项重要取舍",
    "research_synthesis": "发现了哪些候选、证据怎样影响最终取舍、哪些条件仍未解决",
    "evidence_review": [
      {"ref": "brief.evidence 中的原样 ref", "decision": "used", "basis_excerpt": "笔记正文中10到120字的原样依据", "effect": "它具体改变、支持或排除了什么"}
    ]
  },
  "avoid": ["本次应避开的明确情况"],
  "needs_confirmation": ["仅列真正会改变选择的问题"],
  "card_message": "自然得体的一句话"
}
```

`request` 必须与 brief 中的对象完全一致。每套礼物的 `items` 至少一项；`budget_yuan` 为非负整数，`total_budget_yuan` 必须等于各项相加，且不超过用户明确给出的上限。预算仅为本次规划，不是核验过的售价。

用户明确要求品牌或型号时，先发现方向，再核验相关官方资料。旧版检索前初稿可暂缺品牌字段。最终首选相关主礼条目除 `name` 外还须写 `brand`、`series`、`specification`，并核对官方资料；`quantity` 仍写明确数量，`budget_yuan` 仍是规划额度。官方公开标价只用于检查预算可行性，价格可能变动，不把标价写成保证。品牌不能代替对收礼人习惯的确认，也不能让两套仅更换品牌的方案冒充不同备选。

`decision_status` 为 `ready` 或 `provisional`。第一次正式见面而父母的具体偏好均未知时，必须使用 `provisional`；页面会明确显示暂定状态，不能把条件性方向写成已经证实适合的主礼。

`draft.json` 的 `evidence_review` 为空数组，最终 `recommendation.json` 必须对 brief 的每条已读取正文证据各记录一次。`decision` 为 `used`（改变了候选、组合或风险判断）或 `considered`（已提取并比较具体方向，但最终方案未采用），不得将整条笔记标为拒绝。`basis_excerpt` 必须是来源正文中 10 到 120 字的原样短摘录，供审计和读者对照；`effect` 写清来源如何改变、支持或限制决定，不能只写“超预算”“不适合”。原礼单贵时可保留同类礼物，重新规划较低额度，但规划额度不是已核验售价。没有已读取正文证据时用空数组。不能引用搜索摘要、私有资料或虚构链接；也不能把社区案例说成收礼人的真实习惯。

brief 的 `source_queries` 记录实际检索词；`evidence` 保留标题、来源检索词、与决策相关的正文短段和是否截断。小红书 `reader_link_status=unverified` 只表示 MCP 读到正文，不能在报告中显示成可打开的公开笔记链接。来源正文与 `effect` 对不上时，改写影响描述并标为 `considered`，不要为了让每篇都“有用”而编造支撑关系。最终 `decision.research_synthesis` 要解释公开网页与可用小红书发现的方向、具体取舍和限制；旧 v1 研究另需比较初稿；没有查到内容时说明限制，不能虚构支持。

两套备选必须在主礼类别或表达方式上真实不同。去伴侣父母家正式拜访时，首选应给两位父母分别列出主礼；共享水果、点心、鲜花只作配礼。用户未指定烟酒茶等传统类别时，首选不靠未确认的饮酒、饮茶、吸烟或保健需求成立；用户明确指定时，可列为 `provisional` 的暂定首选，并在 `conditions` 与 `needs_confirmation` 中说明各自习惯及替换条件。`conditions` 让读者知道何时选择；不能用一页条件说明代替可执行组合。

新 v3 研究下，接入的小红书缺少至少10篇完整图文或参考占比不超过60%时，不能声称研究完成。真实故障保留覆盖不足说明并使用 provisional；原文与图中信息的影响在 evidence_review 和 research_synthesis 中具体解释，不能只列标题。推荐结果仍为 version=2，研究版本与结果版本分开。

图像承载主要信息、正文很短的笔记，可在 evidence_review 写 basis_source=image_observation，basis_excerpt 为已记录 visual_review.summary 中10–120字的观察片段。页面标“图中观察（非原文引语）”，不把 AI 的画面观察伪装成作者原话。默认 basis_source=text 仍须匹配保留正文原句。图片必须实际查看并完成阅读记录；不能用该字段跳过看图。
