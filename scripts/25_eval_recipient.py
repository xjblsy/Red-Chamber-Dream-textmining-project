# -*- coding: utf-8 -*-
"""受话人 v3.1 评估：200 条冻结样本 + LLM 判定作参照。

对齐方式：unit_id + sentence_idx + event_type(+subtype)；再按
truth_actor / 原 actor / 引语原文命中 / 证据重合打分选择事件，不按
event_id（重跑会重编号）。

口径：
- truth_recipient：LLM correct → 原 recipient；有 recipient_fix → 解析修正；
  wrong 但只有 actor/type 修正 → 视为 recipient 未变；完全无修正 → 不入分母。
- 群体修正（眾人/眾媳婦等）映射 __GROUP__；80 人表外的名字记 external。
- 命中：v3 在该句存在对应事件，且受众集合含 truth_recipient。
- abstain：v3 只有 recipient_kind=none 事件（待 LLM）；
  external_only：v3 只给出名册外受话（truth 为名册内时计错）；
  missing：该句完全没有对应事件（说话人未识别等）。
- strict = correct / (correct+wrong+abstain+missing+external)；
  selective = correct / (correct+wrong) 仅算 v3 已给出具体人的情况。

输出 results/wide/annotation/recipient_eval_v31.json，并打印摘要。
（v3.0 历史评估保留在 recipient_eval_v3.json / recipient_eval_v3_frozen.json。）
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import read_jsonl  # noqa: E402
from lib_recipient_eval import (  # noqa: E402
    ANN, WIDE, load_name_map, match_item, parse_names,
)

OUT = Path(__file__).resolve().parents[1] / "results" / "wide" / "annotation"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    name2cid, _ = load_name_map()
    ann = json.loads((ANN / "events_annot_200.json").read_text(encoding="utf-8"))
    items = ann["items"]
    judg = {x["sample_id"]: x for x in
            json.loads((ANN / "llm_judgments_200.json").read_text(encoding="utf-8"))["items"]}
    final_path = WIDE / "events_wide_final.jsonl"
    events = read_jsonl(final_path if final_path.exists()
                        else WIDE / "events_wide_all.jsonl")
    # 层名自动识别：v3.2（说话人复核）→ recipient_eval_v32.json；否则 v3.1
    layer = "v3.2" if (WIDE / "annotation" / "speaker_v32.jsonl").exists() \
        else "v3.1"

    idx = defaultdict(list)
    for e in events:
        idx[(e["unit_id"], e["sentence_idx"])].append(e)

    rows = []
    for it in items:
        sid = it["sample_id"]
        j = judg[sid]
        actor_truth = j.get("actor_fix") or it["actor"]
        if actor_truth not in name2cid.values() and actor_truth != "__GROUP__":
            actor_truth = it["actor"]
        fix = j.get("recipient_fix") or ""
        cids, ext, is_group = parse_names(fix, name2cid)
        if j["verdict"] == "correct":
            truth = {it["recipient"]}
            truth_kind = "orig"
        elif fix:
            truth = set(cids)
            truth_kind = "group" if is_group else ("fix" if not ext else "external")
        elif j.get("actor_fix"):
            truth = {it["recipient"]}
            truth_kind = "assumed_orig"
        else:
            truth = None
            truth_kind = "ambiguous"

        ev_actor, best_score = match_item(it, idx, actor_truth, name2cid)
        fallback_actor = bool(ev_actor) and ev_actor[0]["actor"] != actor_truth
        matched_actor = ev_actor[0]["actor"] if ev_actor else ""
        rec_set = {e["recipient"] for e in ev_actor if e["recipient"]}
        has_none = any(e["recipient_kind"] == "none" for e in ev_actor)
        has_external = any(e["recipient_kind"] == "external" for e in ev_actor)
        flagged = any(e["needs_llm"] for e in ev_actor) if ev_actor else False
        rules = sorted({e["recipient_rule"] for e in ev_actor}) if ev_actor else []
        confs = sorted({e["recipient_confidence"] for e in ev_actor}) if ev_actor else []

        bucket = idx.get((it["unit_id"], it["sentence_idx"]), [])
        same_sent = [e for e in bucket if e["event_type"] == it["event_type"]]
        if not same_sent:
            status = "missing_sentence"
        elif not ev_actor:
            status = "missing_actor"
        elif truth is None:
            status = "ambiguous"
        elif rec_set & truth:
            status = "correct"
        elif rec_set:
            status = "wrong"
        elif has_none:
            status = "abstain"
        elif has_external:
            status = "external_only"
        else:
            status = "missing_recipient"

        rows.append({
            "sample_id": sid,
            "event_id": it["event_id"],
            "chapter": it["chapter"],
            "unit_id": it["unit_id"],
            "sentence_idx": it["sentence_idx"],
            "event_type": it["event_type"],
            "subtype": it["subtype"],
            "stratum": it["stratum"],
            "weight": it["weight"],
            "v2_actor": it["actor"],
            "v2_recipient": it["recipient"],
            "llm_verdict": j["verdict"],
            "llm_error_type": j.get("error_type", ""),
            "llm_recipient_fix": fix,
            "truth_actor": actor_truth,
            "truth_recipients": sorted(truth) if truth else [],
            "truth_kind": truth_kind,
            "v3_event_ids": [e["event_id"] for e in ev_actor],
            "v3_recipients": sorted(rec_set),
            "v3_rules": rules,
            "v3_confidence": confs,
            "v3_needs_llm": flagged,
            "v3_actor_matched": matched_actor,
            "v3_actor_fallback": fallback_actor,
            "v3_match_score": best_score,
            "status": status,
        })

    def acc(sub):
        n = len(sub)
        if not n:
            return None
        return round(sum(1 for r in sub if r["status"] == "correct") / n, 4)

    def selective(sub):
        sub = [r for r in sub if r["status"] in ("correct", "wrong")]
        if not sub:
            return None
        return round(sum(1 for r in sub if r["status"] == "correct") / len(sub), 4)

    evaluable = [r for r in rows if r["status"] != "ambiguous"
                 and r["truth_kind"] != "external"]
    by_type = defaultdict(list)
    for r in evaluable:
        by_type[r["event_type"]].append(r)
    by_rule = defaultdict(list)
    for r in evaluable:
        for rule in (r["v3_rules"] or ["__none__"]):
            by_rule[rule].append(r)

    v2_correct = sum(1 for r in evaluable
                     if r["v2_recipient"] in set(r["truth_recipients"]))

    recip_err = [r for r in rows if r["llm_error_type"] == "受话人错"]
    both_err = [r for r in rows if r["llm_error_type"] == "说话人+受话人都错"]

    summary = {
        "layer": layer,
        "n_items": len(rows),
        "status_counts": dict(Counter(r["status"] for r in rows)),
        "evaluable_n": len(evaluable),
        "strict_accuracy": acc(evaluable),
        "selective_accuracy": selective(evaluable),
        "v2_recipient_accuracy_same": round(v2_correct / len(evaluable), 4)
        if evaluable else None,
        "by_type": {t: {"n": len(v), "strict": acc(v), "selective": selective(v),
                        "status": dict(Counter(r["status"] for r in v))}
                    for t, v in sorted(by_type.items())},
        "by_rule": {t: {"n": len(v), "strict": acc(v), "selective": selective(v)}
                    for t, v in sorted(by_rule.items(),
                                       key=lambda kv: -len(kv[1]))},
        "needs_llm_share": round(sum(1 for r in evaluable if r["v3_needs_llm"])
                                 / len(evaluable), 4) if evaluable else None,
        "pure_recipient_errors_n": len(recip_err),
        "pure_recipient_errors_correct_now": sum(
            1 for r in recip_err if r["status"] == "correct"),
        "both_errors_n": len(both_err),
        "both_errors_correct_now": sum(1 for r in both_err if r["status"] == "correct"),
    }
    (OUT / f"recipient_eval_{'v32' if layer == 'v3.2' else 'v31'}.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("\n-- wrong/abstain/missing examples --")
    for r in rows:
        if r["status"] in ("wrong", "abstain", "missing_actor", "missing_sentence"):
            print(r["sample_id"], r["unit_id"], r["sentence_idx"], r["event_type"],
                  r["v2_actor"], "->", r["v2_recipient"], "| truth:", r["truth_recipients"],
                  "| v3:", r["v3_recipients"], r["status"], r["v3_rules"])


if __name__ == "__main__":
    main()
