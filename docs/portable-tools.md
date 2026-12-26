# 跨工具使用

本项目把 `skills/gift-planning/` 设计成宿主无关的 Skill 包：核心入口是带 YAML frontmatter 的 `SKILL.md`，参考文件和脚本都使用相对路径。

## Codex

Codex 插件使用根目录 `plugin.json` 声明 `skills/` 和 `.mcp.json`。`.codex-plugin/plugin.json` 是兼容回退文件，方便本地 Codex 插件工具识别。只复制 `skills/gift-planning/` 到其他宿主时，MCP 注册不会随 Skill 文件自动安装；可继续使用项目的只读 Python 适配器。

## Claude Code

Claude Code 项目 Skill 的目录是 `.claude/skills/<skill-name>/SKILL.md`。仓库中的入口文件会将 Claude 引导到规范文件：

```text
.claude/skills/gift-planning/SKILL.md
skills/gift-planning/SKILL.md
```

如果宿主不会沿入口读取仓库相对路径，可以将整个 `skills/gift-planning/` 目录复制到 `.claude/skills/gift-planning/`；复制后仍只有一份需要人工维护的规范内容，发布脚本或同步工具可以在打包时完成复制。

## 其他 Agent 工具

只要工具支持 Agent Skills / `SKILL.md` 开放结构，就可以直接使用 `skills/gift-planning/`。如果工具只支持单文件指令，使用 `SKILL.md` 的正文，并把 `references/` 中需要的文件一并放在相邻目录。

不要把 Codex 专用插件清单、Claude 专用触发语法或具体 MCP 工具名写进核心决策规则。宿主差异放在安装入口和适配器说明中。

当前小红书只读入口提供 `search_gift_examples` / `read_gift_example` / `read_gift_images`，候选只在同一 MCP 进程内保留十分钟。宿主没有该注册入口时，可用自身已配置的同等只读工具并记录真实工具名；只复制 Skill 不会自动安装 MCP。网页研究始终依赖宿主实际提供的搜索与原页面读取能力。

新规划的关键词由宿主 AI 提炼，两个搜索渠道共享，Python 不需要配置模型 API。至少10篇小红书完整图文与>60%的参考覆盖由标准库审计；看图依赖宿主真实的视觉能力，不能以图片下载成功替代。
