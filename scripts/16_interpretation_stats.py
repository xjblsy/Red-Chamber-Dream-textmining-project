#!/usr/bin/env python3
"""
16_interpretation_stats.py — 图谱解读与算法评估的证据汇总

只读 results/wide/mgks_bundle.json、data/wide/events_wide.jsonl、
data/wide/comment_units_wide.jsonl、data/wide/text_units_wide.jsonl，
计算社群结构、跨社群桥、NCAG 端点、方向不对称、批语密度与别名召回缺口，
输出 results/wide/interpretation_evidence.json，供两份报告引用。
"""
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, RANDOM_SEED, read_jsonl, write_json  # noqa: E402

WIDE = DATA / "wide"
WRES = RESULTS / "wide"
N_PERM = 5000


def gini(values):
    v = np.sort(np.asarray(values, dtype=float))
    n = len(v)
    if n == 0 or v.sum() == 0:
        return 0.0
    idx = np.arange(1, n + 1)
    return float((2 * idx - n - 1).dot(v) / (n * v.sum()))


def ari(labels_a, labels_b):
    n = len(labels_a)
    tab = Counter(zip(labels_a, labels_b))
    sum_comb = sum(v * (v - 1) / 2 for v in tab.values())
    a = Counter(labels_a)
    b = Counter(labels_b)
    sa = sum(v * (v - 1) / 2 for v in a.values())
    sb = sum(v * (v - 1) / 2 for v in b.values())
    total = n * (n - 1) / 2
    if total == 0:
        return 1.0
    expected = sa * sb / total
    max_index = (sa + sb) / 2
    if max_index == expected:
        return 1.0
    return float((sum_comb - expected) / (max_index - expected))


def nmi(labels_a, labels_b):
    n = len(labels_a)
    a = Counter(labels_a)
    b = Counter(labels_b)
    tab = Counter(zip(labels_a, labels_b))
    ha = -sum(v / n * math.log(v / n) for v in a.values())
    hb = -sum(v / n * math.log(v / n) for v in b.values())
    if ha == 0 or hb == 0:
        return 1.0
    mi = 0.0
    for (x, y), v in tab.items():
        pxy = v / n
        mi += pxy * math.log(pxy / (a[x] / n * b[y] / n))
    return float(mi / ((ha + hb) / 2))


def main():
    bundle = json.load(open(WRES / "mgks_bundle.json", encoding="utf-8"))
    chars = bundle["characters"]
    n = len(chars)
    names = [c["name"] for c in chars]
    comm = [int(c["community"]) for c in chars]
    cids = [c["id"] for c in chars]
    W = np.zeros((n, n))
    WD = np.zeros((n, n))
    WC = np.zeros((n, n))
    WG = np.zeros((n, n))
    WH = np.zeros((n, n))
    for e in bundle["edges"]:
        i, j = int(e["s"]), int(e["t"])
        W[i, j] = W[j, i] = float(e["w"])
        WD[i, j] = WD[j, i] = float(e.get("wd", 0))
        WC[i, j] = WC[j, i] = float(e.get("wc", 0))
        WG[i, j] = WG[j, i] = float(e.get("wg", 0))
        WH[i, j] = WH[j, i] = float(e.get("wh", 0))

    # ---------------- 社群指标 ----------------
    communities = {}
    for k in sorted(set(comm)):
        mem = [i for i in range(n) if comm[i] == k]
        internal = sum(W[i, j] for i in mem for j in mem if i < j)
        external = sum(W[i, j] for i in mem for j in range(n) if j not in mem)
        typed_in = {
            "對話": sum(WD[i, j] for i in mem for j in mem if i < j),
            "衝突": sum(WC[i, j] for i in mem for j in mem if i < j),
            "贈予/傳話": sum(WG[i, j] for i in mem for j in mem if i < j),
            "幫助/合作": sum(WH[i, j] for i in mem for j in mem if i < j),
        }
        top_edge = None
        for i in mem:
            for j in mem:
                if i < j and W[i, j] > 0:
                    if top_edge is None or W[i, j] > top_edge[2]:
                        top_edge = [names[i], names[j], W[i, j]]
        ncags = [c["ncag"] for c in chars if c["community"] == k and c.get("ncag") is not None]
        communities[str(k)] = {
            "size": len(mem),
            "members": [{"name": names[i], "n": W[i].sum(), "c": chars[i]["c"],
                         "ncag": chars[i].get("ncag")} for i in
                        sorted(mem, key=lambda i: -W[i].sum())],
            "internal_weight": round(float(internal), 1),
            "external_weight": round(float(external), 1),
            "internal_external_ratio": round(float(internal / external), 3) if external else None,
            "type_share_internal": {t: round(float(v / internal), 4) if internal else 0
                                    for t, v in typed_in.items()},
            "top_internal_edge": top_edge,
            "ncag_mean": round(float(np.mean(ncags)), 2) if ncags else None,
        }

    import networkx as nx
    G = nx.Graph()
    G.add_nodes_from(range(n))
    for i in range(n):
        for j in range(i + 1, n):
            if W[i, j] > 0:
                G.add_edge(i, j, weight=float(W[i, j]))
    groups = [set(i for i in range(n) if comm[i] == k) for k in sorted(set(comm))]
    modularity = float(nx.community.modularity(G, groups, weight="weight"))

    # ---------------- 批语层社群与同配 ----------------
    C = np.zeros((n, n))
    cedges_all = []
    cedges_ge2 = []
    for e in bundle["comment_edges"]:
        i, j = int(e["s"]), int(e["t"])
        w = float(e["j"])
        C[i, j] = C[j, i] = w
        cedges_all.append((i, j, w, int(e.get("sh", 0))))
        if int(e.get("sh", 0)) >= 2:
            cedges_ge2.append((i, j, w, int(e.get("sh", 0))))

    def c_louvain(edges):
        g = nx.Graph()
        g.add_nodes_from(range(n))
        for i, j, w, _ in edges:
            g.add_edge(i, j, weight=w)
        parts = nx.community.louvain_communities(g, weight="weight", seed=RANDOM_SEED)
        lab = {}
        for pi, part in enumerate(parts):
            for x in part:
                lab[x] = pi
        return [lab[i] for i in range(n)], len(parts)

    c_all_labels, c_all_k = c_louvain(cedges_all)
    c_ge2_labels, c_ge2_k = c_louvain(cedges_ge2)

    def c_louvain_subset(edges, pool):
        g = nx.Graph()
        g.add_nodes_from(pool)
        for i, j, w, _ in edges:
            if i in pool and j in pool:
                g.add_edge(i, j, weight=w)
        parts = nx.community.louvain_communities(g, weight="weight", seed=RANDOM_SEED)
        lab = {}
        for pi, part in enumerate(parts):
            for x in part:
                lab[x] = pi
        return [lab[i] for i in pool], len(parts)

    core_idx = [i for i, c in enumerate(chars) if c["tier"] == "core"]
    core_comm = [comm[i] for i in core_idx]
    core_all_labels, core_all_k = c_louvain_subset(cedges_all, core_idx)
    core_ge2_labels, core_ge2_k = c_louvain_subset(cedges_ge2, core_idx)

    rng = np.random.default_rng(RANDOM_SEED)
    assort = {}
    for tag, edges in (("all", cedges_all), ("ge2", cedges_ge2)):
        total = sum(w for _, _, w, _ in edges)
        obs = sum(w for i, j, w, _ in edges if comm[i] == comm[j]) / total
        count = 0
        for _ in range(N_PERM):
            perm = rng.permutation(comm)
            if sum(w for i, j, w, _ in edges if perm[i] == perm[j]) / total >= obs - 1e-12:
                count += 1
        assort[tag] = {
            "n_edges": len(edges),
            "within_share": round(float(obs), 4),
            "perm_p": round((1 + count) / (N_PERM + 1), 4),
        }

    # ---------------- 跨社群桥 ----------------
    spanners = []
    for i in range(n):
        internal = sum(W[i, j] for j in range(n) if comm[j] == comm[i])
        external = sum(W[i, j] for j in range(n) if comm[j] != comm[i])
        total = internal + external
        if total >= 20:
            spanners.append({
                "name": names[i], "community": comm[i], "total": round(float(total), 1),
                "external_share": round(float(external / total), 4),
            })
    spanners.sort(key=lambda r: -r["external_share"])

    cross_edges = []
    for i in range(n):
        for j in range(i + 1, n):
            if comm[i] != comm[j] and W[i, j] > 0:
                cross_edges.append({
                    "source": names[i], "target": names[j],
                    "communities": [comm[i], comm[j]],
                    "weight": float(W[i, j]),
                    "wd": float(WD[i, j]), "wc": float(WC[i, j]),
                    "wg": float(WG[i, j]), "wh": float(WH[i, j]),
                })
    cross_edges.sort(key=lambda r: -r["weight"])

    # ---------------- 关键人物伙伴 ----------------
    key_chars = ["賈寶玉", "王熙鳳", "賈母", "林黛玉", "薛寶釵", "賈探春", "李紈", "賈政", "薛蟠"]
    partners = {}
    for nm in key_chars:
        i = names.index(nm)
        rows = []
        for j in range(n):
            if j == i or W[i, j] <= 0:
                continue
            rows.append({
                "name": names[j], "community": comm[j], "w": float(W[i, j]),
                "wd": float(WD[i, j]), "wc": float(WC[i, j]),
                "wg": float(WG[i, j]), "wh": float(WH[i, j]),
            })
        rows.sort(key=lambda r: -r["w"])
        partners[nm] = rows[:8]

    # ---------------- NCAG 端点 ----------------
    ncag_rows = [{"name": c["name"], "n": c["n"], "c": c["c"], "cm": c["cm"],
                  "ncag": c["ncag"], "community": c["community"]}
                 for c in chars if c.get("ncag") is not None]
    ncag_rows.sort(key=lambda r: -r["ncag"])

    # ---------------- 方向不对称 ----------------
    cid2name = {c["id"]: c["name"] for c in chars}
    pair_dir = defaultdict(lambda: [0, 0])
    n_events = 0
    n_undirected = 0
    n_empty_recipient = 0
    for e in read_jsonl(WIDE / "events_wide.jsonl"):
        n_events += 1
        a, b = e.get("actor"), e.get("recipient")
        if not b:
            n_empty_recipient += 1
            continue
        if e.get("direction") != "directed":
            n_undirected += 1
        if a == b:
            continue
        key = tuple(sorted((a, b)))
        pair_dir[key][0 if a == key[0] else 1] += 1
    dir_pairs = {k: v for k, v in pair_dir.items() if sum(v) >= 5}
    one_sided = [v for v in dir_pairs.values() if max(v) / sum(v) >= 0.8]
    one_sided_events = sum(sum(v) for v in one_sided)
    total_pair_events = sum(sum(v) for v in dir_pairs.values())
    examples = []
    for pair in [("baoyu", "daiyu"), ("baoyu", "xiren"), ("xifeng", "pinger"),
                 ("jiamu", "xifeng"), ("baoyu", "jiamu"), ("daiyu", "baoyu")]:
        a, b = pair
        key = tuple(sorted(pair))
        v = pair_dir.get(key)
        if v:
            forward = v[0] if key[0] == a else v[1]
            backward = v[1] if key[0] == a else v[0]
            examples.append({
                "pair": [cid2name.get(a, a), cid2name.get(b, b)],
                "forward": forward, "backward": backward,
            })

    # ---------------- 句级重复（同一段同一对同一类型） ----------------
    groups = Counter()
    for e in read_jsonl(WIDE / "events_wide.jsonl"):
        groups[(e["unit_id"], e["event_type"], e["actor"], e["recipient"])] += 1
    multi = [(k, v) for k, v in groups.items() if v > 1]
    redundancy = {
        "n_events": n_events,
        "n_unit_pair_type_groups": len(groups),
        "n_multi_groups": len(multi),
        "events_in_multi_groups": sum(v for _, v in multi),
        "multi_event_share": round(sum(v for _, v in multi) / n_events, 4),
        "largest_groups": [
            {"unit_id": k[0], "type": k[1],
             "pair": [cid2name.get(k[2], k[2]), cid2name.get(k[3], k[3])], "count": v}
            for k, v in sorted(multi, key=lambda x: -x[1])[:6]
        ],
    }

    # ---------------- 标注样本聚类 ----------------
    annot_path = WIDE / "annotation" / "events_annot_200.json"
    annot = json.load(open(annot_path, encoding="utf-8"))
    annot_units = Counter(item["unit_id"] for item in annot["items"])
    annot_stats = {
        "n_items": len(annot["items"]),
        "n_unique_units": len(annot_units),
        "max_items_per_unit": max(annot_units.values()),
        "units_with_multiple": sum(1 for v in annot_units.values() if v > 1),
    }

    # ---------------- 边集中度与类型 ----------------
    weights = [W[i, j] for i in range(n) for j in range(i + 1, n) if W[i, j] > 0]
    weights_sorted = sorted(weights, reverse=True)
    total_w = sum(weights)
    type_mix = {
        "對話": float(WD.sum() / 2 / total_w),
        "衝突": float(WC.sum() / 2 / total_w),
        "贈予/傳話": float(WG.sum() / 2 / total_w),
        "幫助/合作": float(WH.sum() / 2 / total_w),
    }
    edge_stats = {
        "n_edges": len(weights),
        "total_weight": round(float(total_w), 1),
        "gini": round(gini(weights), 4),
        "top1_share": round(float(weights_sorted[0] / total_w), 4),
        "top10_share": round(float(sum(weights_sorted[:10]) / total_w), 4),
        "top20_share": round(float(sum(weights_sorted[:20]) / total_w), 4),
        "top50_share": round(float(sum(weights_sorted[:50]) / total_w), 4),
        "type_mix": {k: round(v, 4) for k, v in type_mix.items()},
    }

    # ---------------- 场景 ----------------
    scenes = bundle["scenes"]
    sizes = [len(s["members"]) for s in scenes]
    scene_stats = {
        "n": len(scenes),
        "chapters_covered": len(set(s["chapter"] for s in scenes)),
        "size_mean": round(float(np.mean(sizes)), 2),
        "size_median": float(np.median(sizes)),
        "size_min": int(min(sizes)), "size_max": int(max(sizes)),
        "size_dist": {str(k): v for k, v in sorted(Counter(sizes).items())},
        "type_counts": dict(Counter(s["type"] for s in scenes).most_common()),
        "type_share_top": round(Counter(s["type"] for s in scenes).most_common(1)[0][1] / len(scenes), 4),
    }

    # ---------------- 批语密度与版本 ----------------
    units = read_jsonl(WIDE / "text_units_wide.jsonl")
    comments = read_jsonl(WIDE / "comment_units_wide.jsonl")
    band_def = [("1-20", 1, 20), ("21-40", 21, 40), ("41-60", 41, 60), ("61-80", 61, 80)]
    density = {}
    version_band = {}
    for label, lo, hi in band_def:
        u = sum(1 for x in units if lo <= int(x["chapter"]) <= hi)
        c = [x for x in comments if lo <= int(x["chapter"]) <= hi]
        density[label] = {
            "units": u, "comments": len(c),
            "per_unit": round(len(c) / u, 2) if u else 0,
        }
        version_band[label] = dict(Counter(x["version"] for x in c).most_common(5))
    zero_chapters = sorted(set(range(1, 81)) - set(int(x["chapter"]) for x in comments))
    low_chapters = sorted(
        ch for ch in range(1, 81)
        if 0 < sum(1 for x in comments if int(x["chapter"]) == ch) <= 5
    )

    # ---------------- 别名短形召回缺口 ----------------
    texts = [x["comment"] for x in comments]
    alias_probe = {}
    for full, short in [("薛姨媽", "姨媽"), ("趙姨娘", "姨娘"), ("鶯兒", "鶯"),
                        ("紫鵑", "鵑"), ("李紈", "紈"), ("寶釵", "釵"), ("黛玉", "黛")]:
        any_full = sum(1 for t in texts if full in t)
        short_any = sum(1 for t in texts if short in t)
        short_only = sum(1 for t in texts if short in t and full not in t)
        alias_probe[f"{full}/{short}"] = {
            "units_full": any_full, "units_short_any": short_any,
            "units_short_only": short_only,
        }

    # ---------------- 汇总 ----------------
    out = {
        "community_modularity": round(modularity, 4),
        "communities": communities,
        "comment_community_agreement": {
            "all80": {
                "all_edges": {"n_communities": c_all_k,
                              "ari": round(ari(comm, c_all_labels), 4),
                              "nmi": round(nmi(comm, c_all_labels), 4)},
                "ge2_edges": {"n_communities": c_ge2_k,
                              "ari": round(ari(comm, c_ge2_labels), 4),
                              "nmi": round(nmi(comm, c_ge2_labels), 4)},
            },
            "core30": {
                "all_edges": {"n_communities": core_all_k,
                              "ari": round(ari(core_comm, core_all_labels), 4),
                              "nmi": round(nmi(core_comm, core_all_labels), 4)},
                "ge2_edges": {"n_communities": core_ge2_k,
                              "ari": round(ari(core_comm, core_ge2_labels), 4),
                              "nmi": round(nmi(core_comm, core_ge2_labels), 4)},
            },
        },
        "comment_assortativity": assort,
        "spanners_top12": spanners[:12],
        "cross_community_edges_top15": cross_edges[:15],
        "key_partners": partners,
        "ncag_top10": ncag_rows[:10],
        "ncag_bottom10": ncag_rows[-10:][::-1],
        "directionality": {
            "n_events": n_events,
            "n_empty_recipient": n_empty_recipient,
            "n_undirected": n_undirected,
            "n_pairs_ge5": len(dir_pairs),
            "one_sided_pairs_ge80": len(one_sided),
            "one_sided_event_share": round(one_sided_events / total_pair_events, 4),
            "examples": examples,
        },
        "edges": edge_stats,
        "redundancy": redundancy,
        "annotation_sampling": annot_stats,
        "scenes": scene_stats,
        "comments": {
            "density_by_band": density,
            "version_by_band": version_band,
            "zero_chapters": zero_chapters,
            "low_chapters_le5": low_chapters,
        },
        "alias_probe": alias_probe,
    }
    write_json(WRES / "interpretation_evidence.json", out)

    print("== communities ==")
    for k, v in communities.items():
        print(f"C{k} n={v['size']:2d} internal={v['internal_weight']:7.0f} "
              f"external={v['external_weight']:7.0f} ratio={v['internal_external_ratio']} "
              f"ncag_mean={v['ncag_mean']} top={v['top_internal_edge']}")
    print("modularity", round(modularity, 4))
    print("comment agreement", out["comment_community_agreement"])
    print("comment assortativity", assort)
    print("spanners", [(s["name"], s["external_share"]) for s in spanners[:10]])
    print("cross top5", [(e["source"], e["target"], e["weight"]) for e in cross_edges[:5]])
    print("ncag top5", [(r["name"], r["ncag"]) for r in ncag_rows[:5]])
    print("ncag bottom5", [(r["name"], r["ncag"]) for r in ncag_rows[-5:][::-1]])
    print("directionality", {k: v for k, v in out["directionality"].items() if k != "examples"})
    print("direction examples", examples)
    print("edges", edge_stats)
    print("redundancy", redundancy)
    print("annotation", annot_stats)
    print("scenes", scene_stats)
    print("density", density)
    print("versions", version_band)
    print("alias", alias_probe)
    print("->", WRES / "interpretation_evidence.json")


if __name__ == "__main__":
    main()
