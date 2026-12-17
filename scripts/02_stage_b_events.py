# -*- coding: utf-8 -*-
"""阶段B：正文互动事件抽取、边聚合与机会量

规则口径（脚本先固定，见报告）：
- 对话事件：引号「」前 20 字内识别“人名+说话动词”，与同句其他人物（最多2名）连边；
  同句无第二人时，仅当段落恰有2名人物，才与该人物连边。
- 类型事件（衝突>贈予/傳話>幫助/合作）：先去引号内容，在叙述句内找类型动词，
  取动词两侧最近两名人物连边，方向可判定时记 actor/recipient，否则无向。
- 共现基线不进入事件流，由 E1 从 text_units 段落共现另建。

输出：data/events.jsonl, data/edges_narrative.csv, data/opportunity.csv,
      data/audit/event_sample_for_review.csv, data/audit/paragraph_miss_sample.csv,
      results/stage_b_summary.json
"""
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, AUDIT, RESULTS, RANDOM_SEED, load_characters, build_matcher, match_text,
    split_sentences, read_jsonl, write_jsonl, write_csv, write_json, log_experiment,
)

import re  # noqa: E402

QUOTE_RE = re.compile(r"「[^「」]*」|“[^“”]*”|『[^『』]*』")
SPEECH_RE = re.compile(
    r"(冷笑道|哭道|笑道|說道|問道|答道|回道|罵道|叫道|嚷道|歎道|嘆道|忙道|便道|因道|"
    r"又道|方道|點頭道|接著道|吩咐道|囑咐道|告訴道|稟道|嗔道|喝道|啐道|"
    r"道|說|問|答)[：:]?$"
)
CONFLICT_SPEECH = ("罵", "嗔", "喝", "啐", "冷笑")
MESSAGE_SPEECH = ("吩咐", "囑咐", "告訴", "稟", "回")
_ADVERB_CHARS = set("忙又便因也才方復笑冷哭一面接著點頭首")


def classify_speech_surface(surface):
    sfc = surface.rstrip("：:")
    if sfc.startswith(CONFLICT_SPEECH):
        return "衝突"
    if sfc.startswith(MESSAGE_SPEECH):
        return "贈予/傳話"
    return "對話"


def select_speaker(head_spans, head_end):
    """head_spans 为说话动词前的人物 span，head_end 为动词起点。
    1) 末位人名与动词间只隔≤2个副词且无标点 → 取末位；
    2) 否则取首位（汉语句主语常居首）。
    """
    if not head_spans:
        return None
    last = max(head_spans, key=lambda x: x[3])
    gap = head_end - last[3]
    if gap <= 2:
        return last
    return min(head_spans, key=lambda x: x[2])

TYPE_VERBS = {
    "衝突": ["大罵", "痛罵", "罵道", "罵了", "罵他", "罵人", "罵了一頓", "又罵", "便罵",
             "就罵", "還罵", "罵個不住", "罵不絕口", "數落", "搶白", "奚落",
             "拌嘴", "拌了口", "口角", "吵鬧", "吵嘴", "爭執", "打鬧", "廝打", "打架",
             "打了他", "打了", "打了一下", "打了一頓", "打起來", "挨打", "被打", "要打",
             "痛打", "狠打", "摔了", "摔碎", "摔玉", "摔在", "砸了", "砸碎", "啐了", "啐他",
             "攆出去", "攆了", "攆他", "攆走", "發怒", "動怒", "大怒", "怒道", "惱了",
             "惱怒", "著惱", "嗔怪", "嗔著", "尋死", "踢了", "踢他", "責打", "教訓",
             "嚷起來", "嚷著", "嚷了", "鬧起來", "鬧了", "冷笑", "埋怨", "噎住", "頂嘴"],
    "贈予/傳話": ["送了", "送與", "送給", "送來", "送去", "送到", "送他", "送些", "贈與",
                "贈了", "賞了", "賞與", "賞他", "賞賜", "賜了", "遞與", "遞給", "遞了",
                "捎了", "傳話", "帶話", "回話", "送信", "孝敬", "送東西", "送了禮",
                "交給", "交付", "打發", "差人", "派人"],
    "幫助/合作": ["幫著", "幫忙", "幫助", "幫襯", "幫他", "幫了", "替他", "替人", "代他",
                "代替", "代為", "照應", "照顧", "救他", "救了", "救出", "搭救", "解救",
                "勸他", "勸了", "勸著", "勸解", "解勸", "勸慰", "安慰", "苦勸", "扶持",
                "攙他", "攙著", "扶著", "請醫", "送藥", "料理", "周濟", "接濟", "護著", "疼他"],
}
TYPE_PRIORITY = ["衝突", "贈予/傳話", "幫助/合作"]


def mask_quotes(sentence, quotes):
    if not quotes:
        return sentence
    out = list(sentence)
    for s, e in quotes:
        for i in range(s, e):
            out[i] = "※"
    return "".join(out)


def pick_nearest(spans, pos, exclude=(), distinct=True):
    """取距 pos 最近的 span（可排除若干 cid）。"""
    best = None
    for sp in spans:
        cid, form, s, e = sp
        if cid in exclude:
            continue
        d = min(abs(s - pos), abs(e - pos))
        if best is None or d < best[0]:
            best = (d, sp)
    return best[1] if best else None


def main():
    chars = load_characters()
    matcher = build_matcher(chars)
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    units = read_jsonl(DATA / "text_units.jsonl")

    events = []
    per_chapter_seq = Counter()
    for u in units:
        ch = u["chapter"]
        para_spans, _ = match_text(u["text"], matcher, layer="narrative")
        para_cids = sorted({sp[0] for sp in para_spans})
        seen_in_unit = set()
        for si, sent in enumerate(split_sentences(u["text"]), start=1):
            spans, _ = match_text(sent, matcher, layer="narrative")
            if not spans:
                continue
            quotes = [(m.start(), m.end()) for m in QUOTE_RE.finditer(sent)]
            inside = lambda s, e: any(s < qe and e > qs for qs, qe in quotes)  # noqa: E731

            # ---- 对话事件（每个引号独立，窗口局部化） ----
            for qs, qe in quotes:
                win_start = max(0, qs - 25)
                seg = sent[win_start:qs]
                speech = None
                for m in SPEECH_RE.finditer(seg):
                    speech = m
                if not speech:
                    continue
                head_end = win_start + speech.start()
                head_spans = [sp for sp in spans
                              if sp[3] <= head_end and sp[2] >= win_start
                              and not inside(sp[2], sp[3])]
                if not head_spans:
                    head_spans = [sp for sp in spans
                                  if sp[3] <= qs and not inside(sp[2], sp[3])]
                spk = select_speaker(head_spans, head_end)
                if not spk:
                    continue
                speaker = spk[0]
                # “向/對/與/同+人名+說道”时，该人名是受话人，改取窗口首位人名
                last_span = max(head_spans, key=lambda x: x[3])
                if last_span[0] == speaker and last_span[2] > 0:
                    prev_ch = sent[last_span[2] - 1]
                    if prev_ch in ("向", "對", "與", "同", "和"):
                        earlier = [sp for sp in spans
                                   if sp[3] <= last_span[2] and sp[0] != last_span[0]
                                   and not inside(sp[2], sp[3])]
                        if not earlier:
                            continue  # 只出现受话人，说话人不可判，宁缺毋滥
                        speaker = max(earlier, key=lambda x: x[3])[0]
                # 受话人：引号外、非说话人，只在局部窗口（引号±60字）按距离取至多2名
                c_lo = (qs + qe) / 2
                lo, hi = max(0, qs - 60), min(len(sent), qe + 60)
                cands = [sp for sp in spans
                         if sp[0] != speaker and lo <= sp[2] <= hi
                         and not inside(sp[2], sp[3])]
                uniq = {}
                for sp in cands:
                    d = min(abs(sp[2] - c_lo), abs(sp[3] - c_lo))
                    if sp[0] not in uniq or d < uniq[sp[0]][0]:
                        uniq[sp[0]] = (d, sp)
                recips = [sp for _, sp in sorted(uniq.values(), key=lambda x: x[0])[:2]]
                if not recips and len(para_cids) == 2:
                    other = [c for c in para_cids if c != speaker]
                    if other:
                        recips = [(other[0], "", 0, 0)]
                for rc in recips:
                    recipient = rc[0]
                    if recipient == speaker:
                        continue
                    key = (u["unit_id"], qs, classify_speech_surface(speech.group(0)),
                           speaker, recipient)
                    if key in seen_in_unit:
                        continue
                    seen_in_unit.add(key)
                    per_chapter_seq[ch] += 1
                    events.append({
                        "event_id": f"ev-c{ch:02d}-{per_chapter_seq[ch]:04d}",
                        "chapter": ch,
                        "unit_id": u["unit_id"],
                        "sentence_idx": si,
                        "event_type": classify_speech_surface(speech.group(0)),
                        "subtype": speech.group(0).rstrip("：:"),
                        "actor": speaker,
                        "recipient": recipient,
                        "participants": [speaker, recipient],
                        "direction": "directed",
                        "evidence_text": sent[max(0, qs - 30):min(len(sent), qe + 30)][:160],
                        "extraction_rule": "quote_speaker_v2_local",
                        "review_status": "auto_pending",
                    })

            # ---- 类型事件（叙述句） ----
            if not quotes:
                masked = sent
            else:
                masked = mask_quotes(sent, quotes)
            nar_spans = [sp for sp in spans if not inside(sp[2], sp[3])]
            if len({sp[0] for sp in nar_spans}) < 2:
                continue
            chosen = None
            for cat in TYPE_PRIORITY:
                for verb in TYPE_VERBS[cat]:
                    i = masked.find(verb)
                    if i >= 0:
                        chosen = (cat, verb, i)
                        break
                if chosen:
                    break
            if not chosen:
                continue
            cat, verb, vpos = chosen
            # 若类型动词位于某引号的说话标签窗口内，该言语行为已按对话事件计入，跳过
            if any(qs - 25 <= vpos < qs for qs, qe in quotes):
                continue
            before = [sp for sp in nar_spans if sp[3] <= vpos]
            after = [sp for sp in nar_spans if sp[2] >= vpos + len(verb)]
            a = max(before, key=lambda x: x[3]) if before else None
            b = min(after, key=lambda x: x[2]) if after else None
            if a and b and a[0] == b[0]:
                b = None
            if not (a and b):
                # 单侧：取与动词最近的另一名不同人物
                anchor = a or b
                excl = {anchor[0]} if anchor else set()
                other = pick_nearest(nar_spans, vpos, exclude=excl)
                if not other:
                    continue
                if not a:
                    a = other
                elif not b:
                    b = other
            if a[0] == b[0]:
                continue
            actor, recipient = a[0], b[0]
            if actor == recipient:
                continue
            key = (u["unit_id"], si, cat, actor, recipient)
            if key in seen_in_unit:
                continue
            seen_in_unit.add(key)
            per_chapter_seq[ch] += 1
            events.append({
                "event_id": f"ev-c{ch:02d}-{per_chapter_seq[ch]:04d}",
                "chapter": ch,
                "unit_id": u["unit_id"],
                "sentence_idx": si,
                "event_type": cat,
                "subtype": verb,
                "actor": actor,
                "recipient": recipient,
                "participants": [actor, recipient],
                "direction": "directed" if (before and after) else "undirected",
                "evidence_text": sent[:160],
                "extraction_rule": "typed_verb_v1",
                "review_status": "auto_pending",
            })

    write_jsonl(DATA / "events.jsonl", events)

    # ---------------- 边聚合 ----------------
    edge_rows = []

    def aggregate(window_type, windows):
        for wid, chs in windows:
            agg_all = defaultdict(list)
            agg_typed = defaultdict(list)
            for ev in events:
                if ev["chapter"] not in chs:
                    continue
                a, b = sorted(ev["participants"])
                agg_all[(a, b)].append(ev["event_id"])
                agg_typed[(a, b, ev["event_type"])].append(ev["event_id"])
            for (a, b), ids in sorted(agg_all.items()):
                edge_rows.append({
                    "window_type": window_type, "window_id": str(wid),
                    "chapter_start": min(chs), "chapter_end": max(chs),
                    "layer": "narrative", "event_type": "ALL",
                    "source": a, "target": b, "weight": len(ids),
                    "event_ids": "|".join(ids),
                })
            for (a, b, et), ids in sorted(agg_typed.items()):
                edge_rows.append({
                    "window_type": window_type, "window_id": str(wid),
                    "chapter_start": min(chs), "chapter_end": max(chs),
                    "layer": "narrative", "event_type": et,
                    "source": a, "target": b, "weight": len(ids),
                    "event_ids": "|".join(ids),
                })

    chapters = list(range(1, 81))
    aggregate("chapter", [(c, [c]) for c in chapters])
    aggregate("window5", [(i, list(range(i, i + 5))) for i in range(1, 81, 5)])
    aggregate("window10", [(i, list(range(i, i + 10))) for i in range(1, 81, 10)])
    aggregate("book", [("book", chapters)])
    write_csv(DATA / "edges_narrative.csv", edge_rows,
              ["window_type", "window_id", "chapter_start", "chapter_end", "layer",
               "event_type", "source", "target", "weight", "event_ids"])

    # ---------------- 机会量 ----------------
    app_units = Counter()
    app_chaps = defaultdict(set)
    for u in units:
        for cid in u["mentions"]:
            app_units[cid] += 1
            app_chaps[cid].add(u["chapter"])
    comment_units = read_jsonl(DATA / "comment_units.jsonl")
    comments_by_chap = Counter(c["chapter"] for c in comment_units)
    c_mentions = Counter()
    for c in comment_units:
        for cid in c["mentions"]:
            c_mentions[cid] += 1
    opp_rows = []
    for ch in chars:
        cid = ch["cid"]
        chap_set = app_chaps.get(cid, set())
        opp_rows.append({
            "character_id": cid,
            "character": ch["name_trad"],
            "narrative_units": app_units.get(cid, 0),
            "narrative_chapters": len(chap_set),
            "comments_in_appeared_chapters": sum(comments_by_chap.get(c, 0) for c in chap_set),
            "comments_mentioning": c_mentions.get(cid, 0),
        })
    write_csv(DATA / "opportunity.csv", opp_rows, list(opp_rows[0].keys()))

    # ---------------- 核验抽样 ----------------
    rng = random.Random(RANDOM_SEED)
    by_type = defaultdict(list)
    for ev in events:
        by_type[ev["event_type"]].append(ev)
    quota = {"對話": 20, "衝突": 12, "幫助/合作": 10, "贈予/傳話": 8}
    sample = []
    for t, k in quota.items():
        pool = by_type.get(t, [])
        sample += rng.sample(pool, min(k, len(pool)))
    sample.sort(key=lambda x: x["event_id"])
    write_csv(AUDIT / "event_sample_for_review.csv", [{
        "event_id": e["event_id"], "chapter": e["chapter"], "unit_id": e["unit_id"],
        "event_type": e["event_type"], "subtype": e["subtype"],
        "actor": cid2name[e["actor"]], "recipient": cid2name[e["recipient"]],
        "evidence_text": e["evidence_text"], "verdict": "", "note": "",
    } for e in sample],
        ["event_id", "chapter", "unit_id", "event_type", "subtype", "actor",
         "recipient", "evidence_text", "verdict", "note"])

    # 漏检检查：抽段落，附上本段已抽事件数
    ev_by_unit = Counter(e["unit_id"] for e in events)
    cand_units = [u for u in units if len(u["mentions"]) >= 1]
    miss_sample = rng.sample(cand_units, 20)
    miss_sample.sort(key=lambda u: u["unit_id"])
    write_csv(AUDIT / "paragraph_miss_sample.csv", [{
        "unit_id": u["unit_id"], "chapter": u["chapter"],
        "n_mentions": len(u["mentions"]), "n_events": ev_by_unit.get(u["unit_id"], 0),
        "mentions": "|".join(cid2name[c] for c in u["mentions"]),
        "text": u["text"][:400], "missed_events_est": "", "note": "",
    } for u in miss_sample],
        ["unit_id", "chapter", "n_mentions", "n_events", "mentions", "text",
         "missed_events_est", "note"])

    summary = {
        "n_events": len(events),
        "by_type": dict(Counter(e["event_type"] for e in events)),
        "by_chapter": dict(Counter(e["chapter"] for e in events)),
        "n_units_with_events": len({e["unit_id"] for e in events}),
        "n_units_total": len(units),
        "top_pairs": [{"pair": p, "n": n} for p, n in
                      Counter(tuple(sorted(e["participants"])) for e in events).most_common(15)],
        "seed": RANDOM_SEED,
    }
    write_json(RESULTS / "stage_b_summary.json", summary)
    log_experiment("02_stage_b_events.py", "B",
                   {"seed": RANDOM_SEED, "quota": quota},
                   len(events), "阶段B：事件抽取与边聚合")
    print("事件总数:", len(events), summary["by_type"], "| 有事件段落:",
          summary["n_units_with_events"], "/", len(units))
    print("边表行数:", len(edge_rows))


if __name__ == "__main__":
    main()
