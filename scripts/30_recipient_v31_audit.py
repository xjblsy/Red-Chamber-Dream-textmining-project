# -*- coding: utf-8 -*-
"""受话人 v3.1/v3.2 宽口径随机审计（LLM 盲审，非人工金标）。

抽样：从规则层 6,694 条事件中简单随机抽 200 条（seed=20261215），
      审计对象是「源事件」——同一源事件若被拆成多条二元边，仍作为 1 条。
盲审：只给原句/上下文/事件类型/说话人/引语，不给任何规则或 v3.1 判定；
      子 LLM 按与 v3.1 相同的口径输出 valid / recipients / external / verdict。
比较：盲审 vs v3.1 终审层（冻结，可重放）与 v3.2 说话人复核层（若
      data/wide/annotation/speaker_v32.jsonl 存在）；另对照 v3.0 生产合并层
      （冻结口径可重放，仅用于相对比较）。
v3.2 专属指标：盲审判「事件不成立」的行，v3.2 是否处理（剔除/修正说话人/未处理）。
边界：同一模型族盲审，不是独立人工金标；用于发现粗粒度错误方向与覆盖率变化。

用法：
  python -X utf8 scripts/30_recipient_v31_audit.py build
  python -X utf8 scripts/30_recipient_v31_audit.py merge
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import RESULTS, read_jsonl, split_sentences  # noqa: E402
from lib_recipient_eval import ANN, WIDE, load_name_map, strip_quote  # noqa: E402
from lib_recipient_llm import (  # noqa: E402
    apply_judgments, apply_judgments_v31, apply_judgments_v32,
    _v31_resolve_targets, GROUP_ALIASES,
)
from lib_recipient_llm import GROUP_ID  # noqa: E402
from lib_honglou import write_json  # noqa: E402

AUDIT_DIR = ANN / "recipient_v31_audit"
MANIFEST = AUDIT_DIR / "manifest.json"
SAMPLE = AUDIT_DIR / "audit_sample.json"
OUT_JSON = RESULTS / "wide" / "annotation" / "recipient_v31_random_audit.json"

SEED = 20261215
N_SAMPLE = 200
BUDGET = 38000
GROUP_NAME = "眾人"


def name_of(cid, cid2name):
    return GROUP_NAME if cid == "__GROUP__" else cid2name.get(cid, cid)


def trim_context(paragraph, sentence, before=120, after=140):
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
        lines.append(f"{main}（{'/'.join(aliases[:6])}）" if aliases else main)
    lines.append(GROUP_NAME)
    return "、".join(lines)


PROMPT_HEAD = (
    "你是《红楼梦》前八十回的独立审稿人。下面是从事件层随机抽取的 200 条事件记录，"
    "每条只有原句、上下文、事件类型、说话人/施动者和引语，没有现行标注结果。"
    "任务：逐条读原文，判断该事件是否成立，以及它的「受话人」——对话是说话人这句话"
    "对谁说的；非对话是动作的直接对象。\n\n"
    "【判定规则】\n"
    "1. 对话受话人的证据优先级：(a) 引语前的叙述提示，如「X 向/對/告訴/問/請 Y 道」；"
    "(b) 引语开头的呼语；(c) 引语中的第二人称（你/您）结合上下文；"
    "(d) 多轮对话的回合结构：回答通常对上一说话人说。\n"
    "2. 引语之后的叙述（说完后「請妙玉」「回賈母」「叫著鳳姐」）通常是后续动作，"
    "不能当作本句引语的受话人。\n"
    "3. 只在场景中出现、但没有任何参与证据（称名/第二人称/回合/介词）的人，不算受话人。\n"
    "4. 群体受话：明确对多人（眾人/大家/丫頭們/婆子們/親友等，或多个在场者且无 singled-out 对象）"
    "统一写 recipients=[\"眾人\"]，不要展开为个人。\n"
    "   引语只含「你們/您們」时：若呼语或上下文明确只指在场一人 → 写该人；"
    "若明确对多人 → [\"眾人\"]；无法确定 → verdict \"unclear\"，不要默认「眾人」。\n"
    "5. 多受话：只有原文明确并列对多人说（如「對黛玉、寶琴道」「向襲人晴雯等道」）"
    "才可写多个名字；普通在场旁听者不是受话人；最多 3 人。\n"
    "6. 非对话事件：受话人/对象 = 动作的直接对象（宾语/处置对象/被动受事）。"
    "动作对象是施动者自己时写施动者本人。\n"
    "7. 非名册受话：若受话/对象明确是不在 80 人名册中的人物，写进 \"external\" 数组"
    "（用原文称谓），不要硬套到「眾人」，也不要写进 recipients。\n"
    "8. 事件是否成立：引语/动作与给定说话人、类型是否相符；若说话人明显标错或原文找不到，"
    "valid 写 false。\n\n"
    "【人物名册（正名，括号内为常见别名）】\n"
)


def build():
    name2cid, cid2name = load_name_map()
    events = read_jsonl(WIDE / "events_wide_all.jsonl")
    units = {u["unit_id"]: u for u in read_jsonl(WIDE / "text_units_wide.jsonl")}
    sents_cache = {}

    def unit_sents(uid):
        if uid not in sents_cache:
            sents_cache[uid] = split_sentences(units[uid]["text"]) if uid in units else []
        return sents_cache[uid]

    rng = random.Random(SEED)
    picked = rng.sample(events, N_SAMPLE)
    picked.sort(key=lambda e: e["event_id"])

    items, payload = [], []
    for i, e in enumerate(picked, start=1):
        sents = unit_sents(e["unit_id"])
        si = int(e.get("sentence_idx", 1))
        sentence = sents[si - 1] if 0 < si <= len(sents) else (e.get("evidence_text") or "")
        ctx = trim_context(units[e["unit_id"]]["text"] if e["unit_id"] in units else "", sentence)
        q = strip_quote(e.get("quote_text", ""))[:110]
        actor_name = name_of(e["actor"], cid2name)
        item = {
            "audit_id": f"A{i:03d}",
            "event_id": e["event_id"],
            "chapter": e["chapter"],
            "event_type": e["event_type"],
            "subtype": e.get("subtype", ""),
            "actor": e["actor"],
            "actor_name": actor_name,
            "quote": q,
            "sentence": sentence,
            "context": ctx,
        }
        items.append(item)
        payload.append({
            "id": item["audit_id"],
            "回": e["chapter"],
            "type": e["event_type"],
            "说话人/施动者": actor_name,
            "引语": q,
            "句": sentence,
            "上下文": ctx,
        })

    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    for old in list(AUDIT_DIR.glob("prompt_*.txt")) + list(AUDIT_DIR.glob("out_*.json")):
        old.unlink()
    sample = {"seed": SEED, "n": N_SAMPLE, "items": items}
    SAMPLE.write_text(json.dumps(sample, ensure_ascii=False, indent=1), encoding="utf-8")

    batches, cur, size = [], [], 0
    for p in payload:
        blob = json.dumps(p, ensure_ascii=False, indent=0)
        if cur and size + len(blob) > BUDGET:
            batches.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += len(blob)
    if cur:
        batches.append(cur)

    roster = roster_lines(name2cid, cid2name)
    out_req = (
        "\n\n【输出要求】\n"
        "只输出一个 JSON 数组，不要 markdown 代码块，不要任何解释。每个输入事件一个元素：\n"
        '{"id":"A001","valid":true,"recipients":["賈母"],"external":[],"verdict":"clear","note":"不超过30字"}\n'
        "valid=true/false（事件是否成立）；verdict=clear/unclear（证据是否充足）；"
        "recipients 用名册正名或「眾人」，可空数组；external 用原文非名册称谓；"
        "note 一句话写主要证据。每个 id 必须出现且只出现一次。\n\n"
    )
    manifest = {"seed": SEED, "n": N_SAMPLE, "batches": []}
    for b, chunk in enumerate(batches, start=1):
        prompt = PROMPT_HEAD + roster + out_req + "【事件】\n" + json.dumps(
            chunk, ensure_ascii=False, indent=0)
        f = AUDIT_DIR / f"prompt_{b}.txt"
        f.write_text(prompt, encoding="utf-8")
        manifest["batches"].append({
            "batch": b, "prompt": f.name, "out": f"out_{b}.json",
            "n": len(chunk), "prompt_chars": len(prompt),
            "audit_ids": [x["id"] for x in chunk],
        })
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"audit sample: {len(items)}  batches: {len(batches)}  "
          f"chars: {sum(x['prompt_chars'] for x in manifest['batches'])}")
    print("dir:", AUDIT_DIR)


def _parse_out(path):
    txt = path.read_text(encoding="utf-8-sig").strip()
    if txt.startswith("```"):
        txt = txt.strip("`")
        if txt.lower().startswith("json"):
            txt = txt[4:]
        txt = txt.strip()
    data = json.loads(txt)
    if isinstance(data, dict):
        data = data.get("items") or []
    return data


def wilson(k, n, z=1.96):
    if n == 0:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def _src(eid):
    return re.sub(r"-(?:L\d*|EXT)$", "", eid)


def decision_map(events):
    by_src = defaultdict(list)
    for e in events:
        by_src[e.get("source_event_id") or _src(e["event_id"])].append(e)
    out = {}
    for sid, evs in by_src.items():
        persons, group, ext, self_, none = set(), False, False, False, False
        for e in evs:
            k = e.get("recipient_kind")
            if k in ("hearer", "target") and e.get("recipient") and e["recipient"] != GROUP_ID:
                persons.add(e["recipient"])
            elif k == "group":
                group = True
            elif k == "external":
                ext = True
            elif k == "self":
                self_ = True
            elif k == "none":
                none = True
        out[sid] = {
            "persons": persons, "group": group, "external": ext,
            "self": self_, "none": bool(none and not (persons or group or ext or self_)),
            "sig": (tuple(sorted(persons)), group, ext, self_,
                    bool(none and not (persons or group or ext or self_))),
            "n_events": len(evs),
        }
    return out


def blind_sig(item, judgment, name2cid):
    if not judgment:
        return None
    if judgment.get("valid") is False:
        return {"status": "invalid"}
    recips = judgment.get("recipients") or []
    if isinstance(recips, str):
        recips = [recips]
    exts = judgment.get("external") or []
    if isinstance(exts, str):
        exts = [exts]
    cids, ext_names = _v31_resolve_targets(recips, exts, name2cid)
    persons = {c for c in cids if c != GROUP_ID}
    group = GROUP_ID in cids
    if judgment.get("verdict") == "unclear":
        return {"status": "unclear"}
    none = not persons and not group and not ext_names
    return {
        "status": "clear",
        "persons": persons, "group": group, "external": bool(ext_names),
        "self": False, "none": none,
        "sig": (tuple(sorted(persons)), group, bool(ext_names), False, none),
    }


def merge():
    name2cid, cid2name = load_name_map()
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    items = sample["items"]
    outs = {}
    for f in sorted(AUDIT_DIR.glob("out_*.json")):
        try:
            arr = _parse_out(f)
        except Exception as exc:  # noqa: BLE001
            print("bad out", f.name, exc)
            continue
        for x in arr:
            if isinstance(x, dict) and x.get("id"):
                outs[x["id"]] = x
    rule = read_jsonl(WIDE / "events_wide_all.jsonl")
    v31_path = WIDE / "annotation" / "recipient_llm_v31.jsonl"
    if v31_path.exists():
        # v3.1 层从冻结判定文件重建（events_wide_final.jsonl 在 v3.2 后已是 v3.2 层）
        final, _ = apply_judgments_v31(rule, read_jsonl(v31_path), name2cid)
    else:
        final = read_jsonl(WIDE / "events_wide_final.jsonl")
    prod_path = WIDE / "annotation" / "recipient_llm_prod.jsonl"
    v30, _ = apply_judgments(rule, read_jsonl(prod_path), name2cid)
    m31 = decision_map(final)
    m30 = decision_map(v30)

    v32_path = WIDE / "annotation" / "speaker_v32.jsonl"
    m32 = dropped32 = fixed32 = None
    if v32_path.exists():
        v32_out, _, v32_dropped = apply_judgments_v32(
            rule, read_jsonl(v32_path), name2cid)
        m32 = decision_map(v32_out)
        dropped32 = {_src(d["event_id"]) for d in v32_dropped}
        fixed32 = {}
        for e in v32_out:
            if e.get("actor_fixed_from"):
                fixed32[_src(e["event_id"])] = {
                    "from": e["actor_fixed_from"],
                    "to": e["actor"],
                    "to_name": name_of(e["actor"], cid2name),
                }

    rows = []
    for it in items:
        aid = it["audit_id"]
        eid = it["event_id"]
        j = outs.get(aid)
        b = blind_sig(it, j, name2cid) if j else None
        d31 = m31.get(eid)
        d30 = m30.get(eid)
        d32 = m32.get(eid) if m32 is not None else None
        status = "missing_blind"
        same31 = same30 = same32 = None
        if b is not None:
            if b["status"] != "clear":
                status = b["status"]
            else:
                status = "clear"
                if d31 is None:
                    same31 = False
                elif d30 is None:
                    same30 = False
                else:
                    same31 = (b["sig"] == d31["sig"])
                    same30 = (b["sig"] == d30["sig"])
                if d32 is not None:
                    same32 = (b["sig"] == d32["sig"])
                elif d32 is None and m32 is not None:
                    same32 = False
        rows.append({
            "audit_id": aid, "event_id": eid, "chapter": it["chapter"],
            "event_type": it["event_type"], "subtype": it["subtype"],
            "actor": it["actor"], "actor_name": it["actor_name"],
            "sentence": it["sentence"],
            "blind": None if j is None else {
                "valid": j.get("valid"), "verdict": j.get("verdict"),
                "recipients": j.get("recipients"), "external": j.get("external"),
                "note": j.get("note", ""),
            },
            "v31": None if d31 is None else {
                "persons": sorted(d31["persons"]), "group": d31["group"],
                "external": d31["external"], "self": d31["self"],
                "none": d31["none"], "n_events": d31["n_events"],
            },
            "v30": None if d30 is None else {
                "persons": sorted(d30["persons"]), "group": d30["group"],
                "external": d30["external"], "self": d30["self"],
                "none": d30["none"], "n_events": d30["n_events"],
            },
            "v32": None if d32 is None else {
                "persons": sorted(d32["persons"]), "group": d32["group"],
                "external": d32["external"], "self": d32["self"],
                "none": d32["none"], "n_events": d32["n_events"],
            },
            "v32_dropped": bool(dropped32 is not None and eid in dropped32),
            "v32_actor_fix": fixed32.get(eid) if fixed32 is not None else None,
            "blind_status": status,
            "same_v31": same31,
            "same_v30": same30,
            "same_v32": same32,
        })

    evaluable = [r for r in rows if r["blind_status"] == "clear"]
    clear_b = [r for r in rows if r["blind_status"] == "clear"]
    # 只比较 v3.1 有显式输出的 clear 行（若 v31 缺失 source 记错）
    ev31 = [r for r in clear_b if r["v31"] is not None]
    ev30 = [r for r in clear_b if r["v30"] is not None]
    k31 = sum(1 for r in ev31 if r["same_v31"])
    k30 = sum(1 for r in ev30 if r["same_v30"])

    def by_type(sub, key):
        out = {}
        for t in sorted({r["event_type"] for r in sub}):
            s = [r for r in sub if r["event_type"] == t]
            k = sum(1 for r in s if r[key])
            out[t] = {"n": len(s), "match": k,
                      "rate": round(k / len(s), 4) if s else None,
                      "ci95": wilson(k, len(s))}
        return out

    # 人物受话子集：v3.1 终审为 person 的事件
    person_rows = [r for r in ev31 if r["v31"] and r["v31"]["persons"]]
    person_exact = [r for r in person_rows
                    if r["same_v31"] and r["blind"]["verdict"] == "clear"]
    p_overlap = 0
    for r in person_rows:
        if not r["blind"]:
            continue
        cids, _ = _v31_resolve_targets(r["blind"].get("recipients") or [],
                                       r["blind"].get("external") or [], name2cid)
        if set(r["v31"]["persons"]) & set(cids):
            p_overlap += 1

    # 只算盲审 valid 的
    valid_clear = [r for r in ev31 if r["blind"] and r["blind"].get("valid") is not False]
    k31v = sum(1 for r in valid_clear if r["same_v31"])

    v32_block = None
    if m32 is not None:
        ev32 = [r for r in clear_b if r["v32"] is not None]
        k32 = sum(1 for r in ev32 if r["same_v32"])
        invalid_rows = [r for r in rows if r["blind_status"] == "invalid"]
        handled = Counter()
        for r in invalid_rows:
            if r["v32_dropped"]:
                handled["dropped_invalid"] += 1
            elif r["v32_actor_fix"]:
                handled["actor_fixed"] += 1
            else:
                handled["kept_unchanged"] += 1
        dropped_clear = [r for r in clear_b if r["v32"] is None]
        v32_block = {
            "match": k32,
            "rate": round(k32 / len(ev32), 4) if ev32 else None,
            "ci95": wilson(k32, len(ev32)),
            "n_evaluable": len(ev32),
            "by_type": by_type(ev32, "same_v32"),
            "blind_invalid_handling": dict(handled),
            "blind_invalid_n": len(invalid_rows),
            "blind_clear_but_dropped_in_v32": [
                {"audit_id": r["audit_id"], "event_id": r["event_id"],
                 "event_type": r["event_type"]} for r in dropped_clear],
        }
    summary = {
        "seed": SEED, "n": len(rows),
        "blind_status_counts": dict(Counter(r["blind_status"] for r in rows)),
        "blind_valid_false": sum(1 for r in rows if r["blind"] and r["blind"].get("valid") is False),
        "blind_unclear": sum(1 for r in rows if r["blind_status"] == "unclear"),
        "n_clear_evaluable": len(ev31),
        "v31_match": k31,
        "v31_rate": round(k31 / len(ev31), 4) if ev31 else None,
        "v31_ci95": wilson(k31, len(ev31)),
        "v30_match": k30,
        "v30_rate": round(k30 / len(ev30), 4) if ev30 else None,
        "v30_ci95": wilson(k30, len(ev30)),
        "v31_rate_valid_only": round(k31v / len(valid_clear), 4) if valid_clear else None,
        "v31_valid_only_n": len(valid_clear),
        "v31_by_type": by_type(ev31, "same_v31"),
        "v30_by_type": by_type(ev30, "same_v30"),
        "v32": v32_block,
        "person_subset": {
            "n": len(person_rows),
            "match_any_overlap": p_overlap,
            "match_rate_any_overlap": round(p_overlap / len(person_rows), 4) if person_rows else None,
            "exact_same_set": sum(1 for r in person_rows if r["same_v31"]),
            "exact_same_set_rate": round(sum(1 for r in person_rows if r["same_v31"]) / len(person_rows), 4)
            if person_rows else None,
        },
        "v31_vs_v30_direct": {
            "n_common": len(set(m31) & set(m30)),
            "same_sig": sum(1 for sid in set(m31) & set(m30) if m31[sid]["sig"] == m30[sid]["sig"]),
        },
        "note": "LLM 盲审（同模型族、非人工金标）；样本为规则层简单随机 200 条源事件",
    }
    out_path = (RESULTS / "wide" / "annotation" / "recipient_v32_random_audit.json"
                if m32 is not None else OUT_JSON)
    out_path.write_text(json.dumps({"summary": summary, "rows": rows},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("written ->", out_path)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("\n-- v3.1 mismatches --")
    for r in ev31:
        if not r["same_v31"]:
            print(r["audit_id"], r["event_id"], r["event_type"], "v31:",
                  r["v31"], "| blind:", r["blind"])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        build()
    elif cmd == "merge":
        merge()
    else:
        print("usage: 30_recipient_v31_audit.py [build|merge]")
