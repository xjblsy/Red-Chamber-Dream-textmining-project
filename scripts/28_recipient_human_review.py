# -*- coding: utf-8 -*-
"""受话人人工复核结果分析（118/118 完成）。

输入：
- 项目根目录最新导出的 recipient_review_*.json（hlm-recipient-review/1）
- figures/recipient_review.html 内嵌的复核包（rid -> 条目与当时展示的 v3/LLM 判定）
- results/wide/annotation/recipient_eval_v3.json（200 条重抽评估，含生产 LLM 合并后的最终 v3）
- data/wide/characters_wide.csv（名册，用于把 simplified 自定义填写还原为繁体名）

输出：results/wide/annotation/recipient_human_review.json

口径：
- 人工确认的受话人集合：agree -> 展示的 v3（=LLM）集合；v3 -> 展示的 v3 集合；
  llm -> 展示的 LLM 集合；other -> 自定义填写（规范化后按「、」拆分）。
- 对照候选：production_v3（当前 events_wide.jsonl 对应评估行 v3_recipients）、
  rule_v3（复核包展示的合并前 v3 规则结果）、pilot_llm（复核包展示的 LLM 终审）、
  pre_annotation_truth（200 条评估参照）、v2（复核包展示的旧版受话人）。
- 严格匹配 = 集合完全相等；同时给 micro P/R/F1（按受话人元素累计）。
"""
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "wide" / "annotation"
FIGURES = ROOT / "figures"
DATA = ROOT / "data" / "wide"

# 仅对 9 条自定义填写中出现的简繁/简称差异做可由名册验证的规范化。
ALIAS_SIMP = {"宝钗": "薛寶釵", "黛玉": "林黛玉", "众人": "眾人"}
CATS = ["contest", "spot", "edge"]
CANDIDATES = ["production_v3", "rule_v3", "pilot_llm", "pre_annotation_truth", "v2"]


def load_bundle():
    html = (FIGURES / "recipient_review.html").read_text(encoding="utf-8")
    m = re.search(r"const DATA = (\{.*?\});\n", html, re.S)
    if not m:
        raise SystemExit("bundle not found in recipient_review.html")
    return {it["rid"]: it for it in json.loads(m.group(1))["items"]}


def load_export():
    files = sorted(ROOT.glob("recipient_review_*.json"), key=lambda p: p.stat().st_mtime)
    if not files:
        raise SystemExit("no recipient_review_*.json export found")
    path = files[-1]
    return path, json.loads(path.read_text(encoding="utf-8"))


def load_roster():
    with open(DATA / "characters_wide.csv", encoding="utf-8-sig", newline="") as fh:
        chars = list(csv.DictReader(fh))
    cid2name = {c["character_id"]: c["name_trad"] for c in chars}
    simp2trad = {c["name_simp"]: c["name_trad"] for c in chars}
    simp2trad.update(ALIAS_SIMP)
    return cid2name, simp2trad


def set_key(names):
    return frozenset(n for n in names if n)


def normalize_custom(text, simp2trad):
    toks = [t.strip() for t in re.split(r"[、,，;/]", text or "") if t.strip()]
    out, unmapped = [], []
    for t in toks:
        if t in ALIAS_SIMP.values() or t in simp2trad.values():
            out.append(t)
        elif t in simp2trad:
            out.append(simp2trad[t])
        else:
            unmapped.append(t)
            out.append(t)
    return out, unmapped


def micro_scores(answers, choose):
    tp = fp = fn = exact = 0
    for a in answers:
        h = a["human_set"]
        c = choose(a["item"], a["row"])
        tp += len(h & c)
        fp += len(c - h)
        fn += len(h - c)
        exact += int(h == c)
    p = tp / max(1, tp + fp)
    r = tp / max(1, tp + fn)
    f1 = 2 * p * r / max(1e-9, p + r)
    return {"exact": exact, "n": len(answers), "exact_rate": round(exact / len(answers), 4),
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}


def main():
    bundle = load_bundle()
    path, export = load_export()
    cid2name, simp2trad = load_roster()
    ev = json.loads((RESULTS / "recipient_eval_v3.json").read_text(encoding="utf-8"))
    rows = {r["sample_id"]: r for r in ev["rows"]}

    def names(ids):
        return [cid2name.get(c, "眾人" if c == "__GROUP__" else c) for c in ids]

    answers = []
    for a in export["answers"]:
        it = bundle[a["rid"]]
        r = rows[it["sample_id"]]
        if a["choice"] == "agree":
            h = list(it["v3"]["recipients"])
        elif a["choice"] == "v3":
            h = list(it["v3"]["recipients"])
        elif a["choice"] == "llm":
            h = list(it["llm"]["recipients"])
        elif a["choice"] == "other":
            h, _ = normalize_custom(a.get("custom", ""), simp2trad)
        elif a["choice"] == "unclear":
            h = []
        else:
            h = []
        answers.append({
            "rid": a["rid"], "sample_id": it["sample_id"], "category": it["category"],
            "event_type": it["event_type"], "choice": a["choice"],
            "custom": a.get("custom", ""), "ts": a.get("ts"),
            "needs_llm_shown": bool(it["v3"].get("needs_llm")),
            "human_recipients": h, "human_set": set_key(h),
            "item": it, "row": r,
        })
    assert len(answers) == export["total_items"] == len(bundle)

    def cand_sets(a):
        it, r = a["item"], a["row"]
        return {
            "production_v3": set_key(names(r["v3_recipients"])),
            "rule_v3": set_key(it["v3"]["recipients"]),
            "pilot_llm": set_key(it["llm"]["recipients"]),
            "pre_annotation_truth": set_key(names(r["truth_recipients"])),
            "v2": set_key([it["v2"].get("recipient_name")]),
        }

    for a in answers:
        it = a["item"]
        r = a["row"]
        cands = cand_sets(a)
        it2 = dict(it)
        it2["_cands"] = cands
        a["item"] = it2
        a["cands"] = cands
        a["match"] = {k: a["human_set"] == v for k, v in cands.items()}

    def choose_candidate(it, r, c):
        return it["_cands"][c]

    out = {
        "schema": "hlm-recipient-human-review-results/1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "export_file": path.name,
        "exported_at": export.get("exported_at"),
        "coverage": {"total_items": len(bundle), "answered": len(answers),
                     "unclear": sum(a["choice"] == "unclear" for a in answers),
                     "completion_rate": round(len(answers) / len(bundle), 4)},
        "choice_counts": dict(Counter(a["choice"] for a in answers)),
        "by_category": {},
        "by_event_type": {},
        "candidate_vs_human": {},
        "needs_llm_gate": {},
        "contest_resolution": {},
        "sensitivity_eval200": {},
        "custom_answers": [],
        "items": [],
    }

    for cat in CATS + ["all"]:
        sub = answers if cat == "all" else [a for a in answers if a["category"] == cat]
        out["by_category"][cat] = {
            "n": len(sub),
            "choices": dict(Counter(a["choice"] for a in sub)),
            "candidates": {c: micro_scores(sub, lambda it, r, c=c: choose_candidate(it, r, c))
                           for c in CANDIDATES},
        }

    for et in sorted({a["event_type"] for a in answers}):
        sub = [a for a in answers if a["event_type"] == et]
        out["by_event_type"][et] = {
            "n": len(sub), "choices": dict(Counter(a["choice"] for a in sub)),
            "exact": {c: sum(a["match"][c] for a in sub) for c in CANDIDATES},
        }
    out["candidate_vs_human"]["all"] = {
        c: micro_scores(answers, lambda it, r, c=c: choose_candidate(it, r, c))
        for c in CANDIDATES}

    for flag in (True, False):
        sub = [a for a in answers if a["needs_llm_shown"] == flag]
        out["needs_llm_gate"]["true" if flag else "false"] = {
            "n": len(sub), "choices": dict(Counter(a["choice"] for a in sub)),
            "exact": {c: sum(a["match"][c] for a in sub) for c in CANDIDATES},
            "exact_rate": {c: round(sum(a["match"][c] for a in sub) / max(1, len(sub)), 4)
                           for c in CANDIDATES},
        }

    contest = [a for a in answers if a["category"] == "contest"]
    out["contest_resolution"] = {
        "n": len(contest),
        "choices": dict(Counter(a["choice"] for a in contest)),
        "v3_human_confirmed": sum(a["choice"] in ("agree", "v3") for a in contest),
        "llm_human_confirmed": sum(a["choice"] in ("agree", "llm") for a in contest),
        "neither": sum(a["choice"] == "other" for a in contest),
        "exact": {c: sum(a["match"][c] for a in contest) for c in CANDIDATES},
    }

    reviewed_ids = {a["sample_id"] for a in answers}
    evaluable = {r["sample_id"] for r in ev["rows"]
                 if r["status"] != "ambiguous" and r["truth_kind"] != "external"}
    old_correct = {r["sample_id"] for r in ev["rows"] if r["status"] == "correct"}
    new_correct = {s for s in evaluable if s not in reviewed_ids and s in old_correct}
    for a in answers:
        if a["sample_id"] not in evaluable:
            continue
        if a["match"]["production_v3"]:
            new_correct.add(a["sample_id"])
        else:
            new_correct.discard(a["sample_id"])
    out["sensitivity_eval200"] = {
        "n_evaluable": len(evaluable),
        "old_correct": len(old_correct & evaluable),
        "old_strict_accuracy": round(len(old_correct & evaluable) / len(evaluable), 4),
        "reviewed_in_evaluable": len(reviewed_ids & evaluable),
        "old_correct_in_reviewed": len(old_correct & reviewed_ids & evaluable),
        "new_correct_in_reviewed": len(new_correct & reviewed_ids),
        "new_correct": len(new_correct),
        "new_strict_accuracy": round(len(new_correct) / len(evaluable), 4),
        "note": f"仅将 {len(reviewed_ids & evaluable)} 条复核子集（非随机、含争议/边界/抽检）的成立与否替换为人工裁决，其余 {len(evaluable) - len(reviewed_ids & evaluable)} 条沿用旧口径。",
    }

    for a in answers:
        if a["choice"] == "other":
            out["custom_answers"].append({
                "rid": a["rid"], "sample_id": a["sample_id"], "category": a["category"],
                "custom": a["custom"], "normalized": a["human_recipients"],
                "rule_v3": a["item"]["v3"]["recipients"],
                "pilot_llm": a["item"]["llm"]["recipients"],
                "production_v3": sorted(a["cands"]["production_v3"]),
            })
    for a in answers:
        r = a["row"]
        out["items"].append({
            "rid": a["rid"], "sample_id": a["sample_id"], "category": a["category"],
            "event_type": a["event_type"], "choice": a["choice"], "custom": a["custom"],
            "human_recipients": a["human_recipients"],
            "needs_llm_shown": a["needs_llm_shown"],
            "rule_v3": a["item"]["v3"]["recipients"],
            "rule_v3_rules": a["item"]["v3"]["rules"],
            "pilot_llm": a["item"]["llm"]["recipients"],
            "pilot_llm_verdict": a["item"]["llm"]["verdict"],
            "production_v3": sorted(a["cands"]["production_v3"]),
            "production_rules": r["v3_rules"],
            "pre_annotation_truth": sorted(a["cands"]["pre_annotation_truth"]),
            "v2": a["item"]["v2"].get("recipient_name"),
            "match": a["match"],
        })

    RESULTS.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS / "recipient_human_review.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out_path, f"({out_path.stat().st_size/1024:.1f} KB)")
    print("coverage", out["coverage"], "choices", out["choice_counts"])
    for cat in CATS + ["all"]:
        d = out["by_category"][cat]
        print(cat, d["n"], d["choices"], {c: (d["candidates"][c]["exact"],
              round(d["candidates"][c]["exact_rate"] * 100, 1)) for c in CANDIDATES})
    print("needs_llm gate:")
    for k, v in out["needs_llm_gate"].items():
        print(" ", k, v["n"], v["choices"], v["exact_rate"])
    print("sensitivity:", out["sensitivity_eval200"])


if __name__ == "__main__":
    main()
