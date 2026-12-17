# -*- coding: utf-8 -*-
"""受话人 v3.1：全规则层事件的 pilot 式 LLM 读原文复核。

v3.0 的缺口（118 条人工复核结论）：
- 生产 LLM 只覆盖 needs_llm=True 的 2,714 条候选，needs_llm=False 的
  3,539 条规则事件没有读原文；该子集在人工复核中规则/生产 v3 精确率
  仅 61.5%，而试点 LLM 92.3%；
- 试点 LLM（按样本逐条读原句+上下文）在定向复核样本上精确率 86.4%，
  高于生产合并 v3 的 61.9%；
- group_pronoun / 非名册受话 / 多人受话在规则层与生产层口径不一致。

v3.1 做法：
- 对规则层全部 6,694 条事件按「句组」（unit_id + sentence_idx）聚合，
  保留 pilot 式字段：原句、上下文、事件类型、说话人、引语、规则判定；
- 同一句的多个事件共享原句/上下文，显著压缩 prompt（2.1M vs 5.9M 字符）；
- 逐事件输出 keep / fix / unclear，外加 external（名册外受话）；
- 统一口径写在 prompt 与 lib_recipient_llm.apply_judgments_v31 中：
  * group_pronoun：引语只含「你們」时，明确指一人→该人；明确对多人→眾人；
    不确定→unclear，不再默认眾人；
  * 非名册受话：写 external，落库为 recipient_kind="external" 且保留
    recipient_surface，不并入 none、不硬套眾人；
  * 多人受话：仅原文明确并列受话才输出多个 name；应用到事件层时按
    同一事件拆为多条有向二元边，保留 multi_recipient / co_recipients。

用法：
  python -X utf8 scripts/29_recipient_v31.py build
  # 子 LLM 读取 data/wide/annotation/recipient_v31_batches/prompt_N.txt
  # 并将纯 JSON 数组写回同目录 out_N.json
  python -X utf8 scripts/29_recipient_v31.py merge
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, read_jsonl, split_sentences  # noqa: E402
from lib_recipient_eval import ANN, WIDE, load_name_map, strip_quote  # noqa: E402

BATCH_DIR = ANN / "recipient_v31_batches"
MANIFEST = ANN / "recipient_v31_manifest.json"
OUT = ANN / "recipient_llm_v31.jsonl"
REPORT = RESULTS / "wide" / "annotation" / "recipient_v31_merge_report.json"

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
    "上下文与 1–N 条规则层事件（事件 id、类型、说话人/施动者、引语、规则判定）。"
    "任务：逐条读原文，判定每一条事件的「受话人」——对话是说话人这句话对谁说的；"
    "非对话是动作的直接对象。\n\n"
    "【判定规则】\n"
    "1. 对话受话人的证据优先级：(a) 引语前的叙述提示，如「X 向/對/告訴/問/請 Y 道」；"
    "(b) 引语开头的呼语，如「好姐姐，…」「寶玉，…」；(c) 引语中的第二人称（你/您）结合上下文；"
    "(d) 多轮对话的回合结构：回答通常对上一说话人说。\n"
    "2. 引语之后的叙述（说完后「請妙玉」「回賈母」「叫著鳳姐」）通常是后续动作，"
    "不能当作本句引语的受话人。\n"
    "3. 只在场景中出现、但没有任何参与证据（称名/第二人称/回合/介词）的人，不算受话人。"
    "证据不足时 verdict 写 \"unclear\"，不要猜。\n"
    "4. 群体受话：明确对多人（眾人/大家/丫頭們/婆子們/親友等，或多个在场者且无 singled-out 对象）"
    "统一写 recipients=[\"眾人\"]，不要展开为个人。\n"
    "   引语只含「你們/您們」时：若呼语或上下文明确只指在场一人 → 写该人；"
    "若明确对多人 → [\"眾人\"]；无法确定 → verdict \"unclear\"，不要默认「眾人」。\n"
    "5. 多受话：只有原文明确并列对多人说（如「對黛玉、寶琴道」「向襲人晴雯等道」）"
    "才可写多个名字；普通在场旁听者不是受话人；最多 3 人。\n"
    "6. 非对话事件：受话人/对象 = 动作的直接对象（宾语/处置对象/被动受事）。"
    "动作对象是施动者自己时写施动者本人。\n"
    "7. 非名册受话：若受话/对象明确是不在 80 人名册中的人物（如二仙、書啟相公、"
    "外面大夫、莊頭等），写进 \"external\" 数组（用原文称谓），不要硬套到「眾人」，"
    "也不要写进 recipients；若同时有名册内受话与名册外对象，分别填写。\n"
    "8. 每个输入事件 id 必须出现且只出现一次；不要改动 id。\n\n"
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
            label = (rec or "（未给出）") + f" [规则 {e['recipient_rule']}]"
            if e.get("needs_llm"):
                label += " [需复核]"
            items.append({
                "id": e["event_id"],
                "type": e["event_type"],
                "说话人/施动者": name_of(e["actor"], cid2name),
                "引语": strip_quote(e.get("quote_text", ""))[:110],
                "判定": label,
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
        '{"id":"ev-c01-0001","recipients":["賈母"],"external":[],"verdict":"fix","note":"不超过30字"}\n'
        "verdict 含义：keep=下方「判定」正确（若判定为“（未给出）”且你确认确无受话，也写 keep）；"
        "fix=应改为 recipients / external；unclear=无法判定。"
        "recipients 用名册正名或「眾人」；external 用原文非名册称谓。"
        "note 用一句话给出主要证据。\n\n"
    )
    manifest = {"budget": BUDGET, "n_groups": len(payload_all), "n_events": len(events), "batches": []}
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


def merge():
    events = read_jsonl(WIDE / "events_wide_all.jsonl")
    order = [e["event_id"] for e in events]
    valid_ids = set(order)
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
            recips = x.get("recipients") or []
            if isinstance(recips, str):
                recips = [recips]
            ext = x.get("external") or []
            if isinstance(ext, str):
                ext = [ext]
            outs[eid] = {
                "event_id": eid,
                "verdict": (x.get("verdict") or "").strip().lower(),
                "recipients": [str(r).strip() for r in recips if str(r).strip()],
                "external": [str(r).strip() for r in ext if str(r).strip()],
                "note": str(x.get("note") or "")[:160],
            }

    missing = [eid for eid in order if eid not in outs]
    with open(OUT, "w", encoding="utf-8") as fh:
        for eid in order:
            if eid in outs:
                fh.write(json.dumps(outs[eid], ensure_ascii=False) + "\n")
    verdicts = Counter(outs[eid]["verdict"] for eid in outs)
    ext_n = sum(1 for eid in outs if outs[eid]["external"])
    multi_n = sum(1 for eid in outs if len(outs[eid]["recipients"]) > 1)
    group_n = sum(1 for eid in outs if GROUP_NAME in outs[eid]["recipients"])
    empty_fix = sum(1 for eid in outs
                    if outs[eid]["verdict"] == "fix" and not outs[eid]["recipients"]
                    and not outs[eid]["external"])
    rep = {
        "n_rule_events": len(order),
        "n_judged": len(outs),
        "n_missing": len(missing),
        "missing_ids": missing[:50],
        "n_duplicates": len(dup),
        "n_extra": len(extra),
        "bad_files": bad_files,
        "verdict_counts": dict(verdicts),
        "has_external": ext_n,
        "multi_recipient_events": multi_n,
        "group_recipient_events": group_n,
        "fix_empty": empty_fix,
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
        print("usage: 29_recipient_v31.py [build|merge]")
