# -*- coding: utf-8 -*-
"""宽口径管线：80 人、场景超边（仍限前八十回）。

相对核心 30 人管线的新增：
1. 人物：30 核心 + 50 扩展（data/wide/characters_wide.csv）。
2. 二元事件：沿用 對話/衝突/贈予/幫助 四类动词锚点。曾试验追加
   責罰/婚配/死亡/疾病/出行/詩社/偷竊 等动词锚，人工核验精确率
   不足，故不进入二元层，改以场景超边承载这些行为语义。
3. 场景超边：同回连续 3 段滑窗，≥3 人且命中场景锚词，按类型优先级
   合并重叠窗口，输出高阶（hyperedge）事件层。
4. 双通道：脂批二部图与 Jaccard 投影同步扩到 80 人。

输出目录：data/wide/、results/wide/、data/wide/audit/
"""
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    PROJECT_ZW, PROJECT_ZIPI, DATA, RESULTS, RANDOM_SEED, chapter_to_int,
    load_characters, build_matcher, match_text, split_sentences,
    read_csv, read_jsonl, write_jsonl, write_csv, write_json, log_experiment,
)
from recipient_rules import (  # noqa: E402
    GROUP_ID, GROUP_NAME, GROUP_TERMS, decide_dialogue, decide_typed,
    detect_joint_people, find_group_terms, is_question, quote_inner,
)
from lib_recipient_llm import apply_judgments, apply_judgments_v31, apply_judgments_v32  # noqa: E402
from lib_recipient_eval import load_name_map  # noqa: E402

WIDE = DATA / "wide"
WRES = RESULTS / "wide"
WAUDIT = WIDE / "audit"
for p in (WIDE, WRES, WAUDIT):
    p.mkdir(parents=True, exist_ok=True)

CHAR_WIDE = WIDE / "characters_wide.csv"

QUOTE_RE = re.compile(r"「[^「」]*」|“[^“”]*”|『[^『』]*』")
SPEECH_RE = re.compile(
    r"(冷笑道|哭道|笑道|說道|問道|答道|回道|罵道|叫道|嚷道|歎道|嘆道|忙道|便道|因道|"
    r"又道|方道|點頭道|接著道|吩咐道|囑咐道|告訴道|稟道|嗔道|喝道|啐道|"
    r"道|說|問|答)[：:]?$"
)
CONFLICT_SPEECH = ("罵", "嗔", "喝", "啐", "冷笑")
MESSAGE_SPEECH = ("吩咐", "囑咐", "告訴", "稟", "回")


def classify_speech_surface(surface):
    sfc = surface.rstrip("：:")
    if sfc.startswith(CONFLICT_SPEECH):
        return "衝突"
    if sfc.startswith(MESSAGE_SPEECH):
        return "贈予/傳話"
    return "對話"


def select_speaker(head_spans, head_end):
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

SCENE_TYPES = [
    ("死亡/喪葬", ["出殯", "送殯", "弔喪", "祭奠", "停靈", "靈柩", "下葬", "入殮", "棺材",
                  "哭靈", "墳前"]),
    ("婚配/提親", ["提親", "說親", "定親", "許配", "成親", "娶親", "嫁人", "出嫁", "過門",
                  "圓房", "議親", "下聘", "迎娶"]),
    ("省親/典禮", ["省親", "進宮", "謝恩", "朝賀", "祭祀", "祭祖", "典禮", "領宴", "接駕"]),
    ("詩社/創作", ["詩社", "聯句", "做詩", "作詩", "題詩", "評詩", "起社", "填詞", "詠詩",
                  "賦詩", "和詩", "聯詩", "海棠社", "桃花社"]),
    ("宴飲/聚會", ["擺酒", "酒席", "席上", "吃酒", "喝酒", "看戲", "聽戲", "唱戲", "演戲",
                  "生日", "壽辰", "壽宴", "賞花", "賞月", "賞雪", "餞行", "接風", "洗塵",
                  "團圓", "聚會", "元宵", "中秋", "除夕", "年酒"]),
    ("責罰/管束", ["責罰", "責罵", "責打", "教訓", "管教", "管束", "攆出去", "攆了", "罰跪",
                  "打板子", "查問", "審問", "拷問", "盤問", "問罪", "發落", "處置", "革職",
                  "圈禁", "禁足", "搜查", "抄檢", "板子"]),
    ("疾病/醫治", ["診脈", "看脈", "開方", "服藥", "醫治", "治病", "請醫", "用藥", "診治",
                  "病重", "病倒", "調養", "藥方", "煎藥"]),
    ("出行/離別", ["送行", "餞行", "辭別", "遠行", "上任", "回籍", "進京", "出外", "告別",
                  "拜別", "啟程"]),
    ("偷竊/欺騙", ["偷竊", "偷了", "偷去", "偷東西", "竊取", "騙", "賭錢", "作弊", "弄權",
                  "受賄", "貪污"]),
]


def mask_quotes(sentence, quotes):
    if not quotes:
        return sentence
    out = list(sentence)
    for s, e in quotes:
        for i in range(s, e):
            out[i] = "※"
    return "".join(out)


def pick_nearest(spans, pos, exclude=()):
    best = None
    for sp in spans:
        cid, form, s, e = sp
        if cid in exclude:
            continue
        d = min(abs(s - pos), abs(e - pos))
        if best is None or d < best[0]:
            best = (d, sp)
    return best[1] if best else None


def extract_events(units, matcher):
    """事件抽取 v3：受话人按 v3 判定链，群体/自身事件单独存放。"""
    events_all = []
    per_chapter_seq = Counter()

    for u in units:
        ch = u["chapter"]
        unit_text = u["text"]
        para_spans, _ = match_text(unit_text, matcher, layer="narrative")
        para_cids = sorted({sp[0] for sp in para_spans})
        seen_in_unit = set()
        turns = []
        unattributed_quote_ends = []
        cursor = 0

        def add_event(si, etype, subtype, actor, recipient, kind, rule, conf,
                      needs, candidates, co_actors, quote_text, qs, sent_start,
                      direction, evidence, exclude):
            if not actor:
                return
            if not recipient and kind != "none":
                return
            key = (u["unit_id"], si, etype, actor, recipient, qs, subtype)
            if key in seen_in_unit:
                return
            seen_in_unit.add(key)
            per_chapter_seq[ch] += 1
            participants = [actor, recipient] if recipient else [actor]
            events_all.append({
                "event_id": f"ev-c{ch:02d}-{per_chapter_seq[ch]:04d}",
                "chapter": ch,
                "unit_id": u["unit_id"],
                "sentence_idx": si,
                "event_type": etype,
                "subtype": subtype,
                "actor": actor,
                "recipient": recipient,
                "recipient_kind": kind,
                "recipient_rule": rule,
                "recipient_confidence": conf,
                "needs_llm": bool(needs),
                "recipient_candidates": list(dict.fromkeys(candidates))[:8],
                "hearer": recipient if kind == "hearer" else "",
                "target": recipient if kind in ("target", "group") else "",
                "co_actors": list(dict.fromkeys(co_actors)),
                "participants": participants,
                "direction": direction,
                "order": 1 if etype == "對話" else 2,
                "quote_text": quote_text,
                "quote_start": qs,
                "sent_start": sent_start,
                "evidence_text": evidence[:160],
                "extraction_rule": "quote_recipient_v3" if quote_text else "typed_recipient_v3",
                "exclude_from_edges": bool(exclude),
                "review_status": "auto_pending",
            })

        for si, sent in enumerate(split_sentences(unit_text), start=1):
            sent_start = unit_text.find(sent, cursor)
            if sent_start < 0:
                sent_start = cursor
            cursor = sent_start + len(sent)
            spans, _ = match_text(sent, matcher, layer="narrative")
            quotes = [(m.start(), m.end()) for m in QUOTE_RE.finditer(sent)]
            inside = lambda s, e: any(s < qe_ and e > qs_ for qs_, qe_ in quotes)  # noqa: E731

            # ---------------- 对话事件 ----------------
            for qs, qe in quotes:
                win_start = max(0, qs - 30)
                seg = sent[win_start:qs]
                speech = None
                for m in SPEECH_RE.finditer(seg):
                    speech = m
                speaker = None
                joint_actors = []
                if speech:
                    head_end = win_start + speech.start()
                    head_spans = [sp for sp in spans
                                  if sp[3] <= head_end and sp[2] >= win_start
                                  and not inside(sp[2], sp[3])]
                    if not head_spans:
                        head_spans = [sp for sp in spans
                                      if sp[3] <= qs and not inside(sp[2], sp[3])]
                    spk = select_speaker(head_spans, head_end)
                    if spk:
                        speaker = spk[0]
                        pre = seg[:speech.end()]
                        # 「X 和/與/對/向 Y 說」「X 叫過 Y 來罵」：主语是 X
                        agent = re.search(
                            r"(和|與|与|同|對|对|向)([^，。！？]{0,4})$", pre)
                        summon = re.search(
                            r"(叫|喚|唤|拉)(過|过)?[^，。！？]{0,6}(來|来)$", pre)
                        if agent or summon:
                            cut = win_start + (agent or summon).start()
                            earlier2 = [sp for sp in spans
                                        if sp[3] <= cut and not inside(sp[2], sp[3])]
                            if earlier2:
                                speaker = max(earlier2, key=lambda x: x[3])[0]
                        else:
                            # 「…房內的丫頭來說」：泛称主语，无法落实到具体人物
                            tail = pre[-7:]
                            if (re.search(r"(丫頭|丫鬟|婆子|媳婦|小廝|下人|侍兒|侍儿|媳婦子)[們们]?$", tail)
                                    and head_end - max(sp[3] for sp in head_spans) > 2):
                                speaker = None
                        # 并列主语：A 與/和 B（二人/都/也）笑道
                        jp = detect_joint_people(sent, head_end, spans, quotes)
                        if jp:
                            speaker, joint_actors, _ = jp
                        elif speaker:
                            last_span = max(head_spans, key=lambda x: x[3])
                            if last_span[0] == speaker and last_span[2] > 0:
                                prev_ch = sent[last_span[2] - 1]
                                if prev_ch in ("向", "對", "与", "與", "同", "和"):
                                    earlier = [sp for sp in spans
                                               if sp[3] <= last_span[2]
                                               and sp[0] != last_span[0]
                                               and not inside(sp[2], sp[3])]
                                    if not earlier:
                                        speaker = None
                                    else:
                                        speaker = max(earlier, key=lambda x: x[3])[0]
                # 群体说话人（「眾人笑道」）：只记回合，不产生个体事件
                group_speaker = False
                if not speaker:
                    gseg = sent[max(0, qs - 20):qs]
                    ghits = find_group_terms(gseg)
                    if ghits and SPEECH_RE.search(gseg):
                        speaker = GROUP_ID
                        group_speaker = True
                if not speaker:
                    unattributed_quote_ends.append(sent_start + qe)
                    continue

                speech_surface = speech.group(0) if speech else "道"
                etype = classify_speech_surface(speech_surface)
                subtype = speech_surface.rstrip("：:")
                inner, _ = quote_inner(sent, qs, qe)

                if group_speaker:
                    dec = decide_dialogue(sent, qs, qe, spans, speaker, para_cids,
                                          turns, unit_text, sent_start, si,
                                          tuple(unattributed_quote_ends),
                                          tuple(quotes))
                    rec = dec["recipients"][0] if dec["recipients"] else ""
                    turns.append({
                        "speaker": GROUP_ID,
                        "recipient": rec,
                        "quote_end": sent_start + qe,
                        "sentence_idx": si,
                        "question": is_question(inner),
                        "quote": sent[qs:qe][:80],
                    })
                    continue

                dec = decide_dialogue(sent, qs, qe, spans, speaker, para_cids,
                                      turns, unit_text, sent_start, si,
                                      tuple(unattributed_quote_ends),
                                      tuple(quotes))
                recipients = []
                for r in dec["recipients"]:
                    if r and r != speaker and r not in recipients:
                        recipients.append(r)
                evidence = sent[max(0, qs - 30):min(len(sent), qe + 30)]
                if not recipients:
                    # 规则无证据/歧义：保留待判定事件，交 LLM 终审
                    add_event(si, etype, subtype, speaker, "", "none",
                              dec["rule"], "low", True, dec["candidates"],
                              joint_actors, sent[qs:qe], qs, sent_start,
                              "directed", evidence, True)
                for recipient in recipients:
                    add_event(si, etype, subtype, speaker, recipient,
                              dec["kind"], dec["rule"], dec["confidence"],
                              dec["needs_llm"], dec["candidates"], joint_actors,
                              sent[qs:qe], qs, sent_start, "directed", evidence,
                              recipient == GROUP_ID or dec["kind"] in ("group", "self"))
                turns.append({
                    "speaker": speaker,
                    "recipient": recipients[0] if recipients else "",
                    "quote_end": sent_start + qe,
                    "sentence_idx": si,
                    "question": is_question(inner),
                    "quote": sent[qs:qe][:80],
                })

            # ---------------- 类型事件（叙述句） ----------------
            if not spans:
                continue
            masked = sent if not quotes else mask_quotes(sent, quotes)
            nar_spans = [sp for sp in spans if not inside(sp[2], sp[3])]
            if len({sp[0] for sp in nar_spans}) < 2:
                continue
            chosen = None
            for cat in TYPE_PRIORITY:
                for verb in TYPE_VERBS[cat]:
                    occ = None
                    for m in re.finditer(re.escape(verb), masked):
                        pos = m.start()
                        after = [sp for sp in nar_spans
                                 if sp[2] >= pos + len(verb)
                                 and sp[2] - (pos + len(verb)) <= 10]
                        before = [sp for sp in nar_spans if sp[3] <= pos]
                        score = (2 if after else 0) + (1 if before else 0)
                        if occ is None or score > occ[0]:
                            occ = (score, pos)
                        if score == 3:
                            break
                    if occ is not None:
                        chosen = (cat, verb, occ[1])
                        break
                if chosen:
                    break
            if not chosen:
                continue
            cat, verb, vpos = chosen
            if any(qs - 25 <= vpos < qs for qs, qe in quotes):
                continue
            dec = decide_typed(sent, verb, vpos, spans, None, para_cids, quotes,
                               unit_text, sent_start, para_spans)
            actor = dec["actor"]
            if not actor or actor == GROUP_ID:
                continue
            recipients = [r for r in dec["recipients"] if r and r != actor]
            evidence = sent[:160]
            if not recipients and dec["kind"] != "self":
                # 动作对象缺失或歧义：保留待判定事件，交 LLM 终审
                add_event(si, cat, verb, actor, "", "none", dec["rule"],
                          "low", True, dec["candidates"], dec["co_actors"],
                          "", -1, sent_start, "undirected", evidence, True)
                continue
            if dec["kind"] == "self" and not recipients:
                add_event(si, cat, verb, actor, actor, "self", dec["rule"],
                          dec["confidence"], dec["needs_llm"], dec["candidates"],
                          dec["co_actors"], "", -1, sent_start,
                          "undirected", evidence, True)
                continue
            for recipient in recipients:
                add_event(si, cat, verb, actor, recipient, dec["kind"], dec["rule"],
                          dec["confidence"], dec["needs_llm"], dec["candidates"],
                          dec["co_actors"], "", -1, sent_start,
                          "directed", evidence,
                          recipient == GROUP_ID or dec["kind"] == "group")

    return events_all


def extract_scenes(units, matcher):
    """场景超边：局部锚窗种子 + 同类型合并。

    改进要点（相对 3 段滑窗并集）：
    1. 只在叙述层找锚词（引号内台词先屏蔽），避免把「商议生日/提及吃酒」
       当成正在发生的场景。
    2. 以锚词为中心取 ±80 字局部窗口，窗口内 >=3 人才成种子；参与者只取
       窗口内实际被叙述的人物，不再把整段提及者全部卷入。
    3. 同类型、段落相邻（<=1）且共享 >=2 人的种子合并；场景规模与类型
       都来自叙述证据。
    """
    by_chapter = defaultdict(list)
    for u in units:
        by_chapter[u["chapter"]].append(u)
    scenes = []
    for ch, paras in sorted(by_chapter.items()):
        paras = sorted(paras, key=lambda x: x["para_index"])
        seeds = []
        for i, u in enumerate(paras):
            nar = QUOTE_RE.sub(lambda m: "※" * len(m.group(0)), u["text"])
            seen_anchor = set()
            for stype, anchors in SCENE_TYPES:
                for anchor in anchors:
                    for m in re.finditer(re.escape(anchor), nar):
                        pos = m.start()
                        key = (stype, anchor, pos // 40)
                        if key in seen_anchor:
                            continue
                        seen_anchor.add(key)
                        lo = max(0, pos - 80)
                        hi = min(len(nar), pos + len(anchor) + 80)
                        win = nar[lo:hi]
                        _, agg = match_text(win, matcher, layer="narrative")
                        if len(agg) < 3:
                            continue
                        seeds.append({
                            "para_idx": i,
                            "pos": pos,
                            "start_para": u["para_index"],
                            "end_para": u["para_index"],
                            "start_unit": u["unit_id"],
                            "end_unit": u["unit_id"],
                            "primary": stype,
                            "types": {stype},
                            "anchors": {anchor},
                            "cids": set(agg),
                            "text": u["text"][max(0, pos - 60):pos + len(anchor) + 80],
                        })
                        break  # 同一段同一锚词只取首见
        # 合并：同类型、段落相邻（<=1）且共享>=2人；同段锚位相近也合并
        merged = []
        for seed in seeds:
            target = None
            for m in merged:
                if m["primary"] != seed["primary"]:
                    continue
                gap = seed["para_idx"] - m["end_para_idx"]
                if gap < 0 or gap > 1:
                    continue
                shared = len(m["cids"] & seed["cids"])
                if shared >= 2:
                    target = m
                    break
            if target:
                target["end_para_idx"] = max(target["end_para_idx"], seed["para_idx"])
                target["end_para"] = max(target["end_para"], seed["end_para"])
                target["end_unit"] = seed["end_unit"]
                target["cids"] |= seed["cids"]
                target["types"] |= seed["types"]
                target["anchors"] |= seed["anchors"]
            else:
                seed = dict(seed)
                seed["end_para_idx"] = seed["para_idx"]
                merged.append(seed)
        # 同一段内可能留下多个不共享>=2人的种子；保留，作为同章不同场景
        for k, sc in enumerate(merged, start=1):
            scenes.append({
                "scene_id": f"sc-c{ch:02d}-{k:03d}",
                "chapter": ch,
                "start_unit": sc["start_unit"],
                "end_unit": sc["end_unit"],
                "start_para": sc["start_para"],
                "end_para": sc["end_para"],
                "scene_type": sc["primary"],
                "types_all": sorted(sc["types"]),
                "anchors": sorted(sc["anchors"]),
                "participants": sorted(sc["cids"]),
                "n_participants": len(sc["cids"]),
                "evidence_text": sc["text"][:160],
                "extraction_rule": "scene_anchor_window_v3",
                "order": 2,
                "review_status": "auto_pending",
            })
    return scenes


def main():
    chars = load_characters(CHAR_WIDE)
    matcher = build_matcher(chars)
    cids = [c["cid"] for c in chars]
    cid2name = {c["cid"]: c["name_trad"] for c in chars}
    core_ids = {c["cid"] for c in load_characters()}
    index = {cid: i for i, cid in enumerate(cids)}

    # ---------------- 正文单位 ----------------
    zw = read_jsonl(PROJECT_ZW)
    units, chapter_units = [], defaultdict(list)
    for ch_row in zw:
        ch = int(ch_row["chapter"])
        for pi, para in enumerate(ch_row["paragraphs"], start=1):
            uid = f"ch{ch:02d}-p{pi:03d}"
            spans, agg = match_text(para, matcher, layer="narrative")
            unit = {
                "unit_id": uid,
                "chapter": ch,
                "para_index": pi,
                "n_chars": len(para),
                "text": para,
                "mentions": sorted(agg),
                "mention_detail": {cid: {"count": a["count"], "forms": a["forms"]}
                                   for cid, a in agg.items()},
            }
            units.append(unit)
            chapter_units[ch].append(unit)
    write_jsonl(WIDE / "text_units_wide.jsonl", units)

    # ---------------- 脂批单位 ----------------
    zhipi = read_jsonl(PROJECT_ZIPI)
    zhipi = [z for z in zhipi if "校记" not in z["version"]]
    comment_units, incidence = [], []
    anchor_located = 0
    for z in zhipi:
        ch = chapter_to_int(z["chapter"])
        _, agg = match_text(z["comment"], matcher, layer="comment")
        anchor = (z.get("anchor_text") or "").strip()
        anchor_uid = ""
        if anchor:
            for L in (15, 10, 8, 6):
                probe = anchor[:L]
                if len(probe) < 4:
                    continue
                hit = next((u["unit_id"] for u in chapter_units.get(ch, [])
                            if probe in u["text"]), None)
                if hit:
                    anchor_uid = hit
                    break
        if anchor_uid:
            anchor_located += 1
        comment_units.append({
            "comment_id": z["id"],
            "chapter": ch,
            "chapter_raw": z["chapter"],
            "version": z["version"],
            "position": z["position"],
            "anchor_text": anchor,
            "anchor_unit_id": anchor_uid,
            "comment": z["comment"],
            "comment_len": len(z["comment"]),
            "mentions": sorted(agg),
            "mention_detail": {cid: {"count": a["count"], "forms": a["forms"]}
                               for cid, a in agg.items()},
        })
        for cid, a in agg.items():
            incidence.append({
                "comment_id": z["id"],
                "character_id": cid,
                "character": cid2name[cid],
                "chapter": ch,
                "surface_forms": "|".join(sorted(a["forms"])),
                "mention_count": a["count"],
                "confirm": "auto_pending",
            })
    write_jsonl(WIDE / "comment_units_wide.jsonl", comment_units)
    write_csv(WIDE / "comment_incidence_wide.csv", incidence,
              ["comment_id", "character_id", "character", "chapter",
               "surface_forms", "mention_count", "confirm"])

    # ---------------- 事件与场景 ----------------
    events_raw = extract_events(units, matcher)
    # LLM 复核层（可选，按优先级）：
    #   v3.2：说话人/事件成立性全量复核（speaker_v32.jsonl，含受话重判，替代 v3.1）
    #   v3.1：全规则层 LLM 读原文（recipient_llm_v31.jsonl，6,694 条全覆盖）
    #   v3.0：仅 needs_llm 残差候选（recipient_llm_prod.jsonl，2,714 条，已冻结）
    # 文件都不存在时整条管线仍按纯规则运行（v2/v3 规则层可复现）。
    llm_stats = None
    v32_path = WIDE / "annotation" / "speaker_v32.jsonl"
    v31_path = WIDE / "annotation" / "recipient_llm_v31.jsonl"
    llm_judg_path = WIDE / "annotation" / "recipient_llm_prod.jsonl"
    name2cid, _ = load_name_map()
    if v32_path.exists():
        judgments = read_jsonl(v32_path)
        events_all, llm_stats, dropped = apply_judgments_v32(events_raw, judgments, name2cid)
        llm_stats["layer"] = "v3.2_speaker_llm"
        write_jsonl(WIDE / "events_dropped_v32.jsonl", dropped)
    elif v31_path.exists():
        judgments = read_jsonl(v31_path)
        events_all, llm_stats = apply_judgments_v31(events_raw, judgments, name2cid)
        llm_stats["layer"] = "v3.1_full_llm"
    elif llm_judg_path.exists():
        judgments = read_jsonl(llm_judg_path)
        events_all, llm_stats = apply_judgments(events_raw, judgments, name2cid)
        llm_stats["layer"] = "v3.0_prod_residual"
    else:
        events_all = events_raw
    # 下游兼容：person 文件只放可进二元图（hearer/target）的事件；
    # 群体、自指、待判定（none）事件分别存放。
    events = [e for e in events_all
              if e["recipient"] and e["recipient"] != GROUP_ID
              and e["recipient_kind"] in ("hearer", "target")
              and not e["exclude_from_edges"]]
    events_group = [e for e in events_all
                    if e["recipient_kind"] in ("group", "group_actor")]
    events_self = [e for e in events_all if e["recipient_kind"] == "self"]
    events_none = [e for e in events_all if e["recipient_kind"] == "none"]
    events_external = [e for e in events_all
                       if e["recipient_kind"] in ("external", "external_actor")]
    scenes = extract_scenes(units, matcher)
    write_jsonl(WIDE / "events_wide.jsonl", events)
    write_jsonl(WIDE / "events_wide_all.jsonl", events_raw)
    write_jsonl(WIDE / "events_wide_final.jsonl", events_all)
    write_jsonl(WIDE / "events_group_wide.jsonl", events_group)
    write_jsonl(WIDE / "events_self_wide.jsonl", events_self)
    write_jsonl(WIDE / "events_unresolved_wide.jsonl", events_none)
    write_jsonl(WIDE / "events_external_wide.jsonl", events_external)
    write_jsonl(WIDE / "scenes_wide.jsonl", scenes)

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
    write_csv(WIDE / "edges_narrative_wide.csv", edge_rows,
              ["window_type", "window_id", "chapter_start", "chapter_end", "layer",
               "event_type", "source", "target", "weight", "event_ids"])

    # ---------------- 机会量 ----------------
    app_units = Counter()
    app_chaps = defaultdict(set)
    for u in units:
        for cid in u["mentions"]:
            app_units[cid] += 1
            app_chaps[cid].add(u["chapter"])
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
    write_csv(WIDE / "opportunity_wide.csv", opp_rows, list(opp_rows[0].keys()))

    # ---------------- 双通道投影 ----------------
    n = len(cids)
    A = np.zeros((n, len(comment_units)), dtype=np.int8)
    cidx = {c["comment_id"]: j for j, c in enumerate(comment_units)}
    for r in incidence:
        A[index[r["character_id"]], cidx[r["comment_id"]]] = 1
    direct = A.astype(np.int64) @ A.T.astype(np.int64)
    deg = A.sum(axis=1).astype(np.int64)
    jacc = np.zeros((n, n))
    cosine = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            union = deg[i] + deg[j] - direct[i, j]
            jacc[i, j] = direct[i, j] / union if union > 0 else 0.0
            if deg[i] > 0 and deg[j] > 0:
                cosine[i, j] = direct[i, j] / np.sqrt(float(deg[i]) * float(deg[j]))

    def save_matrix(mat, path, float_fmt=False):
        rows = []
        for i in range(n):
            for j in range(i + 1, n):
                if mat[i, j] > 0:
                    rows.append({"source": cids[i], "target": cids[j],
                                 "weight": float(mat[i, j]) if float_fmt else int(mat[i, j])})
        write_csv(path, rows, ["source", "target", "weight"])
        return len(rows)

    n_direct = save_matrix(direct, WIDE / "proj_direct_wide.csv")
    n_jacc = save_matrix(jacc, WIDE / "proj_jaccard_wide.csv", True)
    n_cos = save_matrix(cosine, WIDE / "proj_cosine_wide.csv", True)

    # ---------------- 人物汇总 ----------------
    import networkx as nx
    ev_book = defaultdict(int)
    for r in edge_rows:
        if r["window_type"] == "book" and r["event_type"] == "ALL":
            i, j = index[r["source"]], index[r["target"]]
            ev_book[(min(i, j), max(i, j))] = int(r["weight"])
    G_ev = nx.Graph()
    G_ev.add_nodes_from(cids)
    for (i, j), w in ev_book.items():
        G_ev.add_edge(cids[i], cids[j], weight=w)

    # 加权介数：距离=1/w
    for u, v, d in G_ev.edges(data=True):
        d["dist"] = 1.0 / d["weight"] if d["weight"] > 0 else 1e9
    btw = nx.betweenness_centrality(G_ev, weight="dist", normalized=True)

    ev_count = Counter()
    for e in events:
        ev_count[e["actor"]] += 1
        if e["recipient"] != e["actor"]:
            ev_count[e["recipient"]] += 1
    scene_count = Counter()
    for sc in scenes:
        for cid in sc["participants"]:
            scene_count[cid] += 1

    comments_mentioning = Counter()
    mention_total = Counter()
    for r in incidence:
        comments_mentioning[r["character_id"]] += 1
        mention_total[r["character_id"]] += int(r["mention_count"])

    opp = {r["character_id"]: r for r in read_csv(WIDE / "opportunity_wide.csv")}
    rows = []
    for cid in cids:
        i = index[cid]
        wdeg = sum(d["weight"] for _, _, d in G_ev.edges(cid, data=True))
        rows.append({
            "character_id": cid,
            "character": cid2name[cid],
            "tier": "core" if cid in core_ids else "extended",
            "narrative_events": ev_count.get(cid, 0),
            "scene_events": scene_count.get(cid, 0),
            "event_wdegree": int(wdeg),
            "event_degree": int(G_ev.degree(cid)),
            "event_betweenness": round(btw.get(cid, 0.0), 6),
            "comment_units": comments_mentioning.get(cid, 0),
            "comment_mentions_total": mention_total.get(cid, 0),
            "proj_direct_wdegree": int(direct[i].sum()),
            "proj_jaccard_wdegree": round(float(jacc[i].sum()), 6),
            "proj_cosine_wdegree": round(float(cosine[i].sum()), 6),
            "narrative_units_appeared": int(opp[cid]["narrative_units"]),
            "narrative_chapters_appeared": int(opp[cid]["narrative_chapters"]),
            "comments_in_appeared_chapters": int(opp[cid]["comments_in_appeared_chapters"]),
        })
    write_csv(WRES / "character_summary_wide.csv", rows, list(rows[0].keys()))

    # ---------------- 核验抽样 ----------------
    rng = random.Random(RANDOM_SEED)
    by_type = defaultdict(list)
    for ev in events:
        by_type[ev["event_type"]].append(ev)
    quota = {"對話": 20, "衝突": 10, "幫助/合作": 8, "贈予/傳話": 8}
    sample = []
    for t, k in quota.items():
        pool = by_type.get(t, [])
        sample += rng.sample(pool, min(k, len(pool)))
    sample.sort(key=lambda x: x["event_id"])
    event_audit_path = WAUDIT / "event_sample_wide.csv"
    if event_audit_path.exists():
        print("keep frozen audit sample:", event_audit_path.name)
    else:
        write_csv(event_audit_path, [{
            "event_id": e["event_id"], "chapter": e["chapter"], "unit_id": e["unit_id"],
            "event_type": e["event_type"], "subtype": e["subtype"],
            "actor": cid2name[e["actor"]], "recipient": cid2name[e["recipient"]],
            "evidence_text": e["evidence_text"], "verdict": "", "note": "",
        } for e in sample],
            ["event_id", "chapter", "unit_id", "event_type", "subtype", "actor",
             "recipient", "evidence_text", "verdict", "note"])

    scene_sample = rng.sample(scenes, min(24, len(scenes)))
    scene_sample.sort(key=lambda x: x["scene_id"])
    scene_audit_path = WAUDIT / "scene_sample_wide.csv"
    if scene_audit_path.exists():
        print("keep frozen audit sample:", scene_audit_path.name)
    else:
        write_csv(scene_audit_path, [{
            "scene_id": s["scene_id"], "chapter": s["chapter"],
            "range": f"{s['start_unit']}..{s['end_unit']}",
            "scene_type": s["scene_type"], "types_all": "|".join(s["types_all"]),
            "anchors": "|".join(s["anchors"]), "n": s["n_participants"],
            "participants": "|".join(cid2name[c] for c in s["participants"]),
            "evidence_text": s["evidence_text"], "verdict": "", "note": "",
        } for s in scene_sample],
            ["scene_id", "chapter", "range", "scene_type", "types_all", "anchors",
             "n", "participants", "evidence_text", "verdict", "note"])

    # 新人物表层抽样：每个扩展人物最多 2 条上下文
    ext_ids = {c["cid"] for c in chars} - core_ids
    alias_rows = []
    for cid in sorted(ext_ids):
        picked = 0
        for u in units:
            detail = u["mention_detail"].get(cid)
            if not detail or picked >= 2:
                continue
            form = max(detail["forms"], key=detail["forms"].get)
            i = u["text"].find(form)
            alias_rows.append({
                "character_id": cid, "character": cid2name[cid],
                "chapter": u["chapter"], "surface": form,
                "context": u["text"][max(0, i - 18):i + len(form) + 18],
                "verdict": "", "note": "",
            })
            picked += 1
    alias_audit_path = WAUDIT / "alias_sample_wide.csv"
    if alias_audit_path.exists():
        print("keep frozen audit sample:", alias_audit_path.name)
    else:
        write_csv(alias_audit_path, alias_rows,
                  ["character_id", "character", "chapter", "surface", "context",
                   "verdict", "note"])

    # ---------------- 摘要 ----------------
    by_type_counts = dict(Counter(e["event_type"] for e in events))
    scene_type_counts = dict(Counter(s["scene_type"] for s in scenes))
    summary = {
        "n_characters": len(chars),
        "n_core": 30,
        "n_extended": len(chars) - 30,
        "n_text_units": len(units),
        "n_comment_units": len(comment_units),
        "n_incidence_edges": len(incidence),
        "n_anchor_located": anchor_located,
        "n_events": len(events),
        "n_events_all": len(events_all),
        "n_events_group": len(events_group),
        "n_events_self": len(events_self),
        "n_events_unresolved": len(events_none),
        "n_events_external": len(events_external),
        "n_events_needs_llm": sum(1 for e in events_all if e["needs_llm"]),
        "n_events_needs_llm_raw": sum(1 for e in events_raw if e["needs_llm"]),
        "llm_stats": llm_stats,
        "recipient_rules": dict(Counter(e["recipient_rule"] for e in events_all)
                                .most_common()),
        "recipient_confidence": dict(Counter(e["recipient_confidence"] for e in events_all)),
        "events_by_type": by_type_counts,
        "n_units_with_events": len({e["unit_id"] for e in events}),
        "n_scenes": len(scenes),
        "scenes_by_type": scene_type_counts,
        "n_scene_participations": sum(s["n_participants"] for s in scenes),
        "scene_size_mean": round(float(np.mean([s["n_participants"] for s in scenes])), 3)
        if scenes else None,
        "scene_size_max": max((s["n_participants"] for s in scenes), default=0),
        "narrative_edges_book": G_ev.number_of_edges(),
        "proj_edges": {"direct": n_direct, "jaccard": n_jacc, "cosine": n_cos},
        "isolates_narrative": [cid2name[c] for c in cids if G_ev.degree(c) == 0],
        "isolates_comment": [cid2name[c] for c in cids if direct[index[c]].sum() == 0],
        "top_pairs": [{"pair": p, "n": n} for p, n in
                      Counter(tuple(sorted(e["participants"])) for e in events).most_common(20)],
        "seed": RANDOM_SEED,
    }
    write_json(WRES / "stage_summary_wide.json", summary)
    log_experiment("10_wide_pipeline.py", "WIDE",
                   {"seed": RANDOM_SEED, "n_characters": len(chars)},
                   len(units) + len(comment_units) + len(events) + len(scenes),
                   "宽口径：80人、扩展事件、场景超边")
    print("人物:", len(chars), "| 事件(person):", len(events), by_type_counts)
    print("事件(全部):", len(events_all), "| group:", len(events_group),
          "| self:", len(events_self), "| unresolved:", len(events_none),
          "| external:", len(events_external),
          "| needs_llm:", summary["n_events_needs_llm"])
    print("场景:", len(scenes), scene_type_counts)
    print("二部边:", len(incidence), "| 投影边 direct/jaccard:", n_direct, n_jacc)
    print("事件网络边(book):", G_ev.number_of_edges(),
          "| 孤立:", summary["isolates_narrative"])


if __name__ == "__main__":
    main()
