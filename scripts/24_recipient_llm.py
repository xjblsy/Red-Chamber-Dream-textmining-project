# -*- coding: utf-8 -*-
"""受话人 LLM 判定层（v3 残差试点，200 条冻结样本）。

build 模式：
- 为 200 条样本组装「上下文 + v3 判定」的自包含判定单元（不泄露上一轮 LLM 真值）；
- 生成 8 批 prompt 文本（每批 25 条，含 80 人名册），供独立 Qoder 会话判定；
- 产物：data/wide/annotation/recipient_pilot_200.json
        data/wide/annotation/recipient_pilot_batches/prompt_N.txt

merge 模式：
- 读取各批判定 recipient_pilot_out_*.json，按「keep=沿用 v3 / fix=采用修正 /
  unclear=弃权」合成最终受话人，复算 strict/selective 并与规则层、v2 对比；
- 产物：results/wide/annotation/recipient_pilot_report.json

用法：
  python scripts/24_recipient_llm.py build
  python scripts/24_recipient_llm.py merge
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import read_jsonl, split_sentences  # noqa: E402
from lib_recipient_eval import (  # noqa: E402
    ANN, WIDE, load_name_map, match_item, parse_names, strip_quote,
)
from lib_recipient_llm import apply_judgments, is_candidate  # noqa: E402

BATCH_DIR = ANN / "recipient_pilot_batches"
PILOT = ANN / "recipient_pilot_200.json"
REPORT = Path(__file__).resolve().parents[1] / "results" / "wide" / "annotation" \
    / "recipient_pilot_report.json"

BATCH_SIZE = 25
GROUP_NAME = "眾人"


def name_of(cid, cid2name):
    return GROUP_NAME if cid == "__GROUP__" else cid2name.get(cid, cid)


def trim_context(paragraph, sentence, before=140, after=160):
    if not paragraph:
        return ""
    i = paragraph.find(sentence[:40]) if sentence else -1
    if i < 0:
        return paragraph[:before + after]
    lo = max(0, i - before)
    hi = min(len(paragraph), i + len(sentence) + after)
    return ("…" if lo > 0 else "") + paragraph[lo:hi] + ("…" if hi < len(paragraph) else "")


def roster_lines(name2cid, cid2name):
    seen, lines = set(), []
    for cid in cid2name:
        if cid in seen:
            continue
        seen.add(cid)
        names = [n for n, c in name2cid.items() if c == cid]
        main = cid2name[cid]
        aliases = [n for n in names if n != main]
        lines.append(f"{main}（{('/'.join(aliases[:6]))}）" if aliases else main)
    lines.append(GROUP_NAME)
    return "、".join(lines)


def build():
    name2cid, cid2name = load_name_map()
    ann = json.loads((ANN / "events_annot_200.json").read_text(encoding="utf-8"))
    events = read_jsonl(WIDE / "events_wide_all.jsonl")
    idx = defaultdict(list)
    for e in events:
        idx[(e["unit_id"], e["sentence_idx"])].append(e)

    items_out = []
    for it in ann["items"]:
        ev, score = match_item(it, idx, it["actor"], name2cid)
        if not ev:
            bucket = [e for e in idx.get((it["unit_id"], it["sentence_idx"]), [])
                      if e["event_type"] == it["event_type"]]
            ev = bucket
        recips = sorted({e["recipient"] for e in ev if e["recipient"]})
        rules = sorted({e["recipient_rule"] for e in ev})
        confs = sorted({e["recipient_confidence"] for e in ev})
        needs = any(e["needs_llm"] for e in ev)
        actor = ev[0]["actor"] if ev else it["actor"]
        quote = ""
        for e in ev:
            if e.get("quote_text"):
                quote = strip_quote(e["quote_text"])[:110]
                break
        cands = []
        for e in ev:
            cands.extend(e.get("recipient_candidates") or [])
        cand_names = [name_of(c, cid2name) for c in dict.fromkeys(cands)][:6]

        items_out.append({
            "sample_id": it["sample_id"],
            "chapter": it["chapter"],
            "unit_id": it["unit_id"],
            "sentence_idx": it["sentence_idx"],
            "event_type": it["event_type"],
            "subtype": it["subtype"],
            "actor": actor,
            "actor_name": name_of(actor, cid2name),
            "quote": quote,
            "sentence": it["sentence"],
            "context": trim_context(it.get("paragraph") or "", it["sentence"]),
            "v3": {
                "recipients": recips,
                "names": [name_of(c, cid2name) for c in recips],
                "rules": rules,
                "confidence": confs,
                "needs_llm": needs,
                "candidates": cand_names,
                "matched": bool(ev),
            },
        })

    (ANN / "recipient_pilot_200.json").write_text(
        json.dumps({"items": items_out}, ensure_ascii=False, indent=1), encoding="utf-8")

    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    roster = roster_lines(name2cid, cid2name)
    n_batches = (len(items_out) + BATCH_SIZE - 1) // BATCH_SIZE
    sizes = []
    for b in range(n_batches):
        chunk = items_out[b * BATCH_SIZE:(b + 1) * BATCH_SIZE]
        payload = []
        for x in chunk:
            payload.append({
                "sample_id": x["sample_id"],
                "回": x["chapter"],
                "type": x["event_type"],
                "说话人/施动者": x["actor_name"],
                "引语": x["quote"],
                "句": x["sentence"],
                "上下文": x["context"],
                "v3判定": (("/".join(x["v3"]["names"]) if x["v3"]["names"] else "（未给出）")
                          + (" [需复核]" if x["v3"]["needs_llm"] else "")),
            })
        prompt = (
            "你是《红楼梦》前八十回的事件标注员。任务：为下面每个样本判定「受话人」——"
            "说话人的这句话是对谁说的（對話），或动作的直接对象是谁（幫助/衝突/贈予）。\n\n"
            "【判定规则】\n"
            "1. 对话受话人的证据优先级：(a) 引语前的叙述提示，如「X 向/對/告訴/問/請 Y 道」；"
            "(b) 引语开头的呼语，如「好姐姐，…」「寶玉，…」；(c) 引语中的第二人称（你/你們）结合上下文；"
            "(d) 多轮对话的回合结构：回答通常对上一说话人说。\n"
            "2. 引语之后的叙述（如说完后「請妙玉」「回賈母」「叫著鳳姐」）通常是后续动作，"
            "不能当作本句引语的受话人。\n"
            "3. 只在场景中出现、但没有任何参与证据（称名/第二人称/回合/介词）的人，不算受话人。\n"
            "4. 群体受话（眾人/大家/丫頭們/婆子們等）统一写「眾人」，不要展开为个人。\n"
            "5. 非对话事件：受话人 = 动作的直接对象（宾语/处置对象/被动受事）。"
            "动作对象是施动者自己时（如自己打自己），写施动者本人。\n"
            "6. 证据不足时 verdict 写 \"unclear\"，不要猜。\n\n"
            "【人物名册（正名，括号内为常见别名）】\n"
            f"{roster}\n\n"
            "【输出要求】\n"
            "只输出一个 JSON 数组，不要 markdown 代码块，不要任何解释。每个元素：\n"
            '{"sample_id":"S001","recipients":["王熙鳳"],"verdict":"keep","note":"不超过30字"}\n'
            "verdict 含义：keep=下方 v3判定 正确；fix=应改为 recipients（即使 v3 为空）；"
            "unclear=无法判定。recipients 使用名册正名或「眾人」。"
            "note 用一句话给出主要证据。\n\n"
            "【样本】\n"
            + json.dumps(payload, ensure_ascii=False, indent=0)
        )
        f = BATCH_DIR / f"prompt_{b + 1}.txt"
        f.write_text(prompt, encoding="utf-8")
        sizes.append((f.name, len(prompt)))

    print(f"pilot items: {len(items_out)}  batches: {n_batches}")
    for name, n in sizes:
        print(f"  {name}: {n} chars")
    print(f"prompt dir: {BATCH_DIR}")


def load_out_files():
    outs = {}
    for f in sorted(BATCH_DIR.glob("recipient_pilot_out_*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        arr = data["items"] if isinstance(data, dict) else data
        for x in arr:
            outs[x["sample_id"]] = x
    return outs


def main_merge():
    name2cid, _ = load_name_map()
    pilot = {x["sample_id"]: x for x in
             json.loads(PILOT.read_text(encoding="utf-8"))["items"]}
    ann = {x["sample_id"]: x for x in
           json.loads((ANN / "events_annot_200.json").read_text(encoding="utf-8"))["items"]}
    judg = {x["sample_id"]: x for x in
            json.loads((ANN / "llm_judgments_200.json").read_text(encoding="utf-8"))["items"]}
    outs = load_out_files()
    if not outs:
        print("no out files found:", BATCH_DIR / "recipient_pilot_out_*.json")
        return

    rows = []
    for sid, it in ann.items():
        j = judg[sid]
        actor_truth = j.get("actor_fix") or it["actor"]
        if actor_truth not in name2cid.values() and actor_truth != "__GROUP__":
            actor_truth = it["actor"]
        fix = j.get("recipient_fix") or ""
        cids, ext, is_group = parse_names(fix, name2cid)
        if j["verdict"] == "correct":
            truth, truth_kind = {it["recipient"]}, "orig"
        elif fix:
            truth = set(cids)
            truth_kind = "group" if is_group else ("fix" if not ext else "external")
        elif j.get("actor_fix"):
            truth, truth_kind = {it["recipient"]}, "assumed_orig"
        else:
            truth, truth_kind = None, "ambiguous"

        p = pilot[sid]
        v3 = set(p["v3"]["recipients"])
        o = outs.get(sid)
        if not o:
            final, verdict, note = v3, "missing", "无判定"
        else:
            verdict = o.get("verdict", "")
            note = o.get("note", "")
            if verdict == "fix":
                target = o.get("recipients") or []
                if isinstance(target, str):
                    target = [target]
                fcids, fext, _ = parse_names("、".join(target), name2cid)
                if fext:
                    fcids += ["ext:" + x for x in fext]
                final = set(fcids)
            elif verdict == "unclear":
                final = set()
            else:
                final = v3

        if truth is None:
            status = "ambiguous"
        elif final & truth:
            status = "correct"
        elif final:
            status = "wrong"
        else:
            status = "abstain"
        rows.append({
            "sample_id": sid,
            "event_type": it["event_type"],
            "v2_correct": it["recipient"] in (truth or set()),
            "v3": sorted(v3),
            "llm_verdict": verdict,
            "llm_note": note,
            "final": sorted(final),
            "truth": sorted(truth) if truth else [],
            "truth_kind": truth_kind,
            "status": status,
        })

    evaluable = [r for r in rows if r["status"] != "ambiguous"
                 and r["truth_kind"] != "external"]

    def acc(sub):
        return round(sum(1 for r in sub if r["status"] == "correct") / len(sub), 4) if sub else None

    def sel(sub):
        sub = [r for r in sub if r["status"] in ("correct", "wrong")]
        return round(sum(1 for r in sub if r["status"] == "correct") / len(sub), 4) if sub else None

    # 规则层同口径（v3 作为最终判定）
    rule_rows = []
    for r in evaluable:
        if r["truth_kind"] == "ambiguous":
            continue
        if r["v3"] and set(r["v3"]) & set(r["truth"]):
            st = "correct"
        elif r["v3"]:
            st = "wrong"
        else:
            st = "abstain"
        rule_rows.append({**r, "status": st})

    by_type = defaultdict(list)
    for r in evaluable:
        by_type[r["event_type"]].append(r)

    changed = [r for r in rows if set(r["final"]) != set(r["v3"])]
    summary = {
        "n": len(rows),
        "verdict_counts": dict(Counter(r["llm_verdict"] for r in rows)),
        "status_counts": dict(Counter(r["status"] for r in rows)),
        "evaluable_n": len(evaluable),
        "rules_only": {"strict": acc(rule_rows), "selective": sel(rule_rows)},
        "rules_plus_llm": {"strict": acc(evaluable), "selective": sel(evaluable)},
        "v2_same": round(sum(1 for r in evaluable if r["v2_correct"]) / len(evaluable), 4)
        if evaluable else None,
        "changed_n": len(changed),
        "changed_correct": sum(1 for r in changed if r["status"] == "correct"),
        "changed_wrong": sum(1 for r in changed if r["status"] == "wrong"),
        "status_counts_rules": dict(Counter(r["status"] for r in rule_rows)),
        "by_type": {t: {"n": len(v), "rules_strict": acc([x for x in v if x["status"] in
                                                         ("correct", "wrong", "abstain")]),
                        "llm_strict": acc(v), "llm_selective": sel(v)}
                    for t, v in sorted(by_type.items())},
    }
    REPORT.write_text(json.dumps({"summary": summary, "rows": rows},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("\n-- changed (v3 -> LLM) --")
    for r in changed:
        print(r["sample_id"], r["event_type"], r["v3"], "->", r["final"],
              "| truth:", r["truth"], r["status"], "|", r["llm_note"])
    print("\n-- llm wrong/abstain remain --")
    for r in rows:
        if r["status"] in ("wrong", "abstain") and r["llm_verdict"] != "unclear":
            print(r["sample_id"], r["event_type"], "final:", r["final"],
                  "| truth:", r["truth"], r["status"])


PROD_DIR = ANN / "recipient_prod_batches"
PROD_OUT = ANN / "recipient_llm_prod.jsonl"
PROD_PROMPT_HEAD = (
    "你是《红楼梦》前八十回的事件标注员。任务：为下面每个事件判定「受话人」——"
    "说话人的这句话是对谁说的（對話），或动作的直接对象是谁（幫助/衝突/贈予）。\n\n"
    "【判定规则】\n"
    "1. 对话受话人的证据优先级：(a) 引语前的叙述提示，如「X 向/對/告訴/問/請 Y 道」；"
    "(b) 引语开头的呼语，如「好姐姐，…」「寶玉，…」；(c) 引语中的第二人称（你/你們）结合上下文；"
    "(d) 多轮对话的回合结构：回答通常对上一说话人说。\n"
    "2. 引语之后的叙述（如说完后「請妙玉」「回賈母」「叫著鳳姐」）通常是后续动作，"
    "不能当作本句引语的受话人。\n"
    "3. 只在场景中出现、但没有任何参与证据（称名/第二人称/回合/介词）的人，不算受话人。\n"
    "4. 群体受话（眾人/大家/丫頭們/婆子們等）统一写「眾人」，不要展开为个人。\n"
    "5. 非对话事件：受话人 = 动作的直接对象（宾语/处置对象/被动受事）。"
    "动作对象是施动者自己时（如自己打自己），写施动者本人。\n"
    "6. 证据不足时 verdict 写 \"unclear\"，不要猜。\n\n"
    "【人物名册（正名，括号内为常见别名）】\n"
)


def build_prod():
    name2cid, cid2name = load_name_map()
    events = read_jsonl(WIDE / "events_wide_all.jsonl")
    units = {u["unit_id"]: u for u in read_jsonl(WIDE / "text_units_wide.jsonl")}
    sents_cache = {}

    def unit_sents(uid):
        if uid not in sents_cache:
            sents_cache[uid] = split_sentences(units[uid]["text"]) if uid in units else []
        return sents_cache[uid]

    cand = [e for e in events if is_candidate(e)]
    payload_all = []
    for e in cand:
        sents = unit_sents(e["unit_id"])
        si = int(e.get("sentence_idx", 1))
        sentence = sents[si - 1] if 0 < si <= len(sents) else e.get("evidence_text", "")
        q = strip_quote(e.get("quote_text", ""))[:110]
        context = trim_context(sentence if not units.get(e["unit_id"]) else units[e["unit_id"]]["text"],
                               sentence)
        v3name = name_of(e["recipient"], cid2name) if e.get("recipient") else ""
        v3label = (v3name or "（未给出）") + f" [规则 {e['recipient_rule']}]"
        payload_all.append({
            "id": e["event_id"],
            "回": e["chapter"],
            "type": e["event_type"],
            "说话人/施动者": name_of(e["actor"], cid2name),
            "引语": q,
            "句": sentence,
            "上下文": context,
            "v3判定": v3label,
        })

    roster = roster_lines(name2cid, cid2name)
    PROD_DIR.mkdir(parents=True, exist_ok=True)
    for old in PROD_DIR.glob("prompt_*.txt"):
        old.unlink()
    batches, cur, size = [], [], 0
    budget = 33000
    for it in payload_all:
        blob = json.dumps(it, ensure_ascii=False, indent=0)
        if cur and size + len(blob) > budget:
            batches.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += len(blob)
    if cur:
        batches.append(cur)
    for b, chunk in enumerate(batches, start=1):
        prompt = (
            PROD_PROMPT_HEAD
            + roster + "\n\n"
            + "【输出要求】\n"
            "只输出一个 JSON 数组，不要 markdown 代码块，不要任何解释。每个元素：\n"
            '{"id":"ev-c05-0123","recipients":["賈母"],"verdict":"keep","note":"不超过30字"}\n'
            "verdict 含义：keep=下方 v3判定 正确；fix=应改为 recipients（即使 v3 为空）；"
            "unclear=无法判定。recipients 使用名册正名或「眾人」。"
            "note 用一句话给出主要证据。\n\n"
            "【事件】\n"
            + json.dumps(chunk, ensure_ascii=False, indent=0)
        )
        (PROD_DIR / f"prompt_{b}.txt").write_text(prompt, encoding="utf-8")
    print(f"prod candidates: {len(cand)}  batches: {len(batches)}  "
          f"avg/batch: {len(cand)/max(1,len(batches)):.1f}")
    print("by type:", dict(Counter(e["event_type"] for e in cand)))
    print("by rule:", dict(Counter(e["recipient_rule"] for e in cand)))
    print("dir:", PROD_DIR)


def merge_prod():
    name2cid, _ = load_name_map()
    events = read_jsonl(WIDE / "events_wide_all.jsonl")
    cand = [e for e in events if is_candidate(e)]
    outs = {}
    for f in sorted(PROD_DIR.glob("out_*.json")):
        data = json.loads(f.read_text(encoding="utf-8-sig"))
        arr = data["items"] if isinstance(data, dict) else data
        for x in arr:
            outs[x["id"]] = {
                "event_id": x["id"],
                "verdict": x.get("verdict"),
                "recipients": x.get("recipients") or [],
                "note": x.get("note", ""),
            }
    cand_ids = {e["event_id"] for e in cand}
    missing = [e["event_id"] for e in cand if e["event_id"] not in outs]
    extra = [k for k in outs if k not in cand_ids]
    judg = [outs[e["event_id"]] for e in cand if e["event_id"] in outs]
    with open(PROD_OUT, "w", encoding="utf-8") as f:
        for j in judg:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
    print(f"judged {len(judg)} / candidates {len(cand)}  missing {len(missing)}"
          f"  extra {len(extra)}")
    print("verdicts:", dict(Counter(j.get("verdict") for j in judg)))
    if missing:
        print("missing ids (first 20):", missing[:20])
    # 试应用，确认不产生非法结构
    adjusted, stats = apply_judgments(events, judg, name2cid)
    print("apply stats:", stats)
    print("events:", len(events), "->", len(adjusted))
    print("wrote", PROD_OUT)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        build()
    elif cmd == "merge":
        main_merge()
    elif cmd == "build-prod":
        build_prod()
    elif cmd == "merge-prod":
        merge_prod()
    else:
        print("usage: 24_recipient_llm.py [build|merge|build-prod|merge-prod]")
