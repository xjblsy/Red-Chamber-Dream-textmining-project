# -*- coding: utf-8 -*-
"""图表：方法示意、双层表示、NCAG、置换基线、时间粒度、案例区间

输出 figures/：
  fig1_pipeline.png            方法与数据流示意
  fig2_bipartite_projection.png 二部图统计 + 直接/Jaccard 投影热图
  fig3_ncag_scatter.png        P_N × P_C 散点（NCAG 为对角偏离）
  fig4_permutation.png         置换零分布与观测值
  fig5_time_granularity.png    5回窗口轨迹 + 逐回事件量
  fig6_ncag_ci.png             NCAG 排序与回目 bootstrap 区间
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, FIGURES, read_csv, read_jsonl, setup_matplotlib,
)

plt = setup_matplotlib()
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

INK = "#2b2b2b"
RED = "#b0413e"
BLUE = "#3a6ea5"
GREY = "#8a8a8a"


def box(ax, x, y, w, h, text, fc="#f5f1e8", ec=INK, fs=10, lw=1.2):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
                       fc=fc, ec=ec, lw=lw, transform=ax.transAxes)
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, color=INK, transform=ax.transAxes, linespacing=1.5)


def arrow(ax, p1, p2, color=INK, lw=1.4, style="-|>", rad=0.0):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=13,
                                 lw=lw, color=color, transform=ax.transAxes,
                                 connectionstyle=f"arc3,rad={rad}"))


def fig1():
    sa = json.load(open(RESULTS / "stage_a_summary.json", encoding="utf-8"))
    sb = json.load(open(RESULTS / "stage_b_summary.json", encoding="utf-8"))
    fig, ax = plt.subplots(figsize=(12, 6.4))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")

    ax.text(0.5, 0.965, "双视角动态网络与 NCAG 计算流程", ha="center", va="center",
            fontsize=15, color=INK, weight="bold")

    # 正文支线
    box(ax, 0.035, 0.70, 0.235, 0.15,
        f"正文（前八十回）\n{sa['n_text_units']} 段 / {sa['n_text_chars']:,} 字\n庚辰本为底本", fs=10)
    box(ax, 0.315, 0.70, 0.235, 0.15,
        f"事件抽取（规则）\n{sb['n_events']} 条事件\n對話/衝突/幫助/贈予傳話", fs=10)
    box(ax, 0.595, 0.70, 0.235, 0.15,
        "叙述层事件网络\n全书 + 逐回 + 5回 + 10回\n快照（N_i 加权度）", fs=10)

    # 脂批支线
    box(ax, 0.035, 0.44, 0.235, 0.15,
        f"脂批（前八十回对应批语）\n{sa['n_comment_units']} 条批语\n甲戌/庚辰/蒙府等版本", fs=10)
    box(ax, 0.315, 0.44, 0.235, 0.15,
        f"人物—批语二部图\n{sa['n_incidence_edges']} 条人物×批语边\n（显式提及，规则层）", fs=10)
    box(ax, 0.595, 0.44, 0.235, 0.15,
        "投影：直接 AA^T / Jaccard\n共同关注网络\n（C_i 被批注单元数）", fs=10)

    arrow(ax, (0.27, 0.775), (0.315, 0.775))
    arrow(ax, (0.55, 0.775), (0.595, 0.775))
    arrow(ax, (0.27, 0.515), (0.315, 0.515))
    arrow(ax, (0.55, 0.515), (0.595, 0.515))

    # 汇合
    box(ax, 0.255, 0.245, 0.49, 0.12,
        "人物层比较：秩百分位 P_N 与 P_C\nNCAG = P_C − P_N（机会校正、替代指标、bootstrap）",
        fc="#eef1f7", fs=10.5)
    arrow(ax, (0.83, 0.66), (0.70, 0.365), rad=-0.32)
    arrow(ax, (0.72, 0.44), (0.64, 0.365), rad=0.0)

    box(ax, 0.035, 0.045, 0.28, 0.13,
        "稳健性一：置换基线\n1000 次整体/分层置换\n检验层间耦合与极值", fc="#fbf6ef", fs=9.5)
    box(ax, 0.36, 0.045, 0.28, 0.13,
        "稳健性二：回目区块 bootstrap\n1000 次重抽 80 回\nNCAG 区间与前三名稳定性", fc="#fbf6ef", fs=9.5)
    box(ax, 0.685, 0.045, 0.28, 0.13,
        "稳健性三：表示与口径\n直接/Jaccard/余弦；共现/对话\n只；机会校正与替代中心性", fc="#fbf6ef", fs=9.5)
    arrow(ax, (0.5, 0.245), (0.175, 0.175), rad=0.05)
    arrow(ax, (0.5, 0.245), (0.5, 0.175))
    arrow(ax, (0.5, 0.245), (0.825, 0.175), rad=-0.05)

    fig.savefig(FIGURES / "fig1_pipeline.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def fig2():
    rows = read_csv(RESULTS / "e2" / "results_person.csv")
    order = [r["character_id"] for r in sorted(rows, key=lambda r: -int(r["C_comment_units"]))]
    names = {r["character_id"]: r["character"] for r in rows}
    n = len(order)
    idx = {c: i for i, c in enumerate(order)}
    D = np.zeros((n, n)); J = np.zeros((n, n))
    for r in read_csv(DATA / "proj_direct.csv"):
        i, j = idx[r["source"]], idx[r["target"]]
        D[i, j] = D[j, i] = float(r["weight"])
    for r in read_csv(DATA / "proj_jaccard.csv"):
        i, j = idx[r["source"]], idx[r["target"]]
        J[i, j] = J[j, i] = float(r["weight"])

    # 批语多人规模 → 对边贡献
    comments = read_jsonl(DATA / "comment_units.jsonl")
    m = Counter(len(c["mentions"]) for c in comments)
    pairs = {k: k * (k - 1) // 2 * v for k, v in m.items()}
    total_pairs = sum(pairs.values())
    buckets = ["1人", "2人", "3–4人", "≥5人"]
    b_comments = [m.get(1, 0), m.get(2, 0), m.get(3, 0) + m.get(4, 0),
                  sum(v for k, v in m.items() if k >= 5)]
    b_pairs = [0, pairs.get(2, 0), pairs.get(3, 0) + pairs.get(4, 0),
               sum(v for k, v in pairs.items() if k >= 5)]
    b_share = [p / total_pairs for p in b_pairs]

    fig = plt.figure(figsize=(13.2, 5.0))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.15, 1.35, 1.35], wspace=0.28)
    ax1 = fig.add_subplot(gs[0, 0])
    x = np.arange(4)
    ax1.bar(x, b_comments, width=0.6, color=GREY, alpha=0.75, label="批语条数")
    ax1.set_xticks(x); ax1.set_xticklabels(buckets)
    ax1.set_ylabel("批语条数", color=INK)
    ax1.set_title("批语涉及人物数分布", fontsize=11)
    ax2 = ax1.twinx()
    ax2.plot(x, b_share, "o-", color=RED, lw=2, label="边贡献占比")
    for xi, s in zip(x, b_share):
        if s > 0:
            ax2.annotate(f"{s:.0%}", (xi, s), textcoords="offset points",
                         xytext=(0, 8), ha="center", color=RED, fontsize=9)
    ax2.set_ylim(0, 0.85); ax2.set_ylabel("投影边贡献占比", color=RED)
    ax2.tick_params(axis="y", labelcolor=RED)
    ax1.text(0.02, 0.96, f"≥3人批语占边贡献 {b_share[2] + b_share[3]:.0%}",
             transform=ax1.transAxes, fontsize=9, va="top", color=INK)

    for ax, M, title, cmap, normdesc in [
        (fig.add_subplot(gs[0, 1]), D, "直接投影 AA^T（对数色标）", "viridis", "log1p"),
        (fig.add_subplot(gs[0, 2]), J, "Jaccard 投影（0–1）", "magma", "raw"),
    ]:
        MM = np.log1p(M) if normdesc == "log1p" else M
        im = ax.imshow(MM, cmap=cmap)
        ax.set_title(title, fontsize=11)
        ax.set_xticks(range(n))
        ax.set_yticks(range(n))
        ax.set_xticklabels([names[c] for c in order], rotation=90, fontsize=5.5)
        ax.set_yticklabels([names[c] for c in order], fontsize=5.5)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02)
    fig.suptitle("脂批层：二部图规模效应与投影归一化（按 C_i 降序排列）", fontsize=13)
    fig.savefig(FIGURES / "fig2_bipartite_projection.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def fig3():
    rows = read_csv(RESULTS / "e2" / "results_person.csv")
    P_N = np.array([float(r["P_N"]) for r in rows])
    P_C = np.array([float(r["P_C"]) for r in rows])
    ncag = P_C - P_N
    N = np.array([float(r["N_event_wdegree"]) for r in rows])
    names = [r["character"] for r in rows]

    fig, ax = plt.subplots(figsize=(8.6, 7.2))
    sc = ax.scatter(P_N, P_C, c=ncag, cmap="coolwarm", vmin=-55, vmax=55,
                    s=30 + 130 * (N / N.max()) ** 0.6, edgecolor="white", lw=0.8, zorder=3)
    ax.plot([0, 100], [0, 100], ls="--", color=GREY, lw=1, zorder=1)
    ax.fill_between([0, 100], [0, 100], [6, 106], color=RED, alpha=0.04, zorder=0)
    ax.fill_between([0, 100], [-6, 94], [0, 100], color=BLUE, alpha=0.04, zorder=0)

    focus = {"秦可卿", "香菱", "賈環", "薛姨媽", "尤氏", "李紈", "賈寶玉", "平兒", "賈珍", "林黛玉", "王熙鳳"}
    offs = {
        "賈寶玉": (7, -9, "left"), "林黛玉": (-7, 9, "right"),
        "王熙鳳": (7, -2, "left"),
        "秦可卿": (6, 7, "left"), "香菱": (6, 6, "left"), "賈環": (6, 6, "left"),
        "薛姨媽": (7, 6, "left"), "尤氏": (6, 7, "left"), "李紈": (6, 7, "left"),
        "平兒": (6, 7, "left"), "賈珍": (6, 7, "left"),
    }
    for i, nm in enumerate(names):
        if nm in focus:
            dx, dy, ha = offs.get(nm, (4, 3, "left"))
            ax.annotate(nm, (P_N[i], P_C[i]), xytext=(dx, dy),
                        textcoords="offset points", fontsize=9, color=INK, ha=ha)
    cb = fig.colorbar(sc, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("NCAG = P_C − P_N", color=INK)
    ax.set_xlabel("叙述层百分位 P_N（事件加权度）")
    ax.set_ylabel("批语层百分位 P_C（被批注单元数）")
    ax.set_title("叙述位置 × 批评注意力：对角线上方=批评相对更多（红），下方=批评相对更少（蓝）", fontsize=11)
    ax.set_xlim(-4, 113); ax.set_ylim(-4, 104)
    ax.grid(alpha=0.25, ls=":")
    fig.savefig(FIGURES / "fig3_ncag_scatter.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def fig4():
    dist = json.load(open(RESULTS / "e2" / "permutation_distributions.json", encoding="utf-8"))
    sm = json.load(open(RESULTS / "e2" / "e2_summary.json", encoding="utf-8"))
    rho = np.array(dist["null_spearman"])
    mx = np.array(dist["null_max_ncag"])
    mn = np.array(dist["null_min_ncag"])

    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.6))
    ax = axes[0]
    ax.hist(rho, bins=32, color=BLUE, alpha=0.65, edgecolor="white")
    obs = sm["spearman_N_C_observed"]
    ax.axvline(obs, color=RED, lw=2.2)
    ax.axvline(0, color=GREY, lw=1, ls=":")
    ax.set_title(f"置换 ρ 零分布（观测 ρ={obs:.3f}，p<0.001）", fontsize=10.5)
    ax.set_xlabel("置换后 ρ"); ax.set_ylabel("频次")
    ax.annotate(f"观测 ρ={obs:.3f}", (obs, ax.get_ylim()[1] * 0.86),
                xytext=(8, 0), textcoords="offset points", color=RED, fontsize=9)

    ax = axes[1]
    ax.hist(mx, bins=32, color=RED, alpha=0.55, edgecolor="white", label="置换 max NCAG")
    ax.hist(mn, bins=32, color=BLUE, alpha=0.55, edgecolor="white", label="置换 min NCAG")
    ax.axvline(sm["observed_max_ncag"], color=RED, lw=2, ls="--")
    ax.axvline(sm["observed_min_ncag"], color=BLUE, lw=2, ls="--")
    ax.set_title("NCAG 极值零分布（观测极值均落在分布内侧）", fontsize=10.5)
    ax.set_xlabel("NCAG 极值"); ax.set_ylabel("频次"); ax.legend(fontsize=8.5, loc="upper center")
    ax.annotate(f"观测 max +{sm['observed_max_ncag']:.0f}", (sm["observed_max_ncag"], 1),
                xytext=(-8, 26), textcoords="offset points", ha="right", color=RED, fontsize=9)
    ax.annotate(f"观测 min {sm['observed_min_ncag']:.0f}", (sm["observed_min_ncag"], 1),
                xytext=(8, 26), textcoords="offset points", ha="left", color=BLUE, fontsize=9)
    fig.suptitle("置换检验：层间正相关成立，但个别极端 NCAG 不超出随机可解释范围", fontsize=13, y=1.02)
    fig.savefig(FIGURES / "fig4_permutation.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def fig5():
    traj = read_csv(RESULTS / "e3" / "key_trajectories.csv")
    chapters = list(range(1, 81))
    per = {int(r["chapter"]): r for r in read_csv(RESULTS / "e3" / "per_chapter_summary.csv")}
    xs = [int(r["window5_start"]) + 2 for r in traj]
    fig, axes = plt.subplots(2, 1, figsize=(12.4, 7.2), sharex=False,
                             gridspec_kw={"height_ratios": [1.45, 1]})

    ax = axes[0]
    show = [("賈寶玉", "#b0413e"), ("林黛玉", "#3a6ea5"), ("王熙鳳", "#2f7d4f"),
            ("秦可卿", "#8e5aa8"), ("香菱", "#c98a2b"), ("薛寶釵", "#6b6b6b")]
    for nm, c in show:
        ax.plot(xs, [float(r[nm]) for r in traj], "o-", ms=3.2, lw=1.7, color=c, label=nm)
    ax.set_ylabel("5回窗口内加权度占比")
    ax.set_xticks(range(1, 81, 5))
    ax.set_xlabel("回目（窗口中心）")
    ax.legend(ncol=3, fontsize=8.5, frameon=False)
    ax.set_title("逐回粒度下的核心人物轨迹（5回窗口，比例为窗口内加权度/窗口总量）", fontsize=11)
    ax.grid(alpha=0.22, ls=":")

    ax = axes[1]
    w = [float(per[c]["total_weight"]) for c in chapters]
    ax.bar(chapters, w, color=GREY, alpha=0.55, width=0.8, label="逐回事件量")
    k = 5
    ma = np.convolve(w, np.ones(k) / k, mode="same")
    ax.plot(chapters, ma, color=RED, lw=2, label=f"{k}回滑动平均")
    ax.set_xlabel("回目"); ax.set_ylabel("事件条数")
    ax.set_xlim(0.5, 80.5)
    ax.legend(fontsize=8.5, frameon=False)
    ax.set_title(f"事件量随回目波动：逐回平均密度 {json.load(open(RESULTS / 'e3' / 'e3_summary.json', encoding='utf-8'))['chapter_density_mean']:.3f}（固定30人）",
                 fontsize=11)
    ax.grid(alpha=0.22, ls=":", axis="y")
    fig.tight_layout()
    fig.savefig(FIGURES / "fig5_time_granularity.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def fig6():
    rows = read_csv(RESULTS / "e2" / "results_person.csv")
    rows = sorted(rows, key=lambda r: float(r["NCAG"]))
    names = [r["character"] for r in rows]
    v = np.array([float(r["NCAG"]) for r in rows])
    lo = np.array([float(r["boot_ncag_lo"]) for r in rows])
    hi = np.array([float(r["boot_ncag_hi"]) for r in rows])
    y = np.arange(len(rows))
    colors = [RED if x > 0 else BLUE for x in v]

    fig, ax = plt.subplots(figsize=(8.2, 8.8))
    ax.barh(y, v, color=colors, alpha=0.78, height=0.68)
    ax.errorbar(v, y, xerr=[v - lo, hi - v], fmt="none", ecolor=INK, elinewidth=0.9,
                capsize=2.4, alpha=0.75)
    for yi, vi in zip(y, v):
        ax.text(vi + (2.2 if vi >= 0 else -2.2), yi, f"{vi:+.1f}", va="center",
                ha="left" if vi >= 0 else "right", fontsize=7.5, color=INK)
    ax.set_yticks(y); ax.set_yticklabels(names, fontsize=8.5)
    ax.axvline(0, color=INK, lw=0.9)
    ax.set_xlabel("NCAG（批语百分位 − 叙述百分位），误差线为回目区块 bootstrap 95% 区间")
    ax.set_title("30 人 NCAG 排序：红=批评关注高于叙述位置，蓝=低于", fontsize=11)
    ax.set_xlim(min(lo) - 8, max(hi) + 8)
    ax.grid(alpha=0.22, ls=":", axis="x")
    fig.savefig(FIGURES / "fig6_ncag_ci.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def main():
    fig1(); fig2(); fig3(); fig4(); fig5(); fig6()
    for p in sorted(FIGURES.glob("fig*.png")):
        print(p.name, p.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
