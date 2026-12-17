# -*- coding: utf-8 -*-
"""构建 MGKS 交互式浏览器（单文件 HTML）。

读取 figures/mgks_explorer.template.html，把 results/wide/mgks_bundle.json
注入占位符 __MGKS_BUNDLE_JSON__，输出 figures/mgks_explorer.html。

模板为纯原生 JS/SVG，无外部依赖；数据以 <script type="application/json">
形式内嵌，file:// 直接打开即可使用。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import FIGURES, RESULTS, log_experiment  # noqa: E402

TEMPLATE = FIGURES / "mgks_explorer.template.html"
BUNDLE = RESULTS / "wide" / "mgks_bundle.json"
OUT = FIGURES / "mgks_explorer.html"
PLACEHOLDER = "__MGKS_BUNDLE_JSON__"


def main():
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise ValueError(f"占位符出现 {template.count(PLACEHOLDER)} 次，应为 1")

    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    # 防止 JSON 文本里出现 </script 提前闭合；\\/ 是合法 JSON 转义
    payload = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")

    html = template.replace(PLACEHOLDER, payload)
    OUT.write_text(html, encoding="utf-8")

    kb = OUT.stat().st_size / 1024
    print(f"wrote {OUT} ({kb:.0f} KB)")
    log_experiment(
        "12_build_explorer.py", "figures",
        {"template": TEMPLATE.name, "bundle": BUNDLE.name},
        1, f"单文件 HTML 浏览器，{kb:.0f} KB，含 80 人 / 124 场景 / 16 窗口",
    )


if __name__ == "__main__":
    main()
