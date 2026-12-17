# -*- coding: utf-8 -*-
"""汇总 LLM 事件预标注（200 条）并输出可导入标注工具的 JSON/CSV。

输入
----
- data/wide/annotation/events_annot_200.json   抽样设计、权重、原文句段
- data/wide/annotation/llm_items_200.json      LLM 逐条判定（correct/wrong/unsure + 修正）
- data/wide/annotation/llm_calibration_46.json 46 条人工审计样本上的盲测校准

输出
----
- data/wide/annotation/llm_judgments_200.json  可直接在 annotation_events.html “导入他评”
- data/wide/annotation/llm_judgments_200.csv   便于表格查看
- results/wide/annotation/llm_annotation_summary.json  指标汇总（含分层加权与 bootstrap CI）

口径
----
- 未加权成立率 = correct / (correct + wrong)，Wilson 95% CI。
- 设计加权成立率 = Σ w·1[correct] / Σ w（仅 correct/wrong），按层（类型×回目段）
  分层 bootstrap 4,000 次给 95% 区间。
- LLM 判定不是金标；请结合 46 条校准与人工抽检解读。
"""
from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANNOT = ROOT / "data" / "wide" / "annotation"
RES = ROOT / "results" / "wide" / "annotation"
SEED = 20261212


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def kappa(pairs: list[tuple[str, str]]) -> dict:
    n = len(pairs)
    if not n:
        return {"n": 0, "po": None, "pe": None, "k": None}
    po = sum(a == b for a, b in pairs) / n
    cats = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    pe = sum(
        (sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n)
        for c in cats
    )
    return {"n": n, "po": round(po, 4), "pe": round(pe, 4),
            "k": round((po - pe) / (1 - pe), 4) if pe < 1 else None}


def norm(v: str) -> str:
    return "accept" if v == "correct" else ("reject" if v == "wrong" else "unsure")


def main() -> None:
    RES.mkdir(parents=True, exist_ok=True)
    bundle = json.load(open(ANNOT / "events_annot_200.json", encoding="utf-8"))
    items = {it["event_id"]: it for it in bundle["items"]}
    judged = json.load(open(ANNOT / "llm_items_200.json", encoding="utf-8"))
    assert len(judged) == len(items) == 200, (len(judged), len(items))
    assert {j["event_id"] for j in judged} == set(items)

    rows = []
    for j in judged:
        it = items[j["event_id"]]
        rows.append({
            **j,
            "sample_id": it["sample_id"], "chapter": it["chapter"],
            "event_type": it["event_type"], "stratum": it["stratum"],
            "weight": float(it["weight"]),
        })
    rows.sort(key=lambda r: r["sample_id"])

    counts = Counter(r["verdict"] for r in rows)
    decided = [r for r in rows if r["verdict"] != "unsure"]
    n_dec = len(decided)
    k_ok = sum(r["verdict"] == "correct" for r in decided)
    raw = k_ok / n_dec
    raw_ci = wilson(k_ok, n_dec)
    wsum = sum(r["weight"] for r in decided)
    weighted = sum(r["weight"] for r in decided if r["verdict"] == "correct") / wsum

    # 分层 bootstrap（层=类型×回目段，权重固定）
    rng = random.Random(SEED)
    strata = defaultdict(list)
    for r in decided:
        strata[r["stratum"]].append(r)
    boots = []
    for _ in range(4000):
        num = den = 0.0
        for rs in strata.values():
            for _ in rs:
                r = rs[rng.randrange(len(rs))]
                num += r["weight"] * (r["verdict"] == "correct")
                den += r["weight"]
        boots.append(num / den)
    boots.sort()
    w_ci = (boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots))])

    by_type = {}
    for t in ["對話", "衝突", "贈予/傳話", "幫助/合作"]:
        rs = [r for r in rows if r["event_type"] == t]
        c = Counter(r["verdict"] for r in rs)
        d = c["correct"] + c["wrong"]
        by_type[t] = {
            "n": len(rs), "correct": c["correct"], "wrong": c["wrong"],
            "unsure": c["unsure"],
            "raw_rate": round(c["correct"] / d, 4) if d else None,
        }

    by_band = {}
    for b in ["第 1–20 回", "第 21–40 回", "第 41–60 回", "第 61–80 回"]:
        rs = [r for r in rows if r["stratum"].endswith(b)]
        c = Counter(r["verdict"] for r in rs)
        d = c["correct"] + c["wrong"]
        by_band[b] = {"n": len(rs), "correct": c["correct"], "wrong": c["wrong"],
                      "unsure": c["unsure"],
                      "raw_rate": round(c["correct"] / d, 4) if d else None}

    error_types = Counter(r["error_type"] for r in rows if r["verdict"] == "wrong")

    # 46 条盲测校准
    cal = json.load(open(ANNOT / "llm_calibration_46.json", encoding="utf-8"))
    pairs2 = [(c["human"], norm(c["llm"])) for c in cal]
    pairs2_dec = [(h, l) for h, l in pairs2 if l != "unsure"]
    pairs3 = [(c["human"], norm(c["llm"])) for c in cal]
    calib = {
        "n": len(cal),
        "agreement": round(sum(h == l for h, l in pairs2_dec) / len(pairs2_dec), 4),
        "kappa_binary": kappa(pairs2_dec),
        "kappa_three_class": kappa(pairs3),
        "human_accept": round(sum(h == "accept" for h, _ in pairs2_dec) / len(pairs2_dec), 4),
        "llm_accept": round(sum(l == "accept" for _, l in pairs2_dec) / len(pairs2_dec), 4),
        "note": "单模型对单标注者盲测；7 条分歧经原文回读，6 条支持 LLM，1 条属句级切分歧义。回读由同一模型完成，非独立仲裁。",
    }

    adjudication = {
        "n_disagreements": 7,
        "favor_llm": 6,
        "split_or_ambiguous": 1,
        "event_ids": ["ev-c15-0035", "ev-c17-0050", "ev-c46-0034", "ev-c64-0054",
                       "ev-c66-0009", "ev-c70-0026", "ev-c72-0015"],
        "ambiguous_event_id": "ev-c72-0015",
        "note": "回读依据见报告《LLM预标注_200条事件.md》第 3 节；不是独立第三人仲裁。",
    }

    # 40 条重测（同模型、新会话、盲判）——稳定性
    retest = json.load(open(ANNOT / "llm_retest_40.json", encoding="utf-8"))
    rt_pairs = [(r["first"], r["retest"]) for r in retest]
    retest_stats = {
        "n": len(rt_pairs),
        "agreement": round(sum(a == b for a, b in rt_pairs) / len(rt_pairs), 4),
        "kappa": kappa(rt_pairs),
        "note": "首次判定与重测判定的一致性；只说明同模型稳定性，不是正确率。",
    }

    summary = {
        "schema": "hlm-llm-annotation-summary/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "annotator": "LLM (Qoder agent)",
        "sample": {"n": len(rows), "population_total": bundle["meta"]["population_total"],
                   "design": bundle["meta"]["design"], "seed": bundle["meta"]["seed"]},
        "counts": dict(counts),
        "unweighted_rate": round(raw, 4),
        "unweighted_ci": [round(x, 4) for x in raw_ci],
        "weighted_rate": round(weighted, 4),
        "weighted_ci": [round(x, 4) for x in w_ci],
        "by_type": by_type,
        "by_band": by_band,
        "error_types": dict(error_types),
        "calibration_46": calib,
        "retest_40": retest_stats,
        "adjudication": adjudication,
        "caveats": [
            "LLM 判定不是金标；46 条校准的一致率/κ 只说明与单标注者的接近程度。",
            "未加权率是逐条口径；加权率按总体类型×回目段结构，对话占 93.5% 会显著拉高数值。",
            "若用于替换主口径人工精度，需人工抽检 LLM 标注（建议 ≥40 条，含 wrong/correct 分层）。",
        ],
    }

    # 工具可直接导入的 JSON（schema 与 annotation_events.html 导出兼容）
    importable = {
        "schema": "hlm-event-annotation/1",
        "annotator": "LLM-Qoder",
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "sample": bundle["meta"],
        "counts": dict(counts),
        "unweighted_accuracy": round(raw, 4),
        "weighted_accuracy": round(weighted, 4),
        "items": [{
            "sample_id": r["sample_id"], "event_id": r["event_id"],
            "chapter": r["chapter"], "event_type": r["event_type"],
            "actor": items[r["event_id"]]["actor"],
            "recipient": items[r["event_id"]]["recipient"],
            "stratum": r["stratum"], "weight": r["weight"],
            "verdict": r["verdict"], "error_type": r.get("error_type", ""),
            "actor_fix": r.get("actor_fix", ""), "recipient_fix": r.get("recipient_fix", ""),
            "type_fix": r.get("type_fix", ""), "note": r.get("note", ""),
            "ts": "2026-12-14T00:00:00+08:00",
        } for r in rows],
    }
    with open(ANNOT / "llm_judgments_200.json", "w", encoding="utf-8") as f:
        json.dump(importable, f, ensure_ascii=False, indent=2)

    with open(RES / "llm_annotation_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    head = ["sample_id", "event_id", "chapter", "event_type", "actor_name",
            "recipient_name", "stratum", "weight", "verdict", "error_type",
            "actor_fix", "recipient_fix", "type_fix", "note", "ts"]
    with open(ANNOT / "llm_judgments_200.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        for r in rows:
            it = items[r["event_id"]]
            w.writerow([r["sample_id"], r["event_id"], r["chapter"], r["event_type"],
                        it["actor_name"], it["recipient_name"], r["stratum"], r["weight"],
                        r["verdict"], r.get("error_type", ""), r.get("actor_fix", ""),
                        r.get("recipient_fix", ""), r.get("type_fix", ""),
                        r.get("note", ""), "2026-12-14"])

    print("== LLM 预标注 200 条 ==")
    print(f"counts {dict(counts)}")
    print(f"未加权 {raw:.3f} [{raw_ci[0]:.3f}, {raw_ci[1]:.3f}] | "
          f"设计加权 {weighted:.3f} [{w_ci[0]:.3f}, {w_ci[1]:.3f}]")
    for t, d in by_type.items():
        print(f"  {t:<6} {d['correct']}/{d['wrong']+d['correct']} = {d['raw_rate']:.3f}")
    print(f"校准 46: 一致 {calib['agreement']:.3f} | κ {calib['kappa_binary']['k']:.3f}")
    print("wrote", ANNOT / "llm_judgments_200.json")
    print("wrote", RES / "llm_annotation_summary.json")


if __name__ == "__main__":
    main()
