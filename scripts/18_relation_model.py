# -*- coding: utf-8 -*-
"""关系强度模型 v2：从“共现句数”走向多分量关系测量。

相对主图原始权重（事件条数）的改动：
1. 单元级去重：同一 (unit, type, direction) 内重复句按 1 + 0.5·ln(n) 收缩，
   不再让一句话切出的多条事件线性和。
2. 证据可靠度：受话人只在引语内出现/段落回退的事件降权（引语感知）。
3. 类型加权：對話 1.0、衝突 1.5、贈予/傳話 1.4、幫助/合作 1.8，并计算类型多样性。
4. 重力残差：以人物活动量为零模型期望，计算 log((y+α)/(e+α)) 并收缩，
   压低“两个枢纽因高活动量而必然共现”的边。
5. 跨章持续性、场景超边共现、对话方向互惠作为辅助分量。
6. 社群：Louvain resolution sweep + 多 seed 共识 + 权重置换显著性；
   并对四类型分别做分层社群。

输出目录 results/wide/relation_model/：
  edges_relation.csv、relation_summary.json、communities_relation.json
"""
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, RANDOM_SEED, read_jsonl, write_csv, write_json, split_sentences,
    load_characters,
)

WIDE = DATA / "wide"
WRES = RESULTS / "wide"
OUT = WRES / "relation_model"
OUT.mkdir(parents=True, exist_ok=True)

TYPE_WEIGHT = {"對話": 1.0, "衝突": 1.5, "贈予/傳話": 1.4, "幫助/合作": 1.8}
TYPE_ORDER = ["對話", "衝突", "贈予/傳話", "幫助/合作"]
ALPHA = 0.5          # 重力残差的 Haldane 修正
SHRINK_K = 3.0       # 低计数收缩强度
GROUP_DAMP = 0.5     # 单元内重复句的对数阻尼系数
N_PERM = 1000
N_CONSENSUS = 30
RESOLUTIONS = [0.6, 0.8, 1.0, 1.2, 1.5, 2.0]


# ---------------------------------------------------------------- 基础指标

def gini(values):
    v = np.sort(np.asarray(values, dtype=float))
    if len(v) == 0 or v.sum() == 0:
        return 0.0
    idx = np.arange(1, len(v) + 1)
    return float((2 * idx - len(v) - 1).dot(v) / (len(v) * v.sum()))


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


def auc(scores, pos, neg):
    keys = list(pos) + list(neg)
    s = np.asarray([scores[k] for k in keys], dtype=float)
    y = np.asarray([1] * len(pos) + [0] * len(neg))
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s), dtype=float)
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[order[j + 1]] == s[order[i]]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    n1, n0 = len(pos), len(neg)
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


# ---------------------------------------------------------------- 事件证据可靠度

def attach_confidence(events, units):
    """给每条事件标注受话人证据可靠度。

    v3：直接沿用受话判定层置信度（high=1.0 / medium=0.6 / low=0.3），
    不再用 v2 的「受话人是否出现在同句引语外」启发式——v3 的回合/上下文
    受话本来就是合法证据，不能按同句出现与否再罚一次。
    仅在事件没有 recipient_confidence 字段（旧 v2 事件）时退回旧启发式。
    """
    import re
    from lib_honglou import build_matcher, match_text
    quote_re = re.compile(r"「[^「」]*」|“[^“”]*”|『[^『』]*』")
    matcher = build_matcher(load_characters(WIDE / "characters_wide.csv"))
    sent_cache = {}
    rc_map = {"high": 1.0, "medium": 0.6, "low": 0.3}
    for e in events:
        if e.get("recipient_confidence") in rc_map:
            e["evidence_conf"] = rc_map[e["recipient_confidence"]]
            continue
        uid = e["unit_id"]
        if uid not in sent_cache:
            sent_cache[uid] = split_sentences(units[uid]["text"])
        sents = sent_cache[uid]
        si = int(e.get("sentence_idx") or 1) - 1
        if si < 0 or si >= len(sents):
            e["evidence_conf"] = 0.6
            continue
        sent = sents[si]
        quotes = [(m.start(), m.end()) for m in quote_re.finditer(sent)]
        spans, _ = match_text(sent, matcher, layer="narrative")
        narr = {sp[0] for sp in spans
                if not any(sp[2] < qe and sp[3] > qs for qs, qe in quotes)}
        allc = {sp[0] for sp in spans}
        a, b = e["actor"], e["recipient"]
        if e["event_type"] == "對話":
            if b in narr:
                e["evidence_conf"] = 1.0
            elif b in allc:
                e["evidence_conf"] = 0.3
            else:
                e["evidence_conf"] = 0.2
        else:
            e["evidence_conf"] = 1.0 if (a in narr and b in narr) else 0.6
    return events


# ---------------------------------------------------------------- 边特征

def _scene_pair_counts(scenes):
    out = Counter()
    for s in scenes:
        ids = [s["_ids"][i] for i in s["members"]] if "_ids" in s else s["member_ids"]
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                out[tuple(sorted((ids[i], ids[j])))] += 1
    return out


def build_pairs(events, names, scene_pairs, comment_jac, max_scene, max_chapter=80):
    pairs = defaultdict(list)
    for e in events:
        a, b = sorted(e["participants"])
        pairs[(a, b)].append(e)

    rows = {}
    for (a, b), es in pairs.items():
        groups = defaultdict(list)
        for e in es:
            orient = "f" if e["actor"] == a else ("b" if e["actor"] == b else "u")
            groups[(e["unit_id"], e["event_type"], orient)].append(e)
        y = 0.0
        y_type = Counter()
        units = set()
        for (u, t, _), g in groups.items():
            conf = float(np.mean([x.get("evidence_conf", 1.0) for x in g]))
            contrib = conf * (1.0 + GROUP_DAMP * math.log(len(g)))
            y += TYPE_WEIGHT[t] * contrib
            y_type[t] += TYPE_WEIGHT[t] * contrib
            units.add(u)
        total_t = sum(y_type.values())
        if total_t > 0:
            ent = -sum((v / total_t) * math.log(v / total_t) for v in y_type.values())
            div = ent / math.log(len(TYPE_ORDER))
        else:
            div = 0.0
        chapters = sorted({e["chapter"] for e in es})
        conf_vals = [e.get("evidence_conf", 1.0) for e in es]
        fwd = sum(e.get("evidence_conf", 1.0) for e in es
                  if e.get("direction") == "directed" and e["actor"] == a)
        bwd = sum(e.get("evidence_conf", 1.0) for e in es
                  if e.get("direction") == "directed" and e["actor"] == b)
        directed = fwd + bwd
        mut = (2 * min(fwd, bwd) / directed) if directed > 0 else 0.5
        rows[(a, b)] = {
            "a": a, "b": b,
            "raw_events": len(es),
            "unit_interactions": len(units),
            "type_weighted": y,
            "type_dialogue": y_type.get("對話", 0.0),
            "type_conflict": y_type.get("衝突", 0.0),
            "type_gift": y_type.get("贈予/傳話", 0.0),
            "type_help": y_type.get("幫助/合作", 0.0),
            "type_entropy": div,
            "chapters": len(chapters),
            "first_chapter": chapters[0],
            "last_chapter": chapters[-1],
            "dir_forward": fwd,
            "dir_backward": bwd,
            "mutuality": mut,
            "scene_shared": int(scene_pairs.get((a, b), 0)),
            "comment_jaccard": float(comment_jac.get((a, b), 0.0)),
            "evidence_conf_mean": float(np.mean(conf_vals)) if conf_vals else 1.0,
        }

    # 重力零模型与综合强度
    activity = Counter()
    for (a, b), r in rows.items():
        activity[a] += r["type_weighted"]
        activity[b] += r["type_weighted"]
    total_act = sum(activity.values())
    for (a, b), r in rows.items():
        e = (activity[a] * activity[b] / total_act) if total_act else 0.0
        ratio = math.log((r["type_weighted"] + ALPHA) / (e + ALPHA)) if total_act else 0.0
        r["expected"] = e
        r["gravity_log_ratio"] = ratio
        r["gravity_shrunk"] = ratio * r["type_weighted"] / (r["type_weighted"] + SHRINK_K)
        r["spec01"] = 0.5 + 0.5 * math.tanh(r["gravity_shrunk"] / 2)
        r["persist01"] = math.log1p(r["chapters"]) / math.log1p(max_chapter)
        r["scene01"] = (math.log1p(r["scene_shared"]) / math.log1p(max_scene)
                        if max_scene > 1 else 0.0)
        r["diversity01"] = r["type_entropy"]
        mult = (0.35 + 0.30 * r["spec01"] + 0.10 * r["persist01"]
                + 0.10 * r["diversity01"] + 0.10 * r["scene01"]
                + 0.05 * r["mutuality"])
        r["relation_strength"] = math.log1p(r["type_weighted"]) * mult
        r["multiplier"] = mult
    return rows


# ---------------------------------------------------------------- 社群

def graph_from_rows(rows, field, nodes):
    g = nx.Graph()
    g.add_nodes_from(nodes)
    for r in rows.values():
        w = float(r.get(field, 0.0))
        if w > 0:
            g.add_edge(r["a"], r["b"], weight=w)
    return g


def louvain(g, resolution=1.0, seed=RANDOM_SEED):
    parts = nx.community.louvain_communities(
        g, weight="weight", resolution=resolution, seed=seed)
    lab = {}
    for k, part in enumerate(parts):
        for x in part:
            lab[x] = k
    return [lab[n] for n in g.nodes()], len(parts), parts


def merge_small(parts, g, min_size=4):
    large = [set(p) for p in parts if len(p) >= min_size]
    small = [set(p) for p in parts if len(p) < min_size]
    if not large:
        return [set(p) for p in parts]
    for s in small:
        best, best_w = None, -1.0
        for k, L in enumerate(large):
            w = sum(g[s_node][l_node].get("weight", 1.0)
                    for s_node in s for l_node in L if g.has_edge(s_node, l_node))
            if w > best_w:
                best_w, best = w, k
        if best is None:
            large.append(s)
        else:
            large[best] |= s
    return large


def labels_from_parts(parts, nodes):
    lab = {}
    for k, p in enumerate(parts):
        for x in p:
            lab[x] = k
    return [lab[n] for n in nodes]


def partition_stats(g, labels, nodes):
    groups = defaultdict(set)
    for n, k in zip(nodes, labels):
        groups[k].add(n)
    parts = list(groups.values())
    mod = float(nx.community.modularity(g, parts, weight="weight"))
    sizes = sorted([len(p) for p in parts], reverse=True)
    return {"n_communities": len(parts), "sizes": sizes, "modularity": round(mod, 4)}


def consensus_partition(g, nodes, n_runs=30):
    runs, aris = [], []
    for i in range(n_runs):
        lab, k, _ = louvain(g, 1.0, seed=RANDOM_SEED + i)
        runs.append(lab)
    for i in range(n_runs):
        for j in range(i + 1, n_runs):
            aris.append(ari(runs[i], runs[j]))
    # medoid：与其他运行平均 ARI 最高者
    mean_ari = []
    for i in range(n_runs):
        vals = [ari(runs[i], runs[j]) for j in range(n_runs) if j != i]
        mean_ari.append(float(np.mean(vals)))
    best = int(np.argmax(mean_ari))
    return runs[best], {
        "n_runs": n_runs,
        "pairwise_ari_mean": round(float(np.mean(aris)), 4),
        "pairwise_ari_min": round(float(np.min(aris)), 4),
        "medoid_mean_ari": round(mean_ari[best], 4),
        "medoid_index": best,
    }


def modularity_significance(g, labels, nodes, n_perm=N_PERM, seed=RANDOM_SEED):
    groups = defaultdict(set)
    for n, k in zip(nodes, labels):
        groups[k].add(n)
    parts = list(groups.values())
    obs = float(nx.community.modularity(g, parts, weight="weight"))
    weights = [d["weight"] for _, _, d in g.edges(data=True)]
    rng = np.random.default_rng(seed)
    null = []
    for _ in range(n_perm):
        perm = rng.permutation(weights)
        for (_, _, d), w in zip(g.edges(data=True), perm):
            d["perm_weight"] = float(w)
        null.append(float(nx.community.modularity(g, parts, weight="perm_weight")))
    null = np.asarray(null)
    return {
        "observed_modularity": round(obs, 4),
        "null_mean": round(float(null.mean()), 4),
        "null_sd": round(float(null.std()), 4),
        "p_weight_perm": round(float((1 + np.sum(null >= obs)) / (n_perm + 1)), 4),
        "n_perm": n_perm,
    }


# ---------------------------------------------------------------- 主流程

def main():
    bundle = json.load(open(WRES / "mgks_bundle.json", encoding="utf-8"))
    chars = bundle["characters"]
    nodes = [c["id"] for c in chars]
    names = {c["id"]: c["name"] for c in chars}
    base_labels = [int(c["community"]) for c in chars]

    events_all = read_jsonl(WIDE / "events_wide.jsonl")
    units = {u["unit_id"]: u for u in read_jsonl(WIDE / "text_units_wide.jsonl")}
    events_all = attach_confidence(events_all, units)

    # 场景 / 批语边（全量）
    scenes = []
    for s in bundle["scenes"]:
        scenes.append({"chapter": s["chapter"],
                       "member_ids": [chars[i]["id"] for i in s["members"]]})
    scene_pairs = _scene_pair_counts(scenes)
    max_scene = max(scene_pairs.values()) if scene_pairs else 1
    cedges = []
    comment_jac = {}
    for e in bundle["comment_edges"]:
        a, b = chars[e["s"]]["id"], chars[e["t"]]["id"]
        lo, hi = (e.get("span") or [0, 0])[:2]
        cedges.append({"a": a, "b": b, "j": float(e["j"]),
                       "mid": (int(lo) + int(hi)) / 2})
        comment_jac[tuple(sorted((a, b)))] = float(e["j"])

    rows = build_pairs(events_all, names, scene_pairs, comment_jac, max_scene, 80)

    # ---------------- 边表 ----------------
    raw_sorted = sorted(rows.values(), key=lambda r: (-r["raw_events"], r["a"], r["b"]))
    rel_sorted = sorted(rows.values(), key=lambda r: (-r["relation_strength"], r["a"], r["b"]))
    for i, r in enumerate(raw_sorted, 1):
        r["rank_raw"] = i
    for i, r in enumerate(rel_sorted, 1):
        r["rank_strength"] = i
    for r in rows.values():
        r["rank_change"] = r["rank_raw"] - r["rank_strength"]

    out_rows = []
    for r in sorted(rows.values(), key=lambda x: (x["a"], x["b"])):
        row = {
            "source": r["a"], "target": r["b"],
            "source_name": names[r["a"]], "target_name": names[r["b"]],
            "raw_events": r["raw_events"],
            "unit_interactions": r["unit_interactions"],
            "type_weighted": round(r["type_weighted"], 3),
            "type_dialogue": round(r["type_dialogue"], 3),
            "type_conflict": round(r["type_conflict"], 3),
            "type_gift": round(r["type_gift"], 3),
            "type_help": round(r["type_help"], 3),
            "type_entropy": round(r["type_entropy"], 4),
            "chapters": r["chapters"], "first_chapter": r["first_chapter"],
            "last_chapter": r["last_chapter"],
            "dir_forward": round(r["dir_forward"], 2),
            "dir_backward": round(r["dir_backward"], 2),
            "mutuality": round(r["mutuality"], 4),
            "scene_shared": r["scene_shared"],
            "comment_jaccard": round(r["comment_jaccard"], 4),
            "evidence_conf_mean": round(r["evidence_conf_mean"], 4),
            "expected": round(r["expected"], 4),
            "gravity_log_ratio": round(r["gravity_log_ratio"], 4),
            "gravity_shrunk": round(r["gravity_shrunk"], 4),
            "spec01": round(r["spec01"], 4),
            "persist01": round(r["persist01"], 4),
            "scene01": round(r["scene01"], 4),
            "diversity01": round(r["diversity01"], 4),
            "multiplier": round(r["multiplier"], 4),
            "relation_strength": round(r["relation_strength"], 4),
            "rank_raw": r["rank_raw"], "rank_strength": r["rank_strength"],
            "rank_change": r["rank_change"],
        }
        out_rows.append(row)
    write_csv(OUT / "edges_relation.csv", out_rows, list(out_rows[0].keys()))

    # ---------------- 稳定性 ----------------
    def subset(chs):
        ev = [e for e in events_all if e["chapter"] in chs]
        sc = [s for s in scenes if s["chapter"] in chs]
        sp = _scene_pair_counts(sc)
        ms = max(sp.values()) if sp else 1
        cj = {tuple(sorted((c["a"], c["b"]))): c["j"] for c in cedges if c["mid"] in chs}
        return build_pairs(ev, names, sp, cj, ms, max(chs) if chs else 80)

    splits = {
        "odd_even": (set(range(1, 81, 2)), set(range(2, 81, 2))),
        "half_40": (set(range(1, 41)), set(range(41, 81))),
    }
    stability = {}
    for tag, (s1, s2) in splits.items():
        h1, h2 = subset(s1), subset(s2)
        common = sorted(set(h1) & set(h2))
        rec = {"n_common_pairs": len(common)}
        for f in ("raw_events", "type_weighted", "spec01", "relation_strength"):
            if len(common) >= 3:
                rho = spearmanr([h1[k][f] for k in common],
                                [h2[k][f] for k in common]).correlation
                rec[f"spearman_{f}"] = round(float(rho), 4)
                top1 = set(sorted(common, key=lambda k: -h1[k][f])[:20])
                top2 = set(sorted(common, key=lambda k: -h2[k][f])[:20])
                rec[f"top20_overlap_{f}"] = len(top1 & top2)
        stability[tag] = rec

    # 时间外推：1–60 训练，61–80 测试
    train = subset(set(range(1, 61)))
    test = subset(set(range(61, 81)))
    pos = [k for k in train if test.get(k, {}).get("raw_events", 0) >= 2]
    neg = [k for k in train if test.get(k, {}).get("raw_events", 0) == 0]
    temporal = {"n_pos": len(pos), "n_neg": len(neg)}
    for f in ("raw_events", "type_weighted", "spec01", "relation_strength"):
        sc = {k: train[k][f] for k in train}
        temporal[f"auc_{f}"] = round(auc(sc, pos, neg), 4) if pos and neg else None

    # 集中度
    def concentration(field):
        vals = [r[field] for r in rows.values() if r[field] > 0]
        s = sorted(vals, reverse=True)
        tot = sum(s)
        return {"gini": round(gini(s), 4),
                "top10_share": round(sum(s[:10]) / tot, 4) if tot else 0,
                "top20_share": round(sum(s[:20]) / tot, 4) if tot else 0}

    concentration_stats = {
        "raw_events": concentration("raw_events"),
        "type_weighted": concentration("type_weighted"),
        "relation_strength": concentration("relation_strength"),
    }

    # ---------------- 社群 ----------------
    g_rel = graph_from_rows(rows, "relation_strength", nodes)
    g_vol = graph_from_rows(rows, "type_weighted", nodes)
    g_spec = graph_from_rows(rows, "spec01", nodes)

    def community_block(g, tag):
        labels, k, parts = louvain(g, 1.0, RANDOM_SEED)
        stats = partition_stats(g, labels, nodes)
        merged = merge_small(parts, g, 4)
        mlabels = labels_from_parts(merged, nodes)
        mstats = partition_stats(g, mlabels, nodes)
        cons, cinfo = consensus_partition(g, nodes, N_CONSENSUS)
        cstats = partition_stats(g, cons, nodes)
        sig = modularity_significance(g, cons, nodes)
        # 分辨率扫描
        sweep = []
        for res in RESOLUTIONS:
            lab, kk, _ = louvain(g, res, RANDOM_SEED)
            st = partition_stats(g, lab, nodes)
            sweep.append({"resolution": res, "n_communities": kk,
                          "sizes": st["sizes"], "modularity": st["modularity"]})
        return {
            "tag": tag,
            "n_nodes": g.number_of_nodes(),
            "n_edges": g.number_of_edges(),
            "louvain": {"n_communities": k, **stats},
            "merged_min4": {"n_communities": mstats["n_communities"],
                            "sizes": mstats["sizes"],
                            "modularity": mstats["modularity"]},
            "consensus": {"n_communities": cstats["n_communities"],
                          "sizes": cstats["sizes"],
                          "modularity": cstats["modularity"], **cinfo},
            "significance": sig,
            "resolution_sweep": sweep,
            "labels": cons,
            "ari_vs_baseline": round(ari(base_labels, cons), 4),
            "nmi_vs_baseline": round(nmi(base_labels, cons), 4),
        }

    comm_rel = community_block(g_rel, "relation_strength")
    comm_vol = community_block(g_vol, "type_weighted")
    comm_spec = community_block(g_spec, "specificity")

    # 类型分层
    type_layers = {}
    for t in TYPE_ORDER:
        field = {"對話": "type_dialogue", "衝突": "type_conflict",
                 "贈予/傳話": "type_gift", "幫助/合作": "type_help"}[t]
        g = nx.Graph()
        g.add_nodes_from(nodes)
        for r in rows.values():
            if r[field] > 0:
                g.add_edge(r["a"], r["b"], weight=r[field])
        lab, kk, parts = louvain(g, 1.0, RANDOM_SEED)
        st = partition_stats(g, lab, nodes)
        top = sorted([r for r in rows.values() if r[field] > 0],
                     key=lambda r: -r[field])[:8]
        type_layers[t] = {
            "n_edges": g.number_of_edges(),
            "n_communities": kk,
            "sizes": st["sizes"],
            "modularity": st["modularity"],
            "top_edges": [{"pair": [names[r["a"]], names[r["b"]]],
                           "weight": round(r[field], 2)} for r in top],
        }

    # ---------------- 证据可靠度诊断 ----------------
    conf_dist = Counter()
    affected = defaultdict(list)
    low_pairs = Counter()
    for e in events_all:
        c = e.get("evidence_conf", 1.0)
        conf_dist[str(c)] += 1
        if c < 0.5:
            low_pairs[tuple(sorted(e["participants"]))] += 1
            affected[e["event_type"]].append(e["event_id"])
    low_pair_rows = []
    for (a, b), n in low_pairs.most_common(8):
        r = rows.get((a, b), {})
        low_pair_rows.append({
            "pair": [names[a], names[b]], "low_conf_events": n,
            "raw_events": r.get("raw_events"),
            "type_weighted": round(r.get("type_weighted", 0), 2),
            "relation_strength": round(r.get("relation_strength", 0), 3),
        })
    known_case = None
    for (a, b), n in low_pairs.items():
        if {names[a], names[b]} == {"小紅", "林黛玉"}:
            kr = rows.get((a, b), {})
            known_case = {
                "pair": [names[a], names[b]],
                "low_conf_events": n,
                "raw_events": kr.get("raw_events"),
                "type_weighted": round(kr.get("type_weighted", 0), 2),
                "relation_strength": round(kr.get("relation_strength", 0), 3),
            }
            break
    confidence = {
        "n_events": len(events_all),
        "dist": dict(conf_dist),
        "low_conf_share": round(sum(v for k, v in conf_dist.items()
                                    if float(k) < 0.5) / len(events_all), 4),
        "low_conf_by_type": {t: len(ids) for t, ids in affected.items()},
        "top_low_conf_pairs": low_pair_rows,
        "known_case": known_case,
    }

    # ---------------- 汇总 ----------------
    def top_rows(field, k=15):
        out = []
        for r in sorted(rows.values(), key=lambda x: -x[field])[:k]:
            out.append({"pair": [names[r["a"]], names[r["b"]]],
                        "raw_events": r["raw_events"],
                        "type_weighted": round(r["type_weighted"], 2),
                        "spec01": round(r["spec01"], 3),
                        "persist": r["chapters"],
                        "scene_shared": r["scene_shared"],
                        "relation_strength": round(r["relation_strength"], 3)})
        return out

    movers = []
    for r in sorted(rows.values(), key=lambda x: -abs(x["rank_change"]))[:15]:
        movers.append({"pair": [names[r["a"]], names[r["b"]]],
                       "raw_events": r["raw_events"],
                       "rank_raw": r["rank_raw"],
                       "rank_strength": r["rank_strength"],
                       "rank_change": r["rank_change"],
                       "spec01": round(r["spec01"], 3),
                       "relation_strength": round(r["relation_strength"], 3)})

    summary = {
        "meta": {
            "n_pairs": len(rows),
            "n_events": len(events_all),
            "formula": ("relation_strength = log1p(type_weighted) × "
                        "(0.35 + 0.30·spec01 + 0.10·persist01 + 0.10·diversity01 "
                        "+ 0.10·scene01 + 0.05·mutuality)"),
            "type_weights": TYPE_WEIGHT,
            "alpha": ALPHA, "shrink_k": SHRINK_K, "group_damp": GROUP_DAMP,
            "seed": RANDOM_SEED,
        },
        "concentration": concentration_stats,
        "stability": stability,
        "temporal_holdout": temporal,
        "communities": {
            "relation_strength": {k: v for k, v in comm_rel.items() if k != "labels"},
            "type_weighted": {k: v for k, v in comm_vol.items() if k != "labels"},
            "specificity": {k: v for k, v in comm_spec.items() if k != "labels"},
        },
        "community_labels": {
            "relation_strength": comm_rel["labels"],
            "type_weighted": comm_vol["labels"],
            "specificity": comm_spec["labels"],
        },
        "type_layers": type_layers,
        "top_relation": top_rows("relation_strength"),
        "top_raw": top_rows("raw_events"),
        "top_specific": top_rows("spec01"),
        "movers": movers,
        "confidence": confidence,
    }
    write_json(OUT / "relation_summary.json", summary)
    write_json(OUT / "communities_relation.json", {
        "nodes": [{"id": n, "name": names[n]} for n in nodes],
        "baseline": base_labels,
        "relation_strength": comm_rel["labels"],
        "type_weighted": comm_vol["labels"],
        "specificity": comm_spec["labels"],
        "type_layers": {t: v for t, v in type_layers.items()},
    })

    print("pairs:", len(rows), "events:", len(events_all))
    print("concentration:", json.dumps(concentration_stats, ensure_ascii=False))
    print("stability:", json.dumps(stability, ensure_ascii=False))
    print("temporal:", json.dumps(temporal, ensure_ascii=False))
    print("community rel:", {k: comm_rel[k] for k in
                             ("n_edges", "louvain", "merged_min4", "consensus",
                              "significance", "ari_vs_baseline", "nmi_vs_baseline")})
    print("movers:", json.dumps(movers[:8], ensure_ascii=False))
    print("confidence:", json.dumps({k: v for k, v in confidence.items()
                                     if k != "top_low_conf_pairs"}, ensure_ascii=False))
    print("->", OUT)


if __name__ == "__main__":
    main()
