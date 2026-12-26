# Gift Compass 项目规则

## 项目定位

`gift-compass` 是一个可移植的 `gift-planning` AI Skill 插件。它帮助用户从关系、场合、目的、预算、时间、偏好和文化限制出发，规划少量有理由、可执行、可比较的礼物方向。

核心边界：只做礼物规划；用户明确要求时可推荐经核对的品牌与具体系列，不做商品采购、店铺推荐、下单付款或社交平台操作。

## 目录职责

- `skills/gift-planning/`：规范 Skill 源文件、参考资料、Schema、上下文准备、确定性审计和 HTML 渲染脚本；礼物选择由 AI 宿主完成。
- `tools/xiaohongshu-mcp/`：小红书 MCP 的固定版本、源码补丁、许可、安装器和项目本地运行时管理。检索共用 `skills/gift-planning/adapters/xhs_core/`，不依赖其他项目目录。
- `.claude/skills/gift-planning/`：Claude Code 的项目级发现入口，规则以 `skills/gift-planning/` 为准。
- `skills/gift-planning/schemas/`：稳定的数据契约。
- `tests/`：脚本和固定场景回归测试。
- `examples/`：不含真实个人数据的使用样例。
- `docs/`：产品设计和背景文档。

## 主流程与展示

- 新规划使用必须有 AI keyword-plan 的 v3 研究：用户输入 → AI 提炼共享关键词 → 公开网页发现与原文阅读 + 可用的小红书候选选择/正文与全部图片读取 → 适配与准备条件补查 → 最终推荐。站点按问题选择，不强制逐站打卡。
- `research_round.py merge` 的 v3 路径只合并已完成研究，不自动按排名追加笔记。旧 v1/v2 仅作历史兼容，不自动视为满足新要求。
- 接入且可用的小红书至少读取10篇不同图文笔记，正文与每张图片均实际看过；小红书占去重后有效参考数严格超过60%。服务正常而不足时继续研究；真实故障留具体失败记录，只交标注未达标的暂定稿。
- 小红书工具沿用初始议程 ID 作为 run_id，详情与读图不得隐式补搜。遇到共享暂停或任务停止信号只复用已取得资料，不换工具、账号目录或任务 ID 重试。
- 项目 .mcp.json 配置的小红书即使未运行也视为已接入，不能因健康探测失败规避覆盖缺口；宿主其他 MCP 用 --require-xiaohongshu 声明。
- 新规划使用关键词计划 v2 按 open / personalized 分流，逐件核验见 `references/selection.md`。维护 `selection.py`、`picks_report.py` 和 `scripts/picks/`。默认单文件选物册展示首选、两个条件式备选、灵感墙和本地卡片导出，离线无脚本可读，打印保留依据。旧研究 v1/v2 仍走原手账。

## 开发约束

- 默认中文输出；代码、Schema 字段和状态值保持英文。
- 先使用用户自述信息；外部来源只能补充案例、观点、趋势或文化事实。
- 外部来源适配器必须只读、可降级，不保存 Cookie、令牌、完整私信或不必要的个人数据。
- 没有实际来源工具或来源状态不可用时，必须明确标注，由 AI 宿主根据用户事实和明确假设完成规划；不能回退到固定礼物模板。
- 不把单个平台热门内容写成普遍礼仪，不用性别作为唯一推荐依据。
- 真实研究存入每轮独立的 `.gift-research/` 子目录，私人交付默认放在 `reports/`。发布只使用已核对的 Git 文件，不分发运行目录、登录数据、真实报告或设计草稿。
- 本地托管的上游服务只注册登录检查、搜索和详情读取，保持回环监听、独立鉴权和只读路由测试。禁止把托管服务的凭证发送到外部配置的端点。
- 默认不输出品牌；用户明确要求时可给品牌、系列和规格，并区分核验过的公开标价与规划预算。不输出商品链接、店铺、库存、价格比较或购买渠道。

## 验证命令

```bash
python3 skills/gift-planning/scripts/preflight.py tests/fixtures/friend-birthday.json
python3 skills/gift-planning/scripts/research_sources.py tests/fixtures/parents-visit.json
python3 skills/gift-planning/scripts/prepare_brief.py tests/fixtures/meet-parents.json --output /tmp/gift-brief.json --offline
python3 skills/gift-planning/scripts/prepare_brief.py tests/fixtures/friend-birthday.json --output /tmp/gift-brief.json --offline
python3 skills/gift-planning/scripts/plan_gift.py /tmp/gift-brief.json --recommendation tests/samples/model-plan-friend-birthday.json --output /tmp/gift-plan.html
python3 -m unittest tests.test_research_round -v
python3 -m unittest discover -s tests -v
```
