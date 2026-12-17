# -*- coding: utf-8 -*-
"""后四十回独立对照：81–120 回 vs 前八十回。

设计：
- 不把后四十回并入主分析，只做独立层比较。
- 语料为维基文库 120 回汇校本：前八十回庚辰本、后四十回程甲本。
  因此同时抽取“程本 1–80”作版本控制，与现有“庚辰 1–80”对照，
  把“续书差异”与“版本差异”分开。
- 人物表固定为现有 80 人，保证可比；未入表人物只做覆盖率/OOV 提示。
- 事件层（v3.2 统一口径，由 scripts/32_continuation_v32.py 准备）：
  庚辰 1–80 = 主链终审层 events_wide_final.jsonl；
  程本 1–80 = 续书抽取事件套用主链 v3.2 判定（event_id 1:1 对齐）；
  81–120 = 全量 LLM 复核层 events_cont_81_120_v32.jsonl。
  规则层抽取结果（events_120.jsonl）仅保留作复现对照。

输出 data/continuation/ 与 results/continuation/。
"""
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, RANDOM_SEED, read_jsonl, write_jsonl, write_csv, write_json,
    load_characters, build_matcher, match_text,
)
from importlib import import_module  # noqa: E402

wp = import_module("10_wide_pipeline")

CONT = DATA / "continuation"
CRES = RESULTS / "continuation"
for p in (CONT, CRES):
    p.mkdir(parents=True, exist_ok=True)
CHAR_WIDE = DATA / "wide" / "characters_wide.csv"
TYPE_ORDER = ["對話", "衝突", "贈予/傳話", "幫助/合作"]


def ari(a, b):
    n = len(a)
    tab = Counter(zip(a, b))
    sc = sum(v * (v - 1) / 2 for v in tab.values())
    ca, cb = Counter(a), Counter(b)
    sa = sum(v * (v - 1) / 2 for v in ca.values())
    sb = sum(v * (v - 1) / 2 for v in cb.values())
    total = n * (n - 1) / 2
    if total == 0:
        return 1.0
    exp = sa * sb / total
    mx = (sa + sb) / 2
    return float((sc - exp) / (mx - exp)) if mx != exp else 1.0


def nmi(a, b):
    n = len(a)
    ca, cb = Counter(a), Counter(b)
    tab = Counter(zip(a, b))
    ha = -sum(v / n * math.log(v / n) for v in ca.values())
    hb = -sum(v / n * math.log(v / n) for v in cb.values())
    if ha == 0 or hb == 0:
        return 1.0
    mi = sum(v / n * math.log((v / n) / (ca[x] / n * cb[y] / n))
             for (x, y), v in tab.items())
    return float(mi / ((ha + hb) / 2))


def build_units(records, matcher):
    units = []
    for rec in records:
        ch = int(rec["chapter"])
        for pi, para in enumerate(rec["paragraphs"], start=1):
            _, agg = match_text(para, matcher, layer="narrative")
            units.append({
                "unit_id": f"c120-ch{ch:03d}-p{pi:03d}",
                "chapter": ch,
                "para_index": pi,
                "n_chars": len(para),
                "text": para,
                "mentions": sorted(agg),
                "mention_detail": {cid: {"count": a["count"], "forms": a["forms"]}
                                   for cid, a in agg.items()},
            })
    return units


def edge_eligible(e):
    """v3 事件：只保留可进二元图的具体受话/动作对象事件。"""
    if e.get("exclude_from_edges"):
        return False
    if e.get("recipient_kind") not in (None, "hearer", "target"):
        return False
    p = e.get("participants") or []
    return len(p) == 2 and p[0] != p[1]


def edge_events(events, chs):
    return [e for e in events if e["chapter"] in chs and edge_eligible(e)]


def edge_table(events, chs):
    pairs = defaultdict(int)
    typed = defaultdict(int)
    for e in edge_events(events, chs):
        a, b = sorted(e["participants"])
        pairs[(a, b)] += 1
        typed[(a, b, e["event_type"])] += 1
    return pairs, typed


def graph_stats(pairs, nodes, names):
    g = nx.Graph()
    g.add_nodes_from(nodes)
    for (a, b), w in pairs.items():
        g.add_edge(a, b, weight=w)
    deg = {n: sum(d["weight"] for _, _, d in g.edges(n, data=True)) for n in nodes}
    btw = nx.betweenness_centrality(g, weight=None, normalized=True)
    parts = nx.community.louvain_communities(g, weight="weight", seed=RANDOM_SEED)
    lab = {}
    for k, p in enumerate(parts):
        for x in p:
            lab[x] = k
    sizes = sorted([len(p) for p in parts], reverse=True)
    mod = float(nx.community.modularity(g, parts, weight="weight"))
    return {
        "graph": g, "degree": deg, "betweenness": btw,
        "labels": [lab[n] for n in nodes],
        "n_communities": len(parts), "sizes": sizes,
        "modularity": round(mod, 4),
    }


def rank(vals):
    order = sorted(range(len(vals)), key=lambda i: -vals[i])
    out = [0] * len(vals)
    for r, i in enumerate(order, 1):
        out[i] = r
    return out


def compare_block(tag_a, a, tag_b, b, names, nodes):
    # 加权度秩相关（全 80 人）与活跃人物内秩相关
    da, db = a["degree"], b["degree"]
    va = [da[n] for n in nodes]
    vb = [db[n] for n in nodes]
    rho_all = float(spearmanr(va, vb).correlation)
    active = [n for n in nodes if va[nodes.index(n)] > 0 and vb[nodes.index(n)] > 0]
    rho_active = (float(spearmanr([da[n] for n in active],
                                  [db[n] for n in active]).correlation)
                  if len(active) >= 5 else None)
    ra, rb = rank(va), rank(vb)
    top_a = {nodes[i] for i in range(len(nodes)) if ra[i] <= 10}
    top_b = {nodes[i] for i in range(len(nodes)) if rb[i] <= 10}
    # 边层面
    ea, eb = a["pairs"], b["pairs"]
    common = sorted(set(ea) & set(eb))
    rho_edge = (float(spearmanr([ea[k] for k in common],
                                [eb[k] for k in common]).correlation)
                if len(common) >= 5 else None)
    top_ea = {k for k, _ in sorted(ea.items(), key=lambda kv: -kv[1])[:50]}
    top_eb = {k for k, _ in sorted(eb.items(), key=lambda kv: -kv[1])[:50]}
    return {
        "pair": [tag_a, tag_b],
        "n_nodes_active_a": sum(1 for v in va if v > 0),
        "n_nodes_active_b": sum(1 for v in vb if v > 0),
        "n_edges_a": len(ea), "n_edges_b": len(eb),
        "n_common_edges": len(common),
        "spearman_degree_all80": round(rho_all, 4),
        "spearman_degree_active": round(rho_active, 4) if rho_active is not None else None,
        "top10_degree_overlap": len(top_a & top_b),
        "spearman_edge_weight_common": round(rho_edge, 4) if rho_edge is not None else None,
        "top50_edge_overlap": len(top_ea & top_eb),
        "community_ari": round(ari(a["labels"], b["labels"]), 4),
        "community_nmi": round(nmi(a["labels"], b["labels"]), 4),
    }


def main():
    chars = load_characters(CHAR_WIDE)
    matcher = build_matcher(chars)
    nodes = [c["cid"] for c in chars]
    names = {c["cid"]: c["name_trad"] for c in chars}

    records = read_jsonl(CONT / "正文_一百二十回.jsonl")
    print("chapters:", len(records))

    units = build_units(records, matcher)
    write_jsonl(CONT / "text_units_120.jsonl", units)
    events = wp.extract_events(units, matcher)
    write_jsonl(CONT / "events_120.jsonl", events)
    print("units:", len(units), "events:", len(events),
          Counter(e["event_type"] for e in events))

    # 三个范围（v3.2 统一口径：全部为 LLM 复核后的终审层）
    # - 庚辰_1_80：主链 v3.2 终审层（events_wide_final.jsonl，说话人/受话全量复核）；
    # - 程本_1_80：续书抽取事件套用主链 v3.2 判定（32_continuation_v32.py apply，
    #   event_id 1:1 对齐，文本逐字相同）；
    # - 程本_81_120：81–120 全量 LLM 复核层（speaker_v32c）。
    # 规则层原始事件（events 变量 / events_wide_all.jsonl）仅作复现对照，不再进图。
    ranges = {
        "庚辰_1_80": (set(range(1, 81)),
                      read_jsonl(DATA / "wide" / "events_wide_final.jsonl")),
        "程本_1_80": (set(range(1, 81)),
                      read_jsonl(CONT / "events_cont_1_80_v32.jsonl")),
        "程本_81_120": (set(range(81, 121)),
                        read_jsonl(CONT / "events_cont_81_120_v32.jsonl")),
    }
    stats = {}
    for tag, (chs, evs) in ranges.items():
        pairs, typed = edge_table(evs, chs)
        st = graph_stats(pairs, nodes, names)
        st["pairs"] = pairs
        st["typed"] = typed
        st["n_events"] = len(edge_events(evs, chs))
        st["type_mix"] = {t: sum(v for (a, b, tt), v in typed.items() if tt == t)
                          for t in TYPE_ORDER}
        # 每人活跃章与每活跃章强度
        chs_by_char = defaultdict(set)
        for e in edge_events(evs, chs):
            for cid in e["participants"]:
                chs_by_char[cid].add(e["chapter"])
        st["active_chapters"] = {n: len(chs_by_char[n]) for n in nodes}
        st["degree_per_active_chapter"] = {
            n: (st["degree"][n] / len(chs_by_char[n]) if chs_by_char[n] else 0.0)
            for n in nodes}
        # 只保留可序列化字段
        st.pop("graph")
        stats[tag] = st

    # 人物表
    rows = []
    for n in nodes:
        row = {"character_id": n, "character": names[n]}
        for tag in ranges:
            st = stats[tag]
            row[f"{tag}_degree"] = round(st["degree"][n], 2)
            row[f"{tag}_rank"] = rank([st["degree"][x] for x in nodes])[nodes.index(n)]
            row[f"{tag}_active_chapters"] = st["active_chapters"][n]
            row[f"{tag}_degree_per_chapter"] = round(st["degree_per_active_chapter"][n], 3)
            row[f"{tag}_community"] = st["labels"][nodes.index(n)]
        row["rank_change_81_120_vs_1_80"] = (
            row["庚辰_1_80_rank"] - row["程本_81_120_rank"])
        row["rank_change_81_120_vs_程本1_80"] = (
            row["程本_1_80_rank"] - row["程本_81_120_rank"])
        rows.append(row)
    rows.sort(key=lambda r: r["程本_81_120_rank"])
    write_csv(CRES / "character_compare.csv", rows, list(rows[0].keys()))

    # 边表（81–120 与 1–80 程本）
    edge_rows = []
    for tag in ("程本_1_80", "程本_81_120"):
        pairs = stats[tag]["pairs"]
        typed = stats[tag]["typed"]
        for (a, b), w in sorted(pairs.items(), key=lambda kv: -kv[1]):
            edge_rows.append({
                "range": tag, "source": a, "target": b,
                "source_name": names[a], "target_name": names[b],
                "weight": w,
                "dialogue": typed.get((a, b, "對話"), 0),
                "conflict": typed.get((a, b, "衝突"), 0),
                "gift": typed.get((a, b, "贈予/傳話"), 0),
                "help": typed.get((a, b, "幫助/合作"), 0),
            })
    write_csv(CRES / "edges_compare.csv", edge_rows, list(edge_rows[0].keys()))

    # 对照（程本 1–80 与庚辰 1–80 正文逐字相同，保留为管线复现校验）
    comparisons = [
        compare_block("庚辰_1_80", stats["庚辰_1_80"],
                      "程本_1_80", stats["程本_1_80"], names, nodes),
        compare_block("庚辰_1_80", stats["庚辰_1_80"],
                      "程本_81_120", stats["程本_81_120"], names, nodes),
    ]

    # 社群 roster
    community_rosters = {}
    for tag in ranges:
        groups = defaultdict(list)
        for n, lab in zip(nodes, stats[tag]["labels"]):
            groups[lab].append(n)
        community_rosters[tag] = [
            {"size": len(mem), "members": [names[n] for n in mem]}
            for _, mem in sorted(groups.items(), key=lambda kv: -len(kv[1]))
        ]

    # 类型构成
    type_mix = {}
    for tag in ranges:
        total = sum(stats[tag]["type_mix"].values()) or 1
        type_mix[tag] = {t: round(v / total, 4) for t, v in stats[tag]["type_mix"].items()}

    # 分带类型构成（20 回一带，看断层出现在哪一带）——用 v3.2 终审层
    band_events = (read_jsonl(DATA / "wide" / "events_wide_final.jsonl")
                   + read_jsonl(CONT / "events_cont_81_120_v32.jsonl"))
    band_type_mix = {}
    band_defs = [("1-20", 1, 20), ("21-40", 21, 40), ("41-60", 41, 60),
                 ("61-80", 61, 80), ("81-100", 81, 100), ("101-120", 101, 120)]
    for label, lo, hi in band_defs:
        sub = [e for e in band_events if lo <= e["chapter"] <= hi and edge_eligible(e)]
        cnt = Counter(e["event_type"] for e in sub)
        total = len(sub) or 1
        band_type_mix[label] = {
            "n_events": len(sub),
            "per_chapter": round(len(sub) / (hi - lo + 1), 2),
            **{t: round(cnt.get(t, 0) / total, 4) for t in TYPE_ORDER},
        }

    # 人物最后活跃章（退场位置）与首活跃章
    last_active, first_active = {}, {}
    for tag, (chs, evs) in ranges.items():
        by_char = defaultdict(set)
        for e in edge_events(evs, chs):
            for cid in e["participants"]:
                by_char[cid].add(e["chapter"])
        last_active[tag] = {names[n]: (max(by_char[n]) if by_char[n] else None) for n in nodes}
        first_active[tag] = {names[n]: (min(by_char[n]) if by_char[n] else None) for n in nodes}

    # 强边与存续
    def named_edges(st, k=15):
        return [{"pair": [names[a], names[b]], "weight": w}
                for (a, b), w in sorted(st["pairs"].items(), key=lambda kv: -kv[1])[:k]]

    top_edges = {tag: named_edges(stats[tag]) for tag in ranges}
    top_a = {k for k, _ in sorted(stats["庚辰_1_80"]["pairs"].items(), key=lambda kv: -kv[1])[:30]}
    top_b = {k for k, _ in sorted(stats["程本_81_120"]["pairs"].items(), key=lambda kv: -kv[1])[:30]}
    edge_survival = {
        "top30_1_80_present_in_81_120": len(top_a & set(stats["程本_81_120"]["pairs"])),
        "top30_81_120_present_in_1_80": len(top_b & set(stats["庚辰_1_80"]["pairs"])),
        "intersection_top30": len(top_a & top_b),
    }
    # 续书层相对前八十回“强度上升”的边（共同边内按比例）
    pa, pb = stats["庚辰_1_80"]["pairs"], stats["程本_81_120"]["pairs"]
    common_edges = set(pa) & set(pb)
    risers = sorted(common_edges, key=lambda k: -(pb[k] / pa[k]))[:12]
    edge_risers = [{"pair": [names[a], names[b]], "w_1_80": pa[(a, b)],
                    "w_81_120": pb[(a, b)], "ratio_per_chapter": round((pb[(a, b)] / 40) / (pa[(a, b)] / 80), 2)}
                   for (a, b) in risers]

    # OOV 说话人候选（粗筛，只作提示）
    oov = Counter()
    known = set(matcher["alias2cid"])
    pat = re.compile(r"([\u4e00-\u9fff]{2,3})(?:笑道|說道|道：|問道|答道|回道|又道)")
    for rec in records:
        if int(rec["chapter"]) < 81:
            continue
        for para in rec["paragraphs"]:
            for m in pat.finditer(para):
                s = m.group(1)
                if s not in known and not any(a in s for a in known):
                    oov[s] += 1
    oov_top = [{"name": k, "count": v} for k, v in oov.most_common(20)]

    # 覆盖率
    coverage = {}
    for rec in records:
        ch = int(rec["chapter"])
        if ch < 81:
            continue
        n_para = len(rec["paragraphs"])
        hit = 0
        for u in units:
            if u["chapter"] == ch and u["mentions"]:
                hit += 1
        coverage[str(ch)] = round(hit / n_para, 3) if n_para else 0

    summary = {
        "meta": {
            "n_chapters": len(records),
            "n_units": len(units),
            "n_events_rule": len(events),
            "characters": len(chars),
            "edition": "120回汇校本：1–80庚辰本，81–120程甲本",
            "event_layer": "v3.2 统一口径：庚辰1–80 主链终审层 / 程本1–80 复用主链判定 / 81–120 全量 LLM 复核（speaker_v32c）",
            "seed": RANDOM_SEED,
        },
        "ranges": {
            tag: {
                "n_events": stats[tag]["n_events"],
                "n_edges": len(stats[tag]["pairs"]),
                "type_mix": type_mix[tag],
                "n_communities": stats[tag]["n_communities"],
                "sizes": stats[tag]["sizes"],
                "modularity": stats[tag]["modularity"],
                "top_degree": [
                    {"name": names[n], "degree": round(stats[tag]["degree"][n], 1),
                     "active_chapters": stats[tag]["active_chapters"][n],
                     "degree_per_chapter": round(stats[tag]["degree_per_active_chapter"][n], 2)}
                    for n in sorted(nodes, key=lambda x: -stats[tag]["degree"][x])[:12]
                ],
            } for tag in ranges
        },
        "comparisons": comparisons,
        "band_type_mix": band_type_mix,
        "last_active_chapter": last_active,
        "first_active_chapter": first_active,
        "top_edges": top_edges,
        "edge_survival": edge_survival,
        "edge_risers_common": edge_risers,
        "community_rosters": community_rosters,
        "oov_speaker_candidates": oov_top,
        "coverage_81_120": coverage,
    }
    write_json(CRES / "continuation_summary.json", summary)

    print("== comparisons ==")
    for c in comparisons:
        print(c)
    print("== band type mix ==")
    for k, v in band_type_mix.items():
        print(k, v)
    print("== edge survival ==", edge_survival)
    print("== edge risers ==")
    for r in edge_risers[:8]:
        print(r)
    print("== type mix ==")
    print(json.dumps(type_mix, ensure_ascii=False, indent=1))
    print("== communities 81-120 ==")
    for c in community_rosters["程本_81_120"]:
        print(c["size"], " ".join(c["members"]))
    print("== OOV ==")
    print(oov_top[:15])
    print("->", CRES)


if __name__ == "__main__":
    main()
