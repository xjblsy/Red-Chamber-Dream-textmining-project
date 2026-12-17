# -*- coding: utf-8 -*-
"""带符号网络：敌友双属性 + Heider 结构平衡（v3.2 终审层，零新增标注）。

第一层（纯计算）：
- 事件类型定初值极性：對話/贈予·傳話/幫助·合作 → 正边，衝突 → 负边；
  按无序人物对聚合 pos_count / neg_count；边符号 = 多数极性，两类同时存在
  记 ambivalent（混合边，单独列出）。
- Heider 结构平衡检验：所有三边齐全的三角形，平衡当且仅当负边数为偶数
  （0 或 2）；与符号随机重排零模型（固定图拓扑、置换边符号 ×1000）对照，
  报告平衡占比与置换 p 值。
- 正/负子图对照：边数、密度、巨连通分量、Louvain 社群数与规模、top 度节点；
  每人 友好度 / 敌对度 与敌对 top 榜。

第二层（LLM 边极性判定，另行脚本）：top 边一批次判 友好/敌对/中性/复杂，
修正「冲突事件 ≠ 关系敌对」的偏差。

输出 results/wide/signed_network/。
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, RANDOM_SEED, read_jsonl, write_json, write_csv  # noqa: E402

OUT = RESULTS / "wide" / "signed_network"
OUT.mkdir(parents=True, exist_ok=True)
POS_TYPES = {"對話", "贈予/傳話", "贈予·傳話", "幫助/合作"}
NEG_TYPES = {"衝突"}


def edge_eligible(e):
    if e.get("exclude_from_edges"):
        return False
    if e.get("recipient_kind") not in ("hearer", "target"):
        return False
    p = e.get("participants") or []
    return len(p) == 2 and p[0] != p[1]


def main():
    rng = np.random.default_rng(RANDOM_SEED)
    events = read_jsonl(DATA / "wide" / "events_wide_final.jsonl")
    name2name = {}
    from lib_recipient_eval import load_name_map  # noqa: E402
    _, cid2name = load_name_map()

    pos, neg = defaultdict(int), defaultdict(int)
    typed = defaultdict(lambda: defaultdict(int))
    for e in events:
        if not edge_eligible(e):
            continue
        a, b = sorted(e["participants"])
        if e["event_type"] in NEG_TYPES:
            neg[(a, b)] += 1
        elif e["event_type"] in POS_TYPES:
            pos[(a, b)] += 1
        typed[(a, b)][e["event_type"]] += 1

    pairs = sorted(set(pos) | set(neg))
    nodes = sorted({n for p in pairs for n in p})
    print(f"nodes: {len(nodes)}  signed pairs: {len(pairs)}  "
          f"pos-only: {sum(1 for p in pairs if pos[p] and not neg[p])}  "
          f"neg-only: {sum(1 for p in pairs if neg[p] and not pos[p])}  "
          f"ambivalent: {sum(1 for p in pairs if pos[p] and neg[p])}")

    # 边符号：多数极性；打平（数量相同）按负边计（冲突信息量更大）
    def sign_of(p):
        return -1 if neg[p] >= pos[p] else 1

    signs = {p: sign_of(p) for p in pairs}

    # ---- Heider 结构平衡 ----
    g = nx.Graph()
    g.add_nodes_from(nodes)
    for p in pairs:
        g.add_edge(*p, sign=signs[p])
    pair_idx = {p: i for i, p in enumerate(pairs)}
    triangles = []
    for a in nodes:
        nbrs = sorted(g.neighbors(a))
        for i, b in enumerate(nbrs):
            for c in nbrs[i + 1:]:
                if g.has_edge(b, c):
                    triangles.append((pair_idx[tuple(sorted((a, b)))],
                                      pair_idx[tuple(sorted((a, c)))],
                                      pair_idx[tuple(sorted((b, c)))]))
    sign_vals = np.array([signs[p] for p in pairs])
    tri_signs = np.array(triangles)
    prod = sign_vals[tri_signs[:, 0]] * sign_vals[tri_signs[:, 1]] \
        * sign_vals[tri_signs[:, 2]]
    balanced = int(np.sum(prod > 0))
    tri_total = len(triangles)
    unbalanced = tri_total - balanced
    n_neg_per_tri = np.sum(sign_vals[tri_signs] < 0, axis=1)
    unbalanced_types = Counter(int(x) for x in n_neg_per_tri[prod < 0])
    frac_bal = balanced / tri_total if tri_total else None

    # 零模型：固定拓扑、符号随机重排（保持正/负边数量）
    n_perms = 1000
    sim_fracs = []
    for _ in range(n_perms):
        perm = rng.permutation(sign_vals)
        p2 = perm[tri_signs[:, 0]] * perm[tri_signs[:, 1]] * perm[tri_signs[:, 2]]
        sim_fracs.append(float(np.mean(p2 > 0)))
    p_bal = (1 + sum(1 for f in sim_fracs if f >= frac_bal)) / (n_perms + 1)

    # ---- 正/负子图 ----
    def subgraph_stats(sel):
        sg = nx.Graph()
        sg.add_nodes_from(nodes)
        sg.add_edges_from([p for p in pairs if sel(p)])
        comps = sorted((len(c) for c in nx.connected_components(sg)), reverse=True)
        deg = dict(sg.degree())
        return {
            "n_edges": sg.number_of_edges(),
            "density": round(nx.density(sg), 5),
            "n_components": nx.number_connected_components(sg),
            "giant_component": comps[0] if comps else 0,
            "isolates": sum(1 for n in nodes if deg[n] == 0),
            "top_degree": [
                {"name": cid2name.get(n, n), "degree": deg[n]}
                for n in sorted(nodes, key=lambda x: -deg[x])[:10]
                if deg[n] > 0],
        }

    pos_stats = subgraph_stats(lambda p: pos[p] and not neg[p])
    neg_stats = subgraph_stats(lambda p: neg[p] and not pos[p])
    all_pos_stats = subgraph_stats(lambda p: bool(pos[p]))
    all_neg_stats = subgraph_stats(lambda p: bool(neg[p]))

    # 每人友好度/敌对度
    friend = defaultdict(int)
    foe = defaultdict(int)
    for p in pairs:
        w_pos = pos[p]
        w_neg = neg[p]
        for n in p:
            friend[n] += w_pos
            foe[n] += w_neg
    foe_rank = [{"name": cid2name.get(n, n), "敌对数": foe[n], "友好数": friend[n]}
                for n in sorted(nodes, key=lambda x: -foe[x])[:12] if foe[n] > 0]

    # 混合边（亦敌亦友）清单
    amb_list = sorted(
        [p for p in pairs if pos[p] and neg[p]],
        key=lambda p: -(pos[p] + neg[p]))
    amb_rows = [{
        "source": cid2name.get(a, a), "target": cid2name.get(b, b),
        "pos_events": pos[(a, b)], "neg_events": neg[(a, b)],
        "net": pos[(a, b)] - neg[(a, b)],
    } for (a, b) in amb_list]

    # 边表
    edge_rows = []
    for (a, b) in pairs:
        edge_rows.append({
            "source": a, "target": b,
            "source_name": cid2name.get(a, a), "target_name": cid2name.get(b, b),
            "pos_events": pos[(a, b)], "neg_events": neg[(a, b)],
            "sign": signs[(a, b)],
            "mixed": 1 if (pos[(a, b)] and neg[(a, b)]) else 0,
            "dialogue": typed[(a, b)].get("對話", 0),
            "conflict": typed[(a, b)].get("衝突", 0),
            "gift": typed[(a, b)].get("贈予/傳話", 0),
            "help": typed[(a, b)].get("幫助/合作", 0),
        })
    write_csv(OUT / "signed_edges.csv", edge_rows, list(edge_rows[0].keys()))

    summary = {
        "meta": {
            "layer": "v3.2 终审层（events_wide_final）",
            "polarity_rule": "對話/贈予·傳話/幫助·合作=+，衝突=−；混合边按多数极性定号",
            "seed": RANDOM_SEED,
            "n_nodes": len(nodes),
            "n_pairs": len(pairs),
            "n_pos_only": sum(1 for p in pairs if pos[p] and not neg[p]),
            "n_neg_only": sum(1 for p in pairs if neg[p] and not pos[p]),
            "n_ambivalent": len(amb_list),
        },
        "balance": {
            "n_triangles": tri_total,
            "n_balanced": balanced,
            "n_unbalanced": unbalanced,
            "frac_balanced": round(frac_bal, 4) if frac_bal is not None else None,
            "unbalanced_by_n_neg_edges": dict(unbalanced_types),
            "null_permutations": n_perms,
            "null_frac_mean": round(float(np.mean(sim_fracs)), 4) if sim_fracs else None,
            "null_frac_p025": round(float(np.quantile(sim_fracs, 0.025)), 4) if sim_fracs else None,
            "null_frac_p975": round(float(np.quantile(sim_fracs, 0.975)), 4) if sim_fracs else None,
            "p_balance_greater": round(p_bal, 5),
        },
        "subgraphs": {
            "positive_only": pos_stats,
            "negative_only": neg_stats,
            "positive_all": all_pos_stats,
            "negative_all": all_neg_stats,
        },
        "foe_top12": foe_rank,
        "ambivalent_pairs": amb_rows[:30],
    }
    write_json(OUT / "signed_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    main()
