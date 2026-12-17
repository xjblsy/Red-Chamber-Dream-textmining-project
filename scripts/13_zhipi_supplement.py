# -*- coding: utf-8 -*-
"""脂批缺口检索与补充层构建（第59、67回）。

背景：主语料为维基文库《脂硯齋重評石頭記》（庚辰/己卯/甲戌合璧），
第59回与第67回没有任何批语。本脚本：

1. 读取《汇评脂批石头记》（国学导航转贴，原出 honglm.net）第59、67回
   页面快照（data/supplement/raw/），抽取批语及其版本标签；
2. 写 data/supplement/comment_supplement.csv（带出处与真伪标注）；
3. 用与主管线相同的别名匹配器提取人物提及，计算若并入主语料会新增
   多少条 (批语, 人物) 关联边，输出 results/supplement_summary.json；
4. 不修改主语料与主结果——补充层只用于敏感性核验与覆盖度说明。

检索结论（2026-12-13）：
- 第59回：庚辰本原无批；汇评系统仅见戚序回前评 1 条 + 总评 1 条，
  均无人物指向。
- 第67回：庚辰本缺此回（现存文字为列藏/戚序等配入）；汇评系统仅见
  靖藏批 4 条。靖藏本真伪在学界有争议（见《红楼梦靖藏本辨伪》），
  因此不并入主语料，仅作补充层并标注 disputed。
"""
import html as html_mod
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, load_characters, build_matcher, match_text,
    read_jsonl, read_csv, write_csv, write_json, log_experiment,
)

SUP = DATA / "supplement"
RAW = SUP / "raw"
BASE_URL = "http://www.guoxue123.cn/xiaosuo/jd/hpzphlm/{:02d}.htm"
SOURCE_NOTE = "汇评脂批石头记（国学导航 guoxue123.cn/xiaosuo/jd/hpzphlm，原出 honglm.net）"
RETRIEVED = "2026-12-13"

CHAPTERS = {59: "ch59_huiping.html", 67: "ch67_huiping.html"}
# 汇评页面为简体，自动匹配用繁体别名表会漏"湘莲/宝卿"；按原文人工复核补入
MANUAL_MENTIONS = {
    "sup-67-001": ["liuxianglian", "yousanjie"],   # "中秋前引即湘莲、三姐"
    "sup-67-002": ["baochai"],                      # "宝卿不以为怪…宝卿心机"
    "sup-67-004": ["xuepan"],                       # "岂是呆兄，也是有情之人"
}
# 标签 → (版本, 位置)；位置为回前/回后/眉批/夹批的近似判定
LABEL_MAP = {
    "戚序": ("戚序", ""),
    "戚序总评": ("戚序", "回后总评"),
    "靖藏": ("靖藏", ""),
    "靖藏眉批": ("靖藏", "眉批"),
}


def fetch_raw(n: int, name: str) -> str:
    """优先用仓库内快照；缺失时才联网抓取（gb18030）。"""
    p = RAW / name
    if not p.exists():
        req = urllib.request.Request(
            BASE_URL.format(n),
            headers={"User-Agent": "HonglouMeng-Research/0.1 (academic corpus; local)"})
        RAW.mkdir(parents=True, exist_ok=True)
        p.write_bytes(urllib.request.urlopen(req, timeout=30).read())
    return p.read_bytes().decode("gb18030", "replace")


def plain_text(page: str) -> str:
    t = re.sub(r"(?is)<(script|style).*?</\1>", "", page)
    t = re.sub(r"<br\s*/?>", "\n", t)
    t = re.sub(r"</p>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    return html_mod.unescape(t)


def extract_comments(text: str, chapter: int):
    out = []
    for m in re.finditer(r"【([^】]{1,400})】", text):
        raw = m.group(1).strip()
        label, _, body = raw.partition("：")
        label = label.replace(" ", "")
        if label not in LABEL_MAP:
            continue
        edition, pos_hint = LABEL_MAP[label]
        before = text[:m.start()]
        first_narr = re.search(r"话说|且说|却说|原来", text)
        if pos_hint:
            position = pos_hint
        elif first_narr and first_narr.start() > m.start():
            position = "回前评"
        else:
            position = "眉批/夹批"
        out.append({
            "chapter": chapter,
            "edition": edition,
            "position": position,
            "text": body.strip(),
            "raw_label": label,
        })
    return out


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    comments = []
    for ch, name in CHAPTERS.items():
        page = fetch_raw(ch, name)
        comments.extend(extract_comments(plain_text(page), ch))

    chars = load_characters()
    matcher = build_matcher(chars)
    wide_chars = load_characters(DATA / "wide" / "characters_wide.csv")
    wide_matcher = build_matcher(wide_chars)
    wide_cid2name = {c["cid"]: c["name_trad"] for c in wide_chars}
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    core_ids, wide_ids = set(cid2name), set(wide_cid2name)
    rows = []
    ch_counter = {}
    for c in comments:
        c = dict(c)
        ch_counter[c["chapter"]] = ch_counter.get(c["chapter"], 0) + 1
        c["supplement_id"] = f"sup-{c['chapter']:02d}-{ch_counter[c['chapter']]:03d}"
        _, agg = match_text(c["text"], matcher, layer="comment")
        _, aggw = match_text(c["text"], wide_matcher, layer="comment")
        manual = set(MANUAL_MENTIONS.get(c["supplement_id"], []))
        if manual:
            # 人工复核只补提及边；计数按 1 计，并在 CSV 中标注
            for cid in manual:
                if cid in core_ids:
                    agg.setdefault(cid, {"count": 1, "forms": {"人工复核"}})
                if cid in wide_ids:
                    aggw.setdefault(cid, {"count": 1, "forms": {"人工复核"}})
        c["mentions"] = sorted(agg)
        c["mentions_wide"] = sorted(aggw)
        c["manual_mentions"] = sorted(manual)
        c["mention_detail"] = {cid: {"count": a["count"], "forms": sorted(a["forms"])}
                               for cid, a in agg.items()}
        rows.append(c)

    # 与主语料对照：主语料 59/67 回批语数为 0，因此补充层新增边 = 提及总数
    units = read_jsonl(DATA / "comment_units.jsonl")
    base_by_ch = {}
    for u in units:
        base_by_ch[u["chapter"]] = base_by_ch.get(u["chapter"], 0) + 1
    delta_edges = []
    for c in rows:
        for cid, a in c["mention_detail"].items():
            delta_edges.append({
                "comment_id": c["supplement_id"],
                "character_id": cid,
                "character": cid2name.get(cid, cid),
                "chapter": c["chapter"],
                "mention_count": a["count"],
                "edition": c["edition"],
            })
    delta_edges_wide = [
        {"comment_id": c["supplement_id"], "character_id": cid,
         "character": wide_cid2name.get(cid, cid), "chapter": c["chapter"],
         "edition": c["edition"]}
        for c in rows for cid in c["mentions_wide"]
    ]

    write_csv(SUP / "comment_supplement.csv", [
        {
            "supplement_id": c["supplement_id"],
            "chapter": c["chapter"],
            "edition": c["edition"],
            "position": c["position"],
            "raw_label": c["raw_label"],
            "text": c["text"],
            "mentions": "|".join(c["mentions"]),
            "mentions_wide": "|".join(c["mentions_wide"]),
            "manual_mentions": "|".join(c["manual_mentions"]),
            "source": SOURCE_NOTE,
            "source_file": CHAPTERS[c["chapter"]],
            "retrieved": RETRIEVED,
            "disputed": "是" if c["edition"] == "靖藏" else "否",
        } for c in rows
    ], ["supplement_id", "chapter", "edition", "position", "raw_label", "text",
        "mentions", "mentions_wide", "manual_mentions", "source", "source_file",
        "retrieved", "disputed"])

    by_ch = {}
    for c in rows:
        by_ch.setdefault(c["chapter"], {"n": 0, "editions": {}})
        by_ch[c["chapter"]]["n"] += 1
        by_ch[c["chapter"]]["editions"][c["edition"]] = \
            by_ch[c["chapter"]]["editions"].get(c["edition"], 0) + 1
    # 占比：以主/宽两条线的 (批语,人物) 关联边总数为分母
    core_base = len(read_csv(DATA / "comment_incidence.csv"))
    wide_base = len(read_csv(DATA / "wide" / "comment_incidence_wide.csv"))
    impact = {
        "core_base_edges": core_base,
        "wide_base_edges": wide_base,
        "core_added": len(delta_edges),
        "wide_added": len(delta_edges_wide),
        "core_added_share": round(len(delta_edges) / max(core_base, 1), 5),
        "wide_added_share": round(len(delta_edges_wide) / max(wide_base, 1), 5),
    }
    summary = {
        "retrieved": RETRIEVED,
        "source": SOURCE_NOTE,
        "base_corpus_chapters_with_comments": len(base_by_ch),
        "base_missing_chapters": [ch for ch in range(1, 81) if ch not in base_by_ch],
        "supplement_comments": len(rows),
        "supplement_by_chapter": by_ch,
        "supplement_mentions": len(delta_edges),
        "supplement_mentions_wide": len(delta_edges_wide),
        "editions": sorted({c["edition"] for c in rows}),
        "disputed_comments": sum(1 for c in rows if c["edition"] == "靖藏"),
        "delta_edges": delta_edges,
        "delta_edges_wide": delta_edges_wide,
        "impact": impact,
        "integration_decision": "不并入主语料：补充批语来自戚序/靖藏，与主语料"
                                "（庚辰/己卯/甲戌）版本口径不同，且靖藏真伪有争议；"
                                "仅作覆盖度说明与敏感性核对。",
    }
    write_json(RESULTS / "supplement_summary.json", summary)

    print(f"补充批语 {len(rows)} 条（59回 {by_ch.get(59, {}).get('n', 0)}，"
          f"67回 {by_ch.get(67, {}).get('n', 0)}），新增提及边 核心30人 {len(delta_edges)} / "
          f"宽口径80人 {len(delta_edges_wide)}")
    for d in delta_edges_wide:
        print("  ", d["character"], d["chapter"], d["edition"])
    log_experiment("13_zhipi_supplement.py", "supplement",
                   {"chapters": sorted(CHAPTERS), "source": "guoxue123"},
                   len(rows), f"补充 {len(rows)} 条批语，{len(delta_edges)} 条提及边")


if __name__ == "__main__":
    main()
