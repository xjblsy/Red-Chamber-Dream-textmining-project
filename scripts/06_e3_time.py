# -*- coding: utf-8 -*-
"""E3：时间粒度敏感性

- 逐回网络：密度、活跃人物数、权重合计
- 5回/10回窗口：人物加权度份额轨迹、窗口内排名
- 粒度对照：同一时间位置 5回 vs 10回 的排名 Spearman
- 全书静态盲区：逐回进入前5但全书排名在10名外的人物
- 互动类型：书级各类型网络规模与排名相关
输出：results/e3/
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, load_characters, read_csv, write_csv, write_json,
    log_experiment, RANDOM_SEED,
)

E3 = RESULTS / "e3"
KEY = ["baoyu", "daiyu", "baochai", "xifeng", "xiren", "qingwen", "pinger",
       "xiangyun", "qinkeqing", "xiangling"]


def main():
    chars = load_characters()
    cids = [c["cid"] for c in chars]
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    edges = read_csv(DATA / "edges_narrative.csv")

    # ---------------- 逐回 ----------------
    chap_edges = [r for r in edges if r["window_type"] == "chapter"
                  and r["event_type"] == "ALL"]
    chap_deg = defaultdict(Counter)
    chap_meta = {}
    for r in chap_edges:
        ch = int(r["window_id"])
        w = int(r["weight"])
        chap_deg[ch][r["source"]] += w
        chap_deg[ch][r["target"]] += w
        meta = chap_meta.setdefault(ch, {"edges": 0, "weight": 0})
        meta["edges"] += 1
        meta["weight"] += w

    per_chapter = []
    for ch in range(1, 81):
        deg = chap_deg.get(ch, Counter())
        active = len([c for c in cids if deg.get(c, 0) > 0])
        density = (len(deg) and chap_meta[ch]["edges"] / (30 * 29 / 2)) if ch in chap_meta else 0
        top5 = sorted([c for c in cids if deg.get(c, 0) > 0],
                      key=lambda c: deg[c], reverse=True)[:5]
        per_chapter.append({
            "chapter": ch,
            "n_edges": chap_meta.get(ch, {}).get("edges", 0),
            "total_weight": chap_meta.get(ch, {}).get("weight", 0),
            "n_active_chars": active,
            "density_fixed30": round(density, 4),
            "top5": "|".join(cid2name[c] for c in top5),
        })
    write_csv(E3 / "per_chapter_summary.csv", per_chapter, list(per_chapter[0].keys()))

    # ---------------- 5/10 回窗口轨迹 ----------------
    def window_deg(window_type):
        out = defaultdict(Counter)  # wid -> char -> weight
        for r in edges:
            if r["window_type"] != window_type or r["event_type"] != "ALL":
                continue
            wid = int(r["window_id"]) if r["window_id"].isdigit() else r["window_id"]
            out[wid][r["source"]] += int(r["weight"])
            out[wid][r["target"]] += int(r["weight"])
        return out

    w5, w10 = window_deg("window5"), window_deg("window10")

    traj_rows = []
    for wid in sorted(w5):
        tot = sum(w5[wid].values()) / 2
        row = {"window5_start": wid, "total_weight": int(tot)}
        for cid in KEY:
            row[cid2name[cid]] = round(w5[wid].get(cid, 0) / tot, 4) if tot else 0
        traj_rows.append(row)
    write_csv(E3 / "key_trajectories.csv", traj_rows,
              ["window5_start", "total_weight"] + [cid2name[c] for c in KEY])

    # ---------------- 粒度对照：5回 vs 10回 排名相关 ----------------
    gran_rows = []
    for wid5 in sorted(w5):
        wid10 = ((wid5 - 1) // 10) * 10 + 1
        common = [c for c in cids if w5[wid5].get(c, 0) + w10[wid10].get(c, 0) > 0]
        if len(common) < 4:
            continue
        v5 = [w5[wid5].get(c, 0) for c in common]
        v10 = [w10[wid10].get(c, 0) for c in common]
        rho, p = spearmanr(v5, v10)
        gran_rows.append({"window5_start": wid5, "window10_start": wid10,
                          "n_chars": len(common), "spearman": round(float(rho), 4)})
    write_csv(E3 / "granularity_spearman.csv", gran_rows,
              ["window5_start", "window10_start", "n_chars", "spearman"])

    # 相邻5回窗口排名稳定性
    adj = []
    for a, b in zip(sorted(w5)[:-1], sorted(w5)[1:]):
        common = [c for c in cids if w5[a].get(c, 0) + w5[b].get(c, 0) > 0]
        if len(common) < 4:
            continue
        rho, _ = spearmanr([w5[a].get(c, 0) for c in common],
                           [w5[b].get(c, 0) for c in common])
        adj.append(float(rho))

    # ---------------- 全书静态盲区 ----------------
    book_rank = {}
    summary_rows = read_csv(RESULTS / "character_summary.csv")
    ordered = sorted(summary_rows, key=lambda r: float(r["event_wdegree"]), reverse=True)
    for i, r in enumerate(ordered, start=1):
        book_rank[r["character_id"]] = i
    top5_chaps = defaultdict(list)
    for ch in range(1, 81):
        deg = chap_deg.get(ch, Counter())
        active = sorted([c for c in cids if deg.get(c, 0) > 0],
                        key=lambda c: deg[c], reverse=True)[:5]
        for c in active:
            top5_chaps[c].append(ch)
    blind = []
    for cid in cids:
        chapters_in_top5 = top5_chaps.get(cid, [])
        book_r = book_rank[cid]
        if chapters_in_top5 and book_r > 10:
            blind.append({
                "character": cid2name[cid],
                "book_rank": book_r,
                "n_chapters_top5": len(chapters_in_top5),
                "example_chapters": "|".join(map(str, chapters_in_top5[:8])),
            })
    blind.sort(key=lambda r: r["n_chapters_top5"], reverse=True)
    write_csv(E3 / "book_blind_spots.csv",
              blind, ["character", "book_rank", "n_chapters_top5", "example_chapters"])

    # 排名波动（参与互动的回目内）
    volatility = []
    for cid in cids:
        ranks = []
        for ch in range(1, 81):
            deg = chap_deg.get(ch, Counter())
            active = [c for c in cids if deg.get(c, 0) > 0]
            if cid in active and len(active) >= 5:
                ranks.append(sorted(active, key=lambda c: deg[c], reverse=True).index(cid) + 1)
        if ranks:
            volatility.append({
                "character": cid2name[cid],
                "chapters_active": len(ranks),
                "rank_mean": round(float(np.mean(ranks)), 2),
                "rank_sd": round(float(np.std(ranks)), 2),
                "rank_min": int(min(ranks)),
                "rank_max": int(max(ranks)),
                "book_rank": book_rank[cid],
            })
    volatility.sort(key=lambda r: r["rank_sd"], reverse=True)
    write_csv(E3 / "rank_volatility.csv", volatility, list(volatility[0].keys()))

    # ---------------- 互动类型网络 ----------------
    type_stats = []
    for et in ["對話", "衝突", "幫助/合作", "贈予/傳話"]:
        rows = [r for r in edges if r["window_type"] == "book" and r["event_type"] == et]
        deg = Counter()
        for r in rows:
            deg[r["source"]] += int(r["weight"])
            deg[r["target"]] += int(r["weight"])
        type_stats.append({
            "event_type": et, "n_edges": len(rows),
            "total_weight": sum(int(r["weight"]) for r in rows),
            "n_chars_with_degree": len(deg),
            "top5": "|".join(cid2name[c] for c, _ in deg.most_common(5)),
        })
    write_csv(E3 / "type_network_stats.csv", type_stats, list(type_stats[0].keys()))

    # 类型排名相关（对话 vs 其他合并）
    def degree_vector(etypes):
        deg = Counter()
        for r in edges:
            if r["window_type"] == "book" and r["event_type"] in etypes:
                deg[r["source"]] += int(r["weight"])
                deg[r["target"]] += int(r["weight"])
        return [deg.get(c, 0) for c in cids]

    v_dialog = degree_vector(["對話"])
    v_non = degree_vector(["衝突", "幫助/合作", "贈予/傳話"])
    rho_type, p_type = spearmanr(v_dialog, v_non)

    summary = {
        "chapter_density_mean": round(float(np.mean([r["density_fixed30"] for r in per_chapter])), 4),
        "chapter_density_max": round(float(np.max([r["density_fixed30"] for r in per_chapter])), 4),
        "chapter_edges_mean": round(float(np.mean([r["n_edges"] for r in per_chapter])), 2),
        "granularity_spearman_mean": round(float(np.mean([r["spearman"] for r in gran_rows])), 4),
        "granularity_spearman_min": round(float(np.min([r["spearman"] for r in gran_rows])), 4),
        "adjacent_window_spearman_mean": round(float(np.mean(adj)), 4),
        "dialog_vs_non_dialog_rank_spearman": round(float(rho_type), 4),
        "n_blind_spot_chars": len(blind),
        "blind_spot_top": blind[:5],
        "type_network_stats": type_stats,
        "seed": RANDOM_SEED,
    }
    write_json(E3 / "e3_summary.json", summary)
    log_experiment("06_e3_time.py", "E3", {"seed": RANDOM_SEED},
                   len(per_chapter), "E3 时间粒度敏感性")
    print("逐回密度均值:", summary["chapter_density_mean"],
          "| 5vs10 Spearman均值:", summary["granularity_spearman_mean"],
          "| 相邻窗口:", summary["adjacent_window_spearman_mean"])
    print("对话 vs 非对话排名相关:", summary["dialog_vs_non_dialog_rank_spearman"])
    print("全书盲区人物:", [(b['character'], b['book_rank'], b['n_chapters_top5']) for b in blind[:8]])
    print("波动最大:", [(v['character'], v['rank_sd']) for v in volatility[:6]])


if __name__ == "__main__":
    main()
