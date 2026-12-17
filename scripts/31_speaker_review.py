# -*- coding: utf-8 -*-
"""v3.2：说话人/事件成立性全量复核（在 v3.1 受话层之上）。

背景（2026-12-16 盲审 invalid 37 条逐条归类）：
- 200 条随机盲审中 invalid 37 条全部是施动者/说话人标错（无一受话错）：
  多说话人句取错施动者、称谓换指（「媽」「奶奶」）、丫鬟/小廝/婆子被打到
  主家头上、群体施动被压到个人；30/37 目前在 v3.1 全事件层以 self 事件残留。
- v3.1 已把受话判定推到盲审一致 97.50%（clear 160 中 156 一致），
  剩余误差集中在事件抽取的说话人侧。

v3.2 做法（同 2,455 句组 / 57 批分组，1:1 对齐 v3.1）：
- 每条事件 LLM 读原文输出三件套：
  valid: clear / invalid / unclear（事件成立性：引语/动作确实发生且对得上）；
  actor: 正确说话人/施动者（名册正名 / 「眾人」 / 原文非名册称谓→actor_external）；
  recipients/external: 说话人标错时必须按正确说话人重新判定受话；
  说话人与受话均无误时 verdict=keep、recipients 可留空（merge 回填 v3.1）。
- merge 时对 keep 事件从 recipient_llm_v31.jsonl 回填受话判定，
  应用层（apply_judgments_v32）自包含、不再依赖 v3.1 文件。

用法：
  python -X utf8 scripts/31_speaker_review.py build
  # 子 LLM 读取 data/wide/annotation/speaker_v32_batches/prompt_N.txt
  # 并将纯 JSON 数组写回同目录 out_N.json
  python -X utf8 scripts/31_speaker_review.py merge
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, read_jsonl, split_sentences  # noqa: E402
from lib_recipient_eval import ANN, WIDE, load_name_map, strip_quote, parse_names  # noqa: E402
from lib_recipient_llm import GROUP_ALIASES, GROUP_ID, _v31_resolve_targets  # noqa: E402

BATCH_DIR = ANN / "speaker_v32_batches"
MANIFEST = ANN / "speaker_v32_manifest.json"
OUT = ANN / "speaker_v32.jsonl"
REPORT = RESULTS / "wide" / "annotation" / "speaker_v32_merge_report.json"

V31_JUDG = ANN / "recipient_llm_v31.jsonl"
BUDGET = 40000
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
    "你是《红楼梦》前八十回的事件标注员。输入按「句组」组织：每个句组含原句、"
    "上下文与 1–N 条规则层事件（事件 id、类型、说话人/施动者、引语、当前判定）。"
    "任务：逐条读原文，核对三条——(1) 事件是否成立；(2) 说话人/施动者是否正确；"
    "(3) 受话人是否需要修正。\n\n"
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
    "3. 受话人：只有说话人标错时才需要重新判定（按正确说话人重新判断引语"
    "对谁说、动作对象是谁，规则同受话人 v3.1：呼语/第二人称/回合结构优先，"
    "群体写「眾人」，名册外写 external，并列多人才写多个名字）。\n"
    "4. verdict：说话人与受话均无需修改 → keep（recipients 可留空数组）；"
    "说话人标错 → fix（必须给出正确 actor 与重判后的 recipients/external）；"
    "事件不成立 → valid=invalid、verdict=fix、actor/recipients 留空。\n"
    "5. 每个输入事件 id 必须出现且只出现一次；不要改动 id。\n\n"
    "【人物名册（正名，括号内为常见别名）】\n"
)


def build():
    name2cid, cid2name = load_name_map()
    events = read_jsonl(WIDE / "events_wide_all.jsonl")
    units = {u["unit_id"]: u for u in read_jsonl(WIDE / "text_units_wide.jsonl")}
    v31 = {}
    if V31_JUDG.exists():
        v31 = {j["event_id"]: j for j in read_jsonl(V31_JUDG)}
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
            j = v31.get(e["event_id"])
            if j:
                rec = "、".join(j.get("recipients") or []) or "（无受话）"
                ext = "、".join(j.get("external") or [])
                label = f"{rec}" + (f"（名册外 {ext}）" if ext else "") \
                    + f" [v3.1 {j.get('verdict')}]"
            else:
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

    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    for old in list(BATCH_DIR.glob("prompt_*.txt")) + list(BATCH_DIR.glob("out_*.json")):
        old.unlink()
    roster = roster_lines(name2cid, cid2name)
    out_req = (
        "\n\n【输出要求】\n"
        "只输出一个 JSON 数组，不要 markdown 代码块，不要任何解释。每个输入事件一个元素：\n"
        '{"id":"ev-c01-0001","valid":"clear","actor":"賈母","actor_external":[],'
        '"recipients":["林黛玉"],"external":[],"verdict":"fix","note":"不超过30字"}\n'
        "valid 取值 clear/invalid/unclear；actor 用名册正名、「眾人」或原文称谓"
        "（名册外时同时写进 actor_external）；verdict 含义：keep=说话人与受话均无需修改"
        "（recipients 留空数组即可）；fix=说话人标错或受话需修正（给出正确 actor 与"
        "重判的 recipients/external）；事件不成立 valid=invalid、verdict=fix、"
        "actor/recipients 留空。note 用一句话给出主要证据。\n\n"
    )
    manifest = {"budget": BUDGET, "n_groups": len(payload_all),
                "n_events": len(events), "batches": []}
    for b, chunk in enumerate(batches, start=1):
        prompt = (
            PROMPT_HEAD + roster + out_req
            + "【句组】\n" + json.dumps(chunk, ensure_ascii=False, indent=0)
        )
        f = BATCH_DIR / f"prompt_{b}.txt"
        f.write_text(prompt, encoding="utf-8")
        manifest["batches"].append({
            "batch": b, "prompt": f.name, "out": f"out_{b}.json",
            "n_groups": len(chunk), "n_events": len(ev_ids[b - 1]),
            "prompt_chars": len(prompt), "event_ids": ev_ids[b - 1],
        })

    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"groups: {len(payload_all)}  events: {len(events)}  batches: {len(batches)}")
    print("prompt chars: total", sum(x["prompt_chars"] for x in manifest["batches"]),
          "max", max(x["prompt_chars"] for x in manifest["batches"]))
    print("events/batch: min", min(len(x) for x in ev_ids), "max", max(len(x) for x in ev_ids))
    print("dir:", BATCH_DIR)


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
    events = read_jsonl(WIDE / "events_wide_all.jsonl")
    order = [e["event_id"] for e in events]
    rule_by_id = {e["event_id"]: e for e in events}
    valid_ids = set(order)
    v31 = {}
    if V31_JUDG.exists():
        v31 = {j["event_id"]: j for j in read_jsonl(V31_JUDG)}
    name2cid, cid2name = load_name_map()

    outs = {}
    dup, bad_files, extra = [], [], []
    for f in sorted(BATCH_DIR.glob("out_*.json"), key=lambda p: int(p.stem.split("_")[-1])):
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
            # 回填：verdict=keep 且未给受话 → 用 v3.1 判定；再退到规则层
            recips = x.get("recipients") or []
            exts = x.get("external") or []
            if isinstance(recips, str):
                recips = [recips]
            if isinstance(exts, str):
                exts = [exts]
            note_txt = str(x.get("note") or "")
            if (valid != "invalid" and not recips and not exts
                    and "無受話" not in note_txt and "无受话" not in note_txt):
                j = v31.get(eid)
                if j:
                    recips = j.get("recipients") or []
                    exts = j.get("external") or []
                else:
                    r = rule_by_id[eid]
                    if r.get("recipient") and r.get("recipient") != GROUP_ID:
                        recips = [cid2name.get(r["recipient"], r["recipient"])]
            # 名册外施动者：把原文称谓并入 actor_external 数组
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
    with open(OUT, "w", encoding="utf-8") as fh:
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
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:3000])
    if missing:
        print("MISSING first 20:", missing[:20])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        build()
    elif cmd == "merge":
        merge()
    else:
        print("usage: 31_speaker_review.py [build|merge]")
