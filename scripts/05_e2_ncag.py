# -*- coding: utf-8 -*-
"""E2：NCAG 主实验

- 基础 NCAG：P_C - P_N（共同人物集合内百分位秩）
- 机会校正：正文互动/出场单元数；批语关注/可批注批语数
- 替代指标：介数中心性、Jaccard 投影度、提及总量
- 置换基线：整体置换 + 出场机会分层置换（1000次，固定种子）
- 回目区块重抽样：1000次
- 跨层边重合：共同边/各层独有/二值Jaccard/加权Jaccard
输出：results/e2/results_person.csv、permutation_summary.json、
      bootstrap_ci.csv、case_candidates.json、case_details.json、e2_summary.json
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import rankdata, spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, load_characters, read_csv, read_jsonl, write_csv, write_json,
    log_experiment, RANDOM_SEED,
)

E2 = RESULTS / "e2"
N_PERM = 1000


def pct(values):
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return v
    return (rankdata(v, method="average") - 1) / (len(v) - 1) * 100


def main():
    rng = np.random.default_rng(RANDOM_SEED)
    chars = load_characters()
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    rows = read_csv(RESULTS / "character_summary.csv")
    S = {r["character_id"]: r for r in rows}

    # 共同人物集合：两层都有非零数据
    common = [c["cid"] for c in chars
              if float(S[c["cid"]]["event_wdegree"]) > 0
              and float(S[c["cid"]]["comment_units"]) > 0]
    N = np.array([float(S[c]["event_wdegree"]) for c in common])
    C = np.array([float(S[c]["comment_units"]) for c in common])
    C_ment = np.array([float(S[c]["comment_mentions_total"]) for c in common])
    C_jac = np.array([float(S[c]["proj_jaccard_wdegree"]) for c in common])
    N_btw = np.array([float(S[c]["event_betweenness"]) for c in common])
    appear = np.array([float(S[c]["narrative_units_appeared"]) for c in common])
    comm_in_chaps = np.array([float(S[c]["comments_in_appeared_chapters"]) for c in common])

    P_N, P_C = pct(N), pct(C)
    ncag = P_C - P_N

    N_rate = N / np.maximum(appear, 1)
    C_rate = C / np.maximum(comm_in_chaps, 1)
    ncag_corr = pct(C_rate) - pct(N_rate)

    ncag_btw = P_C - pct(N_btw)
    ncag_jac = pct(C_jac) - P_N

    # 抽取免疫力：只用段落共现（无需事件动词/说话人）与只用对话事件两种叙述层口径
    cooc = np.array([float(S[c]["cooc_wdegree"]) for c in common])
    ncag_cooc = P_C - pct(cooc)
    dialog_w = defaultdict(float)
    for r in read_csv(DATA / "edges_narrative.csv"):
        if r["window_type"] == "book" and r["event_type"] == "對話":
            w = float(r["weight"])
            dialog_w[r["source"]] += w
            dialog_w[r["target"]] += w
    N_dialog = np.array([dialog_w.get(c, 0.0) for c in common])
    ncag_dialog = P_C - pct(N_dialog)

    rho_obs, p_obs = spearmanr(N, C)

    # ---------------- 置换基线 ----------------
    null_rho, null_max, null_min, null_corr_rho = [], [], [], []
    for _ in range(N_PERM):
        perm = rng.permutation(len(common))
        c_perm = C[perm]
        r, _ = spearmanr(N, c_perm)
        null_rho.append(r)
        pc = pct(c_perm)
        d = pc - P_N
        null_max.append(d.max())
        null_min.append(d.min())
        # 机会校正层也做置换（在率空间中交换对应不会改变率分布）
        c_rate_perm = C_rate[perm]
        r2, _ = spearmanr(N_rate, c_rate_perm)
        null_corr_rho.append(r2)
    null_rho = np.array(null_rho)
    null_max = np.array(null_max)
    null_min = np.array(null_min)
    null_corr_rho = np.array(null_corr_rho)

    p_rho = float(np.mean(np.abs(null_rho) >= abs(rho_obs)))
    p_corr = float(np.mean(np.abs(null_corr_rho) >= abs(spearmanr(N_rate, C_rate)[0])))
    p_max = float(np.mean(null_max >= ncag.max()))
    p_min = float(np.mean(null_min <= ncag.min()))

    # 分层置换：按正文出场章数三分位
    terciles = np.quantile(appear, [1 / 3, 2 / 3])
    strata = np.digitize(appear, terciles)
    null_rho_strat, null_corr_strat = [], []
    for _ in range(N_PERM):
        c_perm = C.copy()
        for s in np.unique(strata):
            idx = np.where(strata == s)[0]
            c_perm[idx] = C[rng.permutation(idx)]
        r, _ = spearmanr(N, c_perm)
        null_rho_strat.append(r)
        c_rate_perm = C_rate.copy()
        for s in np.unique(strata):
            idx = np.where(strata == s)[0]
            c_rate_perm[idx] = C_rate[rng.permutation(idx)]
        r2, _ = spearmanr(N_rate, c_rate_perm)
        null_corr_strat.append(r2)
    null_rho_strat = np.array(null_rho_strat)
    p_strat = float(np.mean(np.abs(null_rho_strat) >= abs(rho_obs)))
    p_strat_corr = float(np.mean(np.abs(null_corr_strat) >= abs(spearmanr(N_rate, C_rate)[0])))

    # ---------------- 回目区块重抽样 ----------------
    edges_ch = [r for r in read_csv(DATA / "edges_narrative.csv")
                if r["window_type"] == "chapter" and r["event_type"] == "ALL"]
    n_deg = np.zeros((len(common), 81))
    idx = {c: i for i, c in enumerate(common)}
    for r in edges_ch:
        ch = int(r["window_id"])
        w = int(r["weight"])
        if r["source"] in idx:
            n_deg[idx[r["source"]], ch] += w
        if r["target"] in idx:
            n_deg[idx[r["target"]], ch] += w
    c_deg = np.zeros((len(common), 81))
    for r in read_csv(DATA / "comment_incidence.csv"):
        if r["character_id"] in idx:
            c_deg[idx[r["character_id"]], int(r["chapter"])] += 1

    boot_rows = []
    boot_ncag = []
    boot_corr = []
    boot_rank_pos = np.zeros(len(common))
    boot_rank_neg = np.zeros(len(common))
    chapters = np.arange(1, 81)
    for _ in range(1000):
        samp = rng.choice(chapters, size=len(chapters), replace=True)
        cnt = Counter(samp.tolist())
        nv = np.array([sum(n_deg[i, ch] * cnt[ch] for ch in cnt) for i in range(len(common))])
        cv = np.array([sum(c_deg[i, ch] * cnt[ch] for ch in cnt) for i in range(len(common))])
        d = pct(cv) - pct(nv)
        boot_ncag.append(d)
        nr = nv / np.maximum(appear, 1)
        # 机会量的回目构成随重抽样变化，这里保持出场单元不变（近似），仅用于描述
        cr = cv / np.maximum(comm_in_chaps, 1)
        boot_corr.append(pct(cr) - pct(nr))
        order = np.argsort(-d)
        for rank_i in range(3):
            boot_rank_pos[order[rank_i]] += 1
        for rank_i in range(3):
            boot_rank_neg[order[-1 - rank_i]] += 1
    boot_ncag = np.array(boot_ncag)
    boot_corr = np.array(boot_corr)

    # ---------------- 人物结果表 ----------------
    person_rows = []
    for i, cid in enumerate(common):
        person_rows.append({
            "character_id": cid,
            "character": cid2name[cid],
            "N_event_wdegree": round(float(N[i]), 2),
            "N_betweenness": round(float(N_btw[i]), 6),
            "N_units_appeared": int(appear[i]),
            "N_rate": round(float(N_rate[i]), 4),
            "C_comment_units": int(C[i]),
            "C_mentions_total": int(C_ment[i]),
            "C_rate": round(float(C_rate[i]), 5),
            "C_jaccard_wdegree": round(float(C_jac[i]), 4),
            "N_cooc_wdegree": round(float(cooc[i]), 4),
            "N_dialog_wdegree": round(float(N_dialog[i]), 4),
            "P_N": round(float(P_N[i]), 2),
            "P_C": round(float(P_C[i]), 2),
            "NCAG": round(float(ncag[i]), 2),
            "NCAG_corrected": round(float(ncag_corr[i]), 2),
            "NCAG_betweenness": round(float(ncag_btw[i]), 2),
            "NCAG_jaccard": round(float(ncag_jac[i]), 2),
            "NCAG_cooc": round(float(ncag_cooc[i]), 2),
            "NCAG_dialog": round(float(ncag_dialog[i]), 2),
            "boot_ncag_mean": round(float(boot_ncag[:, i].mean()), 2),
            "boot_ncag_sd": round(float(boot_ncag[:, i].std()), 2),
            "boot_ncag_lo": round(float(np.quantile(boot_ncag[:, i], 0.025)), 2),
            "boot_ncag_hi": round(float(np.quantile(boot_ncag[:, i], 0.975)), 2),
            "boot_top3_pos": int(boot_rank_pos[i]),
            "boot_top3_neg": int(boot_rank_neg[i]),
        })
    person_rows.sort(key=lambda r: r["NCAG"], reverse=True)
    write_csv(E2 / "results_person.csv", person_rows, list(person_rows[0].keys()))

    # ---------------- 稳定性相关 ----------------
    def sp(a, b):
        r, p = spearmanr(a, b)
        return round(float(r), 4)

    stability = {
        "NCAG_vs_corrected": sp(ncag, ncag_corr),
        "NCAG_vs_betweenness": sp(ncag, ncag_btw),
        "NCAG_vs_jaccard": sp(ncag, ncag_jac),
        "NCAG_vs_cooc": sp(ncag, ncag_cooc),
        "NCAG_vs_dialog": sp(ncag, ncag_dialog),
        "N_event_vs_cooc": sp(N, cooc),
        "N_event_vs_dialog": sp(N, N_dialog),
        "P_N_vs_betweenness_pct": sp(P_N, pct(N_btw)),
        "top3_pos_overlap_corrected": len(set(np.argsort(-ncag)[:3]) & set(np.argsort(-ncag_corr)[:3])),
        "top3_neg_overlap_corrected": len(set(np.argsort(ncag)[:3]) & set(np.argsort(ncag_corr)[:3])),
        "top3_pos_overlap_cooc": len(set(np.argsort(-ncag)[:3]) & set(np.argsort(-ncag_cooc)[:3])),
        "top3_neg_overlap_cooc": len(set(np.argsort(ncag)[:3]) & set(np.argsort(ncag_cooc)[:3])),
        "top3_pos_overlap_dialog": len(set(np.argsort(-ncag)[:3]) & set(np.argsort(-ncag_dialog)[:3])),
        "top3_neg_overlap_dialog": len(set(np.argsort(ncag)[:3]) & set(np.argsort(ncag_dialog)[:3])),
    }

    # ---------------- 跨层边重合 ----------------
    def edge_set(path):
        return {(r["source"], r["target"]) for r in read_csv(path)}

    N_edges = {(r["source"], r["target"]) for r in read_csv(DATA / "edges_narrative.csv")
               if r["window_type"] == "book" and r["event_type"] == "ALL"}
    C_edges_dir = edge_set(DATA / "proj_direct.csv")
    C_edges_jac = edge_set(DATA / "proj_jaccard.csv")
    common_set = set(common)
    N_edges = {e for e in N_edges if e[0] in common_set and e[1] in common_set}

    def compare_sets(A, B):
        inter = A & B
        union = A | B
        return {
            "common": len(inter),
            "only_narrative": len(A - B),
            "only_critical": len(B - A),
            "binary_jaccard": round(len(inter) / len(union), 4) if union else None,
        }

    overlap = {
        "narrative_vs_direct": compare_sets(N_edges, C_edges_dir),
        "narrative_vs_jaccard": compare_sets(N_edges, C_edges_jac),
        "direct_vs_jaccard": compare_sets(C_edges_dir, C_edges_jac),
    }

    # edges_narrative.csv 含多窗口，需单独处理 book 层
    wa = {}
    for r in read_csv(DATA / "edges_narrative.csv"):
        if r["window_type"] == "book" and r["event_type"] == "ALL":
            wa[(r["source"], r["target"])] = float(r["weight"])
    wb = {(r["source"], r["target"]): float(r["weight"])
          for r in read_csv(DATA / "proj_direct.csv")}
    wc = {(r["source"], r["target"]): float(r["weight"])
          for r in read_csv(DATA / "proj_jaccard.csv")}

    def wj(wa, wb):
        keys = set(wa) & set(wb)
        # 加权 Jaccard 只在共同边上比较强度：sum min / sum max
        ma = max(wa.values()) if wa else 1
        mb = max(wb.values()) if wb else 1
        num = sum(min(wa[k] / ma, wb[k] / mb) for k in keys)
        den = sum(max(wa[k] / ma, wb[k] / mb) for k in keys)
        return round(num / den, 4) if den else None

    weighted_overlap = {
        "weighted_jaccard_common_support_narrative_vs_direct": wj(wa, wb),
        "weighted_jaccard_common_support_narrative_vs_jaccard": wj(wa, wc),
    }

    # ---------------- 案例候选与细节 ----------------
    order_pos = np.argsort(-ncag)
    order_neg = np.argsort(ncag)
    near_zero = [i for i in np.argsort(np.abs(ncag)) if i not in order_pos[:3]
                 and i not in order_neg[:3]][:3]
    case_ids = {
        "high_positive": [common[i] for i in order_pos[:3]],
        "high_negative": [common[i] for i in order_neg[:3]],
        "near_zero": [common[i] for i in near_zero],
    }
    write_json(E2 / "case_candidates.json", case_ids)

    incidence = read_csv(DATA / "comment_incidence.csv")
    comments = {c["comment_id"]: c for c in read_jsonl(DATA / "comment_units.jsonl")}
    events_by_char = defaultdict(list)
    for e in read_jsonl(DATA / "events.jsonl"):
        events_by_char[e["actor"]].append(e)
        if e["recipient"] != e["actor"]:
            events_by_char[e["recipient"]].append(e)

    case_details = {}
    for label, ids in case_ids.items():
        case_details[label] = []
        for cid in ids:
            c_comments = [comments[r["comment_id"]] for r in incidence
                          if r["character_id"] == cid]
            c_comments.sort(key=lambda c: (-len(c["anchor_text"]), c["comment_id"]))
            sample_comments = [{
                "comment_id": c["comment_id"],
                "chapter": c["chapter"],
                "version": c["version"],
                "position": c["position"],
                "comment": c["comment"],
                "anchor_text": c["anchor_text"][:80],
            } for c in c_comments[:12]]
            evs = events_by_char.get(cid, [])
            ev_by_chap = Counter(e["chapter"] for e in evs)
            ev_by_type = Counter(e["event_type"] for e in evs)
            case_details[label].append({
                "character_id": cid,
                "character": cid2name[cid],
                "N": float(S[cid]["event_wdegree"]),
                "C": int(S[cid]["comment_units"]),
                "NCAG": round(float(ncag[common.index(cid)]), 2),
                "NCAG_corrected": round(float(ncag_corr[common.index(cid)]), 2),
                "NCAG_cooc": round(float(ncag_cooc[common.index(cid)]), 2),
                "NCAG_dialog": round(float(ncag_dialog[common.index(cid)]), 2),
                "events_by_chapter": dict(sorted(ev_by_chap.items())),
                "events_by_type": dict(ev_by_type),
                "comment_chapters": dict(sorted(Counter(c["chapter"] for c in c_comments).items())),
                "sample_comments": sample_comments,
            })
    write_json(E2 / "case_details.json", case_details)

    # ---------------- 摘要 ----------------
    summary = {
        "common_set_size": len(common),
        "spearman_N_C_observed": round(float(rho_obs), 4),
        "p_two_sided": p_rho,
        "p_corrected": p_corr,
        "p_stratified": p_strat,
        "p_stratified_corrected": p_strat_corr,
        "null_spearman_mean": round(float(null_rho.mean()), 4),
        "null_spearman_sd": round(float(null_rho.std()), 4),
        "null_spearman_q025": round(float(np.quantile(null_rho, 0.025)), 4),
        "null_spearman_q975": round(float(np.quantile(null_rho, 0.975)), 4),
        "observed_max_ncag": round(float(ncag.max()), 2),
        "observed_max_character": cid2name[common[int(order_pos[0])]],
        "p_max_ncag": p_max,
        "observed_min_ncag": round(float(ncag.min()), 2),
        "observed_min_character": cid2name[common[int(order_neg[0])]],
        "p_min_ncag": p_min,
        "stability": stability,
        "edge_overlap": overlap,
        "weighted_overlap": weighted_overlap,
        "n_perm": N_PERM,
        "n_bootstrap": 1000,
        "seed": RANDOM_SEED,
    }
    write_json(E2 / "e2_summary.json", summary)
    write_json(E2 / "permutation_distributions.json", {
        "null_spearman": [round(float(x), 4) for x in null_rho],
        "null_max_ncag": [round(float(x), 2) for x in null_max],
        "null_min_ncag": [round(float(x), 2) for x in null_min],
        "null_spearman_stratified": [round(float(x), 4) for x in null_rho_strat],
    })
    log_experiment("05_e2_ncag.py", "E2", {"n_perm": N_PERM, "seed": RANDOM_SEED},
                   len(common), "E2 NCAG主实验")
    print("共同人物:", len(common), "| Spearman N-C:", round(float(rho_obs), 4),
          "| p=", p_rho, "| 分层p=", p_strat)
    print("NCAG max/min:", summary["observed_max_character"], ncag.max(),
          "/", summary["observed_min_character"], ncag.min(),
          "| p:", round(p_max, 4), round(p_min, 4))
    print("稳定性:", stability)
    print("跨层边重合:", overlap)


if __name__ == "__main__":
    main()
