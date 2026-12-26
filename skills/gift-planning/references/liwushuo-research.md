# 礼物说：公开送礼攻略搜索

正常在线规划在初稿后检索该站公开攻略；用户要求离线时跳过。独立 Python 脚本只生成搜索词并导入宿主核验的研究结果，不直接抓取网站。

1. 用 `research_sources.py` 生成的最多 2 条 `site:m.liwushuo.com/posts` 查询搜索公开攻略。查询只包含关系、场合、目的和已确认的兴趣类别，不发送姓名、地址、完整画像或私密预算。
2. 每次最多打开 3 篇与本轮送礼场景相关的攻略。核对文章详情与规范化链接后才标记 `verified`；只看到搜索摘要时标记 `search_only`，不能用于推荐依据。页面没有显示发布时间就写 `null`，不要猜测。
3. 只提炼通用礼物类型、适合条件和需要避开的限制，例如“喜欢记录共同经历的人可考虑纪念相册；需确认照片使用意愿”。不要把文章中的品牌、商品链接、标价、销量、功效宣传或“闭眼买”等绝对断言带入结果。编辑清单只算低置信度灵感，不能证明收礼人会喜欢。
4. 只保留规范化攻略链接和少量结构化信号，不保存正文、图片或评论。不批量抓取，不绕过登录、验证码或风控；公开页面不可访问时标记来源不可用并继续离线规划。

宿主核验后把本轮状态和证据写入 `research.json` 的 `liwushuo` 部分；下面只展示该部分字段：

```json
{
  "retrieved_at": "2026-09-27T00:00:00+00:00",
  "source_status": {
    "liwushuo": {
      "status": "ready",
      "role": "公开送礼攻略",
      "reason": "本轮已核验公开攻略。"
    }
  },
  "evidence": {
    "liwushuo": [
      {
        "source_id": "ABC123",
        "source_type": "community",
        "query": "site:m.liwushuo.com/posts 朋友 生日 礼物 推荐 清单",
        "content_ref": "https://m.liwushuo.com/posts/ABC123",
        "detail_status": "verified",
        "published_at": null,
        "retrieved_at": "2026-09-27T00:00:00+00:00",
        "summary": "攻略列出适合朋友生日的纪念类礼物；需确认对方愿意使用私人照片。",
        "signals": ["纪念", "仪式感"],
        "evidence_kind": "opinion",
        "confidence": "low"
      }
    ]
  }
}
```

正常在线主流程按 [research-round.md](research-round.md) 与其他三类网页来源一起记录并导入。旧 `prepare_brief.py --research-plan` 仍供单来源导入，但不能代替完整研究轮次。若没有已核验攻略，将状态设为 `degraded` 或 `unavailable`，证据保持空数组。
