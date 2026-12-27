# Gift Compass

**一个帮你决定送什么、怎么送的中文 AI Skill。** 告诉它送给谁、什么场合、预算多少，它会查找真实案例和实物资料，做成一本可以离线打开的礼物选物册。首页先给出一个首选，再告诉你什么情况下更适合另外两件。

**[在线体验选物册](https://acorn2.github.io/gift-compass/)** · [下载单文件 HTML](https://acorn2.github.io/gift-compass/download.html) · [快速开始](#快速开始) · [提问示例](#提问示例) · [选物册示例](#选物册示例) · [接入小红书](#接入小红书)

> 女朋友过生日，预算 1500 元。暂时没有其他线索，想送一件实物。

![选物册推荐页，首选积木玫瑰，另外两件是相框音箱和黑天鹅链坠](docs/images/recommendation.jpg)

这次的主意是 **12 枝积木玫瑰，配 12 张约会卡**。第一张写明周六几点、去哪儿，剩下的每月抽一张。拿不准她爱戴哪种首饰，也可以提前为她安排好第一场约会。

## 先体验这本选物册

只用浏览器即可体验，无需 Python、AI 工具或小红书账号。

1. [在线体验选物册](https://acorn2.github.io/gift-compass/)，先看首选和两个备选，看看哪些细节会改变推荐。
2. 点「详情与出处」看花瓶要不要另买，返回推荐页后试试「已有同类，换一个」。想自己挑，进入「灵感墙」浏览 12 件礼物。
3. 点爱心选 1～4 件，打开「分享预览」，改一句祝福，点「保存高清图片」导出 PNG。

**想离线使用？** [下载单文件 HTML](https://acorn2.github.io/gift-compass/download.html)（约 3.8 MB），双击打开即可。如果浏览器限制自动下载，可手动点击「下载 HTML」，或[下载 ZIP 压缩包](https://acorn2.github.io/gift-compass/gift-compass.zip)后解压。已下载仓库的读者可直接打开 `examples/girlfriend-birthday/gift-compass.html`。

图片、样式和交互都在同一个文件里。离线打开时，只有查看外部出处需要联网。关闭 JavaScript 后仍能阅读和打印。

> 示例和截图来自同一次实际研究。[查看当时的输入](examples/girlfriend-birthday/request.json)。当时读取第二篇小红书笔记详情超时，完整图文参考未达标，保留了「暂定方案」标记。示例已去掉原始检索日志，价格为当时记录，部分是历史价格。

## 快速开始

要为自己生成选物册，需要 **Python 3.10+** 和一个能读写项目文件、执行本地命令的 AI 工具。基础脚本使用 Python 标准库，模型由你的 AI 工具提供。第一次使用可以从公开网页开始。

| 我想做什么 | 需要准备什么 | 会得到什么 |
| --- | --- | --- |
| 先用公开网页选礼 | AI 工具能搜索、打开原文和查看图片 | 根据可核实资料生成选物册。跳过仓库内置的小红书服务时会标注图文参考未达标 |
| 加入小红书图文案例 | 在上述基础上[安装并登录只读 MCP](#接入小红书) | 结合网页与笔记正文、图片比较候选。参考不足时会说明缺口 |
| 离线讨论送礼方向 | 在提问中明确要求不联网 | 基于已知信息的建议和准备方案。没有已核验资料时不提供实物图和现价 |

### 1. 获取项目

从 GitHub 的 **Code → Download ZIP** 下载并解压，或在终端执行以下命令。

```bash
git clone https://github.com/Acorn2/gift-compass.git
cd gift-compass
python3 --version
```

### 2. 在 AI 工具中打开项目

- **Codex**　选择 `gift-compass` 文件夹作为工作目录，新建对话，粘贴下一步的提示词。打开的是能看到 `README.md` 和 `skills/` 的那一层。
- **Claude Code**　在仓库根目录运行 `claude`，然后粘贴提示词。[项目入口](.claude/skills/gift-planning/SKILL.md) 指向同一份 Skill。
- **其他 Agent 工具**　让工具读取 [SKILL.md](skills/gift-planning/SKILL.md)。按目录安装时保留整个 [gift-planning 目录](skills/gift-planning/)，包括脚本、参考资料和数据契约。单独复制 Skill 不会安装小红书服务，详见[跨工具使用](docs/portable-tools.md)。

### 3. 把这段话发给 AI

```text
请读取 skills/gift-planning/SKILL.md，用 gift-planning 帮我选礼物。
女朋友过生日，总预算 1500 元，暂时没有其他背景信息。
请实际检索并阅读原文，推荐一件实物和两个备选，告诉我什么时候该改选。
附上实物图、品牌型号、参考价和原始出处。资料不够的地方请标明。
请生成一份 HTML 礼物选物册，完成后告诉我文件保存在哪里。
```

直接换掉收礼人、场合和预算就能用于自己的场景。希望看到品牌、系列或规格时，请像示例一样明确提出。默认侧重礼物方向和准备方式。

### 4. 打开报告

按 AI 返回的路径打开 HTML。默认报告放在 `reports/<task-id>/`，研究资料放在 `.gift-research/<task-id>/`。两个目录均已被 Git 忽略。每次研究的候选可能不同，想看上面的原版结果，可直接[在线体验选物册](https://acorn2.github.io/gift-compass/)。

**发给对方时只分享导出的 PNG。** 完整 HTML 可能包含预算、偏好和研究记录。Gift Compass 不会自动发送、下单或提供店铺和购买链接。详见[隐私说明](PRIVACY.md)。

## 提问示例

**只知道场合和预算**，可以像上面的生日场景一样直接提问。Skill 会从拆开礼物的体验和以后怎么用入手，尽量少猜对方的偏好。

**知道她的日常习惯**，就补充使用场景和已经送过的东西。比如下面这次会从旅行拍摄、记录猫咪等时刻找线索，整批候选都会排除拍立得。

> 用 gift-planning 帮我给女朋友选生日礼物，预算 1500 元。她喜欢拍照、旅游，养了一只猫。以前送过拍立得了，这次别再送同类。想看具体品牌、型号、实物图和有出处的参考价。

<details>
<summary>再看四个场景，选一条复制到对话里</summary>

**第一次见对方父母 · 离线规划**

> 用 gift-planning 帮我准备第一次见对方父母的礼物，预算 1000 元，要坐三小时高铁，不送烟酒。请完全离线规划，给出首选、两个备选和出发前要确认的事。

**结婚三周年**

> 用 gift-planning 帮我准备结婚三周年礼物，预算 1200 元。我们留了很多旅行票根，还有两周时间。想做一件能放在家里、以后还能继续添加回忆的实物。

**朋友乔迁**

> 用 gift-planning 帮我给朋友准备一份乔迁礼物，预算 500 元，周六带过去。我没去过她的新家，请避开需要知道尺寸或装修配色的东西。

**父母生日**

> 用 gift-planning 帮我给父亲选生日礼物，预算 800 元。他每天出门散步，不爱给设备充电。请优先考虑轻便、拿到手就能用的东西。

</details>

## 选物册示例

### 什么时候换成备选

三件礼物各有适合的条件，预算按选其中一件来算。

- **愿意提前拼好、家里有地方摆花**，选乐高 Icons 10328 积木玫瑰。示例按套装 499 元、花瓶预留 120 元、手写卡和丝带预留 30 元计算，共 **649 元**。后续约会的开销另算。
- **她会把合照放在桌上**，改选几光相框音箱。挑一张你们一起笑得很开心的合照，在背面写下当时的那句玩笑。
- **她常戴玫瑰金色细链和小吊坠**，再考虑施华洛世奇黑天鹅小号链坠。如果没见她戴过类似款式，先保留前两个方向。

点击「详情与出处」，可以检查价格依据、准备步骤和容易遗漏的条件。比如这束玫瑰一共 822 片，不含花瓶，打算生日当天直接送花就要留出拼装时间。

<details>
<summary>查看实物详情、预算拆分和原始出处</summary>

![乐高积木玫瑰详情，含历史参考价、准备时间、花瓶和约会卡预算及来源](docs/images/detail.jpg)

</details>

### 还想多看几件

点「已有同类，换一个」可以在本轮候选中换一件。打开「灵感墙」可以按分类筛选、排序，点击实物图查看详情。这次有 12 件候选，实际数量取决于有多少礼物通过了筛选。

![礼物灵感墙，展示本次筛选出的 12 件实物及各自的品牌、型号和参考价](docs/images/gallery.jpg)

### 挑几件发给对方

选中 **1～4 件**，点「分享预览」，编辑称呼、署名和留言，再点「保存高清图片」导出 PNG。对方可以直接回复 A、B 或 C，也可以把选择留给你。

<p align="center">
  <img src="docs/images/mobile.jpg" width="36%" alt="送礼人手机上的推荐页，包含预算、理由和准备建议">
  <img src="docs/images/card.png" width="51%" alt="收礼人看到的 PNG 礼物卡，包含三件礼物和留言，不含预算或研究记录">
</p>

<details>
<summary>查看分享卡编辑界面</summary>

![左侧为礼物卡预览，右侧可以修改称呼、署名、祝福和每件礼物的留言](docs/images/share.jpg)

</details>

[在线体验选物册](https://acorn2.github.io/gift-compass/) · [下载单文件 HTML](https://acorn2.github.io/gift-compass/download.html) · [查看示例输入](examples/girlfriend-birthday/request.json)

## 检索与筛选

1. **先区分两种场景。** 缺少背景时，按场合、拆礼物的体验和日后用途提问。有背景时，把兴趣和习惯拆成具体的使用时刻，记录已送过和明确排除的品类。两种场景首轮都不预设品牌、型号。
2. **从原文找线索。** AI 为网页和小红书提炼同一组关键词，按问题选择什么值得买、知乎、礼物说等来源，再查品牌官网或其他原始资料核实规格与准备条件。搜索摘要、热度、封面不能单独当作推荐依据。
3. **逐件筛选。** 选物册候选需要绑定已读原文、实物图和价格摘录。合并时剔除重复、缺图、缺价和超预算的候选。AI 根据适配程度确定首选和两个备选，写清楚改选条件，脚本检查证据、预算和输出格式。

**如何判断资料够不够？** 已接入且可用的小红书至少要读完 10 篇不同图文笔记的正文和每一张图，并且完整图文占去重后有效参考的比例要**严格超过 60%**。例如 10 篇图文加 6 篇网页占 62.5%，满足数量和比例要求。12 篇图文加 8 篇网页恰好 60%，还要继续查。

仓库自带的 [MCP 配置](.mcp.json) 即使未启动也算已接入。服务未运行、未登录、超时或限流导致资料不足时，会保留失败原因，继续利用可读网页，交付标有「图文参考未达标」的暂定方案。所有原文都打不开时，只给出待核实的建议。

## 接入小红书

仓库内置独立的只读 MCP 工具，无需其他项目。仅做离线规划可以跳过本节。依赖版本和来源见[第三方声明](tools/xiaohongshu-mcp/NOTICE.md)。

安装器支持 **macOS Apple Silicon 和 Linux x86_64**。Windows 与 Intel Mac 暂无内置安装包。需要 Python 3.10+、`curl`、`patch`，登录需要图形桌面。首次安装会联网取得锁定的上游源码、独立 Go 工具链、Go 模块和官方登录程序，在项目运行目录编译。运行时还需要可用的浏览器，首次启动可能下载浏览器。无需全局安装 Go。

```bash
python3 tools/xiaohongshu-mcp/setup.py install
python3 tools/xiaohongshu-mcp/setup.py login
python3 tools/xiaohongshu-mcp/setup.py start
python3 tools/xiaohongshu-mcp/setup.py status
```

已有旧版服务时，先用 `python3 tools/xiaohongshu-mcp/setup.py stop` 停止原服务，再按顺序安装新版并启动。升级保留原登录目录，登录仍有效时跳过 `login`。仅更新源码不会替换正在运行的服务。

运行 `login` 时请本人扫码。若本机同时安装其他基于 `xiaohongshu-mcp` 的工具，请勿用同一小红书账号在多个独立目录分别扫码或并发检索（易互相顶号触发风控），详见 [小红书只读服务与故障排查](docs/xiaohongshu.md)。启动成功后，在 AI 工具中启用或重新加载 [.mcp.json](.mcp.json) 里的 `gift-xiaohongshu`。如果工具需要手动登记 stdio 服务，请将工作目录设为仓库根目录，启动命令填 `python3 ./tools/xiaohongshu-mcp/readonly_server.py`。

- `status` 只检查本机服务。看到 `ready` 表示服务已启动。必要时用 `python3 tools/xiaohongshu-mcp/setup.py check-login` 在线确认登录状态。
- 遇到验证、限流或暂停，先停止请求。用 `python3 tools/xiaohongshu-mcp/setup.py diagnostics` 查看本地记录，不要并发重试。
- 停止服务用 `python3 tools/xiaohongshu-mcp/setup.py stop`。停止服务会清理本次服务凭证，保留登录数据。

[只读权限、端口、历史复用与验证暂停排查](docs/xiaohongshu.md)

## 开发者说明

AI 负责理解输入、检索、看图、比较和撰写推荐。Python 脚本负责整理事实、生成研究议程、合并记录、审计和渲染。下面的命令按阶段展示接口，单独运行脚本无法自动选礼。

<details>
<summary>用匿名样例生成研究议程，了解后续合并和渲染步骤</summary>

在仓库根目录执行。以下示例用[朋友生日输入](tests/fixtures/friend-birthday.json)和配套的[关键词计划](examples/search-keywords-friend-birthday.json)生成 `agenda.json`，不执行搜索。`--offline` 在这里仅表示整理事实时不联网。

```bash
mkdir -p .tmp
demo="$(mktemp -d .tmp/gift-demo.XXXXXX)"
mkdir -p "$demo/assets"
cp examples/search-keywords-friend-birthday.json "$demo"/keyword-plan.json
python3 skills/gift-planning/scripts/prepare_brief.py \
  tests/fixtures/friend-birthday.json --output "$demo"/initial-brief.json --offline
python3 skills/gift-planning/scripts/research_round.py plan \
  "$demo"/initial-brief.json --keyword-plan "$demo"/keyword-plan.json \
  --output "$demo"/agenda.json
```

新规划由 AI 根据用户输入写 `request.json` 和 v2 的 `keyword-plan.json`，其中 `mode` 须与 `initial-brief.strategy.mode` 一致。v3 研究要求提供关键词计划。若使用仓库外的其他小红书 MCP，生成议程时加 `--require-xiaohongshu`。详见[双场景选礼流程](skills/gift-planning/references/selection.md)和[搜索设计](skills/gift-planning/references/search-design.md)。

**以下步骤需要 AI 先完成对应输入。** 按[研究记录契约](skills/gift-planning/references/research-round.md)将实际查询、已读原文、发布者、来源身份、候选和失败状态写入 `$demo/research.json`，再在同一终端合并。

```bash
python3 skills/gift-planning/scripts/research_round.py merge \
  "$demo"/initial-brief.json --agenda "$demo"/agenda.json \
  --research "$demo"/research.json --output "$demo"/brief.json
```

从 `brief.selection.eligible` 选取首选和备选 ID，按[结果契约](skills/gift-planning/references/model-plan-contract.md)写 `$demo/recommendation.json`，将核验过的实物图放入同级 `assets/`，再审计并生成 HTML。

```bash
python3 skills/gift-planning/scripts/plan_gift.py "$demo"/brief.json \
  --recommendation "$demo"/recommendation.json --output "$demo"/report.html
```

旧版 `--draft` 议程、v1 关键词计划和 `--legacy-discovery` 只用于兼容历史数据。仓库保留了[旧版网页研究手账](examples/friend-birthday-researched.html)和[旧版离线手账](examples/friend-birthday-v2.html)，仅供对照旧格式。

</details>

请将个人输入、研究 JSON、报告和登录数据保留在本地，勿随仓库分发。运行回归测试可使用以下命令。

```bash
python3 -m unittest discover -s tests -v
```

测试覆盖关键词追溯、图文门槛、预算、来源绑定、降级与只读边界。推荐是否合适仍需结合真实场景判断，参考[质量评估](docs/quality-benchmark.md)。

插件入口见 [Codex 清单](.codex-plugin/plugin.json)和[项目清单](plugin.json)。产品与数据流见 [MVP.md](MVP.md)、[ARCHITECTURE.md](ARCHITECTURE.md)、[TECH-STACK.md](TECH-STACK.md)。

## 许可与贡献

- Gift Compass 原创代码和文档采用 [MIT 许可证](LICENSE)。小红书上游代码及其修改保留 [Apache-2.0 许可证](tools/xiaohongshu-mcp/LICENSE.upstream)，具体来源和修改范围见[第三方声明](tools/xiaohongshu-mcp/NOTICE.md)。
- 本页截图展示实际生成的选物册。截图与 HTML 示例中的第三方商品图片、商标和品牌标识不包含在项目 MIT 授权中。
- 参与开发请阅读[贡献指南](CONTRIBUTING.md)。反馈问题前请先看[隐私说明](PRIVACY.md)，不要上传登录文件、私人报告或未脱敏的日志。
