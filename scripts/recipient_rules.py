# -*- coding: utf-8 -*-
"""受话人 v3 规则层（候选生成 + 置信度分层）。

设计口径（用户 2026-12-14 确认）：
- 群体受话统一为一个节点 GROUP_ID（显示名「眾人」），不展开为在场每个人；
- 言语受话人 hearer 与动作对象 target 分开记录；
- 在场但没有任何参与证据（称名、第二人称、回合、显式介词）的人不算受话人；
- 规则层只做确定性判定；歧义事件标 needs_llm=True，交给 LLM 终审。

本模块不读写文件，纯函数，便于 tests/test_recipient.py 直接导入。
"""
import re

GROUP_ID = "__GROUP__"
GROUP_NAME = "眾人"

# 群体词：统一映射到 GROUP_ID
GROUP_TERMS = (
    "眾人", "衆人", "眾人們", "衆人們", "大家", "大夥", "眾位", "衆位", "諸位", "諸人",
    "丫頭們", "丫鬟們", "婆子們", "媳婦們", "眾媳婦", "衆媳婦", "小廝們", "姑娘們",
    "奶奶們", "爺們", "親友", "族人", "族中人", "門外的眾媳婦",
)
GROUP_CONTEXT = ("門外", "窗外", "廊下", "院外", "外頭", "兩邊", "地下")

# 言语/动作的受话介词与动词。长词优先，避免「告訴」被「告」截断。
ADDRESS_MARKERS = tuple(sorted({
    "告訴", "告诉", "囑咐", "嘱咐", "吩咐", "打發", "打发", "說與", "说与", "說給", "说给",
    "對", "对", "向", "與", "与", "同", "和", "問", "问", "請", "请", "勸", "劝",
    "罵", "骂", "求", "央", "回", "稟", "禀", "叫", "命", "差", "派", "讓", "让",
    "教", "許", "许",
}, key=len, reverse=True))
_MARKER_RE = re.compile("|".join(re.escape(m) for m in ADDRESS_MARKERS))

HIGH_MARKERS = {"告訴", "告诉", "囑咐", "嘱咐", "吩咐", "說與", "说与", "說給", "说给",
                "對", "对", "向", "問", "问", "請", "请", "勸", "劝", "罵", "骂",
                "求", "央", "稟", "禀", "回"}
JOINT_MARKERS = {"與", "与", "同", "和"}
NESTED_MARKERS = {"叫", "命", "打發", "打发", "差", "派", "讓", "让", "教", "許", "许"}

JOINT_TAIL = ("都", "也", "一齊", "一齐", "一同", "兩個", "两个", "二人", "二人", "齊", "齐", "等也", "等")

# 明确无歧义的称谓/角色。泛称（姑娘/奶奶/姐姐/妹妹）只在场景内唯一时启用。
ROLE_MAP = {
    "老太太": ["jiamu"],
    "老太君": ["jiamu"],
    "姨太太": ["xueyima"],
    "姨媽": ["xueyima"],
    "姨妈": ["xueyima"],
    "媽媽": ["limama"],
    "妈妈": ["limama"],
}
ROLE_YOUNG_FEMALE = {
    "daiyu", "baochai", "xiangyun", "tanchun", "yingchun", "xichun", "xuebaoqin",
    "xingxiuyan", "xiangling", "youerjie", "yousanjie", "xiajingui", "baochan",
    "qiutong", "qingwen", "xiren", "pinger", "zijuan", "yuanyang", "sheyue",
    "qiuwen", "yinger", "xueyan", "fangguan", "ouguan", "lingguan", "siqi",
}
ROLE_NIANG = {"xifeng", "liwan", "youshi", "youerjie"}

SEND_VERBS_BACKWARD = ("送出", "送到", "送行", "送殯", "送殡")
TRANSFER_VERBS = ("送了", "送與", "送与", "送給", "送给", "送來", "送来", "送去", "送到",
                  "送他", "送些", "贈與", "赠与", "贈了", "赠了", "賞了", "赏了", "賞與",
                  "赏与", "賞他", "赏他", "賞賜", "赏赐", "賜了", "赐了", "遞與", "递与",
                  "遞給", "递给", "遞了", "递了", "捎了", "交給", "交给", "交付",
                  "孝敬", "送東西", "送东西", "送了禮", "送了礼")
CONFLICT_VERBS = ("罵", "骂", "數落", "数落", "搶白", "抢白", "奚落", "拌嘴", "口角",
                  "吵鬧", "吵闹", "吵嘴", "爭執", "争执", "打鬧", "打闹", "廝打", "厮打",
                  "打架", "打了他", "打了", "打了一下", "打了一頓", "打了一顿", "打起來",
                  "打起来", "挨打", "被打", "要打", "痛打", "狠打", "摔了", "摔碎", "摔玉",
                  "砸了", "砸碎", "啐了", "啐他", "攆出去", "撵出去", "攆了", "撵了",
                  "攆他", "撵他", "攆走", "撵走", "發怒", "发怒", "動怒", "动怒", "大怒",
                  "怒道", "惱了", "恼了", "惱怒", "恼怒", "著惱", "着恼", "嗔怪", "嗔著",
                  "嗔着", "尋死", "寻死", "踢了", "踢他", "責打", "责打", "教訓", "教训",
                  "嚷起來", "嚷起来", "嚷著", "嚷着", "嚷了", "鬧起來", "闹起来", "鬧了",
                  "闹了", "冷笑", "埋怨", "噎住", "頂嘴", "顶嘴")
HELP_VERBS = ("幫著", "帮着", "幫忙", "帮忙", "幫助", "帮助", "幫襯", "帮衬", "幫他", "帮他",
              "幫了", "帮了", "替他", "替人", "代他", "代替", "代為", "代为", "照應", "照应",
              "照顧", "照顾", "救他", "救了", "救出", "搭救", "解救", "勸他", "劝他", "勸了",
              "劝了", "勸著", "劝着", "勸解", "劝解", "解勸", "解劝", "勸慰", "劝慰", "安慰",
              "苦勸", "苦劝", "扶持", "攙他", "搀他", "攙著", "搀着", "扶著", "扶着", "請醫",
              "请医", "送藥", "送药", "料理", "周濟", "周济", "接濟", "接济", "護著", "护着", "疼他")

QUOTE_CHARS = ("「", "」", "“", "”", "『", "』")


def _inside(pos_start, pos_end, spans):
    return any(pos_start < e and pos_end > s for s, e in spans)


def _negated(sent, pos):
    """介词/动词标记前一字是否为否定词（「不罵賈環」不算以賈環为对象）。"""
    return pos > 0 and sent[pos - 1] in "不沒没未別别休非"


def _span_after(spans, pos, max_gap=6, exclude=()):
    best = None
    for sp in spans:
        if sp[0] in exclude:
            continue
        if sp[2] >= pos and sp[2] - pos <= max_gap:
            if best is None or sp[2] < best[2]:
                best = sp
    return best


def _span_before(spans, pos, max_gap=6, exclude=()):
    best = None
    for sp in spans:
        if sp[0] in exclude:
            continue
        if sp[3] <= pos and pos - sp[3] <= max_gap:
            if best is None or sp[3] > best[3]:
                best = sp
    return best


def _spans_after_all(spans, pos, max_gap=7, exclude=()):
    out = []
    for sp in spans:
        if sp[0] in exclude:
            continue
        if sp[2] >= pos and sp[2] - pos <= max_gap:
            out.append(sp)
    return sorted(out, key=lambda x: x[2])


def find_group_terms(text, start=0):
    """返回 [(term, start, end)]，长词优先、去重叠。"""
    hits = []
    for term in sorted(GROUP_TERMS, key=len, reverse=True):
        i = start
        while True:
            j = text.find(term, i)
            if j < 0:
                break
            if not any(j < e and j + len(term) > s for _, s, e in hits):
                hits.append((term, j, j + len(term)))
            i = j + 1
    return sorted(hits, key=lambda x: x[1])


def quote_inner(sent, qs, qe):
    if qe - qs >= 2 and sent[qs] in "「『“" and sent[qe - 1] in "」』”":
        return sent[qs + 1:qe - 1], qs + 1
    return sent[qs:qe], qs


def has_second_person(text):
    return any(x in text for x in ("你", "您", "妳", "你们", "您們", "妳們"))


def is_question(text):
    if "？" in text or "?" in text:
        return True
    return any(x in text for x in ("嗎", "吗", "麼", "么", "呢", "誰", "谁", "怎", "什麼", "什么",
                                   "那裏", "那里", "如何", "幾時", "几时"))


def _joint_tail_between(text, start, end):
    """判断 start..end 之间是否出现「都/也/二人/兩個」等并列标记。"""
    seg = text[start:end]
    return any(t in seg for t in JOINT_TAIL)


def detect_joint_people(sent, vpos, spans, quote_spans, max_back=14):
    """在 vpos 之前找并列主语。

    两种形态：
    1. A 與/和/同 B（二人/兩個/都/也/一齊）——带连接词；
    2. 「A B 二人/兩個/等/都/也」——相邻人名无连接词，但尾部带并列标记
       （如「紫鵑雪雁等忙來解勸」「賈璉賈蓉二人送出」「湘雲黛玉二人笑道」）。

    返回 (primary_cid, co_cids, surface) 或 None。
    """
    cands = [sp for sp in spans if sp[3] <= vpos and sp[2] >= max(0, vpos - 40)
             and not _inside(sp[2], sp[3], quote_spans)]
    cands.sort(key=lambda x: x[2])
    best = None
    for i in range(len(cands) - 1):
        a, b = cands[i], cands[i + 1]
        if a[0] == b[0]:
            continue
        gap = sent[a[3]:b[2]]
        tail = sent[b[3]:vpos]
        if len(tail) > max_back:
            continue
        has_connective = any(m in gap for m in ("與", "与", "和", "同"))
        clean_gap = gap == "" or all(ch in "、，, 　" for ch in gap)
        plural_flag = (
            any(t in tail for t in ("二人", "兩個", "两个", "一齊", "一齐", "一同",
                                    "都", "也", "齊", "齐"))
            or tail.startswith("等")
        )
        if has_connective:
            ok = plural_flag
        else:
            ok = clean_gap and plural_flag
        if ok:
            if best is None or b[3] > best[1][3]:
                best = (a, b)
    if not best:
        return None
    a, b = best
    return a[0], [b[0]], f"{a[1]}+{b[1]}"


def detect_group_explicit(sent, qs, qe, all_quotes=(), before_window=45, after_window=0):
    """显式群体受话：向/對/告訴/與 + 眾人/大家/…

    只信引语之前的介词标记（after_window 默认 0）：引语之后的叙述多为
    下一动作（如「命書啟相公…請妙玉」），不是本引语的受话。
    所有引语内（含其他引语）的标记与群体词都不参与匹配。
    """
    quote_zones = list(all_quotes) or [(qs, qe)]
    for lo, hi, side in ((max(0, qs - before_window), qs, "before"),
                         (qe, min(len(sent), qe + after_window), "after")):
        win = sent[lo:hi]
        for m in _MARKER_RE.finditer(win):
            abs_start, abs_end = lo + m.start(), lo + m.end()
            if _inside(abs_start, abs_end, quote_zones):
                continue
            if _negated(sent, abs_start):
                continue
            start = abs_end
            for term, s, e in find_group_terms(sent, start):
                if 0 <= s - start <= 8 and not _inside(s, e, quote_zones):
                    return {"recipient": GROUP_ID, "surface": term,
                            "marker": m.group(0), "side": side}
    return None


def detect_explicit_people(sent, qs, qe, spans, speaker, all_quotes=(),
                           before_window=45, after_window=0):
    """显式受话人：對/向/問/告訴/… + 人名。返回按与引语距离排序的候选。

    只信引语之前的介词标记（after_window 默认 0），且跳过所有引语内的
    标记与人物名——避免把后文「請妙玉」「與林姑娘」误当成受话人。
    """
    out = []
    quote_zones = list(all_quotes) or [(qs, qe)]
    for lo, hi, side in ((max(0, qs - before_window), qs, "before"),
                         (qe, min(len(sent), qe + after_window), "after")):
        win = sent[lo:hi]
        for m in _MARKER_RE.finditer(win):
            abs_start, abs_end = lo + m.start(), lo + m.end()
            if _inside(abs_start, abs_end, quote_zones):
                continue
            if _negated(sent, abs_start):
                continue
            marker = m.group(0)
            marker_end = abs_end
            group_hit = [g for g in find_group_terms(sent, marker_end)
                         if 0 <= g[1] - marker_end <= 8
                         and not _inside(g[1], g[2], quote_zones)]
            if group_hit:
                continue  # 群体由 detect_group_explicit 处理
            after = [sp for sp in spans
                     if sp[0] != speaker and sp[2] >= marker_end
                     and sp[2] - marker_end <= 7
                     and not _inside(sp[2], sp[3], quote_zones)]
            if not after:
                continue
            if marker in JOINT_MARKERS:
                # 「A 與 B 都笑道」是并列主语，不是受话
                tail_end = qs if side == "before" else qe
                if any(_joint_tail_between(sent, sp[3], tail_end) for sp in after):
                    continue
            # 同一标记后最多取 3 个（「對黛玉寶琴道」）
            picked, seen = [], set()
            for sp in sorted(after, key=lambda x: x[2]):
                if sp[0] in seen:
                    continue
                seen.add(sp[0])
                picked.append(sp)
                if len(picked) >= 3:
                    break
            for sp in picked:
                dist = abs((qs if side == "before" else qe) - marker_end)
                out.append({"recipient": sp[0], "surface": sp[1],
                            "marker": marker, "side": side, "dist": dist})
    out.sort(key=lambda x: (x["dist"], x["marker"] not in HIGH_MARKERS))
    # 去重，保持最近者优先
    uniq, seen = [], set()
    for d in out:
        key = (d["recipient"], d["marker"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(d)
    return uniq


def _role_candidates(term, para_cids, speaker):
    others = [c for c in para_cids if c != speaker]
    if term in ("姑娘",):
        cand = [c for c in others if c in ROLE_YOUNG_FEMALE]
    elif term in ("奶奶",):
        cand = [c for c in others if c in ROLE_NIANG]
    elif term in ("姐姐", "姐姐們", "姐姐们", "妹妹", "妹妹們", "妹妹们"):
        cand = []
    else:
        cand = [c for c in ROLE_MAP.get(term, []) if c in others]
    return cand


def detect_vocative(sent, qs, qe, spans, speaker, para_cids):
    """引语开头呼语：人名/明确称谓；泛称只在场景唯一时采用。"""
    inner, inner_start = quote_inner(sent, qs, qe)
    prefix = inner[:20]
    # 群体呼语
    for term, s, e in find_group_terms(prefix):
        if s <= 6:
            nxt = prefix[e] if e < len(prefix) else ""
            if nxt in "，,、！!？?：:；; " or nxt == "" or prefix[e:e + 1] in ("你", "您", "們", "们"):
                return {"recipient": GROUP_ID, "surface": term, "kind": "group",
                        "confidence": "high", "needs_llm": False, "rule": "group_vocative"}
    # 人名呼语
    inside = [sp for sp in spans
              if sp[2] >= inner_start and sp[2] - inner_start <= 6
              and sp[3] <= qe and sp[0] != speaker]
    inside.sort(key=lambda x: x[2])
    for sp in inside:
        rel = sp[2] - inner_start
        if rel > 6:
            continue
        nxt = sent[sp[3]] if sp[3] < len(sent) else ""
        tail = sent[sp[3]:sp[3] + 2]
        if nxt in "，,、！!？?：:；; " or nxt == "" or tail.startswith(("你", "您", "妳")):
            return {"recipient": sp[0], "surface": sp[1], "kind": "hearer",
                    "confidence": "high", "needs_llm": False, "rule": "vocative"}
    # 泛称/称谓
    for term in ("老太太", "老太君", "姨太太", "姨媽", "姨妈", "媽媽", "妈妈",
                 "姑娘", "奶奶", "姐姐", "妹妹"):
        if not prefix.startswith(term):
            continue
        nxt = prefix[len(term):len(term) + 1]
        if nxt and nxt not in "，,、！!？?：:；; " and not prefix[len(term):].startswith(("你", "您", "妳")):
            continue
        cand = _role_candidates(term, para_cids, speaker)
        if len(cand) == 1:
            return {"recipient": cand[0], "surface": term, "kind": "hearer",
                    "confidence": "medium", "needs_llm": False, "rule": "vocative_role"}
        if len(cand) > 1:
            return {"recipient": "", "surface": term, "kind": "none",
                    "confidence": "low", "needs_llm": True, "rule": "vocative_role_ambiguous",
                    "candidates": cand}
    return None


def detect_group_pronoun(sent, qs, qe, para_cids, speaker):
    """引语含「你們/您們」且无单数呼语时，统一为群体节点。"""
    inner, _ = quote_inner(sent, qs, qe)
    if not any(x in inner for x in ("你們", "你们", "您們", "妳們")):
        return None
    others = [c for c in para_cids if c != speaker]
    if len(others) >= 2:
        # 「你們」在多人场景里常只指其中一部分，统一节点是候选而非定论
        return {"recipient": GROUP_ID, "kind": "group", "rule": "group_pronoun",
                "confidence": "medium", "needs_llm": True, "surface": "你們"}
    if len(others) == 1:
        return {"recipient": others[0], "kind": "hearer", "rule": "second_person_unique",
                "confidence": "medium", "needs_llm": False, "surface": "你們"}
    return None


def resolve_pronoun(unit_text, unit_spans, pronoun_pos, exclude, window=80):
    """把「他/她/他們」回指到 unit 内最近、且在排除集之外的人物。"""
    lo = max(0, pronoun_pos - window)
    best = None
    for sp in unit_spans:
        if sp[0] in exclude:
            continue
        if sp[3] <= pronoun_pos and sp[2] >= lo:
            if best is None or sp[3] > best[3]:
                best = sp
    return best


def prev_turn(turns, quote_start_global, speaker, sentence_idx):
    """返回最近一个已结束的回合及其关系（respond / inherit）。"""
    for t in reversed(turns):
        if t["quote_end"] > quote_start_global:
            continue
        if t.get("speaker") == speaker:
            return t, "inherit"
        return t, "respond"
    return None, None


def decide_dialogue(sent, qs, qe, spans, speaker, para_cids, turns,
                    unit_text, sent_start, sentence_idx, unattributed_quote_ends=(),
                    all_quotes=()):
    """对话受话人判定链 L1–L6。

    返回 dict: recipients(list), kind, rule, confidence, needs_llm, candidates, note
    """
    qs_global = sent_start + qs
    candidates = [c for c in para_cids if c != speaker]
    inner, _ = quote_inner(sent, qs, qe)

    # L1 显式群体
    g = detect_group_explicit(sent, qs, qe, all_quotes)
    if g:
        return {"recipients": [GROUP_ID], "kind": "group",
                "rule": "group_explicit", "confidence": "high", "needs_llm": False,
                "surface": g["surface"], "candidates": [GROUP_ID] + candidates,
                "note": f"marker={g['marker']}"}

    # L2 呼语（人名/明确称谓/群体）
    v = detect_vocative(sent, qs, qe, spans, speaker, para_cids)
    if v:
        if v["recipient"]:
            return {"recipients": [v["recipient"]], "kind": v["kind"],
                    "rule": v["rule"], "confidence": v["confidence"],
                    "needs_llm": v["needs_llm"], "surface": v["surface"],
                    "candidates": v.get("candidates") or [v["recipient"]] + candidates,
                    "note": "引语开头呼语"}
        return {"recipients": [], "kind": "none", "rule": v["rule"],
                "confidence": "low", "needs_llm": True, "surface": v["surface"],
                "candidates": v.get("candidates", candidates), "note": "呼语多义"}

    # L3 显式介词/动词 + 人名
    exp = detect_explicit_people(sent, qs, qe, spans, speaker, all_quotes)
    if exp:
        top = exp[0]
        same_marker = [d for d in exp if d["marker"] == top["marker"]
                       and d["side"] == top["side"] and d["dist"] == top["dist"]]
        recipients = []
        for d in same_marker:
            if d["recipient"] not in recipients:
                recipients.append(d["recipient"])
        conf = "high" if top["marker"] in HIGH_MARKERS else "medium"
        needs = conf != "high"
        return {"recipients": recipients[:3], "kind": "hearer",
                "rule": "explicit_address", "confidence": conf,
                "needs_llm": needs, "surface": top["marker"],
                "candidates": recipients + candidates,
                "note": f"marker={top['marker']}"}

    # L4 群体代词（你們）
    gp = detect_group_pronoun(sent, qs, qe, para_cids, speaker)
    if gp:
        return {"recipients": [gp["recipient"]], "kind": gp["kind"],
                "rule": gp["rule"], "confidence": gp["confidence"],
                "needs_llm": gp["needs_llm"], "surface": gp["surface"],
                "candidates": [gp["recipient"]] + candidates,
                "note": "第二人称复数"}

    # L5 回合栈
    t, rel = prev_turn(turns, qs_global, speaker, sentence_idx)
    if t:
        needs = False
        note = "上一回合"
        if rel == "respond":
            rec = GROUP_ID if t.get("speaker") == GROUP_ID else t.get("speaker")
            rule = "turn_prev_speaker"
        else:
            rec = t.get("recipient") or ""
            rule = "turn_inherit"
        if rec:
            # 跨句且上一说话人在本句被提及：可能是「你」指旁人，交 LLM
            if t.get("sentence_idx") != sentence_idx and has_second_person(inner):
                between = unit_text[t["quote_end"] - sent_start:qs] if t["quote_end"] >= sent_start else ""
                if t.get("speaker") and t["speaker"] != GROUP_ID:
                    # 上一说话人的名字/代词在本句出现，不能直接当受话
                    if any(sp[0] == t["speaker"] and sp[2] < qs for sp in spans):
                        needs = True
                        note = "跨句且上一说话人在本句被提及"
            # 本回合前有未归属引语：回合栈不可靠
            if any(qs_global - u <= 45 for u in unattributed_quote_ends):
                needs = True
                note = "前有未归属引语"
            # 多人场景且引语含第二人称：回合栈只作候选
            if len(candidates) >= 3 and has_second_person(inner):
                needs = True
                note = "多人场景+第二人称，回合栈为候选"
            return {"recipients": [rec], "kind": "group" if rec == GROUP_ID else "hearer",
                    "rule": rule, "confidence": "medium", "needs_llm": needs,
                    "surface": "", "candidates": [rec] + candidates,
                    "note": note}

    # L6 场景唯一他者
    others = [c for c in para_cids if c != speaker]
    if len(others) == 1:
        needs = any(qs_global - u <= 45 for u in unattributed_quote_ends)
        return {"recipients": [others[0]], "kind": "hearer",
                "rule": "unique_partner", "confidence": "medium",
                "needs_llm": needs, "surface": "",
                "candidates": others,
                "note": "段落唯一他者" if not needs else "前有未归属引语"}

    # L7 无证据
    return {"recipients": [], "kind": "none", "rule": "no_evidence",
            "confidence": "low", "needs_llm": True, "surface": "",
            "candidates": candidates,
            "note": "无称名/第二人称/回合/介词证据"}


def _verb_in(verb, group):
    return any(v in verb for v in group)


def decide_typed(sent, verb, vpos, spans, speaker, para_cids, quotes,
                 unit_text, sent_start, unit_spans):
    """叙述型事件的动作对象（target）判定。

    返回 dict: actor, co_actors, recipients(list), kind, rule, confidence, needs_llm,
              candidates, surface
    """
    sentence_spans = [sp for sp in spans if not _inside(sp[2], sp[3], quotes)]
    before = [sp for sp in sentence_spans if sp[3] <= vpos]
    after = [sp for sp in sentence_spans if sp[2] >= vpos + len(verb)]
    before.sort(key=lambda x: x[3])
    after.sort(key=lambda x: x[2])
    vpos_global = sent_start + vpos
    candidates = [c for c in para_cids if c != speaker]

    # 并列主语 A 與/和 B（二人/都/也）
    joint = detect_joint_people(sent, vpos, spans, quotes)

    # 自身动作：自己打了個嘴巴
    if "自己" in sent[max(0, vpos - 8):vpos] or "自己" in sent[vpos + len(verb):vpos + len(verb) + 2]:
        actor = before[-1][0] if before else speaker
        # 取「自己」前最近的人名作 actor
        q = sent.rfind("自己", 0, vpos)
        if q >= 0:
            sp = _span_before(sentence_spans, q, max_gap=30, exclude=())
            if sp:
                actor = sp[0]
        return {"actor": actor, "co_actors": [], "recipients": [actor],
                "kind": "self", "rule": "self_reference", "confidence": "high",
                "needs_llm": False, "surface": "自己",
                "candidates": [actor], "note": "自指动作，不进二元图"}

    # 被动：被 X 数落（受事=句首主语，通常是第一个出现的人名）
    bei = sent.rfind("被", 0, vpos)
    if bei >= 0 and vpos - bei <= 14:
        p_actor = _span_after([sp for sp in sentence_spans if sp[3] <= vpos],
                              bei + 1, max_gap=6)
        early = [sp for sp in sentence_spans if sp[3] <= bei]
        p_target = min(early, key=lambda x: x[2]) if early else _span_before(
            [sp for sp in sentence_spans if sp[3] <= bei], bei, max_gap=18)
        if p_actor and p_target and p_actor[0] != p_target[0]:
            return {"actor": p_actor[0], "co_actors": [],
                    "recipients": [p_target[0]], "kind": "target",
                    "rule": "passive", "confidence": "high", "needs_llm": False,
                    "surface": "被", "candidates": [p_target[0]],
                    "note": "被动句：被 X 数落的是前文主语"}

    # 把/將 处置式：把 X 骂了一顿
    ba = max(sent.rfind("把", 0, vpos), sent.rfind("將", 0, vpos), sent.rfind("将", 0, vpos))
    if ba >= 0 and vpos - ba <= 20:
        p_target = _span_after([sp for sp in sentence_spans if sp[2] >= ba],
                               ba + 1, max_gap=8)
        p_actor = _span_before([sp for sp in sentence_spans if sp[3] <= ba],
                               ba, max_gap=18)
        if p_target:
            actor = p_actor[0] if p_actor and p_actor[0] != p_target[0] else (
                before[-1][0] if before and before[-1][0] != p_target[0] else speaker)
            return {"actor": actor, "co_actors": [],
                    "recipients": [p_target[0]], "kind": "target",
                    "rule": "ba_construction", "confidence": "high", "needs_llm": False,
                    "surface": "把/將", "candidates": [p_target[0]],
                    "note": "处置式宾语即动作对象"}

    # 并列主体
    if joint:
        actor, co_actors, jsurface = joint
    else:
        co_actors = []
        # actor：动词前最近的人名；若动词前有「和/與 B」且 B 更近，仍取并列处理
        if before:
            actor = before[-1][0]
        else:
            actor = speaker
        jsurface = ""

    # 目标显式：动词后最近人名（transfer 允许 12 字，其他 10 字）
    max_gap = 12 if _verb_in(verb, TRANSFER_VERBS) else 10
    target_span = _span_after([sp for sp in sentence_spans if sp[0] != actor
                               and sp[0] not in co_actors],
                              vpos + len(verb), max_gap=max_gap)
    surface = ""
    rule = ""
    kind = "target"
    confidence = "high"
    needs = False

    if target_span:
        recipients = [target_span[0]]
        surface = target_span[1]
        rule = "target_explicit"
    else:
        # 群体目标：送…與親友
        seg = sent[vpos + len(verb):vpos + len(verb) + 14]
        group_hit = find_group_terms(seg)
        if group_hit and _verb_in(verb, TRANSFER_VERBS + ("送", "賞", "赏", "賜", "赐")):
            recipients = [GROUP_ID]
            surface = group_hit[0][0]
            rule = "target_group"
            kind = "group"
        else:
            # 代词回指：安慰他
            pron = None
            for p in ("他們", "他们", "她們", "她们", "他", "她"):
                i = sent.find(p, vpos + len(verb), vpos + len(verb) + 6)
                if i >= 0:
                    pron = i
                    break
            if pron is not None:
                exclude = {actor, *co_actors}
                sp = resolve_pronoun(unit_text, unit_spans, sent_start + pron, exclude)
                if sp:
                    recipients = [sp[0]]
                    surface = sp[1]
                    rule = "target_pronoun"
                    confidence = "medium"
                    needs = True
                else:
                    recipients = []
                    rule = "target_pronoun_unresolved"
                    confidence = "low"
                    needs = True
            elif _verb_in(verb, SEND_VERBS_BACKWARD) and (joint or len(before) >= 2):
                # 「獨賈璉賈蓉二人送出」：目标在上一句（賈珍）
                exclude = {actor, *co_actors}
                sp = resolve_pronoun(unit_text, unit_spans, vpos_global, exclude, window=80)
                if sp:
                    recipients = [sp[0]]
                    surface = sp[1]
                    rule = "target_backward"
                    confidence = "medium"
                    needs = True
                else:
                    recipients = []
                    rule = "target_backward_unresolved"
                    confidence = "low"
                    needs = True
            else:
                recipients = []
                rule = "target_absent"
                confidence = "low"
                needs = True

    # 说话人本身不能是受话（自指除外）
    recipients = [r for r in recipients if r != speaker or kind == "self"]
    if not recipients and kind != "self":
        kind = "none"

    return {"actor": actor, "co_actors": co_actors, "recipients": recipients,
            "kind": kind, "rule": rule, "confidence": confidence,
            "needs_llm": needs, "surface": surface,
            "candidates": recipients + candidates if recipients else candidates,
            "joint_surface": jsurface,
            "note": "叙述动作对象" if kind == "target" else ("群体对象" if kind == "group" else "无对象")}
