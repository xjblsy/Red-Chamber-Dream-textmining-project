# -*- coding: utf-8 -*-
"""受话人 v3 规则层回归测试。

覆盖 2026-12-14 审计暴露的固定案例：
- 引语之后的叙述标记不得倒灌为受话（「請妙玉」「與林姑娘」泄漏）；
- 呼语、群体受话、群体代词、回合栈；
- 相邻并列人名（无连接词）；
- 自指、处置式、被动式、群体动作对象。

运行：python -m pytest tests/test_recipient.py -q
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from lib_honglou import DATA, build_matcher, load_characters, match_text  # noqa: E402
from recipient_rules import GROUP_ID, decide_dialogue, decide_typed, detect_joint_people  # noqa: E402

QUOTE_RE = re.compile(r"「[^「」]*」|“[^“”]*”|『[^『』]*』")

CHARS = load_characters(DATA / "wide" / "characters_wide.csv")
MATCHER = build_matcher(CHARS)


def spans_of(sent):
    return match_text(sent, MATCHER, layer="narrative")[0]


def quotes_of(sent):
    return [(m.start(), m.end()) for m in QUOTE_RE.finditer(sent)]


def dialog(sent, quote_key, speaker, turns=(), sent_start=0, para_cids=None):
    quotes = quotes_of(sent)
    hit = [(qs, qe) for qs, qe in quotes if quote_key in sent[qs:qe]]
    assert len(hit) == 1, f"quote_key 命中 {len(hit)} 条引语"
    qs, qe = hit[0]
    sp = spans_of(sent)
    if para_cids is None:
        para_cids = sorted({s[0] for s in sp})
    return decide_dialogue(sent, qs, qe, sp, speaker, para_cids, list(turns),
                           sent, sent_start, 1, (), tuple(quotes))


def typed(sent, verb, speaker=None):
    pos = sent.index(verb)
    sp = spans_of(sent)
    paras = sorted({s[0] for s in sp})
    return decide_typed(sent, verb, pos, sp, speaker, paras, quotes_of(sent),
                        sent, 0, sp)


# ---------------- 引语后叙述泄漏（v3 修复点） ----------------

def test_after_quote_marker_does_not_leak_miaoyu():
    sent = ("林之孝家的回道：“請他，他說‘侯門公府，必以貴勢壓人，我再不去的。’”"
            "王夫人笑道：“他既是官宦小姐，自然驕傲些，就下個帖子請他何妨。”"
            "林之孝家的答應了出去，命書啟黃公寫請帖去請妙玉。")
    dec = dialog(sent, "他既是官宦小姐", "wangfuren")
    assert "miaoyu" not in dec["recipients"]


def test_after_quote_marker_does_not_leak_daiyu():
    sent = ("「寶姐姐在家作什麼呢？怎麼這幾日也不過這邊來？」周瑞家的道："
            "「身上不大好呢。」寶玉聽了，便和丫頭說：「誰去瞧瞧？只說我與林姑娘"
            "打發了來請姨太太姐姐安。」")
    dec = dialog(sent, "身上不大好呢", "zhouruijia")
    assert "daiyu" not in dec["recipients"]


def test_after_quote_call_marker_does_not_leak_xifeng():
    sent = ("只見王夫人房內的丫頭來說：“舅太太來了，請奶奶姑娘們出去呢。”"
            "李宮裁聽了，連忙叫著鳳姐等走了。")
    dec = dialog(sent, "舅太太來了", "liwan")
    assert "xifeng" not in dec["recipients"]


# ---------------- 呼语 / 群体 ----------------

def test_vocative_daiyu():
    sent = "寶玉道：“我也不能出去，你們好歹別叫舅母進來。”又道：“林妹妹，你先略站一站，我說一句話。”"
    dec = dialog(sent, "林妹妹", "baoyu")
    assert dec["recipients"] == ["daiyu"]
    assert dec["rule"] == "vocative"
    assert dec["confidence"] == "high"


def test_group_vocative_returns_group_node():
    sent = "鳳姐笑道：「眾位，聽真：我可要說一句話。」"
    dec = dialog(sent, "眾位", "xifeng")
    assert dec["recipients"] == [GROUP_ID]
    assert dec["kind"] == "group"


def test_group_explicit_tell_everyone():
    sent = "又告訴眾人道：“你們說我回了半日的話，太太把二百年頭里的事都想起來問我。”"
    dec = dialog(sent, "你們說我回了半日", "xifeng")
    assert dec["recipients"] == [GROUP_ID]
    assert dec["rule"] == "group_explicit"


def test_group_pronoun_flagged_for_llm():
    sent = "寶玉道：“我也不能出去，你們好歹別叫舅母進來。”"
    dec = dialog(sent, "我也不能出去", "baoyu",
                 para_cids=["baoyu", "daiyu", "youshi"])
    assert dec["recipients"] == [GROUP_ID]
    assert dec["needs_llm"] is True


def test_unique_partner():
    sent = "襲人笑道：“你放心，他已經好了。”"
    dec = dialog(sent, "你放心", "xiren", para_cids=["xiren", "baoyu"])
    assert dec["recipients"] == ["baoyu"]
    assert dec["rule"] == "unique_partner"


# ---------------- 回合栈 ----------------

def test_turn_respond_uses_previous_speaker():
    sent = "襲人笑道：「你且站住。」晴雯冷笑道：「我偏不站住。」"
    q2 = [q for q in quotes_of(sent) if "我偏不站住" in sent[q[0]:q[1]]][0]
    turns = [{"speaker": "xiren", "recipient": "", "quote_end": q2[0] - 1,
              "sentence_idx": 1, "question": False, "quote": ""}]
    dec = dialog(sent, "我偏不站住", "qingwen", turns=turns)
    assert dec["recipients"] == ["xiren"]
    assert dec["rule"] == "turn_prev_speaker"


def test_turn_stack_crowded_scene_flagged():
    sent = "賈母笑道：「你們都來瞧瞧。」鳳姐道：「你們都散了罷。」"
    q2 = [q for q in quotes_of(sent) if "你們都散了罷" in sent[q[0]:q[1]]][0]
    turns = [{"speaker": "jiamu", "recipient": GROUP_ID, "quote_end": q2[0] - 1,
              "sentence_idx": 1, "question": False, "quote": ""}]
    dec = dialog(sent, "你們都散了罷", "xifeng", turns=turns,
                 para_cids=["jiamu", "xifeng", "youshi", "tanchun"])
    assert dec["needs_llm"] is True


# ---------------- 并列人名 ----------------

def test_joint_adjacent_names_with_erren():
    sent = "獨賈璉賈蓉二人送出三日三夜方回。"
    vpos = sent.index("送出")
    joint = detect_joint_people(sent, vpos, spans_of(sent), [])
    assert joint is not None
    actor, co, _ = joint
    assert actor == "jialian" and co == ["jiarong"]


def test_joint_adjacent_names_with_deng():
    sent = "紫鵑雪雁等忙來解勸。"
    vpos = sent.index("解勸")
    joint = detect_joint_people(sent, vpos, spans_of(sent), [])
    assert joint is not None
    actor, co, _ = joint
    assert actor == "zijuan" and co == ["xueyan"]


def test_joint_names_with_connective():
    sent = "湘雲黛玉二人笑道：“原來為此。”"
    vpos = sent.index("笑道")
    joint = detect_joint_people(sent, vpos, spans_of(sent), [])
    assert joint is not None
    actor, co, _ = joint
    assert actor == "xiangyun" and co == ["daiyu"]


# ---------------- 叙述型动作对象 ----------------

def test_self_reference():
    sent = "興兒自己打了個嘴巴。"
    dec = typed(sent, "打了")
    assert dec["kind"] == "self"
    assert dec["actor"] == "xinger"
    assert dec["recipients"] == ["xinger"]


def test_ba_construction():
    sent = "王夫人把寶玉罵了一頓。"
    dec = typed(sent, "罵了")
    assert dec["kind"] == "target"
    assert dec["actor"] == "wangfuren"
    assert dec["recipients"] == ["baoyu"]


def test_passive():
    sent = "賈環被寶玉數落了幾句。"
    dec = typed(sent, "數落")
    assert dec["actor"] == "baoyu"
    assert dec["recipients"] == ["jiahuan"]
    assert dec["rule"] == "passive"


def test_group_target_transfer():
    sent = "鳳姐把花兒遞與眾人看了。"
    dec = typed(sent, "遞與", speaker="xifeng")
    assert dec["kind"] == "group"
    assert dec["recipients"] == [GROUP_ID]


def test_target_absent_flagged():
    sent = "寶玉看著晴雯麝月二人打點妥當，送去之後，晴雯麝月皆卸罷殘妝。"
    dec = typed(sent, "送去")
    assert dec["recipients"] == []
    assert dec["needs_llm"] is True


# ---------------- 200 条样本守门（产物存在时） ----------------

def test_sample200_regression_guardrail():
    import json
    root = Path(__file__).resolve().parents[1]
    p = root / "results" / "wide" / "annotation" / "recipient_eval_v3.json"
    if not p.exists():
        pytest.skip("先运行 scripts/25_eval_recipient.py")
    d = json.loads(p.read_text(encoding="utf-8"))["summary"]
    assert d["status_counts"].get("correct", 0) >= 100
    assert d["strict_accuracy"] >= 0.58
    assert d["selective_accuracy"] >= 0.72
    assert sum(d["status_counts"].values()) > 0
