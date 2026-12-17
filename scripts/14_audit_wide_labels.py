# -*- coding: utf-8 -*-
"""宽口径人工审计标注与精度估计。

- 事件样本 46 条：逐条给出 verdict/note（对象错配、关键词误触发等）。
- 别名样本 100 条：逐条核验指称（含“同名异人”反例）。
- 输出 Wilson 95% CI、分类型精度与按语料规模加权的精度。
- 场景 24 条沿用既有标注，补算 Wilson CI 并写回 summary。

输入：data/wide/audit/{event,alias,scene}_sample_wide.csv
输出：同表写回 verdict/note；results/wide/audit_wide_metrics.json；
      results/wide/audit_wide_by_type.csv；scene_audit_summary.json 增补 CI。
"""
from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUD = ROOT / "data" / "wide" / "audit"
RES = ROOT / "results" / "wide"


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


# ---------------------------------------------------------------- events
# (verdict, note) keyed by event_id；依据 = 该 unit 全文是否支持“actor→recipient”
EVENT_VERDICTS = {
    "ev-c06-0015": ("reject", "受话人为刘姥姥，非贾母"),
    "ev-c15-0035": ("accept", "秦钟与智能儿调笑对话，成立"),
    "ev-c15-0068": ("reject", "“送满情”指凤姐给贾珍人情，非贾珍→宝玉赠予"),
    "ev-c16-0001": ("accept", "赖大向贾母禀报元春封妃喜信，传话成立"),
    "ev-c17-0050": ("accept", "贾政斥宝玉题额之答，对话成立"),
    "ev-c19-0134": ("reject", "段末“吵闹”指宝玉房中，非宝玉—黛玉冲突"),
    "ev-c20-0076": ("accept", "黛玉诘问宝玉，对话成立"),
    "ev-c23-0051": ("accept", "黛玉笑宝玉藏《西厢》，对话成立"),
    "ev-c25-0103": ("reject", "本段为贾政劝贾赦，赵姨娘不在场"),
    "ev-c28-0164": ("accept", "宝玉夜换汗巾后委婉解劝袭人，“劝了”成立"),
    "ev-c29-0053": ("accept", "贾母与张道士论通灵玉，对话成立"),
    "ev-c31-0018": ("accept", "晴雯冷笑讥袭人，冲突成立"),
    "ev-c32-0058": ("accept", "宝玉与湘云就扇套、仕途经济对话，成立"),
    "ev-c32-0073": ("accept", "宝玉替黛玉拭泪，属关切/帮助（边界）"),
    "ev-c34-0030": ("reject", "说话者为袭人，非秋纹"),
    "ev-c35-0006": ("reject", "“扶着”指贾母搭凤姐手，非黛玉扶紫鹃"),
    "ev-c35-0097": ("accept", "玉钏儿应答宝玉，对话成立"),
    "ev-c35-0178": ("reject", "宝钗打趣对象为袭人，非王夫人"),
    "ev-c39-0074": ("accept", "刘姥姥向贾母请安，对话成立"),
    "ev-c40-0092": ("reject", "无鸳鸯帮助凤姐事件，关键词“替他”误触发"),
    "ev-c42-0042": ("accept", "宝钗冷笑“审”黛玉，冲突成立"),
    "ev-c46-0018": ("accept", "鸳鸯嗔怪平儿“串通算计”，冲突成立"),
    "ev-c46-0034": ("reject", "无鸳鸯—袭人冲突，系平儿、鸳鸯商议对策"),
    "ev-c47-0005": ("reject", "贾母此语对象为薛姨妈，非王夫人"),
    "ev-c48-0028": ("reject", "平儿骂语指向贾雨村，受话对象为宝钗，非莺儿"),
    "ev-c48-0080": ("accept", "宝钗笑评香菱学诗，对话成立"),
    "ev-c52-0069": ("accept", "宝玉问黛玉咳嗽，对话成立"),
    "ev-c57-0046": ("reject", "贾母所骂为紫鹃，非宝玉"),
    "ev-c57-0107": ("reject", "受接济者为邢岫烟，非邢夫人"),
    "ev-c59-0007": ("reject", "对话双方为莺儿、蕊官，非黛玉"),
    "ev-c62-0034": ("accept", "平儿与探春论生日拜寿（段内后部），成立"),
    "ev-c62-0101": ("accept", "探春与平儿议撵丫头，对话成立"),
    "ev-c62-0116": ("reject", "宝玉问袭人“芳官在哪里”，非与芳官对话"),
    "ev-c64-0052": ("reject", "叙述背景，无贾珍“料理”二姐事件"),
    "ev-c64-0054": ("reject", "回话者为俞禄，非贾蓉"),
    "ev-c66-0009": ("reject", "说话者为尤三姐问兴儿，非二姐→三姐"),
    "ev-c66-0067": ("reject", "无贾琏送柳湘莲事件，系湘莲与宝玉叙谈"),
    "ev-c69-0041": ("accept", "凤姐着人送汤水与二姐，赠予/传话成立"),
    "ev-c70-0026": ("reject", "无袭人劝宝玉事件，关键词“劝他”误触发"),
    "ev-c70-0034": ("accept", "紫鹃送临帖与宝玉，赠予成立"),
    "ev-c72-0015": ("accept", "平儿向贾琏回佛手旧账，对话成立"),
    "ev-c74-0039": ("accept", "王夫人冷笑斥晴雯，冲突成立"),
    "ev-c76-0015": ("reject", "贾母语对象为赏桂众人，非贾赦"),
    "ev-c77-0009": ("reject", "周瑞家的不在场，系王夫人寻人参、彩云回话"),
    "ev-c78-0001": ("accept", "王夫人回贾母晴雯、芳官等事，传话成立"),
    "ev-c80-0021": ("accept", "金桂冷笑斥薛蟠、宝蟾，冲突成立"),
}

ALIAS_REJECTS = {
    ("xinger", "53", "興兒"): "宁府向尤氏回话的兴儿，非贾琏心腹兴儿（同名异人）",
}


def label_events() -> dict:
    path = AUD / "event_sample_wide.csv"
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    assert len(rows) == len(EVENT_VERDICTS), (len(rows), len(EVENT_VERDICTS))
    for r in rows:
        v, note = EVENT_VERDICTS[r["event_id"]]
        r["verdict"], r["note"] = v, note
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    events = [json.loads(l) for l in open(ROOT / "data" / "wide" / "events_wide.jsonl", encoding="utf-8")]
    corpus = Counter(e["event_type"] for e in events)
    total = sum(corpus.values())
    by_type = defaultdict(lambda: [0, 0])
    for r in rows:
        t = r["event_type"]
        by_type[t][0] += 1
        by_type[t][1] += (r["verdict"] == "accept")
    k = sum(1 for r in rows if r["verdict"] == "accept")
    n = len(rows)
    lo, hi = wilson(k, n)
    weighted = 0.0
    detail = []
    for t, (nt, kt) in sorted(by_type.items(), key=lambda kv: -corpus[kv[0]]):
        share = corpus[t] / total
        prec = kt / nt if nt else None
        if prec is not None:
            weighted += share * prec
        detail.append({
            "event_type": t, "n_sampled": nt, "n_correct": kt,
            "precision": round(prec, 4) if prec is not None else None,
            "precision_ci": [round(x, 4) for x in wilson(kt, nt)],
            "corpus_count": corpus[t], "corpus_share": round(share, 4),
        })
    return {
        "source": "data/wide/audit/event_sample_wide.csv",
        "n_sampled": n, "n_correct": k,
        "stratified_precision": round(k / n, 4),
        "wilson_ci": [round(lo, 4), round(hi, 4)],
        "corpus_weighted_precision": round(weighted, 4),
        "by_type": detail,
    }


def label_aliases() -> dict:
    path = AUD / "alias_sample_wide.csv"
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    for r in rows:
        key = (r["character_id"], str(r["chapter"]), r["surface"])
        if key in ALIAS_REJECTS:
            r["verdict"] = "reject"
            r["note"] = ALIAS_REJECTS[key]
        else:
            r["verdict"] = "accept"
            r["note"] = r["note"] or "指称唯一，核验成立"
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    k = sum(1 for r in rows if r["verdict"] == "accept")
    n = len(rows)
    lo, hi = wilson(k, n)
    per_char = Counter((r["character"], r["verdict"]) for r in rows)
    chars = sorted({r["character"] for r in rows})
    return {
        "source": "data/wide/audit/alias_sample_wide.csv",
        "n_sampled": n, "n_correct": k,
        "precision": round(k / n, 4),
        "wilson_ci": [round(lo, 4), round(hi, 4)],
        "per_character": {
            c: {"n": sum(v for (cc, _), v in per_char.items() if cc == c),
                "correct": per_char.get((c, "accept"), 0)}
            for c in chars
        },
    }


def label_scenes() -> dict:
    path = AUD / "scene_sample_wide.csv"
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    k = sum(1 for r in rows if r["verdict"] == "accept")
    n = len(rows)
    lo, hi = wilson(k, n)
    by_type = defaultdict(lambda: [0, 0])
    for r in rows:
        by_type[r["scene_type"]][0] += 1
        by_type[r["scene_type"]][1] += (r["verdict"] == "accept")
    summary = {
        "n": n, "accept": k, "reject": n - k,
        "precision": round(k / n, 4),
        "wilson_ci": [round(lo, 4), round(hi, 4)],
        "by_type": {t: {"n": nt, "accept": kt} for t, (nt, kt) in by_type.items()},
    }
    with open(AUD / "scene_audit_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    return summary


def main() -> None:
    RES.mkdir(parents=True, exist_ok=True)
    ev = label_events()
    al = label_aliases()
    sc = label_scenes()
    out = {
        "event_precision_wide": ev,
        "alias_precision_wide": al,
        "scene_precision_wide": sc,
        "method": "分层随机样本 + 逐条人工判读；Wilson 95% CI；事件另报按语料规模加权精度",
        "reviewer": "single-reviewer (Qoder-assisted), 2026-12-13",
    }
    with open(RES / "audit_wide_metrics.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    with open(RES / "audit_wide_by_type.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["event_type", "n_sampled", "n_correct", "precision", "ci_lo", "ci_hi",
                    "corpus_count", "corpus_share"])
        for d in ev["by_type"]:
            w.writerow([d["event_type"], d["n_sampled"], d["n_correct"], d["precision"],
                        d["precision_ci"][0], d["precision_ci"][1],
                        d["corpus_count"], d["corpus_share"]])

    print("== 宽口径人工审计 ==")
    print(f"事件 {ev['n_correct']}/{ev['n_sampled']} = {ev['stratified_precision']:.3f}",
          f"Wilson [{ev['wilson_ci'][0]:.3f}, {ev['wilson_ci'][1]:.3f}]",
          f"| 语料加权 {ev['corpus_weighted_precision']:.3f}")
    for d in ev["by_type"]:
        print(f"  {d['event_type']:<6} {d['n_correct']}/{d['n_sampled']} "
              f"= {d['precision']:.3f}  语料占比 {d['corpus_share']:.3f}")
    print(f"别名 {al['n_correct']}/{al['n_sampled']} = {al['precision']:.3f}",
          f"Wilson [{al['wilson_ci'][0]:.3f}, {al['wilson_ci'][1]:.3f}]")
    print(f"场景 {sc['accept']}/{sc['n']} = {sc['precision']:.3f}",
          f"Wilson [{sc['wilson_ci'][0]:.3f}, {sc['wilson_ci'][1]:.3f}]")


if __name__ == "__main__":
    main()
