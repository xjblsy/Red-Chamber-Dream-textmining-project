# -*- coding: utf-8 -*-
"""受话人版本演进的结构守门对照。

对照对象
--------
基线（全部冻结，只读）分别与当前层（relation_model/，现行层）对照：
1. v2（旧口径）          -> 当前层   results/wide/recipient_v2_v31_compare.json
2. v3.0（规则+生产合并） -> 当前层   results/wide/recipient_v3_v31_compare.json
3. v3.1（全量 LLM 复核） -> 当前层   results/wide/recipient_v31_v32_compare.json
   （仅当 relation_model_v31_frozen/ 存在时生成；当前层为 v3.1 时跳过该行）
当前层标签自动判定：data/wide/annotation/speaker_v32.jsonl 存在时为 v32，
否则为 v31。历史对照结果保留在 recipient_v2_v3_compare*.json 与
recipient_v31_v32_compare_v31ref.json。

指标
----
- 事件数、边对数、共同边、Jaccard
- 共同边上 relation_strength / raw_events / type_weighted 的 Spearman
- Top-K 边重合（relation_strength）、人物度秩相关
- relation_strength 社群划分的 ARI / NMI
- 验收闸门（重标定）：Spearman >= 0.8 且 ARI >= 0.7（对每个基线分别检验）
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import RESULTS, read_csv, write_json  # noqa: E402

BASE_V2 = RESULTS / "wide" / "relation_model_v2_frozen"
BASE_V3 = RESULTS / "wide" / "relation_model_v3_frozen"
BASE_V31 = RESULTS / "wide" / "relation_model_v31_frozen"
CUR = RESULTS / "wide" / "relation_model"
OUT_V2_V31 = RESULTS / "wide" / "recipient_v2_v31_compare.json"
OUT_V3_V31 = RESULTS / "wide" / "recipient_v3_v31_compare.json"
OUT_V31_V32 = RESULTS / "wide" / "recipient_v31_v32_compare.json"

SPEARMAN_GATE = 0.8
ARI_GATE = 0.7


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
    ha = -sum(v / n * np.log(v / n) for v in ca.values())
    hb = -sum(v / n * np.log(v / n) for v in cb.values())
    if ha == 0 or hb == 0:
        return 1.0
    mi = sum(v / n * np.log((v / n) / (ca[x] / n * cb[y] / n))
             for (x, y), v in tab.items())
    return float(mi / ((ha + hb) / 2))


def spearman(x, y):
    """带平均秩的 Spearman（不依赖 scipy）。"""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(x) < 3:
        return None
    rx = _rank(x)
    ry = _rank(y)
    rx = rx - rx.mean()
    ry = ry - ry.mean()
    den = np.sqrt((rx ** 2).sum() * (ry ** 2).sum())
    return float((rx * ry).sum() / den) if den > 0 else None


def _rank(v):
    order = np.argsort(v, kind="mergesort")
    r = np.empty(len(v), dtype=float)
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        r[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return r


def load_edges(d):
    rows = read_csv(d / "edges_relation.csv")
    out = {}
    for r in rows:
        k = tuple(sorted((r["source"], r["target"])))
        out[k] = {
            "raw_events": float(r["raw_events"]),
            "type_weighted": float(r["type_weighted"]),
            "relation_strength": float(r["relation_strength"]),
        }
    return out


def load_communities(d):
    p = d / "communities_relation.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def degree(edges):
    deg = defaultdict(float)
    for (a, b), v in edges.items():
        deg[a] += v["raw_events"]
        deg[b] += v["raw_events"]
    return deg


def compare(base_dir, cur_dir, base_label, cur_label, base_rel, cur_rel):
    base_edges = load_edges(base_dir)
    cur_edges = load_edges(cur_dir)
    base_sum = json.loads((base_dir / "relation_summary.json").read_text(encoding="utf-8"))
    cur_sum = json.loads((cur_dir / "relation_summary.json").read_text(encoding="utf-8"))

    bset, cset = set(base_edges), set(cur_edges)
    common = sorted(bset & cset)
    union = sorted(bset | cset)

    rec = {
        "baseline_dir": base_rel,
        "current_dir": cur_rel,
        "labels": {"baseline": base_label, "current": cur_label},
        "event_count": {
            base_label: base_sum["meta"].get("n_events"),
            cur_label: cur_sum["meta"].get("n_events"),
            "delta": (cur_sum["meta"].get("n_events", 0) - base_sum["meta"].get("n_events", 0))
            if cur_sum["meta"].get("n_events") is not None
            and base_sum["meta"].get("n_events") is not None else None,
        },
        "pair_count": {
            base_label: len(bset), cur_label: len(cset),
            "common": len(common),
            f"only_{base_label}": len(bset - cset), f"only_{cur_label}": len(cset - bset),
            "jaccard": round(len(common) / len(union), 4) if union else None,
        },
    }

    sp = {}
    for f in ("relation_strength", "raw_events", "type_weighted"):
        rho = spearman([base_edges[k][f] for k in common],
                       [cur_edges[k][f] for k in common])
        sp[f] = round(rho, 4) if rho is not None else None
    sp_union = {}
    for f in ("relation_strength", "raw_events", "type_weighted"):
        rho = spearman([base_edges.get(k, {}).get(f, 0.0) for k in union],
                       [cur_edges.get(k, {}).get(f, 0.0) for k in union])
        sp_union[f] = round(rho, 4) if rho is not None else None
    rec["edge_spearman"] = {"common_pairs": sp, "union_zero_filled": sp_union}

    topk = {}
    for K in (20, 50, 100):
        b_top = [tuple(sorted((r["source"], r["target"])))
                 for r in sorted(read_csv(base_dir / "edges_relation.csv"),
                                 key=lambda r: -float(r["relation_strength"]))[:K]]
        c_top = [tuple(sorted((r["source"], r["target"])))
                 for r in sorted(read_csv(cur_dir / "edges_relation.csv"),
                                 key=lambda r: -float(r["relation_strength"]))[:K]]
        topk[f"top{K}_overlap"] = len(set(b_top) & set(c_top))
        topk[f"top{K}_same_set"] = set(b_top) == set(c_top)
    rec["top_k_overlap"] = topk

    bd, cd = degree(base_edges), degree(cur_edges)
    nodes = sorted(set(bd) | set(cd))
    rho_deg = spearman([bd.get(n, 0.0) for n in nodes],
                       [cd.get(n, 0.0) for n in nodes])
    rec["degree_spearman"] = {"n_nodes": len(nodes),
                              "value": round(rho_deg, 4) if rho_deg is not None else None}

    bc, cc = load_communities(base_dir), load_communities(cur_dir)
    comm = {}
    if bc and cc:
        b_ids = [n["id"] for n in bc["nodes"]]
        for key in ("relation_strength", "type_weighted", "baseline"):
            if key in bc and key in cc:
                bl = dict(zip(b_ids, bc[key]))
                cl = {n["id"]: cc[key][i] for i, n in enumerate(cc["nodes"])}
                ids = [i for i in b_ids if i in cl and i in bl]
                a, b = [bl[i] for i in ids], [cl[i] for i in ids]
                comm[key] = {
                    "n_nodes": len(ids),
                    "ari": round(ari(a, b), 4),
                    "nmi": round(nmi(a, b), 4),
                    "sizes_base": sorted(Counter(a).values(), reverse=True),
                    "sizes_cur": sorted(Counter(b).values(), reverse=True),
                }
    rec["communities"] = comm

    rs_rho = rec["edge_spearman"]["common_pairs"].get("relation_strength")
    rs_ari = comm.get("relation_strength", {}).get("ari")
    rec["gate"] = {
        "spearman_relation_strength": rs_rho,
        "ari_relation_strength": rs_ari,
        "thresholds": {"spearman": SPEARMAN_GATE, "ari": ARI_GATE},
        "spearman_pass": (rs_rho is not None and rs_rho >= SPEARMAN_GATE),
        "ari_pass": (rs_ari is not None and rs_ari >= ARI_GATE),
        "pass": bool(rs_rho is not None and rs_rho >= SPEARMAN_GATE
                     and rs_ari is not None and rs_ari >= ARI_GATE),
    }
    return rec


def main():
    data_wide = Path(__file__).resolve().parents[1] / "data" / "wide"
    cur_label = "v32" if (data_wide / "annotation" / "speaker_v32.jsonl").exists() \
        else "v31"
    jobs = [
        (BASE_V2, CUR, "v2", cur_label,
         "results/wide/relation_model_v2_frozen", "results/wide/relation_model",
         OUT_V2_V31),
        (BASE_V3, CUR, "v3", cur_label,
         "results/wide/relation_model_v3_frozen", "results/wide/relation_model",
         OUT_V3_V31),
    ]
    if cur_label == "v32" and BASE_V31.exists():
        jobs.append((BASE_V31, CUR, "v31", "v32",
                     "results/wide/relation_model_v31_frozen",
                     "results/wide/relation_model", OUT_V31_V32))
    for base_dir, cur_dir, bl, cl, brel, crel, out in jobs:
        rec = compare(base_dir, cur_dir, bl, cl, brel, crel)
        write_json(out, rec)
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        print(f"\nwritten -> {out}\n")


if __name__ == "__main__":
    main()
