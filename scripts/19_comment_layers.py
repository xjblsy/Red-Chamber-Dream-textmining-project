# -*- coding: utf-8 -*-
"""脂批历时/版本分层：人物关注是否随版本与批型改变。

分层口径（并明确其局限）：
- 版本层：甲戌本（1754）、庚辰本（1759–1760）、蒙府本（晚出抄本）；
  版本字段表示批语“保存在哪种抄本”，不等同于批语写作年代。
- 批型层：双行夹批、侧批、眉批、回前总批；批型是文本层次，不是严格年代。
- 控制回目带：版本/批型与回目位置高度混淆（甲戌多在前二十回），
  因此另做同回目带内的层间相关。

指标：
- 提及率 = 提及该人物的批语数 / 该层批语数；经验贝叶斯收缩。
- 机会校正提及率 = 提及数 / 该层中人物出场回目的批语数。
- 层内 NCAG = pct(机会校正提及率) − pct(正文互动率)。
- 全量 NCAG 的 Beta-Binomial 收缩版本，缓解小样本极端值。
"""
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, read_jsonl, write_csv, write_json  # noqa: E402

WIDE = DATA / "wide"
WRES = RESULTS / "wide"
OUT = WRES / "comment_layers"
OUT.mkdir(parents=True, exist_ok=True)

PRIOR_STRENGTH = 20.0


def pct(values):
    from scipy.stats import rankdata
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return v
    return (rankdata(v, method="average") - 1) / (len(v) - 1) * 100 if len(v) > 1 else np.zeros_like(v)


def beta_shrink(c, n, prior_mean, strength=PRIOR_STRENGTH):
    a = prior_mean * strength
    b = (1 - prior_mean) * strength
    return (c + a) / (n + a + b) if n + a + b > 0 else 0.0


def jaccard(a, b):
    return len(set(a) & set(b)) / len(set(a) | set(b)) if a or b else 0.0


def layer_metrics(layer_name, comments, char_rows, chapter_comments, char_chapters):
    n = len(comments)
    counts = Counter()
    for c in comments:
        for cid in c["mentions"]:
            counts[cid] += 1
    # 先验：全量批语中的人物平均提及率
    total_mentions = sum(counts.values())
    prior_mean = (total_mentions / n / max(len(counts), 1)) if n else 0.0
    prior_mean = max(prior_mean, 0.005)
    rows = {}
    for cid, base in char_rows.items():
        c = counts.get(cid, 0)
        opp = sum(chapter_comments.get(ch, 0) for ch in char_chapters.get(cid, ()))
        rate = c / n if n else 0.0
        crate = c / opp if opp else 0.0
        rows[cid] = {
            "name": base["name"], "tier": base["tier"],
            "count": c, "rate": rate, "rate_shrunk": beta_shrink(c, n, prior_mean),
            "opportunity": opp, "rate_corrected": crate,
            "n_overall": base["n"], "n_rate": base["n_rate"],
            "c_overall": base["c"], "ncag_overall": base["ncag"],
        }
    common = [cid for cid, r in rows.items()
              if r["count"] > 0 and r["rate_corrected"] > 0 and r["n_rate"] > 0]
    if len(common) >= 2:
        pc = pct([rows[c]["rate_corrected"] for c in common])
        pn = pct([rows[c]["n_rate"] for c in common])
        pcr = pct([rows[c]["rate_shrunk"] for c in common])
        for k, cid in enumerate(common):
            rows[cid]["ncag_layer"] = float(pc[k] - pn[k])
            rows[cid]["ncag_layer_shrunk"] = float(pcr[k] - pn[k])
    else:
        for cid in rows:
            rows[cid]["ncag_layer"] = None
            rows[cid]["ncag_layer_shrunk"] = None
    ranked = sorted([r for r in rows.values() if r.get("ncag_layer") is not None],
                    key=lambda r: -r["ncag_layer"])
    ranked_stable = [r for r in ranked if r["count"] >= 3 and r["opportunity"] >= 30]
    top_rows = ranked_stable[:8]
    top_ids = {r["name"] for r in top_rows}
    # 小样本层（达标人数 < 16）时 bottom 排除已进入 top 的人物，避免同一人同时上榜
    bottom_rows = [r for r in ranked_stable if r["name"] not in top_ids][-8:][::-1]
    return {
        "name": layer_name,
        "n_comments": n,
        "n_chapters": len({c["chapter"] for c in comments}),
        "mean_chapter": round(float(np.mean([c["chapter"] for c in comments])), 1) if comments else None,
        "band_dist": dict(sorted(Counter(
            ("1-20" if c["chapter"] <= 20 else "21-40" if c["chapter"] <= 40
             else "41-60" if c["chapter"] <= 60 else "61-80")
            for c in comments).items())),
        "n_characters_mentioned": len(counts),
        "prior_mean": round(prior_mean, 4),
        "top": [{"name": r["name"], "count": r["count"], "rate": round(r["rate"], 4),
                 "rate_corrected": round(r["rate_corrected"], 4),
                 "ncag_layer": round(r["ncag_layer"], 2)}
                for r in top_rows],
        "bottom": [{"name": r["name"], "count": r["count"], "rate": round(r["rate"], 4),
                    "rate_corrected": round(r["rate_corrected"], 4),
                    "ncag_layer": round(r["ncag_layer"], 2)}
                   for r in bottom_rows],
        "top_unfiltered": [{"name": r["name"], "count": r["count"],
                            "ncag_layer": round(r["ncag_layer"], 2)}
                           for r in ranked[:8]],
        "rows": rows,
    }


def main():
    bundle = json.load(open(WRES / "mgks_bundle.json", encoding="utf-8"))
    chars = bundle["characters"]
    char_rows = {}
    for c in chars:
        char_rows[c["id"]] = {
            "name": c["name"], "tier": c["tier"],
            "n": float(c["n"]), "c": int(c["c"]),
            "appear": int(c.get("appear", 0)),
            "n_rate": float(c["n"]) / max(int(c.get("appear", 0)), 1),
            "ncag": c.get("ncag"), "ncag_corr": c.get("ncag_corr"),
        }
    units = read_jsonl(WIDE / "text_units_wide.jsonl")
    char_chapters = defaultdict(set)
    for u in units:
        for cid in u["mentions"]:
            char_chapters[cid].add(u["chapter"])
    comments = read_jsonl(WIDE / "comment_units_wide.jsonl")
    chapter_comments_all = Counter(c["chapter"] for c in comments)
    for cid in char_rows:
        char_rows[cid]["opp_comments"] = sum(
            chapter_comments_all.get(ch, 0) for ch in char_chapters.get(cid, ()))

    version_layers = {
        "甲戌本": [c for c in comments if c["version"] == "甲戌本"],
        "庚辰本": [c for c in comments if c["version"].startswith("庚辰本")],
        "蒙府本": [c for c in comments if c["version"] == "蒙府本"],
        "其他/稀见": [c for c in comments if c["version"] not in
                     ("甲戌本", "蒙府本") and not c["version"].startswith("庚辰本")],
    }
    pos_layers = {
        "双行夹批": [c for c in comments if c["position"] in ("双行夹批", "双行批", "夹批")],
        "侧批": [c for c in comments if c["position"] == "侧批"],
        "眉批": [c for c in comments if c["position"] == "眉批"],
        "回前总批": [c for c in comments if c["position"] == "回前总批"],
        "其他/未标": [c for c in comments if c["position"] in
                     ("未标类型", "回后总批", "其他") or c["position"] not in
                     ("双行夹批", "双行批", "夹批", "侧批", "眉批", "回前总批")],
    }

    def run_layers(layers):
        out = {}
        for name, cs in layers.items():
            if not cs:
                continue
            ch_counts = Counter(c["chapter"] for c in cs)
            out[name] = layer_metrics(name, cs, char_rows, ch_counts, char_chapters)
        return out

    vers = run_layers(version_layers)
    poss = run_layers(pos_layers)

    # 层间稳定性
    def stability(layers):
        names = list(layers)
        out = {}
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                a, b = names[i], names[j]
                ra, rb = layers[a]["rows"], layers[b]["rows"]
                common = [cid for cid in ra
                          if ra[cid]["count"] > 0 and rb[cid]["count"] > 0
                          and ra[cid].get("ncag_layer") is not None
                          and rb[cid].get("ncag_layer") is not None]
                rec = {"n_common": len(common)}
                if len(common) >= 5:
                    rec["spearman_rate"] = round(float(spearmanr(
                        [ra[c]["rate"] for c in common],
                        [rb[c]["rate"] for c in common]).correlation), 4)
                    rec["spearman_ncag"] = round(float(spearmanr(
                        [ra[c]["ncag_layer"] for c in common],
                        [rb[c]["ncag_layer"] for c in common]).correlation), 4)
                top_a = [r["name"] for r in layers[a]["top"]]
                top_b = [r["name"] for r in layers[b]["top"]]
                bot_a = [r["name"] for r in layers[a]["bottom"]]
                bot_b = [r["name"] for r in layers[b]["bottom"]]
                rec["top8_jaccard"] = round(jaccard(top_a, top_b), 4)
                rec["bottom8_jaccard"] = round(jaccard(bot_a, bot_b), 4)
                out[f"{a} vs {b}"] = rec
        return out

    # 同回目带控制：只比较带内存在的层
    bands = [("1-20", 1, 20), ("21-40", 21, 40), ("41-60", 41, 60), ("61-80", 61, 80)]
    band_control = {}
    for label, lo, hi in bands:
        rec = {}
        for layer_name, cs in version_layers.items():
            sub = [c for c in cs if lo <= c["chapter"] <= hi]
            if len(sub) < 30:
                continue
            ch_counts = Counter(c["chapter"] for c in sub)
            metrics = layer_metrics(layer_name, sub, char_rows, ch_counts, char_chapters)
            rec[layer_name] = {
                "n_comments": metrics["n_comments"],
                "top": [x["name"] for x in metrics["top"][:5]],
                "bottom": [x["name"] for x in metrics["bottom"][:5]],
                "rows": metrics["rows"],
            }
        # 带内层间相关
        names = list(rec)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                a, b = names[i], names[j]
                ra, rb = rec[a]["rows"], rec[b]["rows"]
                common = [cid for cid in ra
                          if ra[cid]["count"] > 0 and rb[cid]["count"] > 0
                          and ra[cid].get("ncag_layer") is not None
                          and rb[cid].get("ncag_layer") is not None]
                if len(common) >= 5:
                    rec[f"{a} vs {b}"] = {
                        "n_common": len(common),
                        "spearman_rate": round(float(spearmanr(
                            [ra[c]["rate"] for c in common],
                            [rb[c]["rate"] for c in common]).correlation), 4),
                        "spearman_ncag": round(float(spearmanr(
                            [ra[c]["ncag_layer"] for c in common],
                            [rb[c]["ncag_layer"] for c in common]).correlation), 4),
                    }
        # 清理 rows，避免 JSON 过大
        for nm in names:
            rec[nm].pop("rows", None)
        band_control[label] = rec

    # 全量 NCAG 贝叶斯收缩（机会 = 人物出场回目的全部批语数）
    prior_mean = sum(r["c"] for r in char_rows.values()) / max(
        sum(r["opp_comments"] for r in char_rows.values()), 1)
    bayes = []
    for cid, r in char_rows.items():
        opp = r["opp_comments"]
        post = beta_shrink(r["c"], opp, max(prior_mean, 0.001))
        bayes.append({"cid": cid, "name": r["name"], "c": r["c"], "opp": opp,
                      "p_post": post, "n_rate": r["n_rate"],
                      "ncag_orig": r["ncag"], "ncag_corr": r["ncag_corr"]})
    common_b = [b for b in bayes if b["c"] > 0 and b["n_rate"] > 0 and b["opp"] > 0]
    pc = pct([b["p_post"] for b in common_b])
    pn = pct([b["n_rate"] for b in common_b])
    for k, b in enumerate(common_b):
        b["ncag_bayes"] = float(pc[k] - pn[k])
    # 排名只保留有最低证据量的人物（c>=3 且机会>=50），避免 1 条批语定顶
    ranked_b = [b for b in common_b if b["c"] >= 3 and b["opp"] >= 50]
    ranked_b.sort(key=lambda b: -b["ncag_bayes"])
    for k, b in enumerate(ranked_b, 1):
        b["rank_bayes"] = k
    # 原 NCAG 排名（同一证据量门槛）
    orig = sorted([b for b in ranked_b if b["ncag_orig"] is not None],
                  key=lambda b: -b["ncag_orig"])
    for k, b in enumerate(orig, 1):
        b["rank_orig"] = k
    for b in ranked_b:
        b["rank_change"] = (b.get("rank_orig", 0) - b["rank_bayes"]) if b.get("rank_orig") else None
    bayes_out = {
        "prior_mean": round(prior_mean, 5),
        "prior_strength": PRIOR_STRENGTH,
        "n_common": len(common_b),
        "n_ranked": len(ranked_b),
        "min_count": 3, "min_opportunity": 50,
        "top10": [{k: (round(v, 3) if isinstance(v, float) else v)
                   for k, v in b.items() if k != "cid"} for b in ranked_b[:10]],
        "bottom10": [{k: (round(v, 3) if isinstance(v, float) else v)
                      for k, v in b.items() if k != "cid"} for b in ranked_b[-10:][::-1]],
        "largest_shifts": sorted(
            [{"name": b["name"], "ncag_orig": b["ncag_orig"],
              "ncag_bayes": round(b["ncag_bayes"], 2),
              "rank_change": b["rank_change"]}
             for b in ranked_b if b["rank_change"] is not None],
            key=lambda x: -abs(x["rank_change"]))[:10],
    }

    # 输出
    summary = {
        "version_layers": {k: {kk: vv for kk, vv in v.items() if kk != "rows"}
                           for k, v in vers.items()},
        "position_layers": {k: {kk: vv for kk, vv in v.items() if kk != "rows"}
                            for k, v in poss.items()},
        "version_stability": stability(vers),
        "position_stability": stability(poss),
        "band_controlled": band_control,
        "bayes_ncag": bayes_out,
        "caveats": [
            "版本字段是批语保存于哪种抄本，不是写作年代；甲戌/庚辰/蒙府只能作历时代理。",
            "版本与回目位置高度混淆：甲戌本集中在前二十回，必须看同回目带控制结果。",
            "批型层（双行夹批/侧批/眉批/回前总批）是文本层次，不是严格时间序列。",
            "机会校正只按人物出场回目的批语数，未控制批语长度与批者身份。",
        ],
    }
    write_json(OUT / "comment_layers.json", summary)

    # 人物×层表
    rows = []
    for cid, base in char_rows.items():
        row = {"character_id": cid, "character": base["name"], "tier": base["tier"],
               "n_overall": round(base["n"], 2), "n_rate": round(base["n_rate"], 4),
               "ncag_overall": base["ncag"], "ncag_corr": base["ncag_corr"]}
        for lname, layer in vers.items():
            r = layer["rows"].get(cid, {})
            row[f"v_{lname}_comments"] = r.get("count", 0)
            row[f"v_{lname}_rate"] = round(r.get("rate_corrected", 0), 4)
            row[f"v_{lname}_ncag"] = (round(r["ncag_layer"], 2)
                                      if r.get("ncag_layer") is not None else None)
        for lname, layer in poss.items():
            r = layer["rows"].get(cid, {})
            row[f"p_{lname}_comments"] = r.get("count", 0)
            row[f"p_{lname}_rate"] = round(r.get("rate_corrected", 0), 4)
            row[f"p_{lname}_ncag"] = (round(r["ncag_layer"], 2)
                                      if r.get("ncag_layer") is not None else None)
        rows.append(row)
    write_csv(OUT / "character_layer_rates.csv", rows, list(rows[0].keys()))

    layer_rows = []
    for kind, layers in (("version", vers), ("position", poss)):
        for name, v in layers.items():
            layer_rows.append({
                "kind": kind, "layer": name, "n_comments": v["n_comments"],
                "n_chapters": v["n_chapters"], "mean_chapter": v["mean_chapter"],
                "n_characters": v["n_characters_mentioned"],
                "top1": v["top"][0]["name"] if v["top"] else "",
                "top8": "|".join(x["name"] for x in v["top"]),
            })
    write_csv(OUT / "layer_summary.csv", layer_rows, list(layer_rows[0].keys()))

    print("== version layers ==")
    for k, v in vers.items():
        print(k, v["n_comments"], v["n_chapters"], v["mean_chapter"],
              "top", [x["name"] for x in v["top"][:5]])
    print("== position layers ==")
    for k, v in poss.items():
        print(k, v["n_comments"], v["n_chapters"], v["mean_chapter"],
              "top", [x["name"] for x in v["top"][:5]])
    print("== version stability ==")
    print(json.dumps(summary["version_stability"], ensure_ascii=False, indent=1))
    print("== band control ==")
    print(json.dumps(band_control, ensure_ascii=False, indent=1)[:3000])
    print("== bayes ==")
    print(json.dumps(bayes_out, ensure_ascii=False)[:2500])
    print("->", OUT)


if __name__ == "__main__":
    main()
