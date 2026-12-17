# -*- coding: utf-8 -*-
"""MGKS：多阶图谱的 Koopman–谱系动力学

在宽口径（80 人 / 7,238 二元事件 / 124 场景超边）之上，做三层计算：

1. 宽口径 NCAG（复刻核心 E2 口径）
   N=正文事件加权度，C=脂批提及批语数；机会校正用出场单元 / 可批注批语数；
   1,000 次整体置换 + 分层置换 + 1,000 次回目区块 bootstrap。

2. 多阶 Koopman（DMD）
   每回状态 = 80 人 × 3 节点特征（活跃、伙伴、场景参与）
            + 训练段 top120 边对 × 1 边特征
            + 9 类场景计数 + 场景总数 + 参与总数 = 371 维；
   为抑制单回事件稀疏噪声，状态按 7 回滚动窗口聚合（因果，仅用当前与过去回目）；
   80 个快照，rank 由内层回测在 4/8/12/16 中选择；
   严格回测：边词表、μ/σ、rank 全部只用训练段估计，测试段不回流；
   1–70→71–80、1–60→61–80、1–50→51–60 三段；对照 persistence / mean / AR(1)；
   前后半部状态子空间主角；第 60 回截断的 61–70 回回溯检验（retrodiction）。

3. 谱系双通道
   正文 book 层归一化邻接的 heat-kernel 多尺度中心性（t=0.5…32）；
   对 log1p(出场机会) 残差化后取百分位，构造 spectral NCAG；
   与脂批注意力的尺度对齐曲线、扩散距离—批语 Jaccard 距离 Mantel 检验。

3b. 超图原生谱
   场景超边上的周氏归一化超图拉普拉斯热核，与同批超边的团扩张图对照；
   9,999 次 Mantel + 偏 Mantel（控制出场机会），BH 校正。

4. 反事实
   在第 70 回用严格 1–70 模型对干预前活跃且 |NCAG| 最大的 8 人
   与 9 类场景做“原始计数置零”干预，DMD 前推 10 回；
   同时报告“均值干预（z=0）”对照；200 次安慰剂随机维度置换给出经验分位。

输出：
  results/wide/ncag_wide.csv
  results/wide/ncag_summary_wide.json
  results/wide/permutation_distributions_wide.json
  results/wide/mgks_results.json
  results/wide/mgks_bundle.json         （供 HTML 单文件嵌入）
"""
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import rankdata, spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, RANDOM_SEED, load_characters, read_csv, read_jsonl,
    write_csv, write_json, log_experiment,
)

WIDE = DATA / "wide"
WRES = RESULTS / "wide"
N_PERM = 1000
N_BOOT = 1000
N_PLACEBO = 200
RANK = 16
STATE_WINDOW = 7
SCALES = [0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0]
SCENE_TYPES = ["宴飲/聚會", "責罰/管束", "疾病/醫治", "出行/離別", "死亡/喪葬",
               "省親/典禮", "婚配/提親", "詩社/創作", "偷竊/欺騙"]
SCENE_SHORT = ["宴飲", "責罰", "疾病", "出行", "喪葬", "典禮", "婚配", "詩社", "偷竊"]


def pct(values):
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return v
    if len(v) == 1:
        return np.array([50.0])
    return (rankdata(v, method="average") - 1) / (len(v) - 1) * 100


def rank_corr(a, b):
    ra = rankdata(a)
    rb = rankdata(b)
    return float(np.corrcoef(ra, rb)[0, 1])


def _hist(values, bins=24):
    v = np.asarray(values, dtype=float)
    lo, hi = float(v.min()), float(v.max())
    if hi <= lo:
        hi = lo + 1e-9
    counts, edges = np.histogram(v, bins=bins, range=(lo, hi))
    return {
        "lo": round(lo, 4), "hi": round(hi, 4),
        "counts": [int(x) for x in counts],
        "edges": [round(float(x), 4) for x in edges],
    }


# ------------------------------------------------------------------ 宽口径 NCAG

def wide_ncag(chars, S):
    cids = [c["cid"] for c in chars]
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    common = [cid for cid in cids
              if float(S[cid]["event_wdegree"]) > 0
              and float(S[cid]["comment_units"]) > 0]
    n = len(common)
    idx = {cid: i for i, cid in enumerate(common)}

    N = np.array([float(S[c]["event_wdegree"]) for c in common])
    C = np.array([float(S[c]["comment_units"]) for c in common])
    N_btw = np.array([float(S[c]["event_betweenness"]) for c in common])
    C_jac = np.array([float(S[c]["proj_jaccard_wdegree"]) for c in common])
    appear = np.array([float(S[c]["narrative_units_appeared"]) for c in common])
    comm_in_chaps = np.array([float(S[c]["comments_in_appeared_chapters"]) for c in common])
    C_ment = np.array([float(S[c]["comment_mentions_total"]) for c in common])

    # 段落共现度（与核心层同口径：同段人物两两计数）
    cooc = np.zeros((len(cids), len(cids)))
    ci = {cid: i for i, cid in enumerate(cids)}
    for u in read_jsonl(WIDE / "text_units_wide.jsonl"):
        present = sorted({ci[c] for c in u["mentions"] if c in ci})
        for a in range(len(present)):
            for b in range(a + 1, len(present)):
                cooc[present[a], present[b]] += 1
                cooc[present[b], present[a]] += 1
    cooc_w = np.array([cooc[ci[c]].sum() for c in common])

    # 纯对话事件度
    dialog_w = defaultdict(float)
    for r in read_csv(WIDE / "edges_narrative_wide.csv"):
        if r["window_type"] == "book" and r["event_type"] == "對話":
            w = float(r["weight"])
            dialog_w[r["source"]] += w
            dialog_w[r["target"]] += w
    N_dialog = np.array([dialog_w.get(c, 0.0) for c in common])

    P_N, P_C = pct(N), pct(C)
    ncag = P_C - P_N
    N_rate = N / np.maximum(appear, 1)
    C_rate = C / np.maximum(comm_in_chaps, 1)
    ncag_corr = pct(C_rate) - pct(N_rate)
    ncag_btw = P_C - pct(N_btw)
    ncag_jac = pct(C_jac) - P_N
    ncag_cooc = P_C - pct(cooc_w)
    ncag_dialog = P_C - pct(N_dialog)

    rho_obs = rank_corr(N, C)
    rN, rC = rankdata(N), rankdata(C)

    rng = np.random.default_rng(RANDOM_SEED)
    null_rho, null_max, null_min, null_corr = [], [], [], []
    rN_rate, rC_rate = rankdata(N_rate), rankdata(C_rate)
    rho_corr_obs = rank_corr(N_rate, C_rate)
    for _ in range(N_PERM):
        perm = rng.permutation(n)
        c_perm = C[perm]
        null_rho.append(float(np.corrcoef(rN, rC[perm])[0, 1]))
        d = pct(c_perm) - P_N
        null_max.append(float(d.max()))
        null_min.append(float(d.min()))
        null_corr.append(float(np.corrcoef(rN_rate, rC_rate[perm])[0, 1]))
    null_rho = np.array(null_rho)
    null_max = np.array(null_max)
    null_min = np.array(null_min)
    null_corr = np.array(null_corr)

    p_rho = float(np.mean(np.abs(null_rho) >= abs(rho_obs)))
    p_corr = float(np.mean(np.abs(null_corr) >= abs(rho_corr_obs)))
    p_max = float(np.mean(null_max >= ncag.max()))
    p_min = float(np.mean(null_min <= ncag.min()))

    # 出场机会分层置换：按出场章数三分位
    terciles = np.quantile(appear, [1 / 3, 2 / 3])
    strata = np.digitize(appear, terciles)
    null_strat, null_strat_corr = [], []
    for _ in range(N_PERM):
        c_perm = C.copy()
        cr_perm = C_rate.copy()
        for s in np.unique(strata):
            ids = np.where(strata == s)[0]
            c_perm[ids] = C[rng.permutation(ids)]
            cr_perm[ids] = C_rate[rng.permutation(ids)]
        null_strat.append(float(np.corrcoef(rN, rankdata(c_perm))[0, 1]))
        null_strat_corr.append(float(np.corrcoef(rN_rate, rankdata(cr_perm))[0, 1]))
    null_strat = np.array(null_strat)
    null_strat_corr = np.array(null_strat_corr)
    p_strat = float(np.mean(np.abs(null_strat) >= abs(rho_obs)))
    p_strat_corr = float(np.mean(np.abs(null_strat_corr) >= abs(rho_corr_obs)))

    # 回目区块 bootstrap
    n_deg = np.zeros((n, 81))
    c_deg = np.zeros((n, 81))
    for r in read_csv(WIDE / "edges_narrative_wide.csv"):
        if r["window_type"] != "chapter" or r["event_type"] != "ALL":
            continue
        ch = int(r["window_id"])
        w = float(r["weight"])
        if r["source"] in idx:
            n_deg[idx[r["source"]], ch] += w
        if r["target"] in idx:
            n_deg[idx[r["target"]], ch] += w
    for r in read_csv(WIDE / "comment_incidence_wide.csv"):
        if r["character_id"] in idx:
            c_deg[idx[r["character_id"]], int(r["chapter"])] += 1

    chapters = np.arange(1, 81)
    boot_ncag = np.zeros((N_BOOT, n))
    boot_corr = np.zeros((N_BOOT, n))
    boot_pos = np.zeros(n)
    boot_neg = np.zeros(n)
    for b in range(N_BOOT):
        samp = rng.choice(chapters, size=len(chapters), replace=True)
        cnt = np.bincount(samp, minlength=81).astype(float)
        nv = n_deg @ cnt
        cv = c_deg @ cnt
        d = pct(cv) - pct(nv)
        boot_ncag[b] = d
        nr = nv / np.maximum(appear, 1)
        cr = cv / np.maximum(comm_in_chaps, 1)
        boot_corr[b] = pct(cr) - pct(nr)
        order = np.argsort(-d)
        boot_pos[order[:3]] += 1
        boot_neg[order[-3:]] += 1

    person_rows = []
    for i, cid in enumerate(common):
        person_rows.append({
            "character_id": cid,
            "character": cid2name[cid],
            "tier": S[cid]["tier"],
            "N_event_wdegree": round(float(N[i]), 2),
            "N_betweenness": round(float(N_btw[i]), 6),
            "N_units_appeared": int(appear[i]),
            "N_rate": round(float(N_rate[i]), 4),
            "C_comment_units": int(C[i]),
            "C_mentions_total": int(C_ment[i]),
            "C_rate": round(float(C_rate[i]), 5),
            "C_jaccard_wdegree": round(float(C_jac[i]), 4),
            "N_cooc_wdegree": round(float(cooc_w[i]), 2),
            "N_dialog_wdegree": round(float(N_dialog[i]), 2),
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
            "boot_top3_pos": int(boot_pos[i]),
            "boot_top3_neg": int(boot_neg[i]),
        })
    person_rows.sort(key=lambda r: r["NCAG"], reverse=True)
    write_csv(WRES / "ncag_wide.csv", person_rows, list(person_rows[0].keys()))

    def sp(a, b):
        r, _ = spearmanr(a, b)
        return round(float(r), 4)

    stability = {
        "NCAG_vs_corrected": sp(ncag, ncag_corr),
        "NCAG_vs_betweenness": sp(ncag, ncag_btw),
        "NCAG_vs_jaccard": sp(ncag, ncag_jac),
        "NCAG_vs_cooc": sp(ncag, ncag_cooc),
        "NCAG_vs_dialog": sp(ncag, ncag_dialog),
        "N_event_vs_cooc": sp(N, cooc_w),
        "N_event_vs_dialog": sp(N, N_dialog),
        "P_N_vs_betweenness_pct": sp(P_N, pct(N_btw)),
        "top3_pos_overlap_corrected": len(set(np.argsort(-ncag)[:3]) & set(np.argsort(-ncag_corr)[:3])),
        "top3_neg_overlap_corrected": len(set(np.argsort(ncag)[:3]) & set(np.argsort(ncag_corr)[:3])),
        "top3_pos_overlap_cooc": len(set(np.argsort(-ncag)[:3]) & set(np.argsort(-ncag_cooc)[:3])),
        "top3_neg_overlap_cooc": len(set(np.argsort(ncag)[:3]) & set(np.argsort(ncag_cooc)[:3])),
        "top3_pos_overlap_dialog": len(set(np.argsort(-ncag)[:3]) & set(np.argsort(-ncag_dialog)[:3])),
        "top3_neg_overlap_dialog": len(set(np.argsort(ncag)[:3]) & set(np.argsort(ncag_dialog)[:3])),
    }

    summary = {
        "common_set_size": n,
        "common_set": common,
        "comment_isolates": [cid for cid in cids if float(S[cid]["comment_units"]) == 0],
        "narrative_isolates": [cid for cid in cids if float(S[cid]["event_wdegree"]) == 0],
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
        "observed_max_character": cid2name[common[int(np.argmax(ncag))]],
        "p_max_ncag": p_max,
        "observed_min_ncag": round(float(ncag.min()), 2),
        "observed_min_character": cid2name[common[int(np.argmin(ncag))]],
        "p_min_ncag": p_min,
        "stability": stability,
        "n_perm": N_PERM,
        "n_bootstrap": N_BOOT,
        "seed": RANDOM_SEED,
    }
    write_json(WRES / "ncag_summary_wide.json", summary)
    write_json(WRES / "permutation_distributions_wide.json", {
        "null_spearman": [round(float(x), 4) for x in null_rho],
        "null_max_ncag": [round(float(x), 2) for x in null_max],
        "null_min_ncag": [round(float(x), 2) for x in null_min],
        "null_spearman_stratified": [round(float(x), 4) for x in null_strat],
    })

    arrays = {
        "common": common, "N": N, "C": C, "N_rate": N_rate, "C_rate": C_rate,
        "ncag": ncag, "ncag_corr": ncag_corr, "P_N": P_N, "P_C": P_C,
        "appear": appear, "comm_in_chaps": comm_in_chaps,
        "cooc_w": cooc_w, "N_dialog": N_dialog, "C_ment": C_ment,
        "ncag_btw": ncag_btw, "ncag_jac": ncag_jac, "ncag_cooc": ncag_cooc,
        "ncag_dialog": ncag_dialog, "boot_ncag": boot_ncag,
        "boot_corr": boot_corr, "null_rho": null_rho, "null_max": null_max,
        "null_min": null_min, "null_strat": null_strat, "p": {
            "rho": p_rho, "corr": p_corr, "max": p_max, "min": p_min,
            "strat": p_strat, "strat_corr": p_strat_corr,
        },
    }
    return summary, person_rows, arrays


# ------------------------------------------------------------------ 状态构造

def build_pair_vocab(events, k=120):
    """仅用给定事件集（回测时=训练回）构造边词表，避免未来边泄漏。"""
    pair_w = Counter()
    for e in events:
        a, b = sorted((e["actor"], e["recipient"]))
        if a != b:
            pair_w[(a, b)] += 1
    return [p for p, _ in pair_w.most_common(k)]


def standardize(train, apply_to=None):
    """μ/σ 只从 train 估计；apply_to 用同一变换，避免全样本标准化泄漏。"""
    mu = train.mean(axis=1, keepdims=True)
    sd = train.std(axis=1, keepdims=True)
    # 方差下限 + Winsorize：抑制末回新人物单点爆发对 SVD/DMD 的支配
    sd = np.maximum(sd, 0.30)
    sd[sd < 1e-9] = 1.0
    ztr = np.clip((train - mu) / sd, -2.5, 2.5)
    if apply_to is None:
        return ztr, mu, sd
    return np.clip((apply_to - mu) / sd, -2.5, 2.5), mu, sd


def build_state(chars, events, scenes, cid2name, vocab=None):
    cids = [c["cid"] for c in chars]
    n = len(cids)
    idx = {cid: i for i, cid in enumerate(cids)}
    T = 80
    if vocab is None:
        vocab = build_pair_vocab(events)

    act = np.zeros((n, T))
    partner_sets = [defaultdict(set) for _ in range(T)]
    for e in events:
        ch = int(e["chapter"]) - 1
        if not (0 <= ch < T):
            continue
        a, b = e["actor"], e["recipient"]
        if a in idx:
            act[idx[a], ch] += 1
            if b in idx and b != a:
                partner_sets[ch][a].add(b)
        if b in idx:
            act[idx[b], ch] += 1
            if a in idx and a != b:
                partner_sets[ch][b].add(a)
    partner = np.zeros((n, T))
    for t, d in enumerate(partner_sets):
        for cid, s in d.items():
            partner[idx[cid], t] = len(s)

    scene_part = np.zeros((n, T))
    for sc in scenes:
        ch = int(sc["chapter"]) - 1
        if not (0 <= ch < T):
            continue
        for cid in sc["participants"]:
            if cid in idx:
                scene_part[idx[cid], ch] += 1

    # 全书边词表 top120（若传入 vocab 则复用，供严格回测）
    edge_counts = np.zeros((len(vocab), T))
    pair_index = {p: i for i, p in enumerate(vocab)}
    for e in events:
        a, b = sorted((e["actor"], e["recipient"]))
        p = (a, b)
        if p in pair_index:
            edge_counts[pair_index[p], int(e["chapter"]) - 1] += 1

    scene_type_counts = np.zeros((len(SCENE_TYPES), T))
    scene_total = np.zeros(T)
    scene_parts_total = np.zeros(T)
    for sc in scenes:
        ch = int(sc["chapter"]) - 1
        if not (0 <= ch < T):
            continue
        if sc["scene_type"] in SCENE_TYPES:
            scene_type_counts[SCENE_TYPES.index(sc["scene_type"]), ch] += 1
        scene_total[ch] += 1
        scene_parts_total[ch] += int(sc["n_participants"])

    node = np.zeros((3 * n, T))
    node[0::3] = act
    node[1::3] = partner
    node[2::3] = scene_part
    edge = edge_counts
    scene = np.vstack([scene_type_counts, scene_total[None, :], scene_parts_total[None, :]])
    X_raw = np.vstack([node, edge, scene])

    def trailing(a, w):
        out = np.zeros_like(a, dtype=float)
        for t in range(a.shape[1]):
            out[:, t] = a[:, max(0, t - w + 1):t + 1].sum(axis=1)
        return out

    X = np.log1p(trailing(X_raw, STATE_WINDOW))
    labels = []
    for cid in cids:
        for feat in ("活躍", "夥伴", "場景"):
            labels.append(f"{cid2name[cid]}·{feat}")
    for a, b in vocab:
        labels.append(f"{cid2name[a]}—{cid2name[b]}")
    for st in SCENE_TYPES:
        labels.append(f"場景·{st}")
    labels += ["場景·總數", "場景·參與總數"]

    return {
        "cids": cids, "cid2name": cid2name, "idx": idx,
        "act": act, "partner": partner, "scene_part": scene_part,
        "vocab": vocab, "edge_counts": edge_counts,
        "scene_type_counts": scene_type_counts,
        "scene_total": scene_total, "scene_parts_total": scene_parts_total,
        "X_raw": X_raw, "X": X, "labels": labels,
        "node_dims": 3 * n, "edge_dims": 3 * n + len(vocab), "n_dims": X.shape[0],
        "state_window": STATE_WINDOW,
    }


# ------------------------------------------------------------------ DMD

def fit_dmd(Z, rank=RANK):
    X1, X2 = Z[:, :-1], Z[:, 1:]
    U, s, Vt = np.linalg.svd(X1, full_matrices=False)
    r = min(rank, len(s))
    Ur, sr, Vr = U[:, :r], s[:r], Vt[:r].T
    Atilde = Ur.T @ X2 @ Vr @ np.diag(1.0 / sr)
    lam, W = np.linalg.eig(Atilde)
    Phi = X2 @ Vr @ np.diag(1.0 / sr) @ W
    b = np.linalg.lstsq(Phi, Z[:, 0], rcond=None)[0]
    order = np.argsort(-np.abs(b))
    lam, W, Phi, b = lam[order], W[:, order], Phi[:, order], b[order]
    return {
        "lam": lam, "W": W, "Phi": Phi, "b": b,
        "rank": r, "singular_values": s[:r],
        "Atilde": Atilde,
    }


def dmd_reconstruct(model, steps):
    t = np.arange(steps)
    return np.real(model["Phi"] @ (model["b"][:, None] * model["lam"][:, None] ** t))


def dmd_forecast(model, x0, steps):
    """从给定初值拟合模态振幅后再前推，保证预测轨迹与 x0 对齐。"""
    b0 = np.linalg.lstsq(model["Phi"], x0, rcond=None)[0]
    t = np.arange(1, steps + 1)
    return np.real(model["Phi"] @ (b0[:, None] * model["lam"][:, None] ** t))


def block_metrics(pred, true, mean_base, slices):
    out = {}
    for name, sl in slices.items():
        p, q = pred[sl], true[sl]
        sse = float(np.sum((p - q) ** 2))
        ssm = float(np.sum((q - mean_base[sl]) ** 2))
        out[name] = {
            "rmse": round(math.sqrt(sse / p.size), 5),
            "r2": round(1 - sse / ssm, 5) if ssm > 0 else None,
        }
    return out


def ar1_forecast(train, x0, steps):
    d = train.shape[0]
    a = np.zeros(d)
    c = np.zeros(d)
    for i in range(d):
        prev = train[i, :-1]
        nxt = train[i, 1:]
        A = np.column_stack([prev, np.ones_like(prev)])
        coef = np.linalg.lstsq(A, nxt, rcond=None)[0]
        a[i], c[i] = coef
    # 稳定化：单维 AR(1) 在短训练段可能估计出 |a|>1 的爆炸系数
    a = np.clip(a, -0.999, 0.999)
    pred = np.zeros((d, steps))
    x = x0.copy()
    for h in range(steps):
        x = a * x + c
        pred[:, h] = x
    return pred


def select_rank_inner(Z_train, inner_horizon, rank_grid):
    """内层回测选 rank：只用训练段末尾的 inner_horizon 回做验证。"""
    ic = Z_train.shape[1] - inner_horizon
    if ic < 10:
        return RANK, {"inner_train_end": ic, "grid": [], "rmse": {}, "chosen": RANK}
    Zin, Zval = Z_train[:, :ic], Z_train[:, ic:]
    scores = {}
    for r in rank_grid:
        if r >= min(Zin.shape[0], Zin.shape[1]):
            continue
        model = fit_dmd(Zin, rank=r)
        pred = dmd_forecast(model, Zin[:, -1], Zval.shape[1])
        scores[int(r)] = round(math.sqrt(float(np.mean((pred - Zval) ** 2))), 5)
    chosen = min(scores, key=scores.get) if scores else RANK
    return chosen, {"inner_train_end": ic, "grid": list(scores),
                    "rmse": scores, "chosen": chosen}


def _backtest_core(Ztr, Zte, state, model, cut, horizon_name, extra=None):
    x0 = Ztr[:, -1]
    steps = Zte.shape[1]
    preds = {
        "DMD": dmd_forecast(model, x0, steps),
        "persistence": np.repeat(x0[:, None], steps, axis=1),
        "mean": np.repeat(Ztr.mean(axis=1)[:, None], steps, axis=1),
        "AR1": ar1_forecast(Ztr, x0, steps),
    }
    mean_base = Ztr.mean(axis=1)[:, None]
    slices = {
        "all": np.s_[:],
        "node": np.s_[:state["node_dims"]],
        "edge": np.s_[state["node_dims"]:state["edge_dims"]],
        "scene": np.s_[state["edge_dims"]:],
    }
    result = {"name": horizon_name, "train_end": cut, "test_steps": steps,
              "rank": model["rank"]}
    if extra:
        result.update(extra)
    for name, pred in preds.items():
        result[name] = block_metrics(pred, Zte, mean_base, slices)
        horizon_rmse = []
        for h in range(steps):
            horizon_rmse.append(round(math.sqrt(float(np.mean((pred[:, h] - Zte[:, h]) ** 2))), 4))
        result[name]["horizon_rmse"] = horizon_rmse
    base = result["persistence"]["all"]["rmse"]
    for name in preds:
        result[name]["rmse_vs_persistence"] = round(
            1 - result[name]["all"]["rmse"] / base, 4) if base else None
    result["eigen_abs_max"] = round(float(np.max(np.abs(model["lam"]))), 4)
    result["eigen_stable_count"] = int(np.sum(np.abs(model["lam"]) <= 1.0))
    result["AR1_stabilized"] = True
    return result


def strict_backtest(chars, events, scenes, cid2name, cut, horizon_name,
                    inner_horizon=10, rank_grid=(4, 8, 12, 16)):
    """严格回测：边词表、μ/σ、rank 全部只用训练段估计。

    - 边词表：训练回（chapter<=cut）上的 top120 人物对；测试期新边不进入状态。
    - 标准化：μ/σ 从训练段快照估计，原样应用到测试段。
    - rank：训练段内部再切一次（cut-inner_horizon → cut）选择。
    - 测试段快照的 7 回滚动窗口仍可包含训练回事件，符合"上线时已知近 7 回"的设定。
    """
    train_events = [e for e in events if int(e["chapter"]) <= cut]
    vocab = build_pair_vocab(train_events)
    st = build_state(chars, events, scenes, cid2name, vocab=vocab)
    Ztr, mu, sd = standardize(st["X"][:, :cut])
    Zte, _, _ = standardize(st["X"][:, :cut], st["X"][:, cut:])
    rank, rank_info = select_rank_inner(Ztr, inner_horizon, list(rank_grid))
    model = fit_dmd(Ztr, rank=rank)
    extra = {
        "strict": True,
        "train_only_vocab": len(vocab),
        "train_only_mu_sd": True,
        "rank_selection": rank_info,
    }
    return _backtest_core(Ztr, Zte, st, model, cut, horizon_name, extra), model


def backtest_leaky(Z, state, cut, horizon_name):
    """旧版（含泄漏）回测：全样本词表/μ/σ + 固定 rank，仅用于对照诊断。"""
    train, test = Z[:, :cut], Z[:, cut:]
    model = fit_dmd(train)
    return _backtest_core(train, test, state, model, cut, horizon_name,
                          {"strict": False, "leaky": True}), model


def subspace_drift(Z, state, k=RANK):
    A, B = Z[:, :40], Z[:, 40:]
    Ua = np.linalg.svd(A, full_matrices=False)[0][:, :k]
    Ub = np.linalg.svd(B, full_matrices=False)[0][:, :k]
    sv = np.linalg.svd(Ua.T @ Ub, compute_uv=False)
    angles = np.degrees(np.arccos(np.clip(sv, -1, 1)))
    return {
        "max_deg": round(float(angles.max()), 3),
        "mean_deg": round(float(angles.mean()), 3),
        "angles_deg": [round(float(x), 3) for x in angles],
        "rank": k,
    }


# ------------------------------------------------------------------ 谱系

def spectral_analysis(state, chars, S, common, P_C_support, C_support, A):
    cids, n = state["cids"], len(state["cids"])
    idx = state["idx"]
    deg = A.sum(axis=1)
    dinv = np.where(deg > 0, 1.0 / np.sqrt(np.maximum(deg, 1e-12)), 0.0)
    Sn = (dinv[:, None] * A) * dinv[None, :]
    lam, U = np.linalg.eigh(Sn)
    lam, U = lam[::-1], U[:, ::-1]
    keep = lam < 1 - 1e-8
    lam_k, U_k = lam[keep], U[:, keep]
    zero_nodes = deg <= 0
    support_mask = np.array([cid in set(common) for cid in cids])
    support_idx = np.where(support_mask)[0]
    appear_all = np.array([float(S[c]["narrative_units_appeared"]) for c in cids])
    lexp = np.log1p(appear_all)

    profiles, resid_profiles, ncag_profiles = [], [], []
    align_comment, align_pc = [], []
    for t in SCALES:
        weights = np.exp(-t * (1.0 - lam_k))
        c = (U_k ** 2) @ weights
        c[zero_nodes] = 0.0
        # 相对化：只保留该尺度下的相对热度，避免大 t 整体衰减到 0
        if c.max() > 0:
            c = c / c.max()
        profiles.append(c)
        y = np.log1p(c)
        # 对出场机会残差化（在 dual-support 上拟合）
        coef = np.polyfit(lexp[support_idx], y[support_idx], 1)
        resid = y - np.polyval(coef, lexp)
        resid_profiles.append(resid)
        rk = pct(resid[support_idx])
        ncag_t = P_C_support - rk
        ncag_profiles.append(ncag_t)
        align_comment.append(round(float(spearmanr(c[support_idx], C_support)[0]), 4))
        align_pc.append(round(float(spearmanr(c[support_idx], P_C_support)[0]), 4))

    profiles = np.array(profiles)
    resid_profiles = np.array(resid_profiles)
    ncag_profiles = np.array(ncag_profiles)
    mean_ncag = ncag_profiles.mean(axis=0)

    # 扩散距离 vs 批语 Jaccard 距离
    J = np.zeros((n, n))
    for r in read_csv(WIDE / "proj_jaccard_wide.csv"):
        i, j = idx[r["source"]], idx[r["target"]]
        J[i, j] = J[j, i] = float(r["weight"])
    cd = 1.0 - J
    np.fill_diagonal(cd, 0.0)
    cd_s = cd[np.ix_(support_idx, support_idx)]

    def mantel(D1, D2, n_perm=499, seed=RANDOM_SEED):
        iu = np.triu_indices_from(D1, k=1)
        x, y = D1[iu], D2[iu]
        r = float(np.corrcoef(x, y)[0, 1])
        rng = np.random.default_rng(seed)
        cnt = 0
        for _ in range(n_perm):
            p = rng.permutation(D2.shape[0])
            yp = D2[np.ix_(p, p)][iu]
            if abs(float(np.corrcoef(x, yp)[0, 1])) >= abs(r):
                cnt += 1
        return r, (cnt + 1) / (n_perm + 1)

    mantel_out = {}
    for t in (2.0, 4.0, 8.0, 16.0):
        Y = U_k * np.exp(-t * (1.0 - lam_k))[None, :]
        sq = np.sum(Y ** 2, axis=1)
        D2 = sq[:, None] + sq[None, :] - 2 * (Y @ Y.T)
        D2 = np.sqrt(np.maximum(D2, 0.0))
        D2_s = D2[np.ix_(support_idx, support_idx)]
        r, p = mantel(D2_s, cd_s)
        mantel_out[str(t)] = {"r": round(r, 4), "p": p, "n": len(support_idx)}

    return {
        "scales": SCALES,
        "heat": profiles,
        "resid": resid_profiles,
        "ncag": ncag_profiles,
        "mean_ncag": mean_ncag,
        "align_comment": align_comment,
        "align_pc": align_pc,
        "mantel": mantel_out,
        "support_idx": support_idx,
        "support_mask": support_mask,
        "eigen_top": [round(float(x), 4) for x in lam[:12]],
        "zero_degree_nodes": [state["cid2name"][cids[i]] for i in np.where(zero_nodes)[0]],
    }


# ------------------------------------------------------------------ 超图原生谱

def _heat_profile(M, zero_nodes, support_idx, lexp, P_C_support, C_support):
    """归一化（超）图邻接的热核中心性剖面 + 对出场机会残差化后的 NCAG。"""
    lam, U = np.linalg.eigh(M)
    lam, U = lam[::-1], U[:, ::-1]
    keep = lam < 1 - 1e-8
    lam_k, U_k = lam[keep], U[:, keep]
    profiles, resid_profiles, ncag_profiles, align = [], [], [], []
    for t in SCALES:
        w = np.exp(-t * (1.0 - lam_k))
        c = (U_k ** 2) @ w
        c[zero_nodes] = 0.0
        if c.max() > 0:
            c = c / c.max()
        profiles.append(c)
        y = np.log1p(c)
        coef = np.polyfit(lexp[support_idx], y[support_idx], 1)
        resid = y - np.polyval(coef, lexp)
        resid_profiles.append(resid)
        ncag_profiles.append(P_C_support - pct(resid[support_idx]))
        align.append(round(float(spearmanr(c[support_idx], C_support)[0]), 4))
    return {
        "profiles": np.array(profiles),
        "resid": np.array(resid_profiles),
        "ncag": np.array(ncag_profiles),
        "mean_ncag": np.array(ncag_profiles).mean(axis=0),
        "align_comment": align,
        "eigen_top": [round(float(x), 4) for x in lam[:12]],
        "U_k": U_k, "lam_k": lam_k,
    }


def _resid_on(v, cvec, cc, cc2):
    vc = v - v.mean()
    beta = float(np.dot(vc, cc) / cc2) if cc2 > 1e-12 else 0.0
    return vc - beta * cc


def mantel_test(D1, D2, n_perm=9999, seed=RANDOM_SEED, cov=None):
    """Mantel 检验；cov 给定时做偏 Mantel（对协变量距离残差化）。"""
    iu = np.triu_indices_from(D1, k=1)
    x, y = D1[iu], D2[iu]
    cc = cc2 = None
    if cov is not None:
        c = cov[iu]
        cc = c - c.mean()
        cc2 = float(np.dot(cc, cc))
        x = _resid_on(x, c, cc, cc2)
        y = _resid_on(y, c, cc, cc2)
    r = float(np.corrcoef(x, y)[0, 1])
    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_perm):
        p = rng.permutation(D2.shape[0])
        yp = D2[np.ix_(p, p)][iu]
        if cov is not None:
            yp = _resid_on(yp, cov[iu], cc, cc2)
        if abs(float(np.corrcoef(x, yp)[0, 1])) >= abs(r):
            cnt += 1
    return r, (cnt + 1) / (n_perm + 1)


def bh_adjust(pvals):
    """Benjamini–Hochberg FDR；返回与输入同序的 q 值。"""
    m = len(pvals)
    order = np.argsort(pvals)
    q = np.empty(m)
    prev = 1.0
    for rank, i in enumerate(order[::-1], 1):
        val = min(prev, pvals[i] * m / (m - rank + 1))
        q[i] = prev = val
    return q


def hypergraph_spectral(state, scenes, arrays, S, dyadic_mean_ncag):
    """场景超边上的原生谱：周氏归一化超图拉普拉斯热核 vs 团扩张图。

    Δ = I − Dv^-1/2 H W De^-1 Hᵀ Dv^-1/2，W=I；
    热核中心性 c_t(i)=Σ_k exp(−t(1−λ_k)) U[i,k]²，跳过 λ≈1；
    与图谱相同：逐尺度 max 归一、对 log1p(出场机会) 残差化、在 dual-support 上取百分位 NCAG。
    """
    cids, n, idx = state["cids"], len(state["cids"]), state["idx"]
    H = np.zeros((n, len(scenes)))
    for e, sc in enumerate(scenes):
        for cid in sc["participants"]:
            if cid in idx:
                H[idx[cid], e] = 1.0
    de = H.sum(axis=0)
    H = H[:, de > 0]
    de = H.sum(axis=0)
    dv = H.sum(axis=1)
    zero_nodes = dv <= 0
    dvi = np.where(dv > 0, 1.0 / np.sqrt(np.maximum(dv, 1e-12)), 0.0)
    M = (H * dvi[:, None]) @ (H.T / de[:, None]) * dvi[None, :]

    support_mask = np.array([cid in set(arrays["common"]) for cid in cids])
    support_idx = np.where(support_mask)[0]
    appear_all = np.array([float(S[c]["narrative_units_appeared"]) for c in cids])
    lexp = np.log1p(appear_all)
    P_C_support, C_support = arrays["P_C"], arrays["C"]

    hyper = _heat_profile(M, zero_nodes, support_idx, lexp, P_C_support, C_support)

    # 团扩张：同一批超边两两全连接，权重=共参与次数
    A_clq = H @ H.T
    np.fill_diagonal(A_clq, 0.0)
    deg = A_clq.sum(axis=1)
    dinv = np.where(deg > 0, 1.0 / np.sqrt(np.maximum(deg, 1e-12)), 0.0)
    Sn = (dinv[:, None] * A_clq) * dinv[None, :]
    clique = _heat_profile(Sn, deg <= 0, support_idx, lexp, P_C_support, C_support)

    # 批语 Jaccard 距离
    J = np.zeros((n, n))
    for r in read_csv(WIDE / "proj_jaccard_wide.csv"):
        i, j = idx[r["source"]], idx[r["target"]]
        J[i, j] = J[j, i] = float(r["weight"])
    cd = 1.0 - J
    np.fill_diagonal(cd, 0.0)
    cd_s = cd[np.ix_(support_idx, support_idx)]
    appear_s = appear_all[support_idx]
    appd = np.abs(appear_s[:, None] - appear_s[None, :])
    np.fill_diagonal(appd, 0.0)

    mantel_out = {}
    pvals = []
    keys = []
    for t in (2.0, 4.0, 8.0, 16.0):
        for tag, prof in (("hyper", hyper), ("clique", clique)):
            Y = prof["U_k"] * np.exp(-t * (1.0 - prof["lam_k"]))[None, :]
            sq = np.sum(Y ** 2, axis=1)
            D2 = sq[:, None] + sq[None, :] - 2 * (Y @ Y.T)
            D2 = np.sqrt(np.maximum(D2, 0.0))
            D2_s = D2[np.ix_(support_idx, support_idx)]
            r0, p0 = mantel_test(D2_s, cd_s, n_perm=9999)
            rp, pp = mantel_test(D2_s, cd_s, n_perm=9999, cov=appd)
            key = f"{tag}@{t:g}"
            mantel_out[key] = {"r": round(r0, 4), "p": p0,
                               "partial_r": round(rp, 4), "partial_p": pp,
                               "n": len(support_idx)}
            pvals.extend([p0, pp])
            keys.extend([key, key + "|partial"])
    q = bh_adjust(np.array(pvals))
    qmap = dict(zip(keys, [round(float(x), 4) for x in q]))
    for key in list(mantel_out):
        mantel_out[key]["q"] = qmap[key]
        mantel_out[key]["partial_q"] = qmap[key + "|partial"]

    # 与图谱/提及 NCAG 的对照
    sp = lambda a, b: round(float(spearmanr(a, b)[0]), 4)
    hmean, cmean = hyper["mean_ncag"], clique["mean_ncag"]
    diff = hmean - dyadic_mean_ncag
    order = np.argsort(-np.abs(diff))[:8]
    divergence = [{
        "name": state["cid2name"][cids[support_idx[j]]],
        "hyper_ncag": round(float(hmean[j]), 2),
        "clique_ncag": round(float(cmean[j]), 2),
        "dyadic_ncag": round(float(dyadic_mean_ncag[j]), 2),
        "delta_vs_dyadic": round(float(diff[j]), 2),
        "mention_ncag": round(float(arrays["ncag_corr"][j]), 2),
    } for j in order]

    return {
        "scales": SCALES,
        "hyper": {
            "mean_ncag": [round(float(x), 2) for x in hmean],
            "ncag": [[round(float(hyper["ncag"][k, j]), 2) for j in range(len(support_idx))]
                     for k in range(len(SCALES))],
            "align_comment": hyper["align_comment"],
            "eigen_top": hyper["eigen_top"],
        },
        "clique": {
            "mean_ncag": [round(float(x), 2) for x in cmean],
            "align_comment": clique["align_comment"],
            "eigen_top": clique["eigen_top"],
        },
        "support_idx": support_idx,
        "support_mask": support_mask,
        "zero_degree_nodes": [state["cid2name"][cids[i]] for i in np.where(zero_nodes)[0]],
        "mantel": mantel_out,
        "summary": {
            "rank_corr_hyper_vs_clique": sp(hmean, cmean),
            "rank_corr_hyper_vs_dyadic": sp(hmean, dyadic_mean_ncag),
            "rank_corr_clique_vs_dyadic": sp(cmean, dyadic_mean_ncag),
            "mean_abs_diff_hyper_vs_dyadic": round(float(np.mean(np.abs(diff))), 2),
            "max_abs_diff": round(float(np.max(np.abs(diff))), 2),
            "top_divergence": divergence,
        },
    }


# ------------------------------------------------------------------ 反事实回溯验证

def retrodiction(chars, events, scenes, cid2name, arrays, S):
    """在第 60 回截断，用严格模型前推 61–70，与实际状态对读。

    这不是拟合优度，而是回溯检验：
    - 人物层：预测的 7 回滚动活跃度（末步）与实际值的秩相关；变化量排序命中率；
    - 边层：训练词表内 top 边的末步热度预测与实际值的秩相关；
    - 场景层：9 类场景 + 总数的末步预测与实际值的秩相关。
    """
    cut = 60
    train_events = [e for e in events if int(e["chapter"]) <= cut]
    st = build_state(chars, events, scenes, cid2name,
                     vocab=build_pair_vocab(train_events))
    Xtr = st["X"][:, :cut]
    Ztr, mu, sd = standardize(Xtr)
    Zall = np.clip((st["X"] - mu) / sd, -2.5, 2.5)
    Zte = Zall[:, cut:70]
    rank, rank_info = select_rank_inner(Ztr, 10, [4, 8, 12, 16])
    model = fit_dmd(Ztr, rank=rank)
    pred = dmd_forecast(model, Ztr[:, -1], 10)
    n = len(st["cids"])
    cids = st["cids"]
    act60 = Ztr[0::3, -1]
    act_actual = Zte[0::3, -1]
    act_pred = pred[0::3, -1]
    d_actual, d_pred = act_actual - act60, act_pred - act60

    active = np.array([i for i in range(n) if st["act"][i, 60:70].sum() >= 5])
    cap = [cid2name[cids[i]] for i in active]

    def sp(a, b):
        if len(a) < 3:
            return None
        return round(float(spearmanr(a, b)[0]), 4)

    def topk_overlap(a, b, k=10, rise=True):
        ia = set(np.argsort(-a if rise else a)[:k])
        ib = set(np.argsort(-b if rise else b)[:k])
        return len(ia & ib)

    dir_mask = np.abs(d_actual[active]) >= 0.5
    dir_acc = None
    if dir_mask.sum() >= 5:
        dir_acc = round(float(np.mean(np.sign(d_pred[active][dir_mask]) ==
                                      np.sign(d_actual[active][dir_mask]))), 3)

    # 已登场人物（第 60 回仍有活动）：排除“从零突然出现”的不可预测案例
    established = np.array([i for i in active if st["act"][i, 59] > 0])
    est_metrics = {
        "n": int(len(established)),
        "spearman_level_at70": sp(act_pred[established], act_actual[established])
        if len(established) >= 3 else None,
        "spearman_change": sp(d_pred[established], d_actual[established])
        if len(established) >= 3 else None,
    }
    if len(established) >= 5:
        m = np.abs(d_actual[established]) >= 0.5
        est_metrics["direction_accuracy"] = round(float(
            np.mean(np.sign(d_pred[established][m]) == np.sign(d_actual[established][m]))), 3) \
            if m.sum() >= 5 else None
        est_metrics["direction_n"] = int(m.sum())

    # 边层：训练词表内 top 边（末步滚动计数）
    ed = np.arange(st["node_dims"], st["edge_dims"])
    edge_actual = Zte[ed, -1]
    edge_pred = pred[ed, -1]
    edge_sp = sp(edge_pred, edge_actual) if len(set(np.round(edge_actual, 6))) > 1 else None

    # 场景层
    sd_ = np.arange(st["edge_dims"], st["n_dims"])
    scene_actual = Zte[sd_, -1]
    scene_pred = pred[sd_, -1]
    scene_sp = sp(scene_pred, scene_actual)

    rise_order = np.argsort(-d_actual[active])[:8]
    pred_rise_order = np.argsort(-d_pred[active])[:8]
    fall_order = np.argsort(d_actual[active])[:5]

    return {
        "train_end": cut,
        "horizon": 10,
        "rank": rank,
        "rank_selection": rank_info,
        "n_active": int(len(active)),
        "character_level": {
            "spearman_level_at70": sp(act_pred[active], act_actual[active]),
            "spearman_change": sp(d_pred[active], d_actual[active]),
            "top10_rise_overlap": topk_overlap(d_actual[active], d_pred[active], 10, True),
            "top10_fall_overlap": topk_overlap(d_actual[active], d_pred[active], 10, False),
            "direction_accuracy": dir_acc,
            "direction_n": int(dir_mask.sum()),
            "established": est_metrics,
        },
        "edge_level": {"spearman": edge_sp, "n_edges": int(len(ed))},
        "scene_level": {"spearman": scene_sp, "n_dims": int(len(sd_))},
        "character_table": [{
            "name": cid2name[cids[i]],
            "actual_delta": round(float(d_actual[i]), 3),
            "predicted_delta": round(float(d_pred[i]), 3),
            "actual_level": round(float(act_actual[i]), 3),
            "predicted_level": round(float(act_pred[i]), 3),
        } for i in sorted(active, key=lambda x: -abs(d_actual[x]))[:16]],
        "actual_risers": [{"name": cap[j], "delta_activity": round(float(d_actual[active][j]), 3)}
                          for j in rise_order],
        "predicted_risers": [{"name": cap[j], "delta_activity": round(float(d_pred[active][j]), 3)}
                             for j in pred_rise_order],
        "actual_fallers": [{"name": cap[j], "delta_activity": round(float(d_actual[active][j]), 3)}
                           for j in fall_order],
    }


# ------------------------------------------------------------------ 反事实

def counterfactual(state, model, chars, S, common, ncag_corr, rng):
    cids, idx = state["cids"], state["idx"]
    n = len(cids)
    Z, mu, sd = state["Z"], state["mu"][:, 0], state["sd"][:, 0]
    x0 = Z[:, 69].copy()  # 第 70 回
    steps = 10
    base = dmd_forecast(model, x0, steps)
    zero_z = -mu / sd

    node_activity_dims = np.arange(0, 3 * n, 3)
    vocab = state["vocab"]
    incident = defaultdict(list)
    for e, (a, b) in enumerate(vocab):
        d = 3 * n + e
        incident[a].append(d)
        incident[b].append(d)

    # 末段活跃人物：只用第 64–70 回（干预前已知）选择案例，避免用评估窗信息挑案例
    end_active = [cid for cid in common
                  if state["act"][idx[cid], 63:70].sum() >= 15]
    top_chars = sorted(end_active, key=lambda c: -abs(float(ncag_corr[common.index(c)])))[:8]

    def effect_of(dims, mode="raw_zero"):
        x = x0.copy()
        x[list(dims)] = zero_z[list(dims)] if mode == "raw_zero" else 0.0
        pred = dmd_forecast(model, x, steps)
        delta = pred - base
        per_char = np.mean(np.abs(delta[node_activity_dims]), axis=1)
        return {
            "node_effect": float(np.mean(np.abs(delta[node_activity_dims]))),
            "state_effect": float(np.mean(np.abs(delta))),
            "per_char": per_char,
            "pred": pred,
            "delta": delta,
        }

    # 轨迹展示对象：干预前 7 回活跃 top 18
    traj_chars = sorted([c for c in cids if state["act"][idx[c], 63:70].sum() > 0],
                        key=lambda c: -state["act"][idx[c], 63:70].sum())[:18]
    traj_idx = [idx[c] for c in traj_chars]

    char_cases = []
    for cid in top_chars:
        i = idx[cid]
        dims = [3 * i, 3 * i + 1, 3 * i + 2] + incident[cid]
        real = effect_of(dims)
        mean_zero = effect_of(dims, mode="mean_zero")
        # 安慰剂：同样数量的随机维度（排除被干预人物的维度与场景维）
        pool = np.array([d for d in range(state["edge_dims"])
                         if d not in set(dims) and d not in {3 * i, 3 * i + 1, 3 * i + 2}])
        null_eff = []
        for _ in range(N_PLACEBO):
            pick = rng.choice(pool, size=len(dims), replace=False)
            null_eff.append(effect_of(pick)["node_effect"])
        null_eff = np.array(null_eff)
        top_aff = np.argsort(-real["per_char"])[:8]
        char_cases.append({
            "character": cid,
            "name": state["cid2name"][cid],
            "ncag_corrected": round(float(ncag_corr[common.index(cid)]), 2),
            "pre_activity_64_70": int(state["act"][idx[cid], 63:70].sum()),
            "end_activity": int(state["act"][idx[cid], 63:70].sum()),
            "n_dims": len(dims),
            "node_effect": round(real["node_effect"], 4),
            "state_effect": round(real["state_effect"], 4),
            "mean_zero_effect": round(mean_zero["node_effect"], 4),
            "raw_vs_mean_ratio": round(real["node_effect"] / mean_zero["node_effect"], 3)
            if mean_zero["node_effect"] > 0 else None,
            "placebo_mean": round(float(null_eff.mean()), 4),
            "placebo_q95": round(float(np.quantile(null_eff, 0.95)), 4),
            "placebo_percentile": round(float(np.mean(null_eff < real["node_effect"]) * 100), 1),
            "top_affected": [{"name": state["cid2name"][cids[j]],
                              "effect": round(float(real["per_char"][j]), 4)}
                             for j in top_aff],
            "traj": [[round(float(real["pred"][3 * j, h]), 3) for h in range(steps)]
                     for j in traj_idx],
        })

    scene_cases = []
    for si, st in enumerate(SCENE_TYPES):
        dim = state["edge_dims"] + si
        real = effect_of([dim])
        pool = [state["edge_dims"] + k for k in range(len(SCENE_TYPES)) if k != si]
        null_eff = []
        for _ in range(N_PLACEBO):
            pick = rng.choice(pool, size=1)
            null_eff.append(effect_of(pick)["node_effect"])
        null_eff = np.array(null_eff)
        scene_effect = float(np.mean(np.abs(real["delta"][state["edge_dims"]:state["edge_dims"] + len(SCENE_TYPES)])))
        top_aff = np.argsort(-real["per_char"])[:6]
        scene_cases.append({
            "scene_type": st,
            "state_value": round(float(state["X"][dim, 69]), 3),
            "active": bool(state["X"][dim, 69] > 0),
            "node_effect": round(real["node_effect"], 4),
            "scene_effect": round(scene_effect, 4),
            "placebo_mean": round(float(null_eff.mean()), 4),
            "placebo_percentile": round(float(np.mean(null_eff < real["node_effect"]) * 100), 1),
            "top_affected": [{"name": state["cid2name"][cids[j]],
                              "effect": round(float(real["per_char"][j]), 4)}
                             for j in top_aff],
            "traj": [[round(float(real["pred"][3 * j, h]), 3) for h in range(steps)]
                     for j in traj_idx],
        })

    return {
        "intervention_chapter": 70,
        "horizon": steps,
        "intervention_semantics": "raw_zero = 原始计数置 0（z=-μ/σ）；mean_zero = z=0（均值干预）",
        "train_only_vocab": len(state["vocab"]),
        "baseline": [[round(float(base[3 * j, h]), 3) for h in range(steps)] for j in traj_idx],
        "traj_characters": [state["cid2name"][cids[j]] for j in traj_idx],
        "char_cases": char_cases,
        "scene_cases": scene_cases,
        "n_placebo": N_PLACEBO,
    }


# ------------------------------------------------------------------ 社群与布局

def communities_and_layout(state, A):
    import networkx as nx
    cids, n = state["cids"], len(state["cids"])
    G = nx.Graph()
    G.add_nodes_from(cids)
    for i in range(n):
        for j in range(i + 1, n):
            if A[i, j] > 0:
                G.add_edge(cids[i], cids[j], weight=float(A[i, j]))
    comms = list(nx.community.louvain_communities(G, weight="weight", seed=RANDOM_SEED))
    comms = sorted(comms, key=lambda c: -sum(G.degree(x, weight="weight") for x in c))

    # 小社群并入链接最强的社群
    main = [c for c in comms if len(c) >= 4]
    small = [c for c in comms if len(c) < 4]
    comm_of = {}
    for i, c in enumerate(main):
        for x in c:
            comm_of[x] = i
    for c in small:
        votes = Counter()
        for x in c:
            for y in G.neighbors(x):
                if y in comm_of:
                    votes[comm_of[y]] += G[x][y]["weight"]
        target = votes.most_common(1)[0][0] if votes else 0
        for x in c:
            comm_of[x] = target
    sizes = Counter(comm_of.values())
    n_comm = max(comm_of.values()) + 1 if comm_of else 0
    # 重排为 0..k-1
    order = [c for c, _ in sizes.most_common()]
    remap = {c: i for i, c in enumerate(order)}
    comm_of = {x: remap[c] for x, c in comm_of.items()}
    members = defaultdict(list)
    for x, c in comm_of.items():
        members[c].append(x)

    # 社群中心布局：社群分布在一个椭圆上，簇内弹簧
    centers = {}
    radii = {}
    k = len(order)
    for i in range(k):
        ang = 2 * math.pi * i / max(k, 1) - math.pi / 2
        centers[i] = np.array([0.62 * math.cos(ang), 0.50 * math.sin(ang)])
        radii[i] = 0.10 + 0.16 * math.sqrt(len(members[i]) / max(len(c) for c in members.values()))
    pos = {}
    for i in range(k):
        ms = sorted(members[i], key=lambda x: -G.degree(x, weight="weight"))
        if len(ms) == 1:
            pos[ms[0]] = centers[i].copy()
            continue
        init = {}
        for j, x in enumerate(ms):
            a = 2 * math.pi * j / len(ms)
            init[x] = centers[i] + np.array([math.cos(a), math.sin(a)]) * radii[i] * 0.55
        p = nx.spring_layout(G.subgraph(ms), pos=init, weight="weight",
                             seed=RANDOM_SEED, k=1.05 / math.sqrt(len(ms)), iterations=240)
        arr = np.array([p[x] for x in ms])
        arr -= arr.mean(axis=0)
        mx = np.abs(arr).max()
        if mx > 0:
            arr *= radii[i] * 0.92 / mx
        for x, xy in zip(ms, arr):
            pos[x] = centers[i] + xy

    # 全局排斥，避免跨社群重叠
    nodes = list(cids)
    arr = np.array([pos[x] for x in nodes])
    target = 0.070
    for _ in range(320):
        disp = np.zeros_like(arr)
        for a in range(len(nodes)):
            for b in range(a + 1, len(nodes)):
                d = arr[a] - arr[b]
                dist = float(np.linalg.norm(d))
                if dist < target:
                    if dist < 1e-8:
                        u = np.array([1.0, 0.0])
                    else:
                        u = d / dist
                    push = (target - dist) * 0.5
                    disp[a] += u * push
                    disp[b] -= u * push
        for a, x in enumerate(nodes):
            disp[a] += (centers[comm_of[x]] - arr[a]) * 0.0025
        arr += disp
        arr -= arr.mean(axis=0)
    arr -= arr.mean(axis=0)
    arr /= max(np.abs(arr).max() * 1.08, 1e-9)
    pos = {x: arr[i] for i, x in enumerate(nodes)}
    return comm_of, members, pos, G


# ------------------------------------------------------------------ bundle

def _clip(text, n, lead=True):
    """截取原文节选：尽量从引语处起、在句读处止，省略号表示节选。

    lead=False 用于从开头截取的批语原文，不添加前置省略号。
    """
    s = " ".join(str(text or "").split())
    if not s or len(s) <= n:
        return s
    qs = [q for q in (s.find("「"), s.find("“")) if q >= 0]
    q = min(qs) if qs else -1
    if 0 < q <= 24:
        s = "…" + s[q:]
    elif lead and q != 0:
        s = "…" + s
    cut = s[:n]
    for mark in ("。」", "？”", "！”", "」", "。”", "？”", "！”",
                 "。", "！", "？", "；"):
        pos = cut.rfind(mark)
        if pos >= n * 0.55:
            return cut[:pos + len(mark)]
    return cut.rstrip("，、：；「") + "…"


def _event_evidence(events, idx):
    """按人物对抽取代表性事件，供 HTML 披露边权依据。"""
    by_pair = defaultdict(list)
    for e in events:
        a, b = e.get("actor"), e.get("recipient")
        if not a or not b or a == b or a not in idx or b not in idx:
            continue
        by_pair[tuple(sorted((a, b)))].append(e)
    top_pairs = set(sorted(by_pair, key=lambda k: -len(by_pair[k]))[:40])
    out = {}
    for pair, evs in by_pair.items():
        evs = sorted(evs, key=lambda e: (int(e.get("chapter", 0)),
                                         str(e.get("event_id", ""))))
        k = 3 if pair in top_pairs else 2
        by_type = defaultdict(list)
        for e in evs:
            by_type[e.get("event_type", "")].append(e)
        picks, seen = [], set()
        for t in ("衝突", "幫助/合作", "贈予/傳話", "對話"):
            arr = by_type.get(t, [])
            if not arr or len(picks) >= k:
                continue
            e = arr[len(arr) // 2]
            picks.append(e)
            seen.add(e["event_id"])
        if len(picks) < k:
            n = len(evs)
            for frac in (0.0, 0.5, 1.0, 0.25, 0.75):
                e = evs[min(n - 1, int(frac * (n - 1)))]
                if e["event_id"] in seen:
                    continue
                picks.append(e)
                seen.add(e["event_id"])
                if len(picks) >= k:
                    break
        picks = sorted(picks, key=lambda e: int(e.get("chapter", 0)))
        out[pair] = {
            "span": [int(evs[0].get("chapter", 0)), int(evs[-1].get("chapter", 0))],
            "ev": [{"c": int(e.get("chapter", 0)), "t": e.get("event_type", ""),
                    "q": _clip(e.get("evidence_text", ""), 42)} for e in picks],
        }
    return out


def _comment_evidence(idx):
    """批语共现投影边：Jaccard 权重 + 共同提及批语示例。"""
    inc = read_csv(WIDE / "comment_incidence_wide.csv")
    units = {r["comment_id"]: r for r in read_jsonl(WIDE / "comment_units_wide.jsonl")}
    by_char = defaultdict(set)
    for r in inc:
        cid = r["character_id"]
        if cid in idx:
            by_char[cid].add(r["comment_id"])
    out = []
    for r in read_csv(WIDE / "proj_jaccard_wide.csv"):
        a, b = r["source"], r["target"]
        if a not in idx or b not in idx:
            continue
        A, B = by_char.get(a, set()), by_char.get(b, set())
        shared = sorted(A & B, key=lambda c: (int(units.get(c, {}).get("chapter", 0) or 0), c))
        if not shared:
            continue
        picks = [shared[0]] if len(shared) == 1 else [shared[0], shared[-1]]
        ev = []
        for c in picks:
            u = units.get(c, {})
            ev.append({"c": int(u.get("chapter", 0) or 0), "id": c,
                       "q": _clip(u.get("comment", ""), 34, lead=False)})
        out.append({
            "s": idx[a], "t": idx[b], "j": round(float(r["weight"]), 4),
            "sh": len(shared), "ua": len(A), "ub": len(B),
            "span": [ev[0]["c"], ev[-1]["c"]] if ev else [0, 0],
            "ev": ev,
        })
    out.sort(key=lambda x: -x["j"])
    return out


def make_bundle(chars, state, S, arrays, ncag_summary, dmd, backtests, drift,
                spec, hyper, retro, cf, comm_of, members, pos, A, events, scenes,
                book_edges, backtest_compare=None):
    cids, cid2name, idx = state["cids"], state["cid2name"], state["idx"]
    n = len(cids)
    common = arrays["common"]
    common_idx = {cid: i for i, cid in enumerate(common)}
    spec_map = {}
    for j, ci in enumerate(spec["support_idx"]):
        spec_map[cids[ci]] = j
    hyper_map = {cids[ci]: j for j, ci in enumerate(hyper["support_idx"])}

    # 人物
    char_rows = []
    for cid in cids:
        r = S[cid]
        ci = common_idx.get(cid)
        char_rows.append({
            "id": cid,
            "name": cid2name[cid],
            "tier": r["tier"],
            "community": int(comm_of.get(cid, 0)),
            "x": round(float(pos[cid][0]), 4),
            "y": round(float(pos[cid][1]), 4),
            "n": round(float(r["event_wdegree"]), 1),
            "c": int(float(r["comment_units"])),
            "cm": int(float(r["comment_mentions_total"])),
            "ncag": round(float(arrays["ncag"][ci]), 2) if ci is not None else None,
            "ncag_corr": round(float(arrays["ncag_corr"][ci]), 2) if ci is not None else None,
            "p_n": round(float(arrays["P_N"][ci]), 1) if ci is not None else None,
            "p_c": round(float(arrays["P_C"][ci]), 1) if ci is not None else None,
            "boot_lo": round(float(np.quantile(arrays["boot_ncag"][:, ci], 0.025)), 1) if ci is not None else None,
            "boot_hi": round(float(np.quantile(arrays["boot_ncag"][:, ci], 0.975)), 1) if ci is not None else None,
            "boot_sd": round(float(arrays["boot_ncag"][:, ci].std()), 1) if ci is not None else None,
            "spec_ncag": round(float(spec["mean_ncag"][spec_map[cid]]), 2) if cid in spec_map else None,
            "hyper_ncag": round(float(hyper["hyper"]["mean_ncag"][hyper_map[cid]]), 2)
            if cid in hyper_map else None,
            "heat": [round(float(spec["heat"][k, idx[cid]]), 5) for k in range(len(SCALES))] if cid in spec_map else None,
            "spec_scales": [round(float(spec["ncag"][k, spec_map[cid]]), 2) if cid in spec_map else None
                            for k in range(len(SCALES))],
            "hyper_scales": [round(float(hyper["hyper"]["ncag"][k][hyper_map[cid]]), 2)
                             if cid in hyper_map else None for k in range(len(SCALES))],
            "appear": int(float(r["narrative_units_appeared"])),
            "chapters": int(float(r["narrative_chapters_appeared"])),
            "betweenness": round(float(r["event_betweenness"]), 4),
            "jaccard": round(float(r["proj_jaccard_wdegree"]), 3),
        })

    # 全书边
    edges = []
    narr_ev = _event_evidence(events, idx)
    book_map = defaultdict(lambda: defaultdict(float))
    for r in book_edges:
        a, b = r["source"], r["target"]
        if a not in idx or b not in idx:
            continue
        key = tuple(sorted((a, b)))
        book_map[key][r["event_type"]] += float(r["weight"])
    for (a, b), d in sorted(book_map.items(), key=lambda kv: -sum(kv[1].values())):
        ev = narr_ev.get((a, b), {})
        edges.append({
            "s": idx[a], "t": idx[b],
            "w": round(d.get("ALL", sum(d.values())), 1),
            "wd": round(d.get("對話", 0), 1),
            "wc": round(d.get("衝突", 0), 1),
            "wg": round(d.get("贈予/傳話", 0), 1),
            "wh": round(d.get("幫助/合作", 0), 1),
            "ch": ev.get("span", [0, 0]),
            "ev": ev.get("ev", []),
        })
    comment_edges = _comment_evidence(idx)

    # 5 回窗口
    win_events = defaultdict(float)
    win_typed = defaultdict(lambda: defaultdict(float))
    for e in events:
        w = (int(e["chapter"]) - 1) // 5
        if not (0 <= w < 16):
            continue
        a, b = sorted((e["actor"], e["recipient"]))
        if a == b:
            continue
        win_events[(w, a, b)] += 1
        win_typed[(w, a, b)][e["event_type"]] += 1
    windows = []
    for w in range(16):
        node_act = [0] * n
        for (ww, a, b), v in win_events.items():
            if ww == w:
                node_act[idx[a]] += v
                node_act[idx[b]] += v
        ed = []
        for (ww, a, b), v in win_events.items():
            if ww != w:
                continue
            d = win_typed[(ww, a, b)]
            ed.append({"s": idx[a], "t": idx[b], "w": int(v),
                       "wd": int(d.get("對話", 0)), "wc": int(d.get("衝突", 0)),
                       "wg": int(d.get("贈予/傳話", 0)), "wh": int(d.get("幫助/合作", 0))})
        ed.sort(key=lambda x: -x["w"])
        scs = [sc["scene_id"] for sc in scenes if (sc["chapter"] - 1) // 5 == w]
        windows.append({
            "idx": w, "start": 5 * w + 1, "end": 5 * w + 5,
            "nodes": node_act, "edges": ed[:260], "scenes": scs,
        })

    # 场景
    scene_rows = []
    for sc in scenes:
        scene_rows.append({
            "id": sc["scene_id"], "chapter": sc["chapter"],
            "type": sc["scene_type"],
            "members": [idx[c] for c in sc["participants"] if c in idx],
            "text": sc["evidence_text"][:150],
        })

    # 模态（复共轭对只保留正虚部代表，避免 HTML 中重复展示）
    modes = []
    for k in range(dmd["rank"]):
        lam = dmd["lam"][k]
        if lam.imag < -1e-7:
            continue
        load = np.abs(dmd["Phi"][:, k])
        top = np.argsort(-load)[:12]
        mode_label = []
        for d in top:
            mode_label.append({"label": state["labels"][d], "v": round(float(dmd["Phi"][d, k].real), 4),
                               "abs": round(float(load[d]), 4)})
        sal = load[:3 * n].reshape(n, 3).sum(axis=1)
        if sal.max() > 0:
            sal = sal / sal.max()
        modes.append({
            "k": int(k),
            "real": round(float(lam.real), 4),
            "imag": round(float(lam.imag), 4),
            "abs": round(float(abs(lam)), 4),
            "growth": round(float(math.log(max(abs(lam), 1e-12))), 4),
            "period": round(float(2 * math.pi / abs(np.angle(lam))), 2) if abs(np.angle(lam)) > 1e-9 else None,
            "amp": round(float(abs(dmd["b"][k])), 4),
            "conjugate": bool(abs(lam.imag) > 1e-7),
            "top": mode_label,
            "salience": [round(float(x), 3) for x in sal],
        })

    # 验证
    rec = dmd_reconstruct(dmd, 80)
    sse = float(np.sum((state["Z"] - rec) ** 2))
    sst = float(np.sum(state["Z"] ** 2))
    recon_r2 = 1 - sse / sst
    validation = {
        "reconstruction_r2": round(float(recon_r2), 4),
        "eigen_abs_max": round(float(np.max(np.abs(dmd["lam"]))), 4),
        "backtests": backtests,
        "subspace_drift": drift,
        "ncag": ncag_summary,
        "nulls": {
            "rho": _hist(arrays["null_rho"], 24),
            "max_ncag": _hist(arrays["null_max"], 24),
            "min_ncag": _hist(arrays["null_min"], 24),
            "observed_rho": round(float(ncag_summary["spearman_N_C_observed"]), 4),
            "observed_max": ncag_summary["observed_max_ncag"],
            "observed_min": ncag_summary["observed_min_ncag"],
        },
        "spectral_alignment": {
            "scales": SCALES,
            "with_comment": spec["align_comment"],
            "with_pc": spec["align_pc"],
            "mantel": spec["mantel"],
        },
        "stability": ncag_summary["stability"],
        "support_size": ncag_summary["common_set_size"],
        "backtest_compare": backtest_compare,
        "retrodiction": retro,
        "solid_edge_note": "场景超边为锚词窗口候选，抽样核验精确率 91.7%（22/24），作为软超边使用",
    }

    # 摘要统计
    meta = {
        "n_characters": n,
        "n_core": sum(1 for c in cids if S[c]["tier"] == "core"),
        "n_extended": sum(1 for c in cids if S[c]["tier"] == "extended"),
        "n_events": len(events),
        "n_scenes": len(scenes),
        "n_comments": len(read_jsonl(WIDE / "comment_units_wide.jsonl")),
        "n_incidence": len(read_csv(WIDE / "comment_incidence_wide.csv")),
        "n_book_edges": len(edges),
        "n_projection_edges": len(read_csv(WIDE / "proj_jaccard_wide.csv")),
        "n_comment_edges": len(comment_edges),
        "n_windows": 16,
        "state_dims": state["n_dims"],
        "state_window": state["state_window"],
        "rank": dmd["rank"],
        "seed": RANDOM_SEED,
        "scene_caveat": True,
    }

    return {
        "meta": meta,
        "characters": char_rows,
        "edges": edges,
        "comment_edges": comment_edges,
        "scenes": scene_rows,
        "windows": windows,
        "communities": [
            {"id": i, "members": [cid2name[x] for x in members[i]],
             "size": len(members[i]),
             "internal_weight": round(float(sum(
                 A[idx[x], idx[y]] for x in members[i] for y in members[i] if x < y)), 1)}
            for i in range(len(members))
        ],
        "modes": modes,
        "eigen": [{"real": round(float(z.real), 4), "imag": round(float(z.imag), 4),
                   "abs": round(float(abs(z)), 4)} for z in dmd["lam"]],
        "spectral": {
            "scales": SCALES,
            "alignment_comment": spec["align_comment"],
            "alignment_pc": spec["align_pc"],
            "mantel": spec["mantel"],
            "ncag": [[round(float(spec["ncag"][k, j]), 2) for j in range(len(spec["support_idx"]))]
                     for k in range(len(SCALES))],
            "support": [cid2name[cids[i]] for i in spec["support_idx"]],
        },
        "hypergraph": {
            "scales": SCALES,
            "summary": hyper["summary"],
            "hyper_mean_ncag": hyper["hyper"]["mean_ncag"],
            "clique_mean_ncag": hyper["clique"]["mean_ncag"],
            "hyper_ncag": hyper["hyper"]["ncag"],
            "align_comment_hyper": hyper["hyper"]["align_comment"],
            "align_comment_clique": hyper["clique"]["align_comment"],
            "mantel": hyper["mantel"],
            "eigen_top_hyper": hyper["hyper"]["eigen_top"],
            "eigen_top_clique": hyper["clique"]["eigen_top"],
            "support": [cid2name[cids[i]] for i in hyper["support_idx"]],
        },
        "counterfactual": cf,
        "validation": validation,
        "ncag_summary": ncag_summary,
    }


def main():
    chars = load_characters(WIDE / "characters_wide.csv")
    cids = [c["cid"] for c in chars]
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    S = {r["character_id"]: r for r in read_csv(WRES / "character_summary_wide.csv")}
    events = read_jsonl(WIDE / "events_wide.jsonl")
    scenes = read_jsonl(WIDE / "scenes_wide.jsonl")

    print("== 1/4 宽口径 NCAG ==")
    ncag_summary, person_rows, arrays = wide_ncag(chars, S)
    print("support:", ncag_summary["common_set_size"],
          "| rho:", ncag_summary["spearman_N_C_observed"],
          "| p:", ncag_summary["p_two_sided"])

    print("== 2/4 状态与 DMD ==")
    state = build_state(chars, events, scenes, cid2name)
    Z, mu, sd = standardize(state["X"])
    state.update(Z=Z, mu=mu, sd=sd)
    dmd = fit_dmd(Z)
    rec = dmd_reconstruct(dmd, 80)
    recon_r2 = 1 - float(np.sum((Z - rec) ** 2)) / float(np.sum(Z ** 2))
    print("state:", Z.shape, "| rank:", dmd["rank"], "| recon R2:", round(recon_r2, 4))

    backtest_70, model_70 = strict_backtest(
        chars, events, scenes, cid2name, 70, "train1-70_test71-80")
    backtest_60, _ = strict_backtest(
        chars, events, scenes, cid2name, 60, "train1-60_test61-80")
    backtest_50, _ = strict_backtest(
        chars, events, scenes, cid2name, 50, "train1-50_test51-60")
    leaky_70, _ = backtest_leaky(Z, state, 70, "train1-70_test71-80")
    leaky_60, _ = backtest_leaky(Z, state, 60, "train1-60_test61-80")
    backtest_compare = {
        "note": "leaky=全样本词表/μσ/固定rank；strict=训练段估计词表与μσ+内层选rank",
        "split70": {"strict_rmse": backtest_70["DMD"]["all"]["rmse"],
                    "leaky_rmse": leaky_70["DMD"]["all"]["rmse"],
                    "strict_gain_vs_persistence": backtest_70["DMD"]["rmse_vs_persistence"],
                    "leaky_gain_vs_persistence": leaky_70["DMD"]["rmse_vs_persistence"],
                    "strict_rank": backtest_70["rank"], "leaky_rank": leaky_70["rank"]},
        "split60": {"strict_rmse": backtest_60["DMD"]["all"]["rmse"],
                    "leaky_rmse": leaky_60["DMD"]["all"]["rmse"],
                    "strict_gain_vs_persistence": backtest_60["DMD"]["rmse_vs_persistence"],
                    "leaky_gain_vs_persistence": leaky_60["DMD"]["rmse_vs_persistence"],
                    "strict_rank": backtest_60["rank"], "leaky_rank": leaky_60["rank"]},
    }
    drift = {"top8": subspace_drift(Z, state, 8),
             "top16": subspace_drift(Z, state, 16)}
    print("backtest70 strict RMSE:", backtest_70["DMD"]["all"]["rmse"],
          "vs persistence:", backtest_70["persistence"]["all"]["rmse"],
          "| rank:", backtest_70["rank"],
          "| drift top8 max:", drift["top8"]["max_deg"],
          "top16 max:", drift["top16"]["max_deg"])

    print("== 3/4 谱系双通道 ==")
    A = np.zeros((len(cids), len(cids)))
    for r in read_csv(WIDE / "edges_narrative_wide.csv"):
        if r["window_type"] == "book" and r["event_type"] == "ALL":
            i, j = state["idx"][r["source"]], state["idx"][r["target"]]
            A[i, j] = A[j, i] = float(r["weight"])
    support = arrays["common"]
    P_C_support = arrays["P_C"]
    C_support = arrays["C"]
    spec = spectral_analysis(state, chars, S, support, P_C_support, C_support, A)
    print("spectral mean NCAG range:", round(float(spec["mean_ncag"].min()), 2),
          round(float(spec["mean_ncag"].max()), 2),
          "| align t=4:", spec["align_comment"][SCALES.index(4.0)])

    hyper = hypergraph_spectral(state, scenes, arrays, S, spec["mean_ncag"])
    hs = hyper["summary"]
    print("hypergraph vs clique rho:", hs["rank_corr_hyper_vs_clique"],
          "| vs dyadic:", hs["rank_corr_hyper_vs_dyadic"],
          "| mean|diff|:", hs["mean_abs_diff_hyper_vs_dyadic"])

    retro = retrodiction(chars, events, scenes, cid2name, arrays, S)
    rl = retro["character_level"]
    print("retrodiction 1-60 -> 61-70: level rho:", rl["spearman_level_at70"],
          "| change rho:", rl["spearman_change"],
          "| top10 overlap:", rl["top10_rise_overlap"],
          "| rank:", retro["rank"])

    print("== 4/4 反事实与布局 ==")
    rng = np.random.default_rng(RANDOM_SEED)
    # 反事实用严格 1–70 模型：词表、μ/σ、rank 都只看训练段
    train70 = [e for e in events if int(e["chapter"]) <= 70]
    st70 = build_state(chars, events, scenes, cid2name,
                       vocab=build_pair_vocab(train70))
    Z70, mu70, sd70 = standardize(st70["X"][:, :70])
    st70.update(Z=Z70, mu=mu70, sd=sd70)
    rank70, rank70_info = select_rank_inner(Z70, 10, [4, 8, 12, 16])
    dmd70 = fit_dmd(Z70, rank=rank70)
    cf = counterfactual(st70, dmd70, chars, S, support, arrays["ncag_corr"], rng)
    cf["model_rank"] = rank70
    cf["rank_selection"] = rank70_info
    print("counterfactual model rank:", rank70)
    comm_of, members, pos, G = communities_and_layout(state, A)
    print("communities:", {i: len(m) for i, m in members.items()})

    # 全书边（供 bundle 用）
    book_edges = [r for r in read_csv(WIDE / "edges_narrative_wide.csv")
                  if r["window_type"] == "book"]

    bundle = make_bundle(chars, state, S, arrays, ncag_summary, dmd,
                         {"split70": backtest_70, "split60": backtest_60,
                          "split50": backtest_50},
                         drift, spec, hyper, retro, cf, comm_of, members, pos, A,
                         events, scenes, book_edges, backtest_compare)

    results = {
        "meta": bundle["meta"],
        "ncag": ncag_summary,
        "dmd": {
            "rank": dmd["rank"],
            "singular_values": [round(float(x), 4) for x in dmd["singular_values"]],
            "eigenvalues": bundle["eigen"],
            "modes": bundle["modes"],
            "reconstruction_r2": round(recon_r2, 4),
            "backtest_train70": backtest_70,
            "backtest_train60": backtest_60,
            "backtest_train50": backtest_50,
            "backtest_compare": backtest_compare,
            "subspace_drift": drift,
        },
        "hypergraph": bundle["hypergraph"],
        "retrodiction": retro,
        "spectral": {
            "scales": SCALES,
            "alignment_comment": spec["align_comment"],
            "alignment_pc": spec["align_pc"],
            "mantel": spec["mantel"],
            "eigen_top": spec["eigen_top"],
            "zero_degree_nodes": spec["zero_degree_nodes"],
            "mean_ncag_top": [
                {"name": cid2name[cids[spec["support_idx"][j]]],
                 "spec_ncag": round(float(spec["mean_ncag"][j]), 2),
                 "mention_ncag": round(float(arrays["ncag_corr"][j]), 2)}
                for j in np.argsort(-spec["mean_ncag"])[:10]
            ],
            "mean_ncag_bottom": [
                {"name": cid2name[cids[spec["support_idx"][j]]],
                 "spec_ncag": round(float(spec["mean_ncag"][j]), 2),
                 "mention_ncag": round(float(arrays["ncag_corr"][j]), 2)}
                for j in np.argsort(spec["mean_ncag"])[:10]
            ],
        },
        "counterfactual": cf,
        "validation": bundle["validation"],
        "communities": bundle["communities"],
    }
    write_json(WRES / "mgks_results.json", results)
    write_json(WRES / "mgks_bundle.json", bundle)
    log_experiment("11_mgks.py", "MGKS",
                   {"rank": RANK, "scales": SCALES, "n_perm": N_PERM,
                    "n_boot": N_BOOT, "seed": RANDOM_SEED},
                   len(events) + len(scenes), "MGKS：多阶 Koopman–谱系动力学")

    print("bundle chars/edges/scenes/windows:",
          len(bundle["characters"]), len(bundle["edges"]),
          len(bundle["scenes"]), len(bundle["windows"]))
    print("top NCAG:", [(r["character"], r["NCAG"], r["NCAG_corrected"])
                        for r in person_rows[:6]])
    print("bottom NCAG:", [(r["character"], r["NCAG"], r["NCAG_corrected"])
                           for r in person_rows[-6:]])
    print("cf top effect:", [(c["name"], c["node_effect"], c["placebo_percentile"])
                             for c in cf["char_cases"][:4]])


if __name__ == "__main__":
    main()
