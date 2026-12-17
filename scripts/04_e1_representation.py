# -*- coding: utf-8 -*-
"""E1：网络表示对照实验

比较同一 30 人集合上：
  N1 段落共现基线、N2 事件网络、C0 人物—批语二部参与度、
  C1 直接投影、C2 Jaccard 投影、C3 余弦投影
输出：results/e1/ 下排名、Spearman、边变化与摘要
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, load_characters, read_csv, read_jsonl, write_csv, write_json,
    log_experiment, RANDOM_SEED,
)

E1 = RESULTS / "e1"


def main():
    chars = load_characters()
    cids = [c["cid"] for c in chars]
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    summary_rows = read_csv(RESULTS / "character_summary.csv")
    S = {r["character_id"]: r for r in summary_rows}

    reps = {
        "N1_段落共现": "cooc_wdegree",
        "N2_事件网络": "event_wdegree",
        "C0_二部参与": "comment_units",
        "C1_直接投影": "proj_direct_wdegree",
        "C2_Jaccard投影": "proj_jaccard_wdegree",
        "C3_余弦投影": "proj_cosine_wdegree",
    }

    # ---------------- 排名表 ----------------
    rank_rows = []
    for cid in cids:
        row = {"character_id": cid, "character": cid2name[cid]}
        for rep, col in reps.items():
            row[rep] = float(S[cid][col])
        rank_rows.append(row)
    write_csv(E1 / "e1_metric_values.csv", rank_rows,
              ["character_id", "character"] + list(reps))

    top10 = {}
    for rep in reps:
        ordered = sorted(cids, key=lambda c: float(S[c][reps[rep]]), reverse=True)[:10]
        top10[rep] = [cid2name[c] for c in ordered]
    write_json(E1 / "e1_top10.json", top10)

    # ---------------- Spearman 相关 ----------------
    rep_names = list(reps)
    spear = []
    for i, a in enumerate(rep_names):
        for b in rep_names[i + 1:]:
            va = [float(S[c][reps[a]]) for c in cids]
            vb = [float(S[c][reps[b]]) for c in cids]
            rho, p = spearmanr(va, vb)
            spear.append({"rep_a": a, "rep_b": b, "spearman": round(float(rho), 4),
                          "p": round(float(p), 6)})
    write_csv(E1 / "e1_rank_spearman.csv", spear, ["rep_a", "rep_b", "spearman", "p"])
    spear_map = {(r["rep_a"], r["rep_b"]): r["spearman"] for r in spear}

    # ---------------- 直接投影 vs Jaccard：边权变化 ----------------
    direct = {(r["source"], r["target"]): float(r["weight"])
              for r in read_csv(DATA / "proj_direct.csv")}
    jacc = {(r["source"], r["target"]): float(r["weight"])
            for r in read_csv(DATA / "proj_jaccard.csv")}
    cos = {(r["source"], r["target"]): float(r["weight"])
           for r in read_csv(DATA / "proj_cosine.csv")}

    # 多人批语贡献：每条共同批语按 (size-1) 计入直接投影
    comment_units = {c["comment_id"]: c for c in read_jsonl(DATA / "comment_units.jsonl")}
    incidence_by_char = defaultdict(set)
    for r in read_csv(DATA / "comment_incidence.csv"):
        incidence_by_char[r["character_id"]].add(r["comment_id"])

    edge_rows = []
    tot_direct = sum(direct.values())
    for (a, b), w in direct.items():
        shared = incidence_by_char[a] & incidence_by_char[b]
        sizes = [len(comment_units[c]["mentions"]) for c in shared]
        multi_pairs = sum(s - 1 for s in sizes)
        edge_rows.append({
            "source": a, "target": b,
            "direct_weight": int(w),
            "jaccard": round(jacc.get((a, b), 0.0), 4),
            "cosine": round(cos.get((a, b), 0.0), 4),
            "direct_share": round(w / tot_direct, 4),
            "n_shared_comments": len(shared),
            "multi_person_pair_contrib": multi_pairs,
            "multi_person_share": round(multi_pairs / w, 4) if w else 0,
            "max_comment_size": max(sizes) if sizes else 0,
        })
    edge_rows.sort(key=lambda r: r["direct_share"], reverse=True)
    write_csv(E1 / "e1_edge_changes.csv", edge_rows, list(edge_rows[0].keys()))

    # 直接投影排名前列边 vs Jaccard 排名前列边
    top_direct_edges = [f"{cid2name[r['source']]}—{cid2name[r['target']]}"
                        for r in edge_rows[:10]]
    top_jacc_edges = [f"{cid2name[r['source']]}—{cid2name[r['target']]}"
                      for r in sorted(edge_rows, key=lambda x: x["jaccard"], reverse=True)[:10]]

    # ---------------- 排名变化最大的人物（C1 vs C2） ----------------
    def pct_rank(col):
        vals = np.array([float(S[c][col]) for c in cids])
        order = vals.argsort().argsort().astype(float)
        # 平均并列秩处理较简：这里仅用于 E1 描述，E2 用严格秩
        return order / (len(vals) - 1) * 100

    p_direct = dict(zip(cids, pct_rank(reps["C1_直接投影"])))
    p_jacc = dict(zip(cids, pct_rank(reps["C2_Jaccard投影"])))
    shifts = sorted(cids, key=lambda c: abs(p_direct[c] - p_jacc[c]), reverse=True)
    rank_shift = [{"character": cid2name[c],
                   "pct_direct": round(p_direct[c], 1),
                   "pct_jaccard": round(p_jacc[c], 1),
                   "shift": round(p_jacc[c] - p_direct[c], 1)} for c in shifts[:8]]

    summary = {
        "n_chars": len(cids),
        "representation_stats": {
            "N1_共现边": next(r for r in [read_json(RESULTS / "network_overview.json")["narrative_cooccurrence_graph"]]),
            "N2_事件边": read_json(RESULTS / "network_overview.json")["narrative_event_graph"],
            "C_二部": read_json(RESULTS / "network_overview.json")["critical_bipartite"],
            "C1_直接投影": read_json(RESULTS / "network_overview.json")["critical_direct_projection"],
            "C2_Jaccard投影": read_json(RESULTS / "network_overview.json")["critical_jaccard_projection"],
        },
        "spearman": spear,
        "key_spearman": {
            "N1_vs_N2": spear_map.get(("N1_段落共现", "N2_事件网络")),
            "C0_vs_C2": spear_map.get(("C0_二部参与", "C2_Jaccard投影")),
            "C1_vs_C2": spear_map.get(("C1_直接投影", "C2_Jaccard投影")),
            "N2_vs_C0": spear_map.get(("N2_事件网络", "C0_二部参与")),
        },
        "top10": top10,
        "top_direct_edges": top_direct_edges,
        "top_jaccard_edges": top_jacc_edges,
        "largest_rank_shifts_C1_C2": rank_shift,
        "multi_person_comment_share_of_pair_contrib":
            read_json(RESULTS / "network_overview.json")["projection_pair_weight_contribution"]["multi_share"],
        "seed": RANDOM_SEED,
    }
    write_json(E1 / "e1_summary.json", summary)
    log_experiment("04_e1_representation.py", "E1", {"seed": RANDOM_SEED},
                   len(edge_rows), "E1 表示对照")
    print("Spearman:", summary["key_spearman"])
    print("C1→C2 排名变化最大:", rank_shift[:5])
    print("直接投影前10边:", top_direct_edges[:5])


def read_json(path):
    import json
    return json.load(open(path, encoding="utf-8"))


if __name__ == "__main__":
    main()
