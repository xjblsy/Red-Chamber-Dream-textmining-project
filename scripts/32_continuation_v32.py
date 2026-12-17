# -*- coding: utf-8 -*-
"""后四十回（81–120）说话人/受话人/事件成立性全量复核（v3.2c：续书层对齐主链）。

把 20_continuation.py 的三范围口径从 v3 规则层升到主链现行 v3.2 标准：
- 庚辰_1_80：直接复用主链 v3.2 终审层 data/wide/events_wide_final.jsonl；
- 程本_1_80：文本与庚辰本 1–80 逐字相同、event_id 1:1 对齐，
  apply 命令把主链 speaker_v32.jsonl 判定套用到续书抽取的 1–80 事件；
- 程本_81_120：3,300 条规则层事件切批 LLM 读原文复核（build/merge），
  判定项 = v3.2 三件套（valid/actor/recipients），受话人逐条必判
  （规则层判定仅作提示，不依赖）。

与 31_speaker_review.py 的差异：受话人规则改为「逐条必判」——前八十回 v3.1
已先行复核受话，故 31 只要求说话人错时重判受话；后四十回从未 LLM 复核过
受话，故本轮把受话与说话人/成立性一次复核到位。

用法：
  python -X utf8 scripts/32_continuation_v32.py build
  # 子 LLM 读取 data/continuation/annotation/speaker_v32c_batches/prompt_N.txt，
  # 并将纯 JSON 数组写回同目录 out_N.json
  python -X utf8 scripts/32_continuation_v32.py merge
  python -X utf8 scripts/32_continuation_v32.py apply
  # 然后重跑 20_continuation.py（已改为读三个新层）。
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, read_jsonl, write_jsonl, split_sentences  # noqa: E402
from lib_recipient_eval import load_name_map, strip_quote, parse_names  # noqa: E402
import lib_recipient_llm as libllm  # noqa: E402
from lib_recipient_llm import GROUP_ALIASES, GROUP_ID  # noqa: E402

CONT = DATA / "continuation"
CBATCH = CONT / "annotation" / "speaker_v32c_batches"
CMANIFEST = CONT / "annotation" / "speaker_v32c_manifest.json"
CJUDG = CONT / "annotation" / "speaker_v32c.jsonl"
CREPORT = RESULTS / "continuation" / "speaker_v32c_merge_report.json"
EV120 = CONT / "events_120.jsonl"
UNITS120 = CONT / "text_units_120.jsonl"
EV_1_80_V32 = CONT / "events_cont_1_80_v32.jsonl"
EV_81_120_V32 = CONT / "events_cont_81_120_v32.jsonl"
MAIN_V32 = DATA / "wide" / "annotation" / "speaker_v32.jsonl"

BUDGET = 40000
GROUP_NAME = "眾人"
libllm.GROUP_NAME = GROUP_NAME  # apply_judgments_v32 内部引用的兜底名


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
    "你是《红楼梦》后四十回（81–120 回，程甲本）的事件标注员。输入按「句组」组织："
    "每个句组含原句、上下文与 1–N 条规则层事件（事件 id、类型、说话人/施动者、"
    "引语、当前判定）。任务：逐条读原文，核对三条——(1) 事件是否成立；"
    "(2) 说话人/施动者是否正确；(3) 受话人是谁。\n\n"
    "【判定规则】\n"
    "1. valid（事件成立性）：\n"
    "   clear = 该引语/动作确实发生，且能找到真实的发出者；\n"
    "   invalid = 引语实为心理活动/旁白转述，或说话人被张冠李戴、无法对应任何"
    "真实说出该话的人（事件整体不成立，应剔除）；\n"
    "   unclear = 无法确定，保守保留。\n"
    "2. actor（正确说话人/施动者）：写出真实发出者。用名册正名；群体发出"
    "（眾人/婆子們/丫頭們/媳婦們等）写「眾人」；名册外人物（小丫鬟、小廝、"
    "婆子、媳婦、外人等）写原文称谓、并同时放入 actor_external 数组。\n"
    "   特别注意：(a) 多说话人句——「X 摟了 Y 道」「X 忙問……他女兒笑道」，"
    "引语属于紧邻引语的叙述提示中的施动者，不要取引语附近其他人物；\n"
    "(b) 称谓换指——「媽」「奶奶」「姑娘」等要按上下文还原成真实人物；\n"
    "(c) 丫鬟/小廝/婆子说的话不要记到主家人物头上。\n"
    "3. 受话人：逐条判定，不要留空。呼语/第二人称/回合结构优先；群体写「眾人」；"
    "名册外写 external；并列多人才写多个名字；确认无人受话（独白/自语/无人承接）"
    "写空数组并在 note 注明「無受话」。\n"
    "4. verdict：actor 与受话均与规则层判定一致 → keep（recipients 给出核对后的"
    "结果，通常等于当前判定）；任一需修正 → fix（给出正确 actor 与重判后的 "
    "recipients/external）；事件不成立 → valid=invalid、verdict=fix、"
    "actor/recipients 留空。\n"
    "5. 每个输入事件 id 必须出现且只出现一次；不要改动 id。\n\n"
    "【人物名册（正名，括号内为常见别名）】\n"
)

OUT_REQ = (
    "\n\n【输出要求】\n"
    "只输出一个 JSON 数组，不要 markdown 代码块，不要任何解释。每个输入事件一个元素：\n"
    '{"id":"ev-c81-0001","valid":"clear","actor":"王夫人","actor_external":[],'
    '"recipients":["賈寶玉"],"external":[],"verdict":"keep","note":"不超过30字"}\n'
    "valid 取值 clear/invalid/unclear；actor 用名册正名、「眾人」或原文称谓"
    "（名册外时同时写进 actor_external）；recipients 一律逐条给出（确实无受话写"
    "空数组且 note 注明「無受话」）；verdict 含义：keep=actor 与受话均无需修改；"
    "fix=actor 标错或受话需修正；事件不成立 valid=invalid、verdict=fix、"
    "actor/recipients 留空。note 用一句话给出主要证据。\n\n"
)


def load_81120_events():
    evs = [e for e in read_jsonl(EV120) if e["chapter"] >= 81]
    return evs


def build():
    name2cid, cid2name = load_name_map()
    events = load_81120_events()
    units = {u["unit_id"]: u for u in read_jsonl(UNITS120)}
    sents_cache = {}

    def unit_sents(uid):
        if uid not in sents_cache:
            sents_cache[uid] = split_sentences(units[uid]["text"]) if uid in units else []
        return sents_cache[uid]

    groups = defaultdict(list)
    order = []
    for e in events:
        key = (e["unit_id"], int(e.get("sentence_idx", 1)))
        if key not in groups:
            order.append(key)
        groups[key].append(e)

    payload_all = []
    for gi, key in enumerate(order, start=1):
        uid, si = key
        evs = groups[key]
        sents = unit_sents(uid)
        sentence = sents[si - 1] if 0 < si <= len(sents) else (evs[0].get("evidence_text") or "")
        ctx = trim_context(units[uid]["text"] if uid in units else "", sentence)
        items = []
        for e in evs:
            rec = name_of(e["recipient"], cid2name) if e.get("recipient") else ""
            label = (rec or "（无受话）") + f" [规则 {e['recipient_rule']}]"
            items.append({
                "id": e["event_id"],
                "type": e["event_type"],
                "说话人/施动者": name_of(e["actor"], cid2name),
                "引语": strip_quote(e.get("quote_text", ""))[:110],
                "当前判定": label,
            })
        payload_all.append({
            "组": f"G{gi:04d}",
            "回": evs[0]["chapter"],
            "句": sentence,
            "上下文": ctx,
            "事件": items,
        })

    batches, cur, size, ev_ids = [], [], 0, []
    for g in payload_all:
        blob = json.dumps(g, ensure_ascii=False, indent=0)
        if cur and size + len(blob) > BUDGET:
            batches.append(cur)
            ev_ids.append([x["id"] for grp in cur for x in grp["事件"]])
            cur, size = [], 0
        cur.append(g)
        size += len(blob)
    if cur:
        batches.append(cur)
        ev_ids.append([x["id"] for grp in cur for x in grp["事件"]])

    CBATCH.mkdir(parents=True, exist_ok=True)
    for old in list(CBATCH.glob("prompt_*.txt")) + list(CBATCH.glob("out_*.json")):
        old.unlink()
    roster = roster_lines(name2cid, cid2name)
    manifest = {"budget": BUDGET, "n_groups": len(payload_all),
                "n_events": len(events), "chapters": "81-120", "batches": []}
    for b, chunk in enumerate(batches, start=1):
        prompt = (
            PROMPT_HEAD + roster + OUT_REQ
            + "【句组】\n" + json.dumps(chunk, ensure_ascii=False, indent=0)
        )
        f = CBATCH / f"prompt_{b}.txt"
        f.write_text(prompt, encoding="utf-8")
        manifest["batches"].append({
            "batch": b, "prompt": f.name, "out": f"out_{b}.json",
            "n_groups": len(chunk), "n_events": len(ev_ids[b - 1]),
            "prompt_chars": len(prompt), "event_ids": ev_ids[b - 1],
        })

    CMANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"groups: {len(payload_all)}  events: {len(events)}  batches: {len(batches)}")
    print("prompt chars: total", sum(x["prompt_chars"] for x in manifest["batches"]),
          "max", max(x["prompt_chars"] for x in manifest["batches"]))
    print("events/batch: min", min(len(x) for x in ev_ids), "max", max(len(x) for x in ev_ids))
    print("dir:", CBATCH)


def _parse_out(path):
    txt = path.read_text(encoding="utf-8-sig").strip()
    if txt.startswith("```"):
        txt = txt.strip("`")
        if txt.lower().startswith("json"):
            txt = txt[4:]
        txt = txt.strip()
    data = json.loads(txt)
    if isinstance(data, dict):
        data = data.get("items") or data.get("judgments") or []
    if not isinstance(data, list):
        raise ValueError(f"{path.name}: not a JSON array")
    return data


def _resolve_actor(surface, name2cid):
    """actor 表面文本 → (cid 或 GROUP_ID 或 '', actor_external, actor_surface)"""
    s = str(surface or "").strip()
    if not s:
        return "", False, ""
    if s in GROUP_ALIASES:
        return GROUP_ID, False, s
    cids, exts, _ = parse_names(s, name2cid)
    if cids and cids[0] != GROUP_ID:
        return cids[0], False, s
    if exts:
        return "", True, (exts[0] if exts[0] not in GROUP_ALIASES else s)
    return "", True, s


def merge():
    events = load_81120_events()
    order = [e["event_id"] for e in events]
    rule_by_id = {e["event_id"]: e for e in events}
    valid_ids = set(order)
    name2cid, cid2name = load_name_map()

    outs = {}
    dup, bad_files, extra = [], [], []
    for f in sorted(CBATCH.glob("out_*.json"), key=lambda p: int(p.stem.split("_")[-1])):
        try:
            arr = _parse_out(f)
        except Exception as exc:  # noqa: BLE001
            bad_files.append((f.name, str(exc)))
            continue
        for x in arr:
            if not isinstance(x, dict) or not x.get("id"):
                continue
            eid = str(x["id"]).strip()
            if eid not in valid_ids:
                extra.append(eid)
                continue
            if eid in outs:
                dup.append(eid)
            valid = str(x.get("valid") or "").strip().lower()
            verdict = str(x.get("verdict") or "").strip().lower()
            actor_cid, actor_ext, actor_surface = _resolve_actor(x.get("actor") or "", name2cid)
            recips = x.get("recipients") or []
            exts = x.get("external") or []
            if isinstance(recips, str):
                recips = [recips]
            if isinstance(exts, str):
                exts = [exts]
            note_txt = str(x.get("note") or "")
            # 回填：verdict=keep 且未给受话 → 用规则层判定（后四十回无 v3.1 层）
            if (valid != "invalid" and not recips and not exts
                    and "無受話" not in note_txt and "无受话" not in note_txt):
                r = rule_by_id[eid]
                if r.get("recipient") and r.get("recipient") != GROUP_ID:
                    recips = [cid2name.get(r["recipient"], r["recipient"])]
            act_ext = [str(a).strip() for a in (x.get("actor_external") or []) if str(a).strip()]
            if actor_ext and actor_surface and actor_surface not in act_ext:
                act_ext.append(actor_surface)
            outs[eid] = {
                "event_id": eid,
                "valid": valid if valid in ("clear", "invalid", "unclear") else "unclear",
                "verdict": verdict,
                "actor": actor_cid,
                "actor_surface": actor_surface,
                "actor_external": actor_ext,
                "recipients": [str(r).strip() for r in recips if str(r).strip()],
                "external": [str(r).strip() for r in exts if str(r).strip()],
                "note": str(x.get("note") or "")[:160],
            }

    missing = [eid for eid in order if eid not in outs]
    with open(CJUDG, "w", encoding="utf-8") as fh:
        for eid in order:
            if eid in outs:
                fh.write(json.dumps(outs[eid], ensure_ascii=False) + "\n")

    valid_c = Counter(outs[eid]["valid"] for eid in outs)
    actor_fixed = sum(1 for eid in outs
                      if outs[eid]["actor"] and outs[eid]["actor"] != rule_by_id[eid]["actor"])
    actor_group = sum(1 for eid in outs if outs[eid]["actor"] == GROUP_ID)
    actor_ext = sum(1 for eid in outs if outs[eid]["actor_external"])
    actor_unfixed = sum(1 for eid in outs
                        if not outs[eid]["actor"] and not outs[eid]["actor_external"]
                        and outs[eid]["valid"] == "clear")
    rep = {
        "n_rule_events": len(order),
        "n_judged": len(outs),
        "n_missing": len(missing),
        "missing_ids": missing[:50],
        "n_duplicates": len(dup),
        "n_extra": len(extra),
        "bad_files": bad_files,
        "valid_counts": dict(valid_c),
        "verdict_counts": dict(Counter(outs[eid]["verdict"] for eid in outs)),
        "actor_fixed": actor_fixed,
        "actor_group": actor_group,
        "actor_external": actor_ext,
        "actor_unresolved_clear": actor_unfixed,
        "has_external_recipient": sum(1 for eid in outs if outs[eid]["external"]),
        "multi_recipient_events": sum(1 for eid in outs if len(outs[eid]["recipients"]) > 1),
        "group_recipient_events": sum(1 for eid in outs if GROUP_NAME in outs[eid]["recipients"]),
    }
    CREPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:3000])
    if missing:
        print("MISSING first 20:", missing[:20])


def apply():
    name2cid, _ = load_name_map()
    # 程本 1–80：复用主链 v3.2 判定（event_id 1:1 对齐）
    ev180 = [e for e in read_jsonl(EV120) if e["chapter"] <= 80]
    j_main = read_jsonl(MAIN_V32)
    out180, st180, drop180 = libllm.apply_judgments_v32(ev180, j_main, name2cid)
    write_jsonl(EV_1_80_V32, out180)
    (RESULTS / "continuation" / "apply_1_80_v32_stats.json").write_text(
        json.dumps({"stats": st180, "dropped": drop180, "n_out": len(out180)},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("== 程本 1–80（复用主链 v3.2 判定）==")
    print(json.dumps(st180, ensure_ascii=False, indent=1)[:800])

    # 程本 81–120：本轮回合判定
    ev81120 = load_81120_events()
    j_cont = read_jsonl(CJUDG)
    out8120, st8120, drop8120 = libllm.apply_judgments_v32(ev81120, j_cont, name2cid)
    write_jsonl(EV_81_120_V32, out8120)
    (RESULTS / "continuation" / "apply_81_120_v32_stats.json").write_text(
        json.dumps({"stats": st8120, "dropped": drop8120, "n_out": len(out8120)},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("== 程本 81–120（本轮 LLM 复核）==")
    print(json.dumps(st8120, ensure_ascii=False, indent=1)[:800])

    # 自检：程本 1–80 应用层应与主链 events_wide_final 逐字段一致（unit_id 除外）
    main_final = read_jsonl(DATA / "wide" / "events_wide_final.jsonl")
    mf = {e["event_id"]: e for e in main_final}
    skip = {"unit_id"}
    diffs = []
    for e in out180:
        m = mf.get(e["event_id"])
        if m is None:
            diffs.append((e["event_id"], "missing_in_main_final"))
            continue
        for k in set(m) | set(e):
            if k in skip:
                continue
            if m.get(k) != e.get(k):
                diffs.append((e["event_id"], k, m.get(k), e.get(k)))
                break
    print(f"transfer 一致性检查：main_final {len(mf)} vs 程本1-80 {len(out180)}，"
          f"不一致 {len(diffs)}")
    for d in diffs[:10]:
        print("DIFF:", d)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        build()
    elif cmd == "merge":
        merge()
    elif cmd == "apply":
        apply()
    else:
        print("usage: 32_continuation_v32.py [build|merge|apply]")
