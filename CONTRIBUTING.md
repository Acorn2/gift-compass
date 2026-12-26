# 参与开发

使用 Python 3.10+ 在仓库根目录工作。先阅读 [项目约定](AGENTS.md) 和 [数据流](ARCHITECTURE.md)，从一个可复现的场景开始。规范 Skill 位于 [skills/gift-planning/](skills/gift-planning/)，Claude Code 入口只负责引导加载。

## 修改与验证

- 使用匿名或虚构夹具。新用例应说明输入、预期推荐条件、失败时的行为。涉及检索的测试请使用模拟传输或本机测试服务，无需平台账号。
- 修改页面时，检查桌面端和手机端的推荐、详情、灵感墙、分享卡，并确认离线阅读和打印仍可用。
- 改动 MCP 时保持工具白名单、回环监听、鉴权、遇验证暂停和不自动重试。上游版本、覆盖文件、测试、构建指纹与许可说明应一起复核。

在仓库根目录运行回归测试。

```bash
python3 -m unittest discover -s tests -v
```

首次构建可选 MCP 需要下载依赖。已有完整构建缓存时，可运行以下离线验证。它使用临时目录验证补丁、Go 路由、工具清单和构建产物，不启动服务或登录。

```bash
PYTHONPATH=tools/xiaohongshu-mcp python3 -B - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from setup import DATA_ROOT
import build_runtime

with TemporaryDirectory() as work:
    binary = Path(work) / "gift-mcp"
    build_runtime.build(binary, DATA_ROOT, offline=True)
    assert build_runtime.verified_build(binary)
PY
```

## 提交前

请说明改动目的、测试结果和仍有的限制，检查 `git status --short` 和待提交差异。保留来源与许可说明，确认新增图片和代码可以分发。公开反馈请先阅读[隐私说明](PRIVACY.md)，用模拟输入替换个人信息。

## 发布前

只从经过检查的提交生成源码包，例如 `git archive --format=zip --output=gift-compass.zip HEAD`。不要直接打包工作目录。核对归档内的许可证、第三方声明、插件清单、Skill、测试和示例，确认不含私人报告、设计草稿、运行目录或登录资料。若另行分发二进制文件，请单独核对实际打包的依赖及其许可。

## 更新在线示例

GitHub Pages 使用 GitHub Actions 部署。更新 `main` 上的 [公开示例](examples/girlfriend-birthday/gift-compass.html)、[下载页](.github/pages/download.html) 或 [部署工作流](.github/workflows/pages.yml) 后会自动发布。站点仅包含示例首页、下载页和单文件 ZIP。替换示例前请检查内嵌图片、个人资料和来源链接，切勿直接发布私人报告。

发布后，从 README 打开在线选物册并导出一张分享卡。分别检查 HTML 下载和 ZIP 内的 `gift-compass.html` 与仓库示例内容一致。
