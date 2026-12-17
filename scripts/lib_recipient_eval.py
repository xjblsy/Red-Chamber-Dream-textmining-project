# -*- coding: utf-8 -*-
"""200 条受话样本的公共对齐逻辑（评估 / LLM 批次共用）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, read_csv  # noqa: E402

WIDE = DATA / "wide"
ANN = WIDE / "annotation"

GROUP_FIX_TERMS = {"眾人", "衆人", "大家", "眾媳婦", "衆媳婦", "眾位", "諸位", "諸人",
                   "奶奶姑娘們", "姑娘們", "丫頭們", "丫鬟們", "婆子們", "媳婦們",
                   "小廝們", "親友", "族人"}
GROUP_FIX_LOOSE = {"婆子", "下人", "執事媳婦子", "眾媳婦", "媳婦子"}


def load_name_map():
    rows = read_csv(WIDE / "characters_wide.csv")
    name2cid, cid2name = {}, {}
    for r in rows:
        name2cid[r["name_trad"]] = r["character_id"]
        name2cid[r["name_simp"]] = r["character_id"]
        cid2name[r["character_id"]] = r["name_trad"]
        for a in (r.get("aliases") or "").split("|"):
            a = a.strip()
            if a:
                name2cid.setdefault(a, r["character_id"])
    return name2cid, cid2name


def parse_names(fix, name2cid):
    """把 LLM 修正名解析为 cid 列表；返回 (cids, external_names, is_group)。"""
    if not fix:
        return [], [], False
    fix = fix.strip()
    if fix in GROUP_FIX_TERMS or fix in GROUP_FIX_LOOSE:
        return ["__GROUP__"], [], True
    parts = [p for p in fix.replace("，", "、").replace(",", "、")
             .replace("/", "、").replace("和", "、").split("、") if p]
    cids, ext = [], []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if p in GROUP_FIX_TERMS or p in GROUP_FIX_LOOSE:
            cids.append("__GROUP__")
        elif p in name2cid:
            cids.append(name2cid[p])
        else:
            ext.append(p)
    return cids, ext, False


def strip_quote(t):
    return (t or "").strip("「」『』“”")


def match_item(it, idx, actor_truth, name2cid):
    """在 (unit_id, sentence_idx) 事件中为样本找出最可能对应的 v3 事件。

    打分：truth actor +4；原 actor +2；引语原文命中 +3；证据重合 +1。
    返回 (events_best_bucket, score)。
    """
    bucket = idx.get((it["unit_id"], it["sentence_idx"]), [])
    same = [e for e in bucket if e["event_type"] == it["event_type"]]
    if it["event_type"] != "對話":
        sub = [e for e in same if e["subtype"] == it["subtype"]]
        if sub:
            same = sub
    scored = []
    for e in same:
        s = 0
        if e["actor"] == actor_truth:
            s += 4
        elif e["actor"] == it["actor"]:
            s += 2
        q = strip_quote(e.get("quote_text", ""))
        if q and len(q) >= 4 and q in (it.get("sentence") or ""):
            s += 3
        if it["event_type"] != "對話" and \
                e["evidence_text"][:30] == (it.get("evidence_text") or "")[:30]:
            s += 1
        scored.append((s, e))
    best = max((s for s, _ in scored), default=0)
    if best < 2:
        return [], best
    return [e for s, e in scored if s == best], best
