# -*- coding: utf-8 -*-
"""受话人人工复核包（单文件 HTML）。

组成（互不重复）：
- 受话争议 73 条：上一轮判定中「受话人错」54 + 「说话人+受话人都错」19；
- 抽检 20 条：v3 与参照一致的样本中，按类型分层抽取，验证无回归；
- 边界样例 25 条：needs_llm 或脆弱规则（group_pronoun/turn_inherit/no_evidence/
  target_absent/vocative_role_ambiguous）命中，验证规则边界。

每条展示 v2 / v3 / LLM 三方判定 + 原文上下文，人工选择「一致正确 / v3 / LLM /
其他（手填）/ 无法判定」，浏览器本地保存，导出 JSON。

输出：figures/recipient_review.html
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, FIGURES, read_csv  # noqa: E402

WIDE = DATA / "wide"
ANN = WIDE / "annotation"
RESULTS = Path(__file__).resolve().parents[1] / "results" / "wide" / "annotation"

STRATA_SPOT = {"對話": 10, "衝突": 5, "贈予/傳話": 3, "幫助/合作": 2}
FRAGILE_RULES = {"group_pronoun", "turn_inherit", "no_evidence", "target_absent",
                 "vocative_role_ambiguous", "turn_prev_speaker", "target_pronoun"}


def even_pick(items, k):
    if len(items) <= k:
        return list(items)
    step = len(items) / k
    return [items[int(i * step)] for i in range(k)]


def main():
    name_rows = read_csv(WIDE / "characters_wide.csv")
    cid2name = {r["character_id"]: r["name_trad"] for r in name_rows}
    names = sorted({r["name_trad"] for r in name_rows}) + ["眾人"]

    ann = {x["sample_id"]: x for x in
           json.loads((ANN / "events_annot_200.json").read_text(encoding="utf-8"))["items"]}
    ev = json.loads((RESULTS / "recipient_eval_v3.json").read_text(encoding="utf-8"))
    rows = ev["rows"]
    pilot = {x["sample_id"]: x for x in
             json.loads((RESULTS / "recipient_pilot_report.json")
                        .read_text(encoding="utf-8"))["rows"]}

    contest = [r for r in rows if r["llm_error_type"] in ("受话人错", "说话人+受话人都错")]
    used = {r["sample_id"] for r in contest}

    correct_pool = [r for r in rows
                    if r["sample_id"] not in used and r["status"] == "correct"]
    spot = []
    for t, k in STRATA_SPOT.items():
        pool = sorted([r for r in correct_pool if r["event_type"] == t],
                      key=lambda x: x["sample_id"])
        spot.extend(even_pick(pool, k))
    used |= {r["sample_id"] for r in spot}

    edge_pool = [r for r in rows if r["sample_id"] not in used
                 and (r["v3_needs_llm"]
                      or (set(r["v3_rules"]) & FRAGILE_RULES))]
    edge_pool.sort(key=lambda r: (r["status"] != "correct",
                                  not r["v3_needs_llm"], r["sample_id"]))
    edge = even_pick(edge_pool, 25)
    used |= {r["sample_id"] for r in edge}

    def make(item, category, reason):
        sid = item["sample_id"]
        a = ann[sid]
        pj = pilot.get(sid) or {}
        v3_names = [cid2name.get(c, "眾人" if c == "__GROUP__" else c)
                    for c in item["v3_recipients"]]
        llm_names = [cid2name.get(c, "眾人" if c == "__GROUP__" else c)
                     for c in pj.get("final", [])] if pj.get("llm_verdict") != "unclear" else []
        actor_v3 = item.get("v3_actor_matched") or item["v2_actor"]
        return {
            "sample_id": sid,
            "category": category,
            "reason": reason,
            "chapter": item["chapter"],
            "unit_id": item["unit_id"],
            "sentence_idx": item["sentence_idx"],
            "event_type": item["event_type"],
            "subtype": item["subtype"],
            "sentence": a["sentence"],
            "context": a.get("paragraph", "")[:900],
            "v2": {"actor_name": cid2name.get(item["v2_actor"], item["v2_actor"]),
                   "recipient_name": cid2name.get(item["v2_recipient"],
                                                  "眾人" if item["v2_recipient"] == "__GROUP__"
                                                  else item["v2_recipient"])},
            "v3": {"actor_name": cid2name.get(actor_v3, actor_v3),
                   "recipients": v3_names,
                   "rules": item["v3_rules"],
                   "confidence": item["v3_confidence"],
                   "needs_llm": item["v3_needs_llm"]},
            "llm": {"verdict": pj.get("llm_verdict", "missing"),
                    "recipients": llm_names,
                    "note": pj.get("llm_note", "")},
        }

    items = []
    for r in sorted(contest, key=lambda x: x["sample_id"]):
        items.append(make(r, "contest", f"v2 判定问题：{r['llm_error_type']}"))
    for r in sorted(spot, key=lambda x: x["sample_id"]):
        items.append(make(r, "spot", "v3 与参照一致的抽检"))
    for r in sorted(edge, key=lambda x: x["sample_id"]):
        why = "needs_llm" if r["v3_needs_llm"] else " / ".join(
            sorted(set(r["v3_rules"]) & FRAGILE_RULES))
        items.append(make(r, "edge", f"脆弱规则：{why or '低置信'}"))
    for i, x in enumerate(items, start=1):
        x["rid"] = f"R{i:03d}"

    bundle = {
        "meta": {
            "schema": "hlm-recipient-review-bundle/1",
            "n_contest": len(contest), "n_spot": len(spot), "n_edge": len(edge),
        },
        "items": items,
        "names": names,
    }

    tpl = (FIGURES / "recipient_review.template.html").read_text(encoding="utf-8")
    from datetime import datetime
    payload = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (tpl.replace("__REVIEW_DATA__", payload)
               .replace("__GEN_TIME__", datetime.now().strftime("%Y-%m-%d %H:%M")))
    out = FIGURES / "recipient_review.html"
    out.write_text(html, encoding="utf-8")
    print(f"items: contest={len(contest)} spot={len(spot)} edge={len(edge)} total={len(items)}")
    print(f"wrote {out} ({out.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()
