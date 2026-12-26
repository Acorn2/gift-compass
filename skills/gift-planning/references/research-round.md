# 关键词与图文研究 v3

新规划：用户事实 → AI 关键词计划 → 共享关键词议程 → 公开网页与小红书搜索 → 选择并读取原文与图片 → 候选补查 → 合并与最终审计。无完整检索前礼单。v1/v2 只兼容历史数据，旧示例不自动满足 v3 门槛。

## 小红书图文读取

以下所有工具都传入相同的 `run_id`，取本轮初始 `agenda_id`（64 位小写十六进制）。沿用同一进程，逐篇完成正文和图片，避免积压候选。暂停或 `stop_reason` 非空时仅复用已有资料，停止新增请求，不换工具或任务编号重试。真实故障按下方规则记录，保留全部图片的审阅要求。

1. 用 `search_gift_examples(query, limit)` 发现候选。多条 AI 关键词分别搜，结合标题与作者选择相关图文；一次候选数不是完成参考数。
2. 用 `read_gift_example(candidate_id)` 取得正文、image_count 和 media_type。visual_review 初始为 pending，不能算已经看图。
3. 用 `read_gift_images(content_ref, indices)` 分批准备图片，每次1–3张。例如有5张图，取[1,2,3]和[4,5]。临时访问数据只在同一进程内十分钟有效，过期后仍可复用有效的本地图片。
4. 用宿主实际看图能力查看每个 local_path，提取图中文字、礼物类别、搭配/包装、条件与风险。没有信息的装饰图也实际查看后说明；不要把图中的价格当成当前售价或把广告当亲历。
5. 全部图片查看后写 visual_review 的 reviewed_indices、summary、tool 与 checked_at。记录可追溯短摘要，不能只写“图片已看”。本地文件准备成功不是 OCR、不是视觉提取完成。

遇到 `candidate_expired` 或 `image_context_expired` 时，保留已读内容与 `missing_indices` 所示的缺口。没有暂停或本轮停止信号，且用户明确同意续取时，才可对原查询显式设置 `refresh=true` 恢复候选访问能力，或对原候选显式设置 `refresh_images=true` 重读一次正文以恢复图片访问。核对 `content_ref`，原帖消失就跳过，图片内容或顺序改变时重新核对每张图。不要循环刷新，不能将访问数据过期当作平台故障。

只保留必要的文字摘要、原帖引用与图片序号；不把 CDN 链接、访问令牌或临时图片路径写入研究和报告。不发布、评论、点赞或读取评论。图片在项目忽略的 `.runtime/xiaohongshu-mcp/state/images/` 下供本轮看图，不作为报告素材复用或随插件分发。

宿主有同等只读小红书与看图能力时可使用，记录真实工具名与实际调用。不同工具读同一原帖仍算同一篇参考。原帖如果只有一张标题封面，也实际查看并明确它没有新增具体信息；只看标题/封面而未读正文不算完整图文。工具故障留下的已读正文可以保留作部分参考，但 pending/unavailable 图片不能计入完整图文数。

## 研究记录

新关键词计划 version 2 使用 [候选契约](selection.md)，下例仅展示来源字段。合并前同时提交 candidates、需要时提交 selection_gap，记录至少两条互补发现查询。

同一检索词按空白、全半角和大小写去重。按实际调用分别记录检索与阅读。`attempted` 记录是否实际调用工具取得结果或发起搜索，`network_called` 记录是否访问上游。历史命中的查询行保留 `cache_hit: true`、`network_called: false` 和原 `retrieved_at`，`checked_at` 记录本轮查看时间。不得用旧报告替代本轮工具调用或看图。预先暂停且没有可用结果时记录 `attempted: false`、`unavailable` 和真实的暂停检查信息。遇到验证或限流后停止新请求，不补跑剩余词。

下面是结构示意，不是实际完成的研究；只有一篇笔记，不能满足最低10篇门槛。真实调用时间逐项记录，不能用统一归档时间替代。

```json
{
  "agenda_id": "复制本轮议程ID",
  "retrieved_at": "2026-10-13T10:05:00+08:00",
  "source_status": {
    "web": {"status": "degraded", "attempted": true, "reason": "已搜索，尚未取得相关已读原文"},
    "xiaohongshu": {"status": "ready", "attempted": true, "reason": "实际完成搜索、正文与图片读取"}
  },
  "queries": [
    {"id": "web-search-1", "source": "web", "keyword_id": "interest-discovery", "operation": "search", "question_id": "discover", "stage": "discovery", "query": "摄影爱好者生日礼物", "tool": "实际搜索工具", "checked_at": "2026-10-13T10:00:00+08:00", "status": "success", "outcome": "取得候选，继续阅读原页面"},
    {"id": "xhs-search-1", "source": "xiaohongshu", "keyword_id": "interest-discovery", "operation": "search", "question_id": "discover", "stage": "discovery", "query": "摄影爱好者生日礼物", "tool": "search_gift_examples", "checked_at": "2026-10-13T10:01:00+08:00", "status": "success", "outcome": "选择正文相关且作者不同的图文笔记"},
    {"id": "xhs-read-1", "source": "xiaohongshu", "keyword_id": "interest-discovery", "operation": "read", "question_id": "fit", "stage": "detail", "query": "https://www.xiaohongshu.com/explore/ExampleNote01", "tool": "read_gift_example", "checked_at": "2026-10-13T10:02:00+08:00", "status": "success", "outcome": "取得正文和两张图片，逐张查看图中信息"}
  ],
  "evidence": {
    "web": [],
    "xiaohongshu": [{
      "query_id": "xhs-search-1", "detail_query_id": "xhs-read-1", "query": "摄影爱好者生日礼物",
      "content_ref": "https://www.xiaohongshu.com/explore/ExampleNote01", "origin_url": "https://www.xiaohongshu.com/explore/ExampleNote01",
      "detail_status": "verified", "kind": "community", "publisher": "原始作者", "independence_key": "原始作者身份",
      "title": "已读笔记标题", "summary": "与这次礼物选择相关的真实正文短段",
      "relevance": "具体解释这篇正文及图中搭配如何影响本次候选或准备条件",
      "media_type": "image", "image_count": 2,
      "visual_review": {"status": "reviewed", "reviewed_indices": [1, 2], "summary": "图一的实际搭配信息、图二的实际准备条件；不是模板评价", "tool": "实际看图工具", "checked_at": "2026-10-13T10:04:00+08:00"},
      "published_at": null
    }]
  }
}
```

搜索和读取分别记录：operation=search 引用 AI keyword_id 并使用原词；operation=read 的 query 写公开引用、stage=detail，并沿用发现它的 keyword_id。证据绑定同渠道的成功搜索与成功原文读取，不能借其他工具的证据凑记录。失败/no_results 必须写 reason；未执行不补造查询。

source 是获取渠道 web/xiaohongshu，kind 是原始内容 official/editorial/community/product。product 只用于用户要求的官方产品核验，报告不输出商品链接。publisher/origin_url/independence_key 保留发布者、原文与作者身份，不把转载或多个获取工具算成独立共识。发布时间未知留空。

## 合并与门槛

```bash
python3 skills/gift-planning/scripts/research_round.py merge <initial-brief.json> \
  --agenda <agenda.json> --research <research.json> --output <brief.json>
```

合并不联网。脚本检查本轮关键词与请求绑定、发现先于详情、实际查询追溯、分别读取原文、证据相关性声明、全部图片的阅读记录。

小红书有有效搜索时，即使初始探测误判不可用，也启用门槛：至少10篇去重的完整图文，小红书原帖数 / 全部去重参考数 >60%。相同原帖多次读取不加计数，正文而无图片、只看封面、仅下载或视频都不算合格图文。参考均应参与候选取舍，不能夹入无关笔记。

服务正常而不足时拒绝合并，继续研究；真正不可用、未登录或限流时保留已有资料、生成 research_coverage.status=incomplete，必须同时有 source_status.xiaohongshu.failure={tool,operation,checked_at,reason} 的实际故障记录，最终只能输出 provisional。不能只将状态改为 unavailable 来绕过数量要求。报告展示完整图文数、全部参考数、占比与未达标原因，不能把故障降级写成完整研究。未接入且未执行小红书时标 not_required，继续网页规划并如实说明来源边界。

图像承载主要信息时，evidence_review 可用 basis_source=image_observation，依据须是已记录视觉观察中的片段，页面明确不是原文引语；正文依据默认用 text，并原样引用正文。

最终 evidence_review 逐条解释正文及图中信息的影响，research_synthesis 说明跨来源取舍与缺口。审计再次计算覆盖率并检查合并后改写。字段校验和阅读声明无法自动证明 AI 真正看过每张图或判断正确，仍须语义审阅。

旧 --draft 的 v1 及 --legacy-discovery 的 v2 保留历史规则，不用于新规划。
