# -*- coding: utf-8 -*-
"""37_deploy_pages.py
把 figures/ 下的交付 HTML 部署为仓库根目录的 GitHub Pages 页面：

- figures/site.html      -> index.html（指向仓库文件的 '../' 链接重写为 GitHub blob URL）
- figures/analysis_v2.html -> analysis_v2.html（同上）
- 其余交付页原样复制（mgks_explorer / signed_network / annotation_events / recipient_review / presentation）
- 生成 .nojekyll，禁用 Jekyll 构建（所有文件按静态内容原样提供）

用法：在 22_build_site.py 之后运行 `python scripts/37_deploy_pages.py`；
启用 Pages：仓库 Settings → Pages → Source: Deploy from a branch → main / (root)，
站点地址 https://xjblsy.github.io/Red-Chamber-Dream-textmining-project/
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIGURES = ROOT / "figures"
REPO_BLOB = "https://github.com/xjblsy/Red-Chamber-Dream-textmining-project/blob/main/"

REWRITE = {"site.html": "index.html", "analysis_v2.html": "analysis_v2.html"}
COPY_AS_IS = ["mgks_explorer.html", "signed_network.html",
              "annotation_events.html", "recipient_review.html"]


def rewrite_links(text: str) -> str:
    """把指向仓库文件的 '../xxx' 相对链接重写为 GitHub blob URL（仅部署副本）。"""
    for attr in ("href", "src"):
        text = text.replace(f'{attr}="../', f'{attr}="{REPO_BLOB}')
    return text


def main():
    for src_name, dst_name in REWRITE.items():
        src = FIGURES / src_name
        dst = ROOT / dst_name
        text = src.read_text(encoding="utf-8")
        n = text.count('="../')
        text = rewrite_links(text)
        dst.write_text(text, encoding="utf-8")
        print(f"{src_name} -> {dst_name}（重写 {n} 处仓库链接）")
    for name in COPY_AS_IS:
        src = FIGURES / name
        (ROOT / name).write_bytes(src.read_bytes())
        print(f"{name} 原样复制")
    # presentation.html：站内链接指向 site.html，部署副本改指 index.html（本地副本仍用 site.html）
    src = FIGURES / "presentation.html"
    text = src.read_text(encoding="utf-8")
    n = text.count('href="site.html')
    text = text.replace('href="site.html', 'href="index.html')
    (ROOT / "presentation.html").write_text(text, encoding="utf-8")
    print(f"presentation.html 复制（重写 {n} 处站内链接为 index.html）")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    print("已写入 .nojekyll（禁用 Jekyll，静态文件原样提供）")


if __name__ == "__main__":
    main()
