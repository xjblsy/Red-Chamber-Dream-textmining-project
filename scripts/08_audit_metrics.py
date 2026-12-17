# -*- coding: utf-8 -*-
"""质量核验指标汇总

输入（人工/单标注者核验结果）：
  data/audit/event_sample_for_review.csv + event_audit_verdicts.json     （50条事件）
  data/audit/comment_split_sample.csv  + comment_split_verdicts.json    （32条批语）
  data/audit/paragraph_miss_sample.csv + paragraph_miss_verdicts.json   （20段漏检）
  data/audit/mention_sample_for_review.csv + mention_verdicts.json      （40条提及归一）

输出：
  results/audit_metrics.json
  results/audit_precision_by_type.csv
  results/audit_error_categories.csv
  报告/输入质量核验.md
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, RESULTS, REPORTS, read_csv, read_jsonl, write_csv, write_json,
    log_experiment, RANDOM_SEED,
)

AUDIT = DATA / "audit"


def load_json(name):
    import json
    return json.load(open(AUDIT / name, encoding="utf-8"))


def main():
    REPORTS.mkdir(exist_ok=True)

    # ---------------- 事件精度 ----------------
    ev_sample = read_csv(AUDIT / "event_sample_for_review.csv")
    ev_verd = load_json("event_audit_verdicts.json")["verdicts"]
    by_type = defaultdict(lambda: {"n": 0, "correct": 0})
    cat_counter = Counter()
    for r in ev_sample:
        v = ev_verd[r["event_id"]]
        t = r["event_type"]
        by_type[t]["n"] += 1
        by_type[t]["correct"] += int(v["verdict"])
        if int(v["verdict"]) == 0:
            cat_counter[v.get("category", "unsupported")] += 1
    n_ev = len(ev_sample)
    n_ok = sum(int(ev_verd[r["event_id"]]["verdict"]) for r in ev_sample)
    strat_prec = n_ok / n_ev

    # 按语料中真实类型占比加权（分层抽样对稀有类型过采样）
    actual = Counter(e["event_type"] for e in read_jsonl(DATA / "events.jsonl"))
    total_actual = sum(actual.values())
    weighted_items, weighted_prec = [], 0.0
    for t, cnt in actual.most_common():
        p = by_type[t]["correct"] / by_type[t]["n"] if by_type[t]["n"] else 0.0
        w = cnt / total_actual
        weighted_prec += w * p
        weighted_items.append({
            "event_type": t, "n_sampled": by_type[t]["n"],
            "n_correct": by_type[t]["correct"],
            "precision": round(p, 4),
            "corpus_count": cnt, "corpus_share": round(w, 4),
            "weighted_contribution": round(w * p, 4),
        })

    ev_precision = {
        "n_sampled": n_ev,
        "n_correct": n_ok,
        "stratified_precision": round(strat_prec, 4),
        "corpus_weighted_precision": round(weighted_prec, 4),
        "by_type": weighted_items,
        "error_categories": dict(cat_counter),
        "note": "分层样本(對話20/衝突12/幫助10/贈予8)，overall 报告语料占比加权值；原始比例仅描述样本。",
    }
    write_csv(RESULTS / "audit_precision_by_type.csv", weighted_items,
              list(weighted_items[0].keys()))
    cat_rows = [{"category": k, "n": v} for k, v in cat_counter.most_common()]
    write_csv(RESULTS / "audit_error_categories.csv", cat_rows, ["category", "n"])

    # ---------------- 批语切分 ----------------
    cm_sample = read_csv(AUDIT / "comment_split_sample.csv")
    cm_verd = load_json("comment_split_verdicts.json")["verdicts"]
    cm_by_pos = defaultdict(lambda: {"n": 0, "ok": 0})
    cm_by_ver = defaultdict(lambda: {"n": 0, "ok": 0})
    cm_ok = 0
    for r in cm_sample:
        v = int(cm_verd[r["comment_id"]]["verdict"])
        cm_ok += v
        cm_by_pos[r["position"]]["n"] += 1
        cm_by_pos[r["position"]]["ok"] += v
        cm_by_ver[r["version"]]["n"] += 1
        cm_by_ver[r["version"]]["ok"] += v
    all_comments = read_jsonl(DATA / "comment_units.jsonl")
    n_dream = sum(1 for c in all_comments if c["comment"].strip().startswith(("夢：正是", "梦：正是")))
    n_merge = sum(1 for c in all_comments
                  if any(k in c["comment"] for k in ("甲夾批：", "蒙側批：", "甲侧批：", "庚夾批：")))
    comment_split = {
        "n_sampled": len(cm_sample),
        "n_correct": cm_ok,
        "accuracy": round(cm_ok / len(cm_sample), 4),
        "by_position": {k: {"n": v["n"], "correct": v["ok"],
                            "accuracy": round(v["ok"] / v["n"], 4)}
                        for k, v in cm_by_pos.items()},
        "by_version": {k: {"n": v["n"], "correct": v["ok"],
                           "accuracy": round(v["ok"] / v["n"], 4)}
                       for k, v in cm_by_ver.items()},
        "corpus_artifacts": {
            "n_comments_total": len(all_comments),
            "dream_zhengshi_fragments": n_dream,
            "embedded_version_markers": n_merge,
            "note": "「夢：正是：」残片在语料中恰为3条，均被抽中并判错；内嵌版本标记的拼接批语约28条，未逐条核验。",
        },
    }

    # ---------------- 段落漏检 / 召回 ----------------
    pm_sample = read_csv(AUDIT / "paragraph_miss_sample.csv")
    pm_verd = load_json("paragraph_miss_verdicts.json")["verdicts"]
    n_events_sample = sum(int(r["n_events"]) for r in pm_sample)
    missed_total = sum(int(pm_verd[r["unit_id"]]["missed_events_est"]) for r in pm_sample)
    units_with_miss = sum(1 for r in pm_sample if int(pm_verd[r["unit_id"]]["missed_events_est"]) > 0)
    cat_miss = Counter(pm_verd[r["unit_id"]]["category"] for r in pm_sample
                       if int(pm_verd[r["unit_id"]]["missed_events_est"]) > 0)
    miss_by_cat = Counter()
    for r in pm_sample:
        v = pm_verd[r["unit_id"]]
        if int(v["missed_events_est"]) > 0 or v["category"] != "无漏检":
            miss_by_cat[v["category"]] += int(v["missed_events_est"])
    recall_weighted = n_events_sample / (n_events_sample + missed_total)
    per_para = []
    for r in pm_sample:
        e = int(r["n_events"])
        m = int(pm_verd[r["unit_id"]]["missed_events_est"])
        if e + m > 0:
            per_para.append(e / (e + m))
    recall_macro = float(np.mean(per_para)) if per_para else None
    mention_units = sum(1 for u in read_jsonl(DATA / "text_units.jsonl") if u["mentions"])
    paragraph_miss = {
        "n_units_sampled": len(pm_sample),
        "sampling_pool_units_with_mention": mention_units,
        "n_events_in_sample": n_events_sample,
        "missed_events_est": missed_total,
        "recall_weighted": round(recall_weighted, 4),
        "recall_macro_informative": round(recall_macro, 4) if recall_macro else None,
        "n_informative_units": len(per_para),
        "units_with_miss": units_with_miss,
        "miss_by_category": dict(miss_by_cat),
        "note": "10/20 段无事件且无漏检，对召回不提供信息；加权召回由2个高事件段主导，须谨慎解读。",
    }

    # ---------------- 提及归一 ----------------
    mn_sample = read_csv(AUDIT / "mention_sample_for_review.csv")
    mn_verd = load_json("mention_verdicts.json")["verdicts"]
    text_units = {u["unit_id"]: u for u in read_jsonl(DATA / "text_units.jsonl")}
    comment_units = {c["comment_id"]: c for c in read_jsonl(DATA / "comment_units.jsonl")}
    mn_by_layer = defaultdict(lambda: {"n": 0, "ok": 0})
    mn_ok = 0
    still_present = still_ok = 0
    for r in mn_sample:
        v = int(mn_verd[r["mention_id"]]["verdict"])
        mn_ok += v
        mn_by_layer[r["layer"]]["n"] += 1
        mn_by_layer[r["layer"]]["ok"] += v
        rec = text_units.get(r["unit_id"]) if r["layer"] == "text" else comment_units.get(r["unit_id"])
        forms = (rec.get("mention_detail", {}).get(r["cid"], {}) or {}).get("forms", {})
        if r["surface"] in forms:
            still_present += 1
            still_ok += v
    mention_norm = {
        "n_sampled": len(mn_sample),
        "n_correct_v1": mn_ok,
        "accuracy_v1": round(mn_ok / len(mn_sample), 4),
        "by_layer": {k: {"n": v["n"], "correct": v["ok"],
                         "accuracy": round(v["ok"] / v["n"], 4)}
                     for k, v in mn_by_layer.items()},
        "post_fix": {
            "n_still_present": still_present,
            "n_still_present_correct": still_ok,
            "accuracy": round(still_ok / still_present, 4) if still_present else None,
            "note": "唯一错误（十二釵→宝钗）在修复后不再产生提及；其余39条仍存在且全部正确。",
        },
    }

    # ---------------- 汇总 P/R/F1 ----------------
    precision = weighted_prec
    recall = recall_weighted
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else None
    overall = {
        "precision_corpus_weighted": round(precision, 4),
        "precision_stratified_sample": round(strat_prec, 4),
        "recall_weighted": round(recall, 4),
        "recall_macro_informative": paragraph_miss["recall_macro_informative"],
        "f1": round(f1, 4) if f1 else None,
        "comment_split_accuracy": comment_split["accuracy"],
        "mention_normalization_accuracy_v1": mention_norm["accuracy_v1"],
        "mention_normalization_accuracy_post_fix": mention_norm["post_fix"]["accuracy"],
    }

    limitations = [
        "单标注者（AI 助手）复核，非独立双标；未计算标注者间一致性（κ）。",
        "事件证据句在抽样表中未截断，但漏检段样本正文截断至400字，跨段事件可能被低估。",
        f"事件精度按真实类型占比加权后约 {weighted_prec:.2f}；错误集中于受话人取近、施事归属与多人并列场景。",
        f"召回样本中 {len(pm_sample) - len(per_para)}/20 段无事件亦无漏检，不提供召回信息；有效样本 {len(per_para)} 段，加权召回受高事件段影响大。",
        "批语切分错误集中于「夢：正是：」回末诗联残片（语料中恰为3条）与内嵌多版本标记的拼接批语（约27条未逐条核验）。",
        "人物归一仅40条抽样；集合名词/物指误报已修复一类（十二釵等），其余别名歧义风险已记录于 characters.csv。",
    ]

    metrics = {
        "seed": RANDOM_SEED,
        "event_precision": ev_precision,
        "comment_split": comment_split,
        "paragraph_miss": paragraph_miss,
        "mention_normalization": mention_norm,
        "overall": overall,
        "limitations": limitations,
    }
    write_json(RESULTS / "audit_metrics.json", metrics)

    # ---------------- Markdown 报告 ----------------
    lines = [
        "# 输入质量核验",
        "",
        f"- 随机种子：{RANDOM_SEED}；核验日期：2026-12-12；标注者：单人（AI 助手）",
        "- 核验对象：事件抽样 50 条、批语切分 32 条、漏检段落 20 段、人物提及 40 条",
        "",
        "## 1. 事件抽取精度",
        "",
        f"- 分层样本正确率：**{n_ok}/{n_ev} = {strat_prec:.1%}**（该样本对稀有事件类型过采样，不代表语料整体）",
        f"- 按语料真实类型占比加权：**{weighted_prec:.1%}**",
        "",
        "| 事件类型 | 样本数 | 正确 | 精度 | 语料条数 | 占比 | 加权贡献 |",
        "|---|---|---|---|---|---|---|",
    ]
    for it in weighted_items:
        lines.append(
            f"| {it['event_type']} | {it['n_sampled']} | {it['n_correct']} | "
            f"{it['precision']:.1%} | {it['corpus_count']} | {it['corpus_share']:.1%} | "
            f"{it['weighted_contribution']:.3f} |")
    lines += [
        "",
        "错误分类（21 条错误）：",
        "",
        "| 类别 | 含义 | 条数 |",
        "|---|---|---|",
    ]
    cat_names = {
        "recipient": "受话人取近错误", "actor": "施事归属错误", "direction": "方向颠倒",
        "duplicate": "重复计数", "multi_party": "多人并列误作二元", "unsupported": "证据不支持",
    }
    for k, v in cat_counter.most_common():
        lines.append(f"| {k} | {cat_names.get(k, k)} | {v} |")
    lines += [
        "",
        "主要失败模式：多人在场时按距离取受话人、旁听者/转述者被误作施事、多人并列动作被拆成二元边。"
        "方向颠倒不影响加权度（N 指标按无向边计），但对有向事件分析有影响。",
        "",
        "## 2. 批语切分",
        "",
        f"- 准确率：**{cm_ok}/{len(cm_sample)} = {cm_ok / len(cm_sample):.1%}**",
        f"- 语料层面：「夢：正是：」回末诗联残片 {n_dream} 条（抽样全部命中）；内嵌多版本标记的拼接批语约 {n_merge} 条。",
        "",
        "| 位置 | 样本 | 正确 | 准确率 |",
        "|---|---|---|---|",
    ]
    for k, v in cm_by_pos.items():
        lines.append(f"| {k} | {v['n']} | {v['ok']} | {v['ok'] / v['n']:.0%} |")
    lines += [
        "",
        "## 3. 段落漏检与召回（近似）",
        "",
        f"- 抽样：{len(pm_sample)} 段（抽自 {mention_units} 个含人物提及的段落）；样本内已抽事件 {n_events_sample} 条",
        f"- 估计漏检：{missed_total} 条；**加权召回 ≈ {recall_weighted:.1%}**",
        f"- 含漏检段落：{units_with_miss}/{len(pm_sample)}；提供召回信息的段落仅 {len(per_para)} 段，宏平均召回 {recall_macro:.1%}",
        "",
        "| 漏检类别 | 估计条数 |",
        "|---|---|",
    ]
    for k, v in miss_by_cat.items():
        lines.append(f"| {k} | {v} |")
    lines += [
        "",
        "漏检集中在：①说话标签与引语被诗行/分段切开的联句场景（ch50）；②动词不在词表（回了/遣人/掷与）；"
        "③省略动词的礼单（ch62）；④连续「又道」的说话人定位失败。",
        "",
        "## 4. 人物归一",
        "",
        f"- 抽样 40 条（叙述层 20、批语层 20），初版正确 **{mn_ok}/{len(mn_sample)} = {mn_ok / len(mn_sample):.1%}**",
        "- 唯一错误：批语「總應十二釵」中的「釵」被单字规则归为宝钗（集合名词）。",
        "- 修复：加入排除词 十二釵/裙釵/諸釵/四釵/銀釵（宝钗）、眉顰（黛玉）并重跑；修复后样本中仍存在的 "
        f"{still_present} 条提及全部正确（{still_ok}/{still_present}）。",
        "- 口径说明：「通靈寶玉/石兄」按 characters.csv 既定口径计入宝玉本体；「太太/姨太太」等语境别名在抽样处均正确。",
        "",
        "## 5. 汇总",
        "",
        "| 指标 | 值 |",
        "|---|---|",
        f"| 事件精度（语料加权） | {precision:.1%} |",
        f"| 事件精度（分层样本原始） | {strat_prec:.1%} |",
        f"| 召回（加权近似） | {recall:.1%} |",
        f"| F1（按加权精度/召回） | {f1:.1%} |",
        f"| 批语切分准确率 | {cm_ok / len(cm_sample):.1%} |",
        f"| 人物归一准确率（初版/修复后） | {mn_ok / len(mn_sample):.1%} / {still_ok}/{still_present} |",
        "",
        "## 6. 限制",
        "",
    ]
    lines += [f"- {x}" for x in limitations]
    lines += [
        "",
        "> 说明：以上均为单标注者核验，模型置信分数未作为准确率使用；各项指标对应文件见 `data/audit/` 与 `results/audit_*.csv`。",
    ]
    (REPORTS / "输入质量核验.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    log_experiment("08_audit_metrics.py", "AUDIT", {"seed": RANDOM_SEED},
                   n_ev + len(cm_sample) + len(pm_sample) + len(mn_sample), "质量核验指标")
    print(f"事件精度: 分层 {strat_prec:.4f} | 加权 {weighted_prec:.4f}")
    print(f"批语切分: {cm_ok}/{len(cm_sample)} = {cm_ok / len(cm_sample):.4f}")
    print(f"召回: {n_events_sample}/({n_events_sample}+{missed_total}) = {recall_weighted:.4f} | F1={f1:.4f}")
    print(f"提及归一: {mn_ok}/{len(mn_sample)} 初版 | 修复后 {still_ok}/{still_present}")


if __name__ == "__main__":
    main()
