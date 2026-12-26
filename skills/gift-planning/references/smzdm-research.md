# 什么值得买：初稿后的公开文章研究

正常在线规划在初稿之后检索该站。用户要求离线时跳过本流程；与本次需求无关或不可访问时记录检索状态，不编造文章。

1. 优先使用用户给的文章链接。需要发现内容且宿主有网页搜索工具时，用关系、场合、兴趣类别生成最多 2 条查询，例如 `site:post.smzdm.com 朋友 生日 送礼 经验`；不要发送姓名、地址、完整画像或私密预算。
2. 每次最多查看 3 篇公开文章。搜索结果只用于发现链接；必须打开文章并核对正文、发布时间和链接，才可记为 `verified`。无法打开时保留 `search_only`，不用于推荐依据。
3. 只提炼准备方法和风险信号，例如 `包装`、`体验`、`家庭或长辈`。排除商品、品牌、价格、促销和购买渠道；广告、单篇观点与陈旧文章只能作为低置信度线索。
4. 保留规范化的文章链接与少量结构化信号，不归档正文、图片或评论。不批量抓取、绕过风控或调用未授权接口。若站点或工具拒绝访问，停止该来源并继续离线规划。

宿主已核验文章后，把结果作为 `research.json` 中的 `smzdm` 部分；下面只展示该部分字段：

```json
{
  "retrieved_at": "本轮研究的 ISO 8601 时间",
  "source_status": {
    "smzdm": {
      "status": "ready",
      "role": "公开文章中的送礼准备经验",
      "reason": "本轮已核对公开文章详情。"
    }
  },
  "evidence": {
    "smzdm": [
      {
        "source_id": "文章ID",
        "source_type": "community",
        "query": "site:post.smzdm.com 朋友 生日 送礼 经验",
        "content_ref": "https://post.smzdm.com/p/文章ID/",
        "detail_status": "verified",
        "published_at": "文章显示的发布时间",
        "retrieved_at": "本轮核验的 ISO 8601 时间",
        "summary": "公开文章涉及包装准备；仅作经验线索。",
        "signals": ["包装"],
        "evidence_kind": "community_experience",
        "confidence": "low"
      }
    ]
  }
}
```

正常在线主流程按 [research-round.md](research-round.md) 与其他三类网页来源一起记录并导入。旧 `prepare_brief.py --research-plan` 仍供单来源导入，但不能代替完整研究轮次。若没有已核验文章，将 `smzdm` 状态设为 `degraded` 或 `unavailable`，并留空证据。
