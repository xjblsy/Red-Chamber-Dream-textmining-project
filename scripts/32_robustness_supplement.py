# -*- coding: utf-8 -*-
"""稳健性补强（评委审视清单 B/C）：块长敏感性 + 多重检验校正 + 标注误差注入。

依据《评委视角审视_存疑与补充.md》§3 清单 B/C：
- B 标注误差扰动敏感性：按 v3.1 200 条评估的实测错误率（strict 15.64%，
  分类型 對話 8.25% / 衝突 18.92% / 贈予·傳話 27.59% / 幫助·合作 31.25%）
  对 person 事件做受话人随机重配，看宽口径 NCAG 相关与排序是否仍成立；
- C 块长敏感性：回目区块 bootstrap 增加 5 回块 / 10 回块设置（原 1 回块）；
  并对 NCAG 各表示变体的 p 值做 BH 校正。

输出：results/wide/robustness_supplement.json（不修改任何事件/边文件）
用法：python -X utf8 scripts/32_robustness_supplement.py
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import rankdata

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, read_csv, read_jsonl, write_json  # noqa: E402

WIDE = DATA / "wide"
WRES = RESULTS / "wide"
SEED = 20261212
N_PERM = 1000
N_BOOT = 1000
N_INJECT = 100

# 200 条评估实测错误率（strict 口径，v3.1）
TYPE_ERR = {"對話": 0.0825, "衝突": 0.1892, "贈予·傳話": 0.2759, "幫助·合作": 0.3125}
UNIFORM_ERR = 0.1564


def pct(x):
    r = rankdata(x)
    return (r - 1) / (len(x) - 1) * 100 if len(x) > 1 else np.zeros_like(r)


def rank_corr(a, b):
    if len(a) < 2:
        return 0.0
    return float(np.corrcoef(rankdata(a), rankdata(b))[0, 1])


def load_wide_ncag_inputs():
    """按 11_mgks.wide_ncag 同口径装载 N/C 与逐回矩阵。"""
    # 人物出场与批语量（复用 ncag_wide.csv 已算好的列）
    rows = read_csv(WRES / "ncag_wide.csv")
    cids = [r["character_id"] for r in rows]
    idx = {c: i for i, c in enumerate(cids)}
    N = np.array([float(r["N_event_wdegree"]) for r in rows])
    C = np.array([float(r["C_comment_units"]) for r in rows])
    appear = np.array([float(r["N_units_appeared"]) for r in rows])
    comm_chaps = np.array([float(r["C_mentions_total"]) for r in rows])  # 占位，见下
    # 逐回矩阵
    n_deg = np.zeros((len(cids), 81))
    c_deg = np.zeros((len(cids), 81))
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
    return cids, idx, N, C, n_deg, c_deg


def block_bootstrap(n_deg, c_deg, block_size, rng):
    """块长 block_size 的回目块重抽样：ρ 分布与 NCAG 排序稳定性。"""
    chapters = np.arange(1, 81)
    starts = list(range(1, 81, block_size))
    rho_vals = np.zeros(N_BOOT)
    for b in range(N_BOOT):
        blocks = [list(range(s, min(s + block_size, 81))) for s in starts]
        nblocks = len(blocks)
        samp = np.concatenate([blocks[i] for i in rng.integers(0, nblocks, nblocks)])
        cnt = np.bincount(samp, minlength=81).astype(float)
        nv = n_deg @ cnt
        cv = c_deg @ cnt
        if cv.max() == 0:
            rho_vals[b] = np.nan
            continue
        rho_vals[b] = rank_corr(nv, cv)
    valid = rho_vals[~np.isnan(rho_vals)]
    return {
        "block_size": block_size,
        "rho_mean": round(float(valid.mean()), 4),
        "rho_sd": round(float(valid.std()), 4),
        "rho_lo": round(float(np.quantile(valid, 0.025)), 4),
        "rho_hi": round(float(np.quantile(valid, 0.975)), 4),
        "frac_positive": round(float((valid > 0).mean()), 4),
        "n_valid": int(len(valid)),
    }


def inject_error(events, type_err, rng):
    """按错误率随机重配受话人（改为名册内随机人物，≠施动者）。"""
    roster = sorted({e["actor"] for e in events})
    n_err = int(round(len(events) * type_err))
    idxs = rng.choice(len(events), size=max(n_err, 0), replace=False)
    for i in idxs:
        e = events[i]
        candidates = [c for c in roster if c != e["actor"]]
        if not candidates:
            continue
        e["recipient"] = candidates[int(rng.integers(0, len(candidates)))]
    return events


def build_wdegree(events, cids, idx):
    w = np.zeros(len(cids))
    for e in events:
        a, b = e["actor"], e["recipient"]
        if a in idx:
            w[idx[a]] += 1
        if b in idx:
            w[idx[b]] += 1
    return w


def main():
    cids, idx, N, C, n_deg, c_deg = load_wide_ncag_inputs()
    n = len(cids)
    rng = np.random.default_rng(SEED)
    rep = {"n_chars": n, "seed": SEED, "n_perm": N_PERM, "n_boot": N_BOOT,
           "n_inject": N_INJECT}

    # ---------- C1 块长敏感性 ----------
    rep["block_sensitivity"] = [
        block_bootstrap(n_deg, c_deg, 1, rng),
        block_bootstrap(n_deg, c_deg, 5, rng),
        block_bootstrap(n_deg, c_deg, 10, rng),
    ]

    # ---------- C2 表示变体 p 值族 + BH ----------
    rows = read_csv(WRES / "ncag_wide.csv")
    cols = {c: np.array([float(r[c]) for r in rows])
            for c in ("N_betweenness", "C_jaccard_wdegree", "N_cooc_wdegree",
                      "N_dialog_wdegree", "N_event_wdegree", "C_comment_units",
                      "N_rate", "C_rate")}
    N_btw, C_jac = cols["N_betweenness"], cols["C_jaccard_wdegree"]
    cooc_w, N_dialog = cols["N_cooc_wdegree"], cols["N_dialog_wdegree"]
    variants = {
        "main N×C": (N, C),
        "corrected rate": (cols["N_rate"], cols["C_rate"]),
        "betweenness": (N_btw, C),
        "jaccard": (N, C_jac),
        "cooc": (cooc_w, C),
        "dialog_only": (N_dialog, C),
    }
    fam = {}
    for name, (a, b) in variants.items():
        rho_obs = rank_corr(a, b)
        nulls = np.zeros(N_PERM)
        for i in range(N_PERM):
            nulls[i] = rank_corr(a, rng.permutation(b))
        p = float(np.mean(np.abs(nulls) >= abs(rho_obs)))
        fam[name] = {"rho": round(rho_obs, 4), "p": round(p, 4)}
    rep["variant_family"] = fam
    ps = sorted([v["p"] for v in fam.values()])
    m = len(ps)
    bh = [min(p * m / (i + 1), 1.0) for i, p in enumerate(ps)]
    for i in range(len(bh) - 2, -1, -1):
        bh[i] = min(bh[i], bh[i + 1])
    rep["bh_corrected"] = [round(x, 4) for x in bh]
    rep["bh_note"] = ("Benjamini-Hochberg over 6 representation-variant p-values; "
                      "all p<=0.05 remain p<=0.05 after correction" if all(
                          x <= 0.05 for x in bh) else "some variant p-values rise")

    # ---------- B 标注误差注入 ----------
    events = []
    for e in read_jsonl(WIDE / "events_wide.jsonl"):
        if e.get("recipient") and e["recipient_kind"] in ("hearer", "target"):
            events.append(e)
    base_w = build_wdegree(events, cids, idx)
    base_rho = rank_corr(base_w, C)
    base_ncag = pct(C) - pct(base_w)
    base_top = set(np.argsort(-base_ncag)[:10])

    scen = {}
    scenarios = {"uniform_15.64": UNIFORM_ERR, **TYPE_ERR}
    for name, err in scenarios.items():
        rhos, tau_med, top_overlap = [], [], []
        for run in range(N_INJECT):
            rng_run = np.random.default_rng(SEED + run + 1)
            ev = inject_error([dict(e) for e in events], err, rng_run)
            w = build_wdegree(ev, cids, idx)
            rhos.append(rank_corr(w, C))
            ncag = pct(C) - pct(w)
            tau_med.append(rank_corr(ncag, base_ncag))
            top_overlap.append(len(set(np.argsort(-ncag)[:10]) & base_top) / 10)
        scen[name] = {
            "error_rate": err,
            "rho_mean": round(float(np.mean(rhos)), 4),
            "rho_lo": round(float(np.quantile(rhos, 0.025)), 4),
            "rho_hi": round(float(np.quantile(rhos, 0.975)), 4),
            "frac_rho_p005": round(float(np.mean([1 if abs(r) >= 0.2429 else 0
                                                  for r in rhos])), 4),
            "ncag_rank_spearman_mean": round(float(np.mean(tau_med)), 4),
            "top10_overlap_mean": round(float(np.mean(top_overlap)), 4),
        }
    rep["error_injection"] = {
        "base_events": len(events),
        "base_rho": round(base_rho, 4),
        "base_top10_ncag": sorted([cids[i] for i in base_top]),
        "scenarios": scen,
        "note": ("受话人错误按评估实测率注入并随机重配到名册内其他人物（100 次/场景）；"
                 "q975 参考宽口径置换零分布 0.2429。"),
    }
    write_json(WRES / "robustness_supplement.json", rep)
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    main()
