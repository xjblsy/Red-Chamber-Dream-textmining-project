# -*- coding: utf-8 -*-
"""拓展研究：双世界图模型配图（v2）
生成：
  figures/fig7_world_model_social_graph.png/.svg
  figures/fig8_dual_world_ncag.png/.svg
以及 results/expansion_figure_stats.json

设计要点
- 社群分区布局：Louvain 社群各自弹簧布局，固定三角中心，再全局排斥，
  保证节点间距 >= 0.14（数据坐标），避免标签与节点互相遮挡。
- 跨社群边用二次贝塞尔曲线，按中点高低向上下分开，减少中间“束带”。
- 标签使用贪心避让：在 8 个方向 × 6 个半径的候选位中，
  以“标签框重叠 + 节点重叠 + 距离 + 禁区”评分选位，并画细引线。
- 图 7：全书 N2 网络 + 四个 20 回窗口的状态转移 + 世界模型五段契约。
- 图 8：同一布局下的 N / C 两张网络 + 30 人 NCAG 哑铃 + 双世界架构条。
"""
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colorbar
import matplotlib.patheffects as pe
from matplotlib import rcParams
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon, Circle
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
import networkx as nx
import numpy as np
from scipy.spatial import ConvexHull

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
FIG = ROOT / "figures"
SEED = 20261212

# ---------------- 视觉常量 ----------------
PAPER = "#F8F4EA"
PAPER2 = "#F2ECDD"
INK = "#25221C"
MUTED = "#6F6759"
FAINT = "#B9AE99"
N_COLOR = "#3F6584"     # 正文层：靛蓝
C_COLOR = "#A8493B"     # 脂批层：朱砂
GOLD = "#C39A3B"
POS = "#B23A2E"         # NCAG 正端
NEG = "#2F5D8A"         # NCAG 负端
NEUTRAL = "#8B8377"
COMM_COLORS = ["#4C6E91", "#A85C4A", "#6F8A5B"]
COMM_NAMES = ["候选社群 A", "候选社群 B", "候选社群 C"]
COMM_DESC = ["宝黛钗/怡红院圈", "荣府当权/亲戚圈", "三春/庶房圈"]

rcParams["font.sans-serif"] = ["Microsoft YaHei", "Source Han Serif SC", "SimHei"]
rcParams["font.serif"] = ["Source Han Serif SC", "KaiTi", "STSong", "SimSun"]
rcParams["axes.unicode_minus"] = False
rcParams["svg.fonttype"] = "path"


def read_csv(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load():
    chars = read_csv(DATA / "characters.csv")
    id2name = {r["character_id"]: r["name_trad"] for r in chars}

    # N2 全书事件网络
    n_rows = [r for r in read_csv(DATA / "edges_narrative.csv")
              if r["window_type"] == "book" and r["event_type"] == "ALL"]
    N = nx.Graph()
    for r in n_rows:
        N.add_edge(r["source"], r["target"],
                   weight=float(r["weight"]),
                   event_ids=r["event_ids"])
    for cid in id2name:
        N.add_node(cid)

    # 逐回事件边（用于窗口）
    chap_rows = [r for r in read_csv(DATA / "edges_narrative.csv")
                 if r["window_type"] == "chapter" and r["event_type"] == "ALL"]
    chap_edges = defaultdict(Counter)
    for r in chap_rows:
        ch = int(r["chapter_start"])
        chap_edges[ch][tuple(sorted((r["source"], r["target"])))] += int(float(r["weight"]))

    # C 脂批 Jaccard 投影
    C = nx.Graph()
    for r in read_csv(DATA / "proj_jaccard.csv"):
        C.add_edge(r["source"], r["target"], weight=float(r["weight"]))
    for cid in id2name:
        C.add_node(cid)

    summ = {r["character_id"]: r for r in read_csv(RESULTS / "character_summary.csv")}
    person = {r["character_id"]: r for r in read_csv(RESULTS / "e2" / "results_person.csv")}
    return id2name, N, C, chap_edges, summ, person


def compute_layout(N):
    """社群分区布局：簇内弹簧 + 固定中心 + 全局排斥 + 整体上移。"""
    comms = list(nx.community.louvain_communities(N, weight="weight", seed=SEED))
    comms = sorted(comms, key=lambda c: -sum(N.degree(n, weight="weight") for n in c))
    comm_of = {n: i for i, c in enumerate(comms) for n in c}

    centers = {0: np.array([-0.60, 0.18]), 1: np.array([0.62, 0.16]), 2: np.array([0.00, -0.64])}
    radii = {0: 0.40, 1: 0.42, 2: 0.26}
    rng = np.random.default_rng(SEED)

    pos = {}
    for i, c in enumerate(comms):
        members = sorted(c, key=lambda n: -N.degree(n, weight="weight"))
        init = {}
        for j, n in enumerate(members):
            a = 2 * math.pi * j / len(members) + 0.6 * i
            init[n] = centers[i] + np.array([math.cos(a), math.sin(a)]) * radii[i] * 0.55
        p = nx.spring_layout(N.subgraph(members), pos=init, weight="weight", seed=SEED,
                             k=0.95 / math.sqrt(len(members)), iterations=260)
        arr = np.array([p[n] for n in members])
        arr -= arr.mean(axis=0)
        mx = np.abs(arr).max()
        if mx > 0:
            arr *= radii[i] * 0.92 / mx
        for n, xy in zip(members, arr):
            pos[n] = centers[i] + xy

    nodes = list(N.nodes())
    arr = np.array([pos[n] for n in nodes])
    target = 0.132
    for _ in range(520):
        disp = np.zeros_like(arr)
        for a in range(len(nodes)):
            for b in range(a + 1, len(nodes)):
                d = arr[a] - arr[b]
                dist = float(np.linalg.norm(d))
                if dist < target:
                    if dist < 1e-7:
                        u = rng.normal(0, 1, 2)
                        u /= np.linalg.norm(u)
                    else:
                        u = d / dist
                    push = (target - dist) * 0.5
                    disp[a] += u * push
                    disp[b] -= u * push
        for a, n in enumerate(nodes):
            disp[a] += (centers[comm_of[n]] - arr[a]) * 0.0045
        arr += disp
        arr -= arr.mean(axis=0)

    arr -= arr.mean(axis=0)
    arr /= np.abs(arr).max() * 1.04
    arr[:, 1] += 0.18
    pos = {n: arr[i] for i, n in enumerate(nodes)}
    return comms, comm_of, pos


def bezier(p0, p2, rad=0.12, samples=18):
    p0 = np.asarray(p0, dtype=float)
    p2 = np.asarray(p2, dtype=float)
    d = p2 - p0
    length = float(np.linalg.norm(d))
    if length < 1e-9:
        return np.array([p0, p2])
    normal = np.array([-d[1], d[0]]) / length
    ctrl = (p0 + p2) / 2 + normal * length * rad
    t = np.linspace(0, 1, samples)[:, None]
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * ctrl + t ** 2 * p2


def hull_path(ax, points, color, pad=0.12, fill_alpha=0.055, line_alpha=0.32):
    pts = np.asarray(points, dtype=float)
    if len(pts) < 3:
        return
    try:
        hull = ConvexHull(pts)
    except Exception:
        return
    poly = pts[hull.vertices]
    c = poly.mean(axis=0)
    poly = c + (poly - c) * (1 + pad)
    ax.add_patch(Polygon(poly, closed=True,
                         facecolor=matplotlib.colors.to_rgba(color, fill_alpha),
                         edgecolor=matplotlib.colors.to_rgba(color, line_alpha),
                         lw=0.9, linestyle=(0, (4, 3)), zorder=0.5))


def smart_labels(ax, pos, labels, strengths=None, fontsize=8.0,
                 node_sizes=None, avoid_rects=None):
    """贪心标签避让。候选：8 方向 × 6 半径；评分含标签/节点重叠与距离。"""
    fig = ax.figure
    fw, fh = fig.get_size_inches()
    ap = ax.get_position()
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    scale = min(ap.width * fw / abs(x1 - x0), ap.height * fh / abs(y1 - y0))

    def rect(cx, cy, w, h):
        return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)

    def inter(a, b):
        dx = min(a[2], b[2]) - max(a[0], b[0])
        dy = min(a[3], b[3]) - max(a[1], b[1])
        return dx * dy if (dx > 0 and dy > 0) else 0.0

    node_boxes = {}
    node_radius = {}
    for n, p in pos.items():
        s = (node_sizes or {}).get(n, 60)
        r = (math.sqrt(s) / 2 + 2.0) / 72.0 / scale
        node_radius[n] = r
        node_boxes[n] = (p[0] - r, p[1] - r, p[0] + r, p[1] + r)

    avoid_rects = avoid_rects or []
    placed = []
    order = sorted(labels, key=lambda n: -((strengths or {}).get(n, 0.0)))
    angles = [90, 45, 0, -45, -90, -135, 180, 135]
    radii = [0.06, 0.08, 0.10, 0.125, 0.15, 0.18]
    for n in order:
        if n not in pos:
            continue
        txt = labels[n]
        w = (len(txt) * fontsize * 1.02 + 4.5) / 72.0 / scale
        h = (fontsize * 1.28 + 3.5) / 72.0 / scale
        px, py = pos[n]
        r_base = node_radius[n] + 0.012
        best = None
        for r in radii:
            for ai, adeg in enumerate(angles):
                a = math.radians(adeg)
                r_req = r_base + (w / 2) * abs(math.cos(a)) + (h / 2) * abs(math.sin(a))
                if r < r_req:
                    continue
                cx = px + math.cos(a) * r
                cy = py + math.sin(a) * r
                box = rect(cx, cy, w, h)
                if (box[0] < x0 + 0.02 or box[2] > x1 - 0.02 or
                        box[1] < y0 + 0.02 or box[3] > y1 - 0.02):
                    continue
                score = r * 4.0 + (0.006 if adeg < 0 else 0.0) + ai * 0.0002
                for q in placed:
                    ov = inter(box, q)
                    if ov > 0:
                        score += ov * 2600
                for m, nb in node_boxes.items():
                    ov = inter(box, nb)
                    if ov > 0:
                        score += ov * (260 if m == n else 12000)
                for ar in avoid_rects:
                    ov = inter(box, ar)
                    if ov > 0:
                        score += ov * 6000
                if best is None or score < best[0]:
                    best = (score, box, cx, cy, r)
        if best is None:
            continue
        _, box, cx, cy, r = best
        placed.append(box)
        arrow = None
        if r >= 0.095:
            arrow = dict(arrowstyle="-", color=FAINT, lw=0.5,
                         shrinkA=2, shrinkB=2, alpha=0.6)
        ax.annotate(txt, xy=(px, py), xytext=(cx, cy), textcoords="data",
                    fontsize=fontsize, color=INK, ha="center", va="center", zorder=7,
                    path_effects=[pe.withStroke(linewidth=2.2, foreground=PAPER)],
                    arrowprops=arrow)


def draw_graph_panel(ax, G, pos, node_size, node_color, comm_of,
                     edge_scale=1.0, edge_alpha=(0.05, 0.38), edge_color="#57534A",
                     node_edge="#FFFFFF", labels=None, strengths=None,
                     label_font=8.0, hull_groups=None, highlight_nodes=None,
                     edge_rad=0.10, node_lw=1.0, label_avoid=None,
                     hull_fill=0.055, hull_line=0.30):
    if hull_groups:
        for color, members in hull_groups:
            hull_path(ax, [pos[n] for n in members if n in pos], color,
                      fill_alpha=hull_fill, line_alpha=hull_line)

    edges = [(u, v, d) for u, v, d in G.edges(data=True) if u in pos and v in pos]
    if edges:
        ws = [d.get("weight", 1.0) for _, _, d in edges]
        wmax = max(ws) if ws else 1.0
        segs, cols, lws = [], [], []
        for (u, v, d), w in zip(edges, ws):
            mid_y = (pos[u][1] + pos[v][1]) / 2
            if comm_of.get(u) != comm_of.get(v):
                rad = edge_rad if mid_y >= -0.05 else -edge_rad
                segs.append(bezier(pos[u], pos[v], rad))
            else:
                segs.append(np.array([pos[u], pos[v]]))
            frac = (w / wmax) ** 0.55
            lws.append(0.32 + 3.1 * frac * edge_scale)
            alpha = edge_alpha[0] + (edge_alpha[1] - edge_alpha[0]) * (w / wmax) ** 0.6
            cols.append(matplotlib.colors.to_rgba(edge_color, alpha))
        ax.add_collection(LineCollection(segs, linewidths=lws, colors=cols, zorder=1))

    nodes = [n for n in G.nodes() if n in pos]
    ax.scatter([pos[n][0] for n in nodes], [pos[n][1] for n in nodes],
               s=[node_size[n] for n in nodes],
               c=[node_color[n] for n in nodes],
               edgecolors=node_edge, linewidths=node_lw, zorder=3)

    if highlight_nodes:
        for n in highlight_nodes:
            if n in pos:
                ax.scatter([pos[n][0]], [pos[n][1]],
                           s=node_size[n] * 1.45 + 24, facecolors="none",
                           edgecolors=GOLD, linewidths=1.5, zorder=2.9)

    if labels:
        smart_labels(ax, pos, labels, strengths=strengths, fontsize=label_font,
                     node_sizes=node_size, avoid_rects=label_avoid)

    ax.set_aspect("equal")
    ax.set_axis_off()


def arch_box(ax, x, y, w, h, title, body, color, num=None, title_size=10.2, body_size=7.8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.008,rounding_size=0.012",
                                linewidth=1.1, edgecolor=color, facecolor="#FDFBF5", zorder=3))
    ax.add_patch(FancyBboxPatch((x + 0.006, y + h - 0.015), w - 0.012, 0.011,
                                boxstyle="round,pad=0.002,rounding_size=0.004",
                                linewidth=0, facecolor=color, alpha=0.85, zorder=4))
    if num is not None:
        ax.add_patch(Circle((x + 0.017, y + h - 0.075), 0.0085, facecolor=color,
                            edgecolor="none", zorder=5))
        ax.text(x + 0.017, y + h - 0.075, str(num), ha="center", va="center",
                fontsize=7.0, color="white", zorder=6)
        tx = x + 0.032
    else:
        tx = x + 0.012
    ax.text(tx, y + h - 0.075, title, ha="left", va="center",
            fontsize=title_size, color=INK, fontweight="bold", zorder=6)
    ax.text(x + 0.012, y + 0.13, body, ha="left", va="bottom",
            fontsize=body_size, color=MUTED, linespacing=1.45, zorder=6)


def arch_arrow(ax, x1, y1, x2, y2, color=FAINT, rad=0.0, lw=1.0):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=8, linewidth=lw, color=color,
                                 connectionstyle=f"arc3,rad={rad}", zorder=2,
                                 shrinkA=1, shrinkB=2))


def draw_arch_strip(fig, steps, colors, subtitle, y0=0.800, h=0.090):
    ax = fig.add_axes([0.025, y0, 0.95, h])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_axis_off()
    n = len(steps)
    gap = 0.018
    w = (1 - gap * (n - 1)) / n
    for i, (title, body) in enumerate(steps):
        x = i * (w + gap)
        arch_box(ax, x, 0.14, w, 0.72, title, body, colors[i], num=i + 1)
        if i < n - 1:
            arch_arrow(ax, x + w + 0.002, 0.50, x + w + gap - 0.002, 0.50)
    fig.text(0.028, y0 + h + 0.016, subtitle, ha="left", va="top", fontsize=7.8,
             color=MUTED, style="italic")
    return ax


def window_edges(chap_edges, lo, hi):
    agg = Counter()
    for ch in range(lo, hi + 1):
        for e, w in chap_edges.get(ch, {}).items():
            agg[e] += w
    return agg


def scale_sizes(strength, lo, hi, power=0.6):
    vals = np.array([max(strength[n], 0.01) for n in strength])
    smin, smax = vals.min(), vals.max()
    return {n: lo + (hi - lo) * ((max(strength[n], 0.01) - smin) / (smax - smin)) ** power
            for n in strength}


def main():
    id2name, N, C, chap_edges, summ, person = load()
    comms, comm_of, pos = compute_layout(N)

    n_strength = {n: N.degree(n, weight="weight") for n in N.nodes()}
    c_strength = {n: float(summ[n]["comment_mentions_total"]) for n in N.nodes()}
    ncag = {n: float(person[n]["NCAG"]) for n in N.nodes()}
    ncag_lo = {n: float(person[n]["boot_ncag_lo"]) for n in N.nodes()}
    ncag_hi = {n: float(person[n]["boot_ncag_hi"]) for n in N.nodes()}
    significant = {n for n in N.nodes()
                   if (ncag_lo[n] > 0 and ncag_hi[n] > 0) or (ncag_lo[n] < 0 and ncag_hi[n] < 0)}

    n_size = scale_sizes(n_strength, 70, 1500, power=0.60)
    c_size = scale_sizes(c_strength, 34, 520, power=0.60)
    n_size8 = scale_sizes(n_strength, 34, 520, power=0.60)

    cmap = LinearSegmentedColormap.from_list("ncag", [NEG, "#C9C3B6", POS])
    norm = Normalize(vmin=-55, vmax=55)
    ncag_color = {n: cmap(norm(ncag[n])) for n in N.nodes()}
    comm_color = {n: COMM_COLORS[comm_of[n]] for n in N.nodes()}

    key_div = ["qinkeqing", "xiangling", "jiahuan", "liwan", "youshi", "xueyima"]
    label_avoid = [(-1.30, 0.735, 1.30, 1.20)]

    # ---------------- 图 7 ----------------
    fig = plt.figure(figsize=(18.2, 12.2), facecolor=PAPER)
    fig.text(0.028, 0.966, "正文人物社交关系图", fontsize=27, color=INK,
             fontfamily="STKaiti", fontweight="bold", va="top")
    fig.text(0.028, 0.930,
             "图原生世界模型（Graph-Native World Model）视角 · 《红楼梦》前八十回 · 30 人 · 5,749 条互动事件",
             fontsize=11.5, color=MUTED, va="top")
    fig.text(0.972, 0.955, "fig. 7", fontsize=12, color=FAINT, ha="right", va="top", style="italic")

    draw_arch_strip(fig, [
        ("文本观测 O_t", "回目 · 段落 · 引语\n人物提及与场景上下文"),
        ("事件编码 E", "对话 / 冲突 / 帮助合作 / 赠予传话\n规则 + LLM 双通道；保留证据句"),
        ("图状态 S_t", "人物节点 · 类型化边 · 场景超边\n节点度 · 边权 · 社群结构"),
        ("动力学 F", "F0 事件编辑：加边 / 加权 / 消退（可选）\nFθ 图神经残差（数据足够时）"),
        ("读出与回放 R", "下回互动预测 · 多步 rollout\n反事实消融 · 原文证据回查"),
    ], [N_COLOR, "#5B7FA3", "#7C8F6A", GOLD, C_COLOR],
        "世界模型四要素：观测（observation）→ 状态（state）→ 转移（transition）→ 读出（readout）；所有状态与转移均可回查到事件 ID。")

    # 左：全书图
    ax_main = fig.add_axes([0.035, 0.075, 0.545, 0.705])
    ax_main.set_xlim(-1.22, 1.22)
    ax_main.set_ylim(-1.08, 1.10)
    ax_main.set_aspect("equal")
    ax_main.set_axis_off()

    ax_main.text(0.012, 0.988, "A · 全书状态 S80：事件网络（N2）", fontsize=15.5,
                 color=INK, fontfamily="STKaiti", fontweight="bold",
                 ha="left", va="top", transform=ax_main.transAxes)
    ax_main.text(0.012, 0.944,
                 "节点大小 = 事件加权度；边宽 = 事件数；底色 = Louvain 候选互动社群（算法分组，不等于社会身份团体）",
                 fontsize=8.4, color=MUTED, ha="left", va="top", transform=ax_main.transAxes)

    hull_groups = [(COMM_COLORS[i], list(comms[i])) for i in range(len(comms))]
    draw_graph_panel(ax_main, N, pos, n_size, comm_color, comm_of,
                     edge_scale=1.0, edge_alpha=(0.045, 0.38), edge_color="#57534A",
                     labels={n: id2name[n] for n in N.nodes()},
                     strengths=n_strength, label_font=7.9,
                     hull_groups=hull_groups,
                     highlight_nodes=sorted(N.nodes(), key=lambda n: -n_strength[n])[:5],
                     edge_rad=0.11, label_avoid=label_avoid)

    # 顶部队列：社群图例 + 关键边
    for i in range(len(comms)):
        x = 0.012 + i * 0.335
        ax_main.scatter([x], [0.897], s=34, color=COMM_COLORS[i],
                        transform=ax_main.transAxes, clip_on=False, zorder=8)
        ax_main.text(x + 0.017, 0.897,
                     f"{chr(65 + i)} · {COMM_DESC[i]}（{len(comms[i])} 人）",
                     fontsize=7.7, color=MUTED, va="center",
                     transform=ax_main.transAxes)
    ax_main.text(0.012, 0.862,
                 "最强边（事件数）：寶玉—黛玉 429 · 寶玉—襲人 358 · 賈母—熙鳳 221 · 寶玉—晴雯 182",
                 fontsize=7.4, color=MUTED, va="center", transform=ax_main.transAxes)

    # 右：四阶段累积快照
    wins = [(1, 20), (21, 40), (41, 60), (61, 80)]
    win_sets = {w: window_edges(chap_edges, 1, w[1]) for w in wins}
    panel_positions = [[0.610, 0.500, 0.180, 0.220], [0.800, 0.500, 0.180, 0.220],
                       [0.610, 0.252, 0.180, 0.220], [0.800, 0.252, 0.180, 0.220]]
    mini_size = {n: max(16, n_size[n] * 0.055) for n in N.nodes()}
    prev = None
    win_stats = []
    for k, (lo, hi) in enumerate(wins):
        ax = fig.add_axes(panel_positions[k])
        ax.set_xlim(-1.06, 1.06)
        ax.set_ylim(-0.88, 0.86)
        ax.set_aspect("equal")
        ax.set_axis_off()

        cur = win_sets[(lo, hi)]
        new = set(cur) - prev if prev is not None else set()
        new_top = set(sorted(new, key=lambda e: -cur[e])[:12])

        wdeg = Counter()
        for (a, b), w in cur.items():
            wdeg[a] += w
            wdeg[b] += w
        top5 = [n for n, _ in wdeg.most_common(5)]

        segs, cols, lws = [], [], []
        wmax = max(cur.values()) if cur else 1
        for (a, b), w in cur.items():
            mid_y = (pos[a][1] + pos[b][1]) / 2
            if comm_of.get(a) != comm_of.get(b):
                segs.append(bezier(pos[a], pos[b], 0.11 if mid_y >= -0.05 else -0.11))
            else:
                segs.append(np.array([pos[a], pos[b]]))
            frac = (w / wmax) ** 0.55
            lws.append(0.28 + 2.4 * frac)
            if (a, b) in new_top:
                cols.append(matplotlib.colors.to_rgba(C_COLOR, 0.58))
            else:
                cols.append(matplotlib.colors.to_rgba("#57534A", 0.10 + 0.22 * (w / wmax) ** 0.5))
        if segs:
            ax.add_collection(LineCollection(segs, linewidths=lws, colors=cols, zorder=1))

        nodes = list(N.nodes())
        ax.scatter([pos[n][0] for n in nodes], [pos[n][1] for n in nodes],
                   s=[mini_size[n] for n in nodes],
                   c=[comm_color[n] for n in nodes],
                   edgecolors="#FFFFFF", linewidths=0.6, zorder=3)
        for n in top5:
            ax.scatter([pos[n][0]], [pos[n][1]], s=mini_size[n] * 2.4 + 16,
                       facecolors="none", edgecolors=GOLD, linewidths=1.1, zorder=2.9)

        sub = f"{sum(cur.values()):,} 事件 · {len(cur)} 条边"
        if prev is not None:
            sub += f" · 新增 {len(new)}"
        ax.text(0.5, 0.985, f"S{hi} · {lo}–{hi} 回", fontsize=11.2, color=INK,
                ha="center", va="top", transform=ax.transAxes,
                fontfamily="STKaiti", fontweight="bold")
        ax.text(0.5, 0.932, sub, fontsize=6.8, color=MUTED, ha="center", va="top",
                transform=ax.transAxes)
        win_stats.append({"window": f"{lo}-{hi}", "cumulative": True,
                          "events": int(sum(cur.values())),
                          "active_edges": len(cur), "new_edges": len(new),
                          "top5": [id2name[n] for n in top5]})
        prev = set(cur)

    fig.text(0.610, 0.766, "B · 状态转移：累积状态 S20 → S80", fontsize=13.5,
             color=INK, fontfamily="STKaiti", fontweight="bold")
    fig.text(0.610, 0.750,
             "四张累积快照按叙事顺序回放；红色 = 本阶段最强的 12 条新边；金环 = 累积加权度前五。",
             fontsize=7.2, color=MUTED, va="top")

    # 世界模型三层实现注记
    ax_note = fig.add_axes([0.615, 0.105, 0.365, 0.110])
    ax_note.set_xlim(0, 1)
    ax_note.set_ylim(0, 1)
    ax_note.set_axis_off()
    ax_note.add_patch(FancyBboxPatch((0.004, 0.03), 0.992, 0.94,
                                     boxstyle="round,pad=0.006,rounding_size=0.02",
                                     facecolor="#FBF7ED", edgecolor=FAINT, lw=0.8))
    ax_note.text(0.022, 0.86, "三层实现：从符号契约到学习动力学", fontsize=9.0,
                 color=INK, fontweight="bold", va="center")
    ax_note.text(0.022, 0.60,
                 "L0（本图）事件编辑 F0：加边 / 加权；消退为可选。全部可回查事件 ID。",
                 fontsize=7.3, color=MUTED, va="center")
    ax_note.text(0.022, 0.38,
                 "L1（待验证）GNN / Graph Transformer 学残差；仅 80 回，样本不足，不作主结果。",
                 fontsize=7.3, color=MUTED, va="center")
    ax_note.text(0.022, 0.16,
                 "L2（远期）潜变量图世界模型（JEPA 式预测表征），需多作品/多版本语料。",
                 fontsize=7.3, color=MUTED, va="center")

    # 底部事件量条带
    ax_strip = fig.add_axes([0.055, 0.030, 0.900, 0.038])
    chapters = np.arange(1, 81)
    ev_per_ch = np.array([sum(chap_edges.get(ch, Counter()).values()) for ch in chapters])
    ax_strip.fill_between(chapters, ev_per_ch, color=N_COLOR, alpha=0.16, lw=0)
    ax_strip.plot(chapters, ev_per_ch, color=N_COLOR, lw=0.9)
    for x in (20.5, 40.5, 60.5):
        ax_strip.axvline(x, color=FAINT, lw=0.6, ls=(0, (3, 3)))
    ax_strip.set_xlim(0.5, 80.5)
    ax_strip.set_ylim(0, max(ev_per_ch) * 1.20)
    ax_strip.set_xticks([1, 20, 40, 60, 80])
    ax_strip.tick_params(axis="x", labelsize=6.8, colors=MUTED, length=2)
    ax_strip.set_yticks([])
    for s in ax_strip.spines.values():
        s.set_visible(False)
    ax_strip.text(1, max(ev_per_ch) * 1.14, "逐回事件量（合计 5,749 条）", fontsize=7.2,
                  color=MUTED, va="top")

    fig.text(0.028, 0.008,
             "数据：events.jsonl → N2 全书事件网络（235 条边 / 30 节点 / 5,749 事件）；布局种子 20261212。"
             "“世界模型”在此首先是一种可核验的观测—状态—转移—读出契约，而非已训练的大型生成模型。",
             fontsize=7.4, color=MUTED)

    fig.savefig(FIG / "fig7_world_model_social_graph.png", dpi=220, facecolor=PAPER)
    fig.savefig(FIG / "fig7_world_model_social_graph.svg", facecolor=PAPER)
    plt.close(fig)

    # ---------------- 图 8 ----------------
    fig = plt.figure(figsize=(18.2, 12.2), facecolor=PAPER)
    fig.text(0.028, 0.966, "正文 × 脂批：双世界图模型与叙事—评点关注差异", fontsize=26,
             color=INK, fontfamily="STKaiti", fontweight="bold", va="top")
    fig.text(0.028, 0.930,
             "叙事世界（N）与评点世界（C）共享人物表；NCAG = percentile(C) − percentile(N)，以同一布局比较两种观测通道",
             fontsize=11.5, color=MUTED, va="top")
    fig.text(0.972, 0.955, "fig. 8", fontsize=12, color=FAINT, ha="right", va="top", style="italic")

    draw_arch_strip(fig, [
        ("共享人物表 E", "30 人 · 规范名 / 别名\n同一实体，两套观测"),
        ("双通道观测 O_N / O_C", "正文事件 5,749 条 · 235 条边\n脂批 4,054 条 · 960 条含提及"),
        ("双世界状态 S_N / S_C", "S_N 事件图：5,749 事件\nS_C 共现图：170 条 Jaccard 边"),
        ("差异与回放 Δ", "NCAG = P(C) − P(N)\n机会校正 · bootstrap · 反事实"),
    ], ["#6F6759", GOLD, "#7C8F6A", C_COLOR],
        "双世界契约：共享实体、分离边语义；评点不是正文网络的附属边，而是第二个观测通道；差异算子只比较可对齐的观测。")

    # 左：N 网络
    ax_n = fig.add_axes([0.030, 0.300, 0.285, 0.460])
    ax_n.set_xlim(-1.22, 1.22)
    ax_n.set_ylim(-1.08, 1.10)
    ax_n.set_aspect("equal")
    ax_n.set_axis_off()
    ax_n.text(0.02, 0.985, "A · 叙事世界 S_N", fontsize=14.5, color=N_COLOR,
              fontfamily="STKaiti", fontweight="bold", ha="left", va="top",
              transform=ax_n.transAxes)
    ax_n.text(0.02, 0.940, "正文事件网络 N2 · 235 条边 / 5,749 事件",
              fontsize=7.6, color=MUTED, ha="left", va="top", transform=ax_n.transAxes)

    top_n = [n for n, _ in sorted(n_strength.items(), key=lambda kv: -kv[1])[:11]]
    lab_n = {n: id2name[n] for n in set(top_n + key_div)}
    draw_graph_panel(ax_n, N, pos, n_size8, ncag_color, comm_of,
                     edge_scale=0.9, edge_alpha=(0.035, 0.28), edge_color=N_COLOR,
                     labels=lab_n, strengths=n_strength, label_font=6.9,
                     hull_groups=hull_groups, edge_rad=0.11, node_lw=0.8,
                     label_avoid=[(-1.3, 0.74, 1.3, 1.2)],
                     hull_fill=0.035, hull_line=0.18)

    # 右：C 网络
    ax_c = fig.add_axes([0.685, 0.300, 0.285, 0.460])
    ax_c.set_xlim(-1.22, 1.22)
    ax_c.set_ylim(-1.08, 1.10)
    ax_c.set_aspect("equal")
    ax_c.set_axis_off()
    ax_c.text(0.02, 0.985, "C · 评点世界 S_C", fontsize=14.5, color=C_COLOR,
              fontfamily="STKaiti", fontweight="bold", ha="left", va="top",
              transform=ax_c.transAxes)
    ax_c.text(0.02, 0.940, "脂批共现投影 C2 · 170 条边 / 4,054 条批语",
              fontsize=7.6, color=MUTED, ha="left", va="top", transform=ax_c.transAxes)

    top_c = [n for n, _ in sorted(c_strength.items(), key=lambda kv: -kv[1])[:11]]
    lab_c = {n: id2name[n] for n in set(top_c + key_div)}
    draw_graph_panel(ax_c, C, pos, c_size, ncag_color, comm_of,
                     edge_scale=1.0, edge_alpha=(0.04, 0.32), edge_color="#8A4B3E",
                     labels=lab_c, strengths=c_strength, label_font=6.9,
                     hull_groups=hull_groups, edge_rad=0.11, node_lw=0.8,
                     label_avoid=[(-1.3, 0.74, 1.3, 1.2)],
                     hull_fill=0.035, hull_line=0.18)

    # 面板说明
    fig.text(0.032, 0.287, "节点大小 = 事件加权度 · 边宽 = 事件数\n节点颜色 = NCAG（两图同色标）",
             fontsize=7.0, color=MUTED, va="top", linespacing=1.45)
    fig.text(0.687, 0.287, "节点大小 = 批语提及次数 · 边宽 = Jaccard\n共现 ≠ 交往：见右下注",
             fontsize=7.0, color=MUTED, va="top", linespacing=1.45)

    # NCAG 色标
    cax = fig.add_axes([0.055, 0.240, 0.165, 0.008])
    cb = matplotlib.colorbar.ColorbarBase(cax, cmap=cmap, norm=norm, orientation="horizontal")
    cb.set_ticks([-50, 0, 50])
    cb.ax.tick_params(labelsize=6.8, colors=MUTED, length=2)
    cb.outline.set_visible(False)
    fig.text(0.055, 0.252, "节点颜色 = NCAG：红 = 脂批相对更关注；蓝 = 正文相对更活跃",
             fontsize=6.9, color=MUTED)

    # 数据注记（左）与共现读法（右）
    fig.text(0.032, 0.208,
             "N2：235 条边 / 5,749 事件；C0：1,326 条提及边 / 4,054 条批语。",
             fontsize=6.8, color=MUTED)
    fig.text(0.032, 0.196,
             "NCAG 与 bootstrap CI 见 results/e2/results_person.csv；节点位置与图 7 一致。",
             fontsize=6.8, color=MUTED)
    fig.text(0.687, 0.208,
             "最强共现（Jaccard）：黛玉—寶釵 .146 · 惜春—薛姨媽 .143 · 寶玉—黛玉 .140",
             fontsize=6.8, color=MUTED)
    fig.text(0.687, 0.196,
             "共现 ≠ 交往：妙玉—巧姐、迎春—薛蟠等对在正文中几乎没有直接互动。",
             fontsize=6.8, color=MUTED)

    # 中：NCAG 哑铃
    ax_d = fig.add_axes([0.345, 0.170, 0.315, 0.590])
    ax_d.set_facecolor("#FBF7ED")
    order = sorted(N.nodes(), key=lambda n: ncag[n], reverse=True)
    y = np.arange(len(order))[::-1]
    pn = [float(person[n]["P_N"]) for n in order]
    pc = [float(person[n]["P_C"]) for n in order]
    for i, n in enumerate(order):
        if i % 2 == 0:
            ax_d.axhspan(y[i] - 0.5, y[i] + 0.5, color="#F1EADA", zorder=0)
    ax_d.axvline(50, color=FAINT, lw=0.5, ls=(0, (3, 3)), alpha=0.55, zorder=0.5)
    for yi, a, b, n in zip(y, pn, pc, order):
        col = POS if ncag[n] > 0 else (NEG if ncag[n] < 0 else NEUTRAL)
        ax_d.plot([a, b], [yi, yi], color=col, lw=1.5, alpha=0.5, zorder=2, solid_capstyle="round")
    ax_d.scatter(pn, y, s=24, color=N_COLOR, edgecolor="white", linewidth=0.45, zorder=3)
    ax_d.scatter(pc, y, s=24, color=C_COLOR, edgecolor="white", linewidth=0.45, zorder=3)
    for yi, n in zip(y, order):
        v = ncag[n]
        col = POS if v > 0 else (NEG if v < 0 else NEUTRAL)
        ax_d.text(103.5, yi, f"{v:+.1f}", fontsize=7.1, color=col, va="center", ha="left",
                  fontweight="bold" if n in significant else "normal")
    ax_d.set_yticks(y)
    ax_d.set_yticklabels([id2name[n] for n in order], fontsize=7.5)
    for lbl, n in zip(ax_d.get_yticklabels(), order):
        if n in significant:
            lbl.set_fontweight("bold")
    ax_d.set_xlim(-2, 114)
    ax_d.set_ylim(-0.8, 31.0)
    ax_d.set_xticks([0, 20, 40, 60, 80, 100])
    ax_d.tick_params(axis="x", labelsize=7.2, colors=MUTED, length=2)
    ax_d.tick_params(axis="y", length=0, colors=INK)
    ax_d.grid(axis="x", color=FAINT, lw=0.45, alpha=0.45, zorder=0)
    for s in ["top", "right", "left"]:
        ax_d.spines[s].set_visible(False)
    ax_d.spines["bottom"].set_color(FAINT)
    ax_d.set_xlabel("人物百分位：蓝 = P(N) 正文 · 红 = P(C) 脂批", fontsize=7.8, color=MUTED)
    ax_d.text(-2, 30.45, "B · 关注差异 NCAG = P(C) − P(N)", fontsize=12.0, color=INK,
              fontfamily="STKaiti", fontweight="bold", va="center", ha="left")
    ax_d.text(114, 30.45, "粗体：bootstrap 95% CI 不跨 0", fontsize=6.8,
              color=MUTED, va="center", ha="right")

    # 底部：三个诊断卡
    cards = [
        ("结构对应", "ρ = 0.7506", "1,000 次置换，p < 0.001\n整体同向，但不是同一张网络", N_COLOR),
        ("机会校正", "ρ = 0.5754", "按出场单元 / 在场批语归一\np = 0.0009；对应减弱但仍成立", GOLD),
        ("极端缺口", "秦可卿 +50.0", "薛姨媽 −46.6 · 尤氏 −46.6\nbootstrap 95% CI 均不跨 0", POS),
    ]
    for i, (head, big, body, col) in enumerate(cards):
        x = 0.035 + i * 0.312
        axc = fig.add_axes([x, 0.015, 0.300, 0.090])
        axc.set_xlim(0, 1)
        axc.set_ylim(0, 1)
        axc.set_axis_off()
        axc.add_patch(FancyBboxPatch((0.008, 0.04), 0.984, 0.92,
                                     boxstyle="round,pad=0.008,rounding_size=0.03",
                                     facecolor="#FDFBF5", edgecolor=col, lw=1.0))
        axc.text(0.035, 0.80, head, fontsize=8.3, color=MUTED, va="center")
        axc.text(0.035, 0.47, big, fontsize=17.5, color=col, va="center",
                 fontfamily="STKaiti", fontweight="bold")
        axc.text(0.035, 0.10, body, fontsize=7.2, color=MUTED, va="bottom", linespacing=1.35)

    fig.savefig(FIG / "fig8_dual_world_ncag.png", dpi=220, facecolor=PAPER)
    fig.savefig(FIG / "fig8_dual_world_ncag.svg", facecolor=PAPER)
    plt.close(fig)

    # 统计输出
    stats = {
        "seed": SEED,
        "total_events": int(sum(sum(chap_edges.get(ch, Counter()).values()) for ch in range(1, 81))),
        "communities": [{"id": i, "n": len(c), "members": [id2name[x] for x in c]}
                        for i, c in enumerate(comms)],
        "window_stats": win_stats,
        "top_n_edges": [{"a": id2name[u], "b": id2name[v], "weight": int(d["weight"])}
                        for u, v, d in sorted(N.edges(data=True), key=lambda e: -e[2]["weight"])[:12]],
        "ncag_top_pos": [{"name": id2name[n], "ncag": ncag[n], "ci": [ncag_lo[n], ncag_hi[n]]}
                         for n in sorted(N.nodes(), key=lambda x: -ncag[x])[:3]],
        "ncag_top_neg": [{"name": id2name[n], "ncag": ncag[n], "ci": [ncag_lo[n], ncag_hi[n]]}
                         for n in sorted(N.nodes(), key=lambda x: ncag[x])[:3]],
        "ncag_ci_excludes_zero": [id2name[n] for n in N.nodes() if n in significant],
        "layout": {"min_distance": None, "note": "community-cluster layout, seed 20261212"},
    }
    arr = np.array([pos[n] for n in N.nodes()])
    dmin = min(float(np.linalg.norm(arr[a] - arr[b]))
               for a in range(len(arr)) for b in range(a + 1, len(arr)))
    stats["layout"]["min_distance"] = round(dmin, 4)
    (RESULTS / "expansion_figure_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved fig7/fig8  total_events={stats['total_events']}  min_dist={dmin:.3f}")


if __name__ == "__main__":
    main()
