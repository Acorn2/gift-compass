#!/usr/bin/env python3
"""Retired deterministic gift generator.

Kept as a clear migration error for callers of the previous script path.
"""

from __future__ import annotations

import sys
from typing import Any


def assemble(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    raise RuntimeError(
        "固定模板推荐已停用。运行 prepare_brief.py，交由 AI 宿主生成 v2 推荐 JSON，再用 plan_gift.py 审计和渲染。"
    )


if __name__ == "__main__":
    print("固定模板推荐已停用；请使用 prepare_brief.py + AI 宿主 + plan_gift.py。", file=sys.stderr)
    raise SystemExit(2)
