# 小红书只读服务与故障排查

[安装与启动](../README.md#接入小红书) · [隐私说明](../PRIVACY.md)

以下命令均在仓库根目录执行。

只读 MCP 提供 `search_gift_examples`（候选标题与作者）、`read_gift_example`（所选正文和图片数量）与 `read_gift_images`（分批准备本地图片）。宿主实际看图并记录 `visual_review` 后，才可计入完整图文。候选访问数据仅在同一进程内留存十分钟，不输出访问令牌。旧 `research_gift_examples` 保留兼容。

安装器构建的 `readonly-v6-gift` 仅在本机提供健康检查和需要鉴权的 MCP。上游只注册检查登录、搜索和读取详情三个工具，未注册发布、互动、删除登录信息或其他 REST 接口。每次启动自动生成本地凭证，不需要复制密钥。

## 连接方式

默认地址为 `http://127.0.0.1:18060/mcp`。用 `GIFT_XIAOHONGSHU_MCP_BASE_URL` 同时修改安装器与检索端口。可用 `GIFT_XIAOHONGSHU_MCP_URL` 单独指定已有本机只读检索端点，优先级更高，只允许本机 HTTP 的 `/mcp`。安装器只管理自身启动的服务。外部服务不接收托管凭证，也不受本项目的服务端权限约束，请自行确认它的只读范围。

## 运行目录与缓存

- Gift Compass 的运行目录由 `GIFT_COMPASS_XIAOHONGSHU_MCP_HOME` 指定，默认 `.runtime/xiaohongshu-mcp/`。同账号的 Gift Compass 进程使用同一目录。锁默认最多等 5 秒，可用 `XHS_ACCOUNT_WAIT_SECONDS` 设置 0 到 300 秒。超时返回 `account_busy`，不要并行重试。
- 同机设置了 `XHS_SEARCH_HOME` 或存在 `~/.xiaohongshu-search/state/` 时，默认按同一账号处理，另与该运行目录共用 `state/research.lock` 和 `state/research-pause.json`。不依赖其他项目的源码或服务。用 `GIFT_XHS_ACCOUNT_HOME` 显式指定协调目录，优先级最高。确实分属不同账号时各用独立目录，不能借此绕开暂停。
- **避免同账号多目录撞号**：如果本机同时安装了多个基于 `xiaohongshu-mcp` 的工具，切勿用同一个小红书账号在多个独立运行目录分别扫码登录或并发检索，否则不同浏览器指纹与会话会互相顶号并显著放大风控概率。请错开使用并停止闲置服务，或通过 `GIFT_XIAOHONGSHU_MCP_URL` 指向同一本机只读端点、配合 `GIFT_XHS_ACCOUNT_HOME` 共用串行锁与暂停标记。
- 同词同筛选的候选复用 30 分钟，空结果 2 分钟，已读取的笔记正文 24 小时，图片文件 20 分钟；连续联网搜索默认间隔至少 3 秒、连续详情读取至少 2 秒，缓存命中不等待。`cache_hit` 和 `retrieved_at` 标识历史结果及原时间。有效历史可在暂停期间读取。缺少访问数据会返回 `candidate_expired` 或 `image_context_expired`，不自动补搜或重读正文。缺图时保留已准备的图片，按[图文读取流程](../skills/gift-planning/references/research-round.md)处理。
- 每次调用沿用初始议程的 `agenda_id` 作为 `run_id`。省略时只在当前 MCP 进程内关联同一轮。`calls` 和 `run_calls` 分别统计本次和本轮的登录检查、搜索、正文、取图次数，服务探测另计入 `probes` 与 `run_probes`。这些数字无法反映浏览器内部的全部 HTTP 请求。连续两次普通详情失败或出现 `stop_reason` 时停止本轮，保留已读资料，不自动重试。
## 暂停与恢复

- `python3 tools/xiaohongshu-mcp/setup.py diagnostics` 只读本地暂停记录。`operation` 标明阶段，`signal` 区分页面提示与传输错误。`access_frequency` 表示页面明确提示频繁，`captcha_visible` 表示验证码界面，`device_verification` 表示设备验证，`http_429` 表示 MCP 返回限流。只有 `risk_control` 时无法判定触发原因。`no_pause` 只表示当前检查的目录没有暂停记录。
- 验证、登录失效和限流会停止后续请求。若有 `shared_pause: true`，由本人在发起暂停的工具中处理并复查。由 Gift Compass 发起的暂停，本人处理完后才运行 `python3 tools/xiaohongshu-mcp/setup.py resume-account`。该命令仅在线复查登录态，成功后解除本地暂停及本工具写入的对应共享标记，不执行搜索，也不能证明平台限制已解除。不要删除暂停文件、换端口或切换服务重试。
- 运行时登录文件与历史数据留在 Git 忽略目录，切勿随项目分发。研究层不保存访问令牌、图片地址、原始响应或评论。正文可读不代表公开链接可打开。
