# -*- coding: utf-8 -*-
"""38_gap_fill.py — 评委缺漏补齐（可计算部分，不新增人工标注）

1. LLM 参照测量误差：以「LLM–人工一致率」锚定参照准确率 r，推导真实精度 t 的
   代数界 [a+r−1, a+1−r] 与独立误差点估计；对 strict/selective/盲审三个口径分算。
2. 社群种子稳定性：30 次 Louvain 运行的 pairwise ARI 分布、每个运行相对共识
   medoid 的 ARI、模块度范围（复用 18_relation_model 的共识框架）。
3. 拆边敏感性：同一 source_event_id 的并列受话只保留首条（不拆边）→ 重算
   边表与社群，与主口径（拆边）对照 ρ、Top20、度秩、ARI 与模块度。
4. 协议通道 LLM 调用量统计：全部历史批次（v3.0 生产 / v3.1 全量 / v3.2 / v3.2c /
   边极性 / 盲审 / 预标注）的判定条数合计。

输出 results/wide/gap_fill.json
"""
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

# 复用关系模型 18 的构建函数与常数（main 有 __main__ 保护，导入无副作用）
_spec = importlib.util.spec_from_file_location("rel18", ROOT / "scripts" / "18_relation_model.py")
rel18 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rel18)

WIDE = ROOT / "data" / "wide"
WRES = ROOT / "results" / "wide"
OUT = WRES / "gap_fill.json"


def load_events():
    return rel18.read_jsonl(WIDE / "events_wide.jsonl")


def bundle_inputs():
    bundle = json.load(open(WRES / "mgks_bundle.json", encoding="utf-8"))
    chars = bundle["characters"]
    ids = [c["id"] for c in chars]
    names = {c["id"]: c["name"] for c in chars}
    scenes = [{"chapter": s["chapter"],
               "member_ids": [chars[i]["id"] for i in s["members"]]}
              for s in bundle["scenes"]]
    scene_pairs = rel18._scene_pair_counts(scenes)
    max_scene = max(scene_pairs.values()) if scene_pairs else 1
    comment_jac = {}
    for e in bundle["comment_edges"]:
        a, b = chars[e["s"]]["id"], chars[e["t"]]["id"]
        comment_jac[tuple(sorted((a, b)))] = float(e["j"])
    return ids, names, scene_pairs, comment_jac, max_scene


# ---------------------------------------------------------------- 1. 测量误差

def measurement_error():
    """锚定参照准确率 r（LLM–人工一致），推真实精度 t 的可行区间。"""
    anchor_46 = 84.8  # 46 条人工盲测：LLM 与人工一致率（%）
    anchor_118 = 86.4  # 118 条人工复核：试点 LLM 与人工选择一致率（%）
    targets = [
        ("eval_strict", 78.8),
        ("eval_selective", 91.19),
        ("blind_audit_clear", 98.12),
    ]
    rows = []
    for name, a_pct in targets:
        a = a_pct / 100.0
        for tag, r_pct in (("r=0.848(46条锚)", anchor_46), ("r=0.864(118条锚)", anchor_118)):
            r = r_pct / 100.0
            lo = max(0.0, a + r - 1.0)        # t ≥ a + r − 1（无假设下界）
            hi = min(1.0, a + 1.0 - r)        # t ≤ a + 1 − r（无假设上界）
            ind = (a - (1.0 - r)) / (2.0 * r - 1.0) if r > 0.5 else None
            feasible = (ind is not None) and (0.0 <= ind <= 1.0)
            rows.append({
                "metric": name, "anchor": tag,
                "observed_agreement": round(a, 4),
                "reference_acc_r": r,
                "bound_lower": round(lo, 4),
                "bound_upper": round(hi, 4),
                "independence_estimate": round(ind, 4) if feasible else None,
                "independence_feasible": bool(feasible),
            })
    return rows


# ---------------------------------------------------------------- 2. 种子稳定性

def seed_stability(g, nodes):
    from networkx.algorithms import community as nxcom
    n_runs = 30
    runs, mods = [], []
    for i in range(n_runs):
        lab, _, parts = rel18.louvain(g, 1.0, rel18.RANDOM_SEED + i)
        mods.append(float(nxcom.modularity(g, parts, weight="weight")))
        runs.append(lab)
    aris = [rel18.ari(runs[i], runs[j]) for i in range(n_runs) for j in range(i + 1, n_runs)]
    # 与主口径共识 medoid（communities_relation.json）的 ARI
    cc = json.load(open(WRES / "relation_model" / "communities_relation.json", encoding="utf-8"))
    rs = cc["relation_strength"]
    if isinstance(rs, list) and rs and isinstance(rs[0], dict):
        lab_map = {r["node"]: int(r["community"]) for r in rs}
    elif isinstance(rs, list) and cc.get("nodes"):
        lab_map = {cc["nodes"][i]["id"]: int(rs[i]) for i in range(len(rs))}
    else:
        lab_map = {}
    consensus = [lab_map.get(n, 0) for n in nodes]
    ari_vs_consensus = [float(rel18.ari(r, consensus)) for r in runs]
    out = {
        "n_runs": n_runs,
        "pairwise_ari_mean": round(float(np.mean(aris)), 4),
        "pairwise_ari_min": round(float(np.min(aris)), 4),
        "pairwise_ari_p10": round(float(np.percentile(aris, 10)), 4),
        "pairwise_ari_p90": round(float(np.percentile(aris, 90)), 4),
        "ari_vs_consensus_mean": round(float(np.mean(ari_vs_consensus)), 4),
        "ari_vs_consensus_min": round(float(np.min(ari_vs_consensus)), 4),
        "modularity_mean": round(float(np.mean(mods)), 4),
        "modularity_min": round(float(np.min(mods)), 4),
        "modularity_max": round(float(np.max(mods)), 4),
        "consensus_available": bool(lab_map),
    }
    return out


# ---------------------------------------------------------------- 3. 拆边敏感性

def split_sensitivity(events, names, scene_pairs, comment_jac, max_scene, nodes):
    kept, seen = [], set()
    dropped = 0
    for e in events:
        sid = e.get("source_event_id")
        if sid is None or sid not in seen:
            kept.append(e)
            if sid is not None:
                seen.add(sid)
        else:
            dropped += 1
    rows_main = rel18.build_pairs(events, names, scene_pairs, comment_jac, max_scene, 80)
    rows_ns = rel18.build_pairs(kept, names, scene_pairs, comment_jac, max_scene, 80)
    common = sorted(set(rows_main) & set(rows_ns))
    from scipy.stats import spearmanr
    res = {
        "records_main": len(events), "records_nosplit": len(kept),
        "records_dropped": dropped,
        "pairs_main": len(rows_main), "pairs_nosplit": len(rows_ns),
        "pairs_lost": sorted(set(rows_main) - set(rows_ns))[:40],
        "n_common": len(common),
    }
    for f in ("raw_events", "type_weighted", "relation_strength"):
        if len(common) >= 3:
            res[f"spearman_{f}"] = round(float(spearmanr(
                [rows_main[k][f] for k in common],
                [rows_ns[k][f] for k in common]).correlation), 4)
        t1 = set(sorted(common, key=lambda k: -rows_main[k][f])[:20])
        t2 = set(sorted(common, key=lambda k: -rows_ns[k][f])[:20])
        res[f"top20_overlap_{f}"] = len(t1 & t2)
    deg_m, deg_n = defaultdict(float), defaultdict(float)
    for (a, b), r in rows_main.items():
        deg_m[a] += r["type_weighted"]; deg_m[b] += r["type_weighted"]
    for (a, b), r in rows_ns.items():
        deg_n[a] += r["type_weighted"]; deg_n[b] += r["type_weighted"]
    nodes_all = sorted(set(deg_m) | set(deg_n))
    res["degree_spearman"] = round(float(spearmanr(
        [deg_m[n] for n in nodes_all], [deg_n[n] for n in nodes_all]).correlation), 4)
    g_m = rel18.graph_from_rows(rows_main, "relation_strength", nodes_all)
    g_n = rel18.graph_from_rows(rows_ns, "relation_strength", nodes_all)
    lab_m, k_m, _ = rel18.louvain(g_m, 1.0, rel18.RANDOM_SEED)
    lab_n, k_n, _ = rel18.louvain(g_n, 1.0, rel18.RANDOM_SEED)
    res["louvain_ari"] = round(float(rel18.ari(lab_m, lab_n)), 4)
    res["n_comm_main"] = k_m
    res["n_comm_nosplit"] = k_n
    res["pairs_lost_names"] = [
        [names.get(a, a), names.get(b, b), round(rows_main[(a, b)]["type_weighted"], 2)]
        for (a, b) in res["pairs_lost"][:10]]
    del res["pairs_lost"]
    return res


# ---------------------------------------------------------------- 4. LLM 调用量

def llm_calls():
    dirs = [
        ("speaker_v32_batches", WIDE / "annotation" / "speaker_v32_batches"),
        ("speaker_v32_fix9", WIDE / "annotation" / "speaker_v32_fix9"),
        ("speaker_v32c_batches", ROOT / "data" / "continuation" / "annotation" / "speaker_v32c_batches"),
        ("recipient_v31_batches", WIDE / "annotation" / "recipient_v31_batches"),
        ("recipient_prod_batches", WIDE / "annotation" / "recipient_prod_batches"),
        ("recipient_v31_audit", WIDE / "annotation" / "recipient_v31_audit"),
        ("edge_polarity_batches", WIDE / "annotation" / "edge_polarity_batches"),
        ("llm_raw_batches", WIDE / "annotation" / "llm_raw_batches"),
    ]
    total, rows = 0, []
    for tag, d in dirs:
        n = 0
        if d.is_dir():
            patterns = [p for p in d.glob("out_*.json")]
            if tag == "speaker_v32_fix9":
                patterns += [p for p in [d / "out.json"] if p.is_file()]
                patterns = sorted(set(patterns))
            for f in patterns:
                try:
                    data = json.load(open(f, encoding="utf-8"))
                    n += len(data) if isinstance(data, list) else 1
                except Exception:
                    continue
            if tag == "llm_raw_batches":
                n = 0
                for f in sorted(d.glob("*.json")):
                    try:
                        data = json.load(open(f, encoding="utf-8"))
                        n += len(data) if isinstance(data, list) else 0
                    except Exception:
                        continue
        total += n
        rows.append({"batch_group": tag, "judgments": n})
    rows.append({"batch_group": "total_all_history", "judgments": total})
    return rows


def main():
    events = load_events()
    ids, names, scene_pairs, comment_jac, max_scene = bundle_inputs()
    out = {"meta": {"script": "38_gap_fill.py",
                    "events_person": len(events)}}
    out["measurement_error"] = measurement_error()
    g = rel18.graph_from_rows(
        rel18.build_pairs(events, names, scene_pairs, comment_jac, max_scene, 80),
        "relation_strength", ids)
    out["seed_stability"] = seed_stability(g, ids)
    out["split_sensitivity"] = split_sensitivity(
        events, names, scene_pairs, comment_jac, max_scene, ids)
    out["llm_calls"] = llm_calls()
    rel18.write_json(OUT, out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()