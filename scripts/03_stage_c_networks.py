# -*- coding: utf-8 -*-
"""阶段C：双视角网络构建

- 正文层：事件网络（book 聚合）+ 段落共现基线
- 脂批层：人物—批语二部图 A；直接投影 AA^T；Jaccard 投影；余弦投影
输出：
  data/bipartite_edges.csv
  data/proj_direct.csv, data/proj_jaccard.csv, data/proj_cosine.csv
  results/character_summary.csv
  results/network_overview.json
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, load_characters, read_csv, read_jsonl, write_csv, write_json,
    log_experiment, RANDOM_SEED,
)


def main():
    chars = load_characters()
    cids = [c["cid"] for c in chars]
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    index = {cid: i for i, cid in enumerate(cids)}

    comment_units = read_jsonl(DATA / "comment_units.jsonl")
    incidence = read_csv(DATA / "comment_incidence.csv")

    # ---------------- 二部图边表 ----------------
    bip_rows = [{
        "character_id": r["character_id"],
        "comment_id": r["comment_id"],
        "chapter": r["chapter"],
        "weight": 1,
        "mention_count": r["mention_count"],
        "surface_forms": r["surface_forms"],
    } for r in incidence]
    write_csv(DATA / "bipartite_edges.csv", bip_rows,
              ["character_id", "comment_id", "chapter", "weight",
               "mention_count", "surface_forms"])

    # ---------------- 矩阵 ----------------
    n = len(cids)
    A = np.zeros((n, len(comment_units)), dtype=np.int8)
    cidx = {c["comment_id"]: j for j, c in enumerate(comment_units)}
    for r in incidence:
        if r["character_id"] in index:
            A[index[r["character_id"]], cidx[r["comment_id"]]] = 1

    direct = A.astype(np.int64) @ A.T.astype(np.int64)
    deg = A.sum(axis=1).astype(np.int64)

    # Jaccard：|N(i)∩N(j)| / |N(i)∪N(j)|
    inter = direct.copy()
    jacc = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            union = deg[i] + deg[j] - inter[i, j]
            jacc[i, j] = inter[i, j] / union if union > 0 else 0.0

    # 余弦
    norm = np.sqrt(deg)
    cosine = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i == j or norm[i] == 0 or norm[j] == 0:
                continue
            cosine[i, j] = inter[i, j] / (norm[i] * norm[j])

    def save_matrix(mat, path):
        rows = []
        for i in range(n):
            for j in range(i + 1, n):
                if mat[i, j] > 0:
                    rows.append({"source": cids[i], "target": cids[j],
                                 "weight": float(mat[i, j])})
        write_csv(path, rows, ["source", "target", "weight"])
        return len(rows)

    n_direct = save_matrix(direct, DATA / "proj_direct.csv")
    n_jacc = save_matrix(jacc, DATA / "proj_jaccard.csv")
    n_cos = save_matrix(cosine, DATA / "proj_cosine.csv")

    # ---------------- 正文层 ----------------
    units = read_jsonl(DATA / "text_units.jsonl")
    cooc = np.zeros((n, n), dtype=np.int64)
    for u in units:
        present = [index[c] for c in u["mentions"] if c in index]
        for a in range(len(present)):
            for b in range(a + 1, len(present)):
                cooc[present[a], present[b]] += 1
                cooc[present[b], present[a]] += 1

    edges = read_csv(DATA / "edges_narrative.csv")
    ev_book = defaultdict(int)
    ev_book_typed = defaultdict(int)
    for r in edges:
        if r["window_type"] != "book":
            continue
        i, j = index[r["source"]], index[r["target"]]
        if r["event_type"] == "ALL":
            ev_book[(min(i, j), max(i, j))] = int(r["weight"])
        else:
            ev_book_typed[(min(i, j), max(i, j), r["event_type"])] = int(r["weight"])

    import networkx as nx
    G_ev = nx.Graph()
    G_ev.add_nodes_from(cids)
    for (i, j), w in ev_book.items():
        G_ev.add_edge(cids[i], cids[j], weight=w)
    G_cooc = nx.Graph()
    G_cooc.add_nodes_from(cids)
    for i in range(n):
        for j in range(i + 1, n):
            if cooc[i, j] > 0:
                G_cooc.add_edge(cids[i], cids[j], weight=int(cooc[i, j]))
    G_dir = nx.Graph()
    G_dir.add_nodes_from(cids)
    for i in range(n):
        for j in range(i + 1, n):
            if direct[i, j] > 0:
                G_dir.add_edge(cids[i], cids[j], weight=int(direct[i, j]))
    G_jac = nx.Graph()
    G_jac.add_nodes_from(cids)
    for i in range(n):
        for j in range(i + 1, n):
            if jacc[i, j] > 0:
                G_jac.add_edge(cids[i], cids[j], weight=float(jacc[i, j]))

    # 加权介数（距离=1/w）
    def weighted_betweenness(G):
        for u, v, d in G.edges(data=True):
            d["dist"] = 1.0 / d["weight"] if d["weight"] > 0 else 1e9
        return nx.betweenness_centrality(G, weight="dist", normalized=True)

    btw = weighted_betweenness(G_ev)

    # ---------------- 人物汇总 ----------------
    ev_wdeg = Counter()
    ev_nde = Counter()
    ev_count = Counter()
    for e in read_jsonl(DATA / "events.jsonl"):
        ev_count[e["actor"]] += 1
        if e["recipient"] != e["actor"]:
            ev_count[e["recipient"]] += 1
    for cid in cids:
        ev_wdeg[cid] = sum(d["weight"] for _, _, d in G_ev.edges(cid, data=True))
        ev_nde[cid] = G_ev.degree(cid)

    comments_mentioning = Counter()
    mention_total = Counter()
    for r in incidence:
        comments_mentioning[r["character_id"]] += 1
        mention_total[r["character_id"]] += int(r["mention_count"])

    opp = {r["character_id"]: r for r in read_csv(DATA / "opportunity.csv")}
    rows = []
    for cid in cids:
        i = index[cid]
        rows.append({
            "character_id": cid,
            "character": cid2name[cid],
            "narrative_events": ev_count.get(cid, 0),
            "event_wdegree": int(ev_wdeg.get(cid, 0)),
            "event_degree": int(ev_nde.get(cid, 0)),
            "event_betweenness": round(btw.get(cid, 0.0), 6),
            "cooc_wdegree": int(cooc[i].sum()),
            "comment_units": comments_mentioning.get(cid, 0),
            "comment_mentions_total": mention_total.get(cid, 0),
            "proj_direct_wdegree": int(direct[i].sum()),
            "proj_jaccard_wdegree": round(float(jacc[i].sum()), 6),
            "proj_cosine_wdegree": round(float(cosine[i].sum()), 6),
            "narrative_units_appeared": int(opp[cid]["narrative_units"]),
            "narrative_chapters_appeared": int(opp[cid]["narrative_chapters"]),
            "comments_in_appeared_chapters": int(opp[cid]["comments_in_appeared_chapters"]),
        })
    write_csv(RESULTS / "character_summary.csv", rows, list(rows[0].keys()))

    # ---------------- 网络总览 ----------------
    multi_person_comments = [c for c in comment_units if len(c["mentions"]) >= 3]
    contrib_multi = sum(len(c["mentions"]) * (len(c["mentions"]) - 1) // 2
                        for c in multi_person_comments)
    total_pair_contrib = sum(len(c["mentions"]) * (len(c["mentions"]) - 1) // 2
                             for c in comment_units if len(c["mentions"]) >= 2)
    overview = {
        "n_characters": n,
        "narrative_event_graph": {
            "nodes": G_ev.number_of_nodes(), "edges": G_ev.number_of_edges(),
            "density": round(nx.density(G_ev), 4),
            "isolates": [cid2name[c] for c in cids if G_ev.degree(c) == 0],
            "total_weight": int(sum(d["weight"] for _, _, d in G_ev.edges(data=True))),
        },
        "narrative_cooccurrence_graph": {
            "edges": G_cooc.number_of_edges(), "density": round(nx.density(G_cooc), 4),
            "isolates": [cid2name[c] for c in cids if G_cooc.degree(c) == 0],
            "total_weight": int(sum(d["weight"] for _, _, d in G_cooc.edges(data=True))),
        },
        "critical_bipartite": {
            "n_comments": len(comment_units),
            "n_edges": len(incidence),
            "comments_with_any_mention": sum(1 for c in comment_units if c["mentions"]),
            "comments_multi_person_ge3": len(multi_person_comments),
        },
        "critical_direct_projection": {
            "edges": G_dir.number_of_edges(), "density": round(nx.density(G_dir), 4),
            "isolates": [cid2name[c] for c in cids if G_dir.degree(c) == 0],
        },
        "critical_jaccard_projection": {
            "edges": G_jac.number_of_edges(), "density": round(nx.density(G_jac), 4),
            "isolates": [cid2name[c] for c in cids if G_jac.degree(c) == 0],
        },
        "projection_pair_weight_contribution": {
            "pairs_from_multi_person_comments_ge3": contrib_multi,
            "pairs_from_all_co_mention_comments": total_pair_contrib,
            "multi_share": round(contrib_multi / total_pair_contrib, 4)
            if total_pair_contrib else None,
        },
        "seed": RANDOM_SEED,
    }
    write_json(RESULTS / "network_overview.json", overview)
    log_experiment("03_stage_c_networks.py", "C", {"seed": RANDOM_SEED},
                   len(bip_rows), "阶段C：二部图与投影")
    print("二部边:", len(bip_rows), "| 直接投影边:", n_direct,
          "| Jaccard边:", n_jacc, "| 事件网络边:", G_ev.number_of_edges(),
          "| 共现边:", G_cooc.number_of_edges())
    print("多人数批语(≥3人)对数贡献占比:", overview["projection_pair_weight_contribution"]["multi_share"])


if __name__ == "__main__":
    main()
