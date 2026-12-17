# -*- coding: utf-8 -*-
"""LLM 受话判定：候选筛选与判定应用（规则层 → 终审）。

判定文件格式（jsonl，一行一事件）：
    {"event_id": "...", "verdict": "keep|fix|unclear",
     "recipients": ["賈母"], "note": "..."}

应用规则：
- keep    ：保留原受话人，needs_llm 关闭；
- fix     ：按名单重建事件（可为多人 → 拆成多条；群體/施动者本人 → 不进边）；
- unclear ：清空受话人，记 llm_unclear，不进边。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_recipient_eval import GROUP_FIX_LOOSE, GROUP_FIX_TERMS, parse_names  # noqa: E402

GROUP_ID = "__GROUP__"

# v3.1 统一口径：LLM 可能把群体代词/近义群体词写进 recipients 或 external，
# 这些词一律归一到 GROUP_ID（绝不展开成个人，也不当作名册外人物）。
GROUP_ALIASES = {
    "眾人", "衆人", "众人", "眾人們", "衆人們", "众人們", "大家", "大夥", "大伙",
    "眾位", "衆位", "諸位", "诸位", "諸人", "诸人", "丫頭們", "丫鬟們", "丫头们",
    "丫鬟们", "婆子們", "婆子们", "媳婦們", "媳妇们", "小廝們", "小厮们",
    "姑娘們", "姑娘们", "奶奶們", "奶奶们", "爺們", "爷们", "親友", "亲友",
    "族人", "族中人", "你們", "你们", "您們", "妳們",
    "婆子", "下人", "媳婦子", "執事媳婦子",
}

V31_RULE_EXTERNAL = "llm_external"
V31_RULE_UNCLEAR = "llm_unclear"
V31_RULE_FIX_EMPTY = "llm_fix_unparsed"


def is_candidate(e):
    """需要 LLM 终审的事件：needs_llm 且（有具体个人受话 或 无受话）。"""
    if not e.get("needs_llm"):
        return False
    if e["recipient_kind"] == "none":
        return True
    return bool(e.get("recipient")) and e["recipient"] != GROUP_ID \
        and e["recipient_kind"] in ("hearer", "target")


def apply_judgments(events, judgments, name2cid):
    """把 LLM 判定应用到事件列表，返回 (新事件列表, 统计)。"""
    judg = {j["event_id"]: j for j in judgments}
    out, stats = [], {"keep": 0, "fix": 0, "unclear": 0, "missing": 0,
                      "new_people": 0, "new_group": 0, "external_drop": 0}
    for e in events:
        j = judg.get(e["event_id"])
        if not j:
            if is_candidate(e):
                stats["missing"] += 1
            out.append(e)
            continue
        verdict = j.get("verdict")
        note = (j.get("note") or "")[:120]
        if verdict == "keep":
            e2 = dict(e)
            e2["needs_llm"] = False
            e2["llm_verdict"] = "keep"
            e2["llm_note"] = note
            out.append(e2)
            stats["keep"] += 1
        elif verdict == "fix":
            target = j.get("recipients") or []
            if isinstance(target, str):
                target = [target]
            cids, ext, is_group = parse_names("、".join(target), name2cid)
            if not cids and not ext:
                e2 = dict(e)
                e2["needs_llm"] = False
                e2["recipient"] = ""
                e2["recipient_kind"] = "none"
                e2["recipient_rule"] = "llm_fix_unparsed"
                e2["exclude_from_edges"] = True
                e2["participants"] = [e["actor"]]
                out.append(e2)
                stats["unclear"] += 1
                continue
            stats["fix"] += 1
            for i, c in enumerate(dict.fromkeys(cids)):
                e2 = dict(e)
                suffix = f"-L{i}" if len(cids) > 1 else "-L"
                e2["event_id"] = e["event_id"] + suffix
                e2["recipient"] = c
                if c == GROUP_ID:
                    kind = "group"
                elif c == e["actor"]:
                    kind = "self"
                else:
                    kind = "hearer" if e["event_type"] == "對話" else "target"
                e2["recipient_kind"] = kind
                e2["recipient_rule"] = "llm_fix"
                e2["recipient_confidence"] = "high"
                e2["needs_llm"] = False
                e2["llm_verdict"] = "fix"
                e2["llm_note"] = note
                e2["hearer"] = c if kind == "hearer" else ""
                e2["target"] = c if kind in ("target", "group") else ""
                e2["participants"] = [e["actor"], c] if c != e["actor"] else [e["actor"]]
                e2["exclude_from_edges"] = c in (GROUP_ID, e["actor"])
                out.append(e2)
                if kind in ("hearer", "target"):
                    stats["new_people"] += 1
                elif kind == "group":
                    stats["new_group"] += 1
            for x in ext:
                e2 = dict(e)
                e2["needs_llm"] = False
                e2["recipient"] = ""
                e2["recipient_kind"] = "none"
                e2["recipient_rule"] = "llm_external"
                e2["llm_verdict"] = "fix"
                e2["llm_note"] = f"{note}（名册外：{x}）"[:140]
                e2["exclude_from_edges"] = True
                e2["participants"] = [e["actor"]]
                out.append(e2)
                stats["external_drop"] += 1
        elif verdict == "unclear":
            e2 = dict(e)
            e2["needs_llm"] = False
            e2["recipient"] = ""
            e2["recipient_kind"] = "none"
            e2["recipient_rule"] = "llm_unclear"
            e2["llm_verdict"] = "unclear"
            e2["llm_note"] = note
            e2["exclude_from_edges"] = True
            e2["participants"] = [e["actor"]]
            out.append(e2)
            stats["unclear"] += 1
        else:
            out.append(e)
            stats["missing"] += 1
    return out, stats


def _v31_resolve_targets(recipients, external, name2cid):
    """把 v3.1 LLM 的 recipients/external 归一为 (cids, ext_names)。

    - recipients/external 里的群体词（含「你們」）一律归到 GROUP_ID；
    - recipients 里出现的名册外名称也归入 ext（不丢、不硬套眾人）；
    - 保持首次出现顺序并去重。
    """
    cids, exts = [], []
    raw = []
    for x in recipients or []:
        raw.append(("r", x))
    for x in external or []:
        raw.append(("e", x))
    for origin, item in raw:
        item = str(item or "").strip()
        if not item:
            continue
        parts = [p.strip() for p in item.replace("，", "、").replace(",", "、")
                 .replace("/", "、").replace("和", "、").split("、") if p.strip()]
        if not parts:
            parts = [item]
        for p in parts:
            if p in GROUP_ALIASES:
                if GROUP_ID not in cids:
                    cids.append(GROUP_ID)
                continue
            cs, es, _ = parse_names(p, name2cid)
            for c in cs:
                if c == GROUP_ID:
                    if GROUP_ID not in cids:
                        cids.append(GROUP_ID)
                elif c not in cids:
                    cids.append(c)
            for e in es:
                if e in GROUP_ALIASES:
                    if GROUP_ID not in cids:
                        cids.append(GROUP_ID)
                elif e not in exts:
                    exts.append(e)
    return cids, exts


def _v31_kind(actor, cid, event_type):
    if cid == GROUP_ID:
        return "group"
    if cid == actor:
        return "self"
    return "hearer" if event_type == "對話" else "target"


def apply_judgments_v31(events, judgments, name2cid):
    """应用受话人 v3.1（全规则层 LLM 读原文）判定。

    统一口径：
    - keep：保留规则层判定（含“未给出”确认无受话），needs_llm=False；
    - fix：按 recipients/external 重建事件；
      * 多人受话：仅当 LLM 明确列出多个名册人物时才拆分（首条保留原
        event_id，其余 eid-L1..；均带 multi_recipient / co_recipients）；
      * 群体：recipient=__GROUP__，kind=group，exclude_from_edges=True；
      * 自指：recipient=actor，kind=self，exclude_from_edges=True；
      * 名册外：kind=external，recipient_surface 保留原文称谓，
        exclude_from_edges=True，不并入 none；
    - unclear / fix 空：kind=none，needs_llm=True（重标定后 needs_llm 表示
      “LLM 复核后仍未解决”，不是“等待送审”）。
    """
    judg = {j["event_id"]: j for j in judgments}
    out = []
    stats = {
        "keep": 0, "fix": 0, "unclear": 0, "missing": 0, "invalid": 0,
        "fix_empty": 0, "external": 0, "new_people": 0, "new_group": 0,
        "self": 0, "multi_recipient_events": 0, "multi_recipient_edges": 0,
        "kept_none": 0,
    }
    for e in events:
        j = judg.get(e["event_id"])
        if not j:
            stats["missing"] += 1
            out.append(e)
            continue
        verdict = (j.get("verdict") or "").strip().lower()
        note = (j.get("note") or "")[:160]
        base = dict(e)
        base["review_layer"] = "llm_v31"
        base["source_event_id"] = e.get("source_event_id") or e["event_id"]
        if verdict == "keep":
            e2 = dict(base)
            e2["needs_llm"] = False
            e2["llm_verdict"] = "keep"
            e2["llm_note"] = note
            if not e.get("recipient"):
                stats["kept_none"] += 1
            out.append(e2)
            stats["keep"] += 1
            continue
        if verdict == "unclear":
            e2 = dict(base)
            e2["needs_llm"] = True
            e2["recipient"] = ""
            e2["recipient_kind"] = "none"
            e2["recipient_rule"] = V31_RULE_UNCLEAR
            e2["recipient_confidence"] = "low"
            e2["hearer"] = ""
            e2["target"] = ""
            e2["participants"] = [e["actor"]]
            e2["exclude_from_edges"] = True
            e2["llm_verdict"] = "unclear"
            e2["llm_note"] = note
            out.append(e2)
            stats["unclear"] += 1
            continue
        if verdict != "fix":
            stats["invalid"] += 1
            out.append(e)
            continue

        cids, exts = _v31_resolve_targets(
            j.get("recipients") or [], j.get("external") or [], name2cid)
        if not cids and not exts:
            e2 = dict(base)
            e2["needs_llm"] = True
            e2["recipient"] = ""
            e2["recipient_kind"] = "none"
            e2["recipient_rule"] = V31_RULE_FIX_EMPTY
            e2["recipient_confidence"] = "low"
            e2["hearer"] = ""
            e2["target"] = ""
            e2["participants"] = [e["actor"]]
            e2["exclude_from_edges"] = True
            e2["llm_verdict"] = "fix"
            e2["llm_note"] = note
            out.append(e2)
            stats["fix_empty"] += 1
            stats["unclear"] += 1
            continue

        stats["fix"] += 1
        n_targets = len(cids) + (1 if exts else 0)
        multi = n_targets > 1
        if len(cids) > 1:
            stats["multi_recipient_events"] += 1
        for i, c in enumerate(cids):
            e2 = dict(base)
            e2["event_id"] = e["event_id"] if i == 0 else f"{e['event_id']}-L{i}"
            kind = _v31_kind(e["actor"], c, e["event_type"])
            e2["recipient"] = c
            e2["recipient_kind"] = kind
            e2["recipient_rule"] = "llm_fix"
            e2["recipient_confidence"] = "high"
            e2["needs_llm"] = False
            e2["llm_verdict"] = "fix"
            e2["llm_note"] = note
            e2["hearer"] = c if kind == "hearer" else ""
            e2["target"] = c if kind in ("target", "group") else ""
            e2["participants"] = ([e["actor"], c] if c != e["actor"] else [e["actor"]])
            e2["exclude_from_edges"] = kind in ("group", "self")
            if multi:
                e2["multi_recipient"] = True
                e2["co_recipients"] = [x for x in cids if x != c]
                if exts:
                    e2["co_recipients"] = e2["co_recipients"] + ["external:" + x for x in exts]
            out.append(e2)
            if kind in ("hearer", "target"):
                stats["new_people"] += 1
                if multi:
                    stats["multi_recipient_edges"] += 1
            elif kind == "group":
                stats["new_group"] += 1
            elif kind == "self":
                stats["self"] += 1
        if exts:
            e2 = dict(base)
            e2["event_id"] = (e["event_id"] + "-EXT") if cids else e["event_id"]
            e2["recipient"] = ""
            e2["recipient_kind"] = "external"
            e2["recipient_rule"] = V31_RULE_EXTERNAL
            e2["recipient_confidence"] = "low"
            e2["recipient_surface"] = "、".join(exts)
            e2["needs_llm"] = False
            e2["llm_verdict"] = "fix"
            e2["llm_note"] = (f"{note}（名册外：{'、'.join(exts)}）" if note else
                              f"名册外：{'、'.join(exts)}")[:200]
            e2["hearer"] = ""
            e2["target"] = ""
            e2["participants"] = [e["actor"]]
            e2["exclude_from_edges"] = True
            if multi:
                e2["multi_recipient"] = True
                e2["co_recipients"] = list(cids)
            out.append(e2)
            stats["external"] += 1
    return out, stats


def apply_judgments_v32(events, judgments, name2cid):
    """v3.2 说话人/事件成立性全量复核应用（替代 v3.1 应用层）。

    判定文件（speaker_v32.jsonl，merge 已回填受话）：
        {"event_id", "valid": clear|invalid|unclear, "verdict": keep|fix,
         "actor": cid|__GROUP__|"", "actor_surface", "actor_external": [...],
         "recipients": [...], "external": [...], "note"}

    应用规则：
    - valid=invalid → 事件整体剔除（进 dropped 清单，不进入任何层）；
    - valid=unclear → 保守保留（needs_llm=True，confidence low）；
    - actor 修正：名册 cid → 更新 actor 与 participants；GROUP_ID → 群体施动
      （actor=__GROUP__，kind=group_actor，exclude_from_edges）；名册外 →
      actor_external=True（kind=external_actor，actor 置空，exclude_from_edges）；
    - 受话：与 v3.1 同口径（multi 拆边 / group / self / external / none）。
    """
    judg = {j["event_id"]: j for j in judgments}
    out, dropped = [], []
    stats = {
        "keep": 0, "fix": 0, "unclear": 0, "missing": 0, "dropped_invalid": 0,
        "fix_empty": 0, "external": 0, "new_people": 0, "new_group": 0,
        "self": 0, "multi_recipient_events": 0, "multi_recipient_edges": 0,
        "kept_none": 0, "actor_fixed": 0, "actor_group": 0, "actor_external": 0,
    }
    for e in events:
        j = judg.get(e["event_id"])
        if not j:
            stats["missing"] += 1
            out.append(e)
            continue
        valid = (j.get("valid") or "unclear").strip().lower()
        verdict = (j.get("verdict") or "").strip().lower()
        note = (j.get("note") or "")[:160]
        if valid == "invalid":
            dropped.append({
                "event_id": e["event_id"], "chapter": e.get("chapter"),
                "event_type": e.get("event_type"), "actor": e.get("actor"),
                "note": note,
            })
            stats["dropped_invalid"] += 1
            continue
        base = dict(e)
        base["review_layer"] = "llm_v32"
        base["source_event_id"] = e.get("source_event_id") or e["event_id"]
        base["speaker_valid"] = valid

        # ---- 施动者修正 ----
        actor = j.get("actor") or ""
        actor_ext = j.get("actor_external") or []
        if actor == GROUP_ID:
            base["actor"] = GROUP_ID
            base["actor_surface"] = j.get("actor_surface") or GROUP_NAME
            base["actor_group"] = True
            base["participants"] = [e["actor"]]
            base["exclude_from_edges"] = True
            base["needs_llm"] = False
            base["llm_verdict"] = "fix" if verdict == "fix" else "keep"
            base["llm_note"] = note
            base["recipient"] = ""
            base["recipient_kind"] = "group_actor"
            base["recipient_rule"] = "llm_v32_group_actor"
            base["hearer"] = ""
            base["target"] = ""
            out.append(base)
            stats["actor_group"] += 1
            continue
        if actor_ext and not actor:
            base["actor_external"] = True
            base["actor_surface"] = j.get("actor_surface") or "、".join(actor_ext)
            base["actor"] = ""
            base["participants"] = [e["actor"]]
            base["exclude_from_edges"] = True
            base["needs_llm"] = False
            base["llm_verdict"] = "fix" if verdict == "fix" else "keep"
            base["llm_note"] = note
            base["recipient"] = ""
            base["recipient_kind"] = "external_actor"
            base["recipient_rule"] = "llm_v32_external_actor"
            base["hearer"] = ""
            base["target"] = ""
            out.append(base)
            stats["actor_external"] += 1
            continue
        if actor and actor != e["actor"]:
            base["actor_fixed_from"] = e["actor"]
            base["actor"] = actor
            stats["actor_fixed"] += 1

        # ---- 受话应用（v3.1 同口径；merge 已回填） ----
        if valid == "unclear" and verdict != "fix":
            e2 = dict(base)
            e2["needs_llm"] = True
            e2["recipient"] = ""
            e2["recipient_kind"] = "none"
            e2["recipient_rule"] = V31_RULE_UNCLEAR
            e2["recipient_confidence"] = "low"
            e2["hearer"] = ""
            e2["target"] = ""
            e2["participants"] = [base["actor"]]
            e2["exclude_from_edges"] = True
            e2["llm_verdict"] = "unclear"
            e2["llm_note"] = note
            out.append(e2)
            stats["unclear"] += 1
            continue
        if verdict == "keep":
            # keep = 说话人与受话均维持 v3.1 判定；merge 已把 v3.1 受话回填进
            # 判定文件，故必须走统一受话应用路径（不能保留规则层受话）。
            pass

        cids, exts = _v31_resolve_targets(
            j.get("recipients") or [], j.get("external") or [], name2cid)
        rule_label = "llm_keep" if verdict == "keep" else "llm_fix"
        if not cids and not exts:
            e2 = dict(base)
            e2["recipient"] = ""
            e2["recipient_kind"] = "none"
            e2["hearer"] = ""
            e2["target"] = ""
            e2["participants"] = [base["actor"]]
            e2["exclude_from_edges"] = True
            if verdict == "keep":
                # v3.1 确认无受话：保留判定，不是待解决
                e2["needs_llm"] = False
                e2["recipient_rule"] = rule_label
                e2["recipient_confidence"] = "high"
                e2["llm_verdict"] = "keep"
                stats["kept_none"] += 1
            elif "無受話" in note or "无受话" in note:
                # 定向补判轮明确判定「无受话」：确认 none，不是待解决
                e2["needs_llm"] = False
                e2["recipient_rule"] = rule_label
                e2["recipient_confidence"] = "high"
                e2["llm_verdict"] = "fix"
                stats["kept_none"] += 1
            else:
                e2["needs_llm"] = True
                e2["recipient_rule"] = V31_RULE_FIX_EMPTY
                e2["recipient_confidence"] = "low"
                e2["llm_verdict"] = "fix"
                stats["fix_empty"] += 1
                stats["unclear"] += 1
            e2["llm_note"] = note
            out.append(e2)
            stats["keep" if verdict == "keep" else "fix"] += 1
            continue

        stats["keep" if verdict == "keep" else "fix"] += 1
        n_targets = len(cids) + (1 if exts else 0)
        multi = n_targets > 1
        if len(cids) > 1:
            stats["multi_recipient_events"] += 1
        for i, c in enumerate(cids):
            e2 = dict(base)
            e2["event_id"] = e["event_id"] if i == 0 else f"{e['event_id']}-L{i}"
            kind = _v31_kind(base["actor"], c, e["event_type"])
            e2["recipient"] = c
            e2["recipient_kind"] = kind
            e2["recipient_rule"] = rule_label
            e2["recipient_confidence"] = "high"
            e2["needs_llm"] = False
            e2["llm_verdict"] = verdict
            e2["llm_note"] = note
            e2["hearer"] = c if kind == "hearer" else ""
            e2["target"] = c if kind in ("target", "group") else ""
            e2["participants"] = ([base["actor"], c] if c != base["actor"]
                                  else [base["actor"]])
            e2["exclude_from_edges"] = kind in ("group", "self")
            if multi:
                e2["multi_recipient"] = True
                e2["co_recipients"] = [x for x in cids if x != c]
                if exts:
                    e2["co_recipients"] = e2["co_recipients"] + ["external:" + x for x in exts]
            out.append(e2)
            if kind in ("hearer", "target"):
                stats["new_people"] += 1
                if multi:
                    stats["multi_recipient_edges"] += 1
            elif kind == "group":
                stats["new_group"] += 1
            elif kind == "self":
                stats["self"] += 1
        if exts:
            e2 = dict(base)
            e2["event_id"] = (e["event_id"] + "-EXT") if cids else e["event_id"]
            e2["recipient"] = ""
            e2["recipient_kind"] = "external"
            e2["recipient_rule"] = V31_RULE_EXTERNAL
            e2["recipient_confidence"] = "low"
            e2["recipient_surface"] = "、".join(exts)
            e2["needs_llm"] = False
            e2["llm_verdict"] = verdict
            e2["llm_note"] = (f"{note}（名册外：{'、'.join(exts)}）" if note else
                              f"名册外：{'、'.join(exts)}")[:200]
            e2["hearer"] = ""
            e2["target"] = ""
            e2["participants"] = [base["actor"]]
            e2["exclude_from_edges"] = True
            if multi:
                e2["multi_recipient"] = True
                e2["co_recipients"] = list(cids)
            out.append(e2)
            stats["external"] += 1
    return out, stats, dropped
