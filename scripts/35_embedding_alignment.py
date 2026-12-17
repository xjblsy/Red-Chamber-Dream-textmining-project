# -*- coding: utf-8 -*-
"""#62 嵌入语义对齐：正文↔脂批语义通道（对照 NCAG 统计共现通道）。

思路（方法对照叙事）：
- 通道 A（NCAG，已有）：人物在叙事段/脂批中的字面共现 + 机会校正；
- 通道 B（本脚本）：把叙事段与脂批编码为句向量，用余弦相似建立
  「脂批 → 对齐叙事段」与「叙事段 → 对齐脂批」的语义耦合，
  再由对齐端的 mention 聚合出人物注意力。

验证与对照：
1. 锚点回收（语义通道有效性）：2,872 条有锚批语的 top-1 / top-5 命中率
   （全局与同回两种检索范围，对照随机基线）。
2. 通道内一致：语义注意力 vs 字面共现（Spearman + top10 重合）。
3. 通道间对照：ρ(N_semantic, C_semantic) vs NCAG 的 ρ(N, C)（spearman_N_C_observed），
   并附排列基线（打乱对齐关系 200 次 → 零分布）。

用法：
  python -X utf8 scripts/35_embedding_alignment.py all
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, RANDOM_SEED, read_jsonl, write_csv, write_json  # noqa: E402

RES = RESULTS / "wide" / "embedding_alignment"
RES.mkdir(parents=True, exist_ok=True)
CACHE = DATA / "wide" / "annotation" / "embed_cache.npz"
MODEL_NAME = "BAAI/bge-small-zh-v1.5"
TOP_K = 5
MAX_CHARS = 400
N_PERMS = 200


def load_embedder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL_NAME)


def encode(texts, model, cache_key):
    """编码并缓存（npz）。"""
    if CACHE.exists():
        z = np.load(CACHE, allow_pickle=True)
        if cache_key in z:
            return z[cache_key]
    model.encode([""])  # 预热
    vecs = model.encode(
        [t[:MAX_CHARS] for t in texts],
        batch_size=32, normalize_embeddings=True, show_progress_bar=False,
    ).astype(np.float32)
    if CACHE.exists():
        with np.load(CACHE, allow_pickle=True) as z:
            old = {k: z[k] for k in z.files}
    else:
        old = {}
    old[cache_key] = vecs
    np.savez(CACHE, **old)
    return vecs


def topk_align(sim, k):
    """sim: (n_query, n_doc)。返回 (idx, val) 各 (n_query, k)。"""
    idx = np.argpartition(-sim, kth=min(k, sim.shape[1] - 1), axis=1)[:, :k]
    val = np.take_along_axis(sim, idx, axis=1)
    order = np.argsort(-val, axis=1)
    idx = np.take_along_axis(idx, order, axis=1)
    val = np.take_along_axis(val, order, axis=1)
    return idx, val


def char_attention(aligned_idx, aligned_val, unit_mentions, char_order):
    """对齐端 mention 聚合 → (n_query, n_char) 注意力（逐条归一）。"""
    n_q, k = aligned_idx.shape
    att = np.zeros((n_q, len(char_order)), dtype=np.float32)
    for qi in range(n_q):
        wsum = 0.0
        for j in range(k):
            u = aligned_idx[qi, j]
            w = float(aligned_val[qi, j])
            if w <= 0:
                continue
            for cid, cnt in unit_mentions[u].items():
                if cid in char_order:
                    n = cnt.get("count", cnt) if isinstance(cnt, dict) else cnt
                    att[qi, char_order[cid]] += w * n
            wsum += w
        if wsum > 0:
            att[qi] /= wsum
    return att


def main():
    rng = np.random.default_rng(RANDOM_SEED)
    units = read_jsonl(DATA / "wide" / "text_units_wide.jsonl")
    comments = read_jsonl(DATA / "comment_units.jsonl")
    texts = [u["text"] for u in units]
    com_texts = [c["comment"] for c in comments]
    print("units:", len(units), "comments:", len(comments))

    model = load_embedder()
    Vn = encode(texts, model, "units")
    Vc = encode(com_texts, model, "comments")
    print("embed dims:", Vn.shape, Vc.shape)

    sim = Vc @ Vn.T  # (n_comment, n_unit) 余弦（已归一）
    n_u, n_c = len(units), len(comments)
    ch_of_u = np.array([u["chapter"] for u in units])
    ch_of_c = np.array([c["chapter"] for c in comments])

    # ---- 1. 锚点回收 ----
    anchor_mask = np.array([bool(c.get("anchor_unit_id")) for c in comments])
    unit_index = {u["unit_id"]: i for i, u in enumerate(units)}
    anchor_idx = np.array([
        unit_index.get(c.get("anchor_unit_id"), -1) for c in comments])
    qs = np.where(anchor_mask & (anchor_idx >= 0))[0]
    print("anchored comments:", len(qs))

    def hit_rate(mask_sim):
        """mask_sim: 检索相似矩阵；返回 top1/top5 命中率与 MRR。"""
        idx, _ = topk_align(mask_sim[qs], TOP_K)
        top1 = np.mean(idx[:, 0] == anchor_idx[qs])
        top5 = np.mean((idx == anchor_idx[qs][:, None]).any(axis=1))
        # MRR 用全排序太重，改用 top5 内的平均倒数排名
        ranks = np.array([
            np.where(idx[i] == anchor_idx[qs[i]])[0][0] + 1
            for i in range(len(qs)) if (idx[i] == anchor_idx[qs[i]]).any()
        ])
        mrr5 = float(np.mean(1.0 / ranks)) if len(ranks) else 0.0
        return float(top1), float(top5), mrr5

    g_t1, g_t5, g_mrr = hit_rate(sim)
    same_ch = np.where(ch_of_c[:, None] == ch_of_u[None, :], sim, -1.0)
    s_t1, s_t5, s_mrr = hit_rate(same_ch)
    # 随机基线：同回范围内随机检索的 top1 命中率 ≈ 1/同回段数
    n_units_by_ch = Counter(ch_of_u.tolist())
    baseline_t1 = float(np.mean([1.0 / max(n_units_by_ch[ch_of_c[i]], 1)
                                 for i in qs]))
    # 全库随机基线
    baseline_global = 1.0 / n_u

    # ---- 2. 语义 → 人物注意力 ----
    char_order = {cid: i for i, cid in enumerate(sorted({
        cid for u in units for cid in u.get("mentions", [])}))}
    unit_mentions = [u.get("mention_detail", {}) for u in units]
    com_mentions = [c.get("mention_detail", {}) for c in comments]
    char_names = {}
    # 取人物名（从 characters_wide.csv）
    import csv as _csv
    with open(DATA / "wide" / "characters_wide.csv", encoding="utf-8-sig") as f:
        for row in _csv.DictReader(f):
            if row["character_id"] in char_order:
                char_names[row["character_id"]] = row["name_trad"]

    # C_semantic: 脂批 → top-k 叙事段 → mention 注意力（逐条归一后全库求和）
    idx_c, val_c = topk_align(sim, TOP_K)
    att_c = char_attention(idx_c, val_c, unit_mentions, char_order)
    C_sem = att_c.sum(axis=0)

    # N_semantic: 叙事段 → top-k 脂批 → mention 注意力
    simT = sim.T
    idx_n, val_n = topk_align(simT, TOP_K)
    att_n = char_attention(idx_n, val_n, com_mentions, char_order)
    N_sem = att_n.sum(axis=0)

    # 字面基线：直接 mention 频次
    def _cnt(mention_detail, c):
        v = mention_detail.get(c, 0)
        return v.get("count", v) if isinstance(v, dict) else v

    C_lex = np.array([sum(_cnt(com_mentions[i], c) for i in range(n_c))
                      for c in char_order])
    N_lex = np.array([sum(_cnt(unit_mentions[i], c) for i in range(n_u))
                      for c in char_order])

    chars = list(char_order)
    names = [char_names.get(c, c) for c in chars]

    # ---- 3. NCAG 对照（同集合、同口径） ----
    ncag = {}
    with open(RESULTS / "wide" / "ncag_wide.csv", encoding="utf-8-sig") as f:
        for row in _csv.DictReader(f):
            ncag[row["character_id"]] = {
                "N_event_wdegree": float(row["N_event_wdegree"]),
                "C_mentions_total": float(row["C_mentions_total"]),
                "C_comment_units": float(row["C_comment_units"]),
                "N_cooc_wdegree": float(row["N_cooc_wdegree"]),
            }
    chars = list(char_order)
    names = [char_names.get(c, c) for c in chars]
    # NCAG 口径的公共集合：两通道都活跃（event_wdegree>0 且 comment_units>0）
    common_ncag = [c for c in chars if c in ncag
                   and ncag[c]["N_event_wdegree"] > 0
                   and ncag[c]["C_comment_units"] > 0]
    ci_all = [char_order[c] for c in chars if c in ncag]
    cn_idx = [char_order[c] for c in common_ncag]

    def rho(a, b):
        if np.std(a) == 0 or np.std(b) == 0:
            return None
        return float(spearmanr(a, b).correlation)

    # 统计通道（字面共现）复现 NCAG 观测
    N_ev_c = np.array([ncag[c]["N_event_wdegree"] for c in common_ncag])
    C_cu_c = np.array([ncag[c]["C_comment_units"] for c in common_ncag])
    rho_stat = rho(N_ev_c, C_cu_c)
    # 语义通道同集合
    N_sem_c = N_sem[cn_idx]
    C_sem_c = C_sem[cn_idx]
    rho_sem = rho(N_sem_c, C_sem_c)
    rho_sem_all = rho(N_sem[ci_all], C_sem[ci_all])

    # 通道内一致（语义 vs 字面，全 80 人）
    N_ev_all = np.array([ncag[c]["N_event_wdegree"] for c in chars if c in ncag])
    C_cu_all = np.array([ncag[c]["C_comment_units"] for c in chars if c in ncag])
    r_N_sem_ev = rho(N_sem[ci_all], N_ev_all)
    r_C_sem_cu = rho(C_sem[ci_all], C_cu_all)
    r_lex_sem_n = rho(N_lex[ci_all], N_sem[ci_all])
    r_lex_sem_c = rho(C_lex[ci_all], C_sem[ci_all])

    # ---- 4. 人物重标号零模型：跨通道一致是否依赖人物身份 ----
    # 对 C 向量做人物重标号（permutation），保持边际分布不变、
    # 只破坏 N↔C 的跨通道对应。统计与语义两通道同做。
    def relabel_null(Nv, Cv, n_perms):
        nulls = []
        for _ in range(n_perms):
            perm = rng.permutation(len(Cv))
            nulls.append(rho(Nv, Cv[perm]) or 0.0)
        return np.array(nulls)

    null_stat = relabel_null(N_ev_c, C_cu_c, N_PERMS)
    null_sem = relabel_null(N_sem_c, C_sem_c, N_PERMS)
    p_stat = float((np.sum(null_stat >= rho_stat) + 1) / (N_PERMS + 1))
    p_sem = float((np.sum(null_sem >= rho_sem) + 1) / (N_PERMS + 1))

    # 锚点命中显著性（Poisson-二项正态近似，逐条机会不等）
    n_ch_probs = np.array([1.0 / max(n_units_by_ch[ch_of_c[i]], 1)
                           for i in qs])
    exp_hits = float(n_ch_probs.sum())
    var_hits = float((n_ch_probs * (1 - n_ch_probs)).sum())
    hits = int(round(s_t1 * len(qs)))
    z = (hits - exp_hits) / np.sqrt(var_hits)
    from scipy.stats import norm
    p_anchor = float(2 * norm.sf(abs(z)))
    hits5 = int(round(s_t5 * len(qs)))
    p5_ch_probs = np.array([
        1 - np.prod([1 - 1.0 / max(n_units_by_ch[ch_of_c[i]], 1)
                     for _ in range(min(TOP_K, n_units_by_ch[ch_of_c[i]]))])
        for i in qs])
    exp5 = float(p5_ch_probs.sum())
    var5 = float((p5_ch_probs * (1 - p5_ch_probs)).sum())
    z5 = (hits5 - exp5) / np.sqrt(var5)
    p_anchor5 = float(2 * norm.sf(abs(z5)))

    def top10(v):
        return set(np.argsort(-v)[:10].tolist())

    overlap = {
        "N_semantic_vs_N_event": len(top10(N_sem[ci_all]) & top10(N_ev_all)),
        "C_semantic_vs_C_ncag": len(top10(C_sem[ci_all]) & top10(C_cu_all)),
        "N_semantic_vs_C_semantic": len(top10(N_sem[cn_idx]) & top10(C_sem[cn_idx])),
        "N_event_vs_C_ncag": len(top10(N_ev_c) & top10(C_cu_c)),
    }

    summary = {
        "meta": {
            "model": MODEL_NAME, "n_units": n_u, "n_comments": n_c,
            "n_anchored": int(len(qs)), "top_k": TOP_K, "n_perms": N_PERMS,
            "seed": RANDOM_SEED, "n_common_ncag": len(common_ncag),
        },
        "anchor_retrieval": {
            "global_top1": round(g_t1, 4), "global_top5": round(g_t5, 4),
            "global_mrr5": round(g_mrr, 4),
            "same_chapter_top1": round(s_t1, 4),
            "same_chapter_top5": round(s_t5, 4),
            "same_chapter_mrr5": round(s_mrr, 4),
            "baseline_same_chapter_random_top1": round(baseline_t1, 4),
            "baseline_global_random_top1": round(baseline_global, 4),
            "z_same_chapter_top1": round(z, 2),
            "p_same_chapter_top1": p_anchor,
            "p_same_chapter_top5": p_anchor5,
        },
        "correlations": {
            "set": "NCAG 双通道活跃人物（event_wdegree>0 且 comment_units>0）",
            "rho_statistical_N_C": round(rho_stat, 4),
            "rho_semantic_N_C": round(rho_sem, 4),
            "rho_semantic_N_C_all80": round(rho_sem_all, 4) if rho_sem_all is not None else None,
            "delta_semantic_minus_statistical": round((rho_sem - rho_stat), 4),
            "rho_N_semantic_vs_N_event": round(r_N_sem_ev, 4) if r_N_sem_ev is not None else None,
            "rho_C_semantic_vs_C_ncag": round(r_C_sem_cu, 4) if r_C_sem_cu is not None else None,
            "rho_N_lexical_vs_N_semantic": round(r_lex_sem_n, 4),
            "rho_C_lexical_vs_C_semantic": round(r_lex_sem_c, 4),
            "ncag_reference_spearman_N_C": None,
        },
        "relabel_null": {
            "statistical": {
                "null_mean": round(float(null_stat.mean()), 4),
                "null_sd": round(float(null_stat.std()), 4),
                "null_q975": round(float(np.quantile(null_stat, 0.975)), 4),
                "p": p_stat,
            },
            "semantic": {
                "null_mean": round(float(null_sem.mean()), 4),
                "null_sd": round(float(null_sem.std()), 4),
                "null_q975": round(float(np.quantile(null_sem, 0.975)), 4),
                "p": p_sem,
            },
        },
        "top10_overlap": overlap,
    }
    ncag_sum = json.load(open(RESULTS / "wide" / "ncag_summary_wide.json",
                              encoding="utf-8"))
    summary["correlations"]["ncag_reference_spearman_N_C"] = \
        ncag_sum.get("spearman_N_C_observed")

    write_json(RES / "embedding_summary.json", summary)

    # 人物得分表
    rows = []
    for c in [x for x in chars if x in ncag]:
        k = char_order[c]
        rows.append({
            "character_id": c, "character": char_names.get(c, c),
            "N_semantic": round(float(N_sem[k]), 4),
            "C_semantic": round(float(C_sem[k]), 4),
            "N_lexical": round(float(N_lex[k]), 4),
            "C_lexical": round(float(C_lex[k]), 4),
            "N_event_wdegree": round(ncag[c]["N_event_wdegree"], 4),
            "C_comment_units": round(ncag[c]["C_comment_units"], 4),
            "in_common_ncag": c in common_ncag,
        })
    write_csv(RES / "character_semantic_scores.csv", rows, list(rows[0].keys()))

    # 锚点批语对齐明细（只写有锚的）
    qs_list = qs.tolist()
    detail = []
    for i in qs_list:
        sims = sim[i]
        order = np.argsort(-sims)
        rank = int(np.where(order == anchor_idx[i])[0][0]) + 1
        detail.append({
            "comment_id": comments[i]["comment_id"],
            "chapter": comments[i]["chapter"],
            "anchor_unit_id": comments[i]["anchor_unit_id"],
            "anchor_rank_global": rank,
            "top1_unit_id": units[int(order[0])]["unit_id"],
            "top1_chapter": units[int(order[0])]["chapter"],
            "top1_sim": round(float(sims[order[0]]), 4),
            "anchor_sim": round(float(sims[anchor_idx[i]]), 4),
        })
    write_csv(RES / "anchor_alignment_detail.csv", detail, list(detail[0].keys()))

    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("->", RES)


if __name__ == "__main__":
    main()
