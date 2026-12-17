# -*- coding: utf-8 -*-
"""LLM 边极性判定（#63 第二层）：修正「冲突事件 ≠ 关系敌对」。

从 v3.2 终审层聚合出人物对，选：全部含冲突事件的对 + 正事件数 top 30 的纯正对
（约 110 对）。每条给出类型统计与抽样证据（全部冲突引语 + 最多 8 条正事件引语
按回目均匀抽样），LLM 读证据判该对关系极性：

  友好 / 敌对 / 中性 / 复杂（亦敌亦友等）

输出 data/wide/annotation/edge_polarity_batches/prompt_N.txt ← out_N.json；
merge → data/wide/annotation/edge_polarity.jsonl + 合并报告；
apply → 回写 signed_edges.csv 新增 llm_polarity 列 + signed_summary 更新。

用法：
  python -X utf8 scripts/34_edge_polarity.py build
  python -X utf8 scripts/34_edge_polarity.py merge
  python -X utf8 scripts/34_edge_polarity.py apply
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, RESULTS, read_jsonl, write_jsonl, write_csv, write_json  # noqa: E402
from lib_recipient_eval import load_name_map, strip_quote  # noqa: E402

ANN = DATA / "wide" / "annotation"
BATCH_DIR = ANN / "edge_polarity_batches"
MANIFEST = ANN / "edge_polarity_manifest.json"
JUDG = ANN / "edge_polarity.jsonl"
REPORT = RESULTS / "wide" / "signed_network" / "edge_polarity_merge_report.json"
BUDGET = 40000
POS_TYPES = {"對話", "贈予/傳話", "贈予·傳話", "幫助/合作"}
NEG_TYPES = {"衝突"}
N_TOP_POS = 30
MAX_POS_QUOTES = 8


def edge_eligible(e):
    if e.get("exclude_from_edges"):
        return False
    if e.get("recipient_kind") not in ("hearer", "target"):
        return False
    p = e.get("participants") or []
    return len(p) == 2 and p[0] != p[1]


PROMPT_HEAD = (
    "你是《红楼梦》前八十回的人物关系标注员。输入是一组人物对，每对给出该对"
    "二人之间的全部互动统计与抽样证据（回目、事件类型、原文引语）。任务：读证据，"
    "判断二人关系的极性。\n\n"
    "【判定规则】\n"
    "极性四选一：\n"
    "  友好 = 互动以亲近/关心/合作/善意为主，无实质敌意；\n"
    "  敌对 = 互动以冲突/争斗/算计/恶意为主；\n"
    "  中性 = 礼节性/事务性往来，无明显情感倾向；\n"
    "  复杂 = 友好与敌对并存、或关系存在明显阶段性/表面与内里不一（如钗黛、凤琏）。\n"
    "注意：冲突事件不必然等于关系敌对（亲密者争吵常见）；对话次数多不必然等于"
    "友好（事务对话、争吵也计入对话）。要结合引语内容与二人身份关系判断。\n"
    "每个输入 id 必须出现且只出现一次。\n\n"
    "【输出要求】\n"
    "只输出一个 JSON 数组，不要 markdown 代码块，不要任何解释。每个输入对一个元素：\n"
    '{"id":"baoyu|lin-daiyu","极性":"复杂","note":"不超过30字"}\n\n'
)


def load_pairs():
    events = read_jsonl(DATA / "wide" / "events_wide_final.jsonl")
    pos, neg = defaultdict(int), defaultdict(int)
    ev_by_pair = defaultdict(list)
    for e in events:
        if not edge_eligible(e):
            continue
        a, b = sorted(e["participants"])
        if e["event_type"] in NEG_TYPES:
            neg[(a, b)] += 1
        elif e["event_type"] in POS_TYPES:
            pos[(a, b)] += 1
        ev_by_pair[(a, b)].append(e)
    pairs = sorted(set(pos) | set(neg))
    sel = {p for p in pairs if neg[p] > 0}
    top_pos = [p for p in pairs if not neg[p]]
    top_pos.sort(key=lambda p: -pos[p])
    sel |= set(top_pos[:N_TOP_POS])
    sel = sorted(sel, key=lambda p: -(pos[p] + neg[p]))
    return pos, neg, ev_by_pair, sel


def build():
    pos, neg, ev_by_pair, sel = load_pairs()
    _, cid2name = load_name_map()
    payload = []
    for (a, b) in sel:
        evs = sorted(ev_by_pair[(a, b)], key=lambda e: e["chapter"])
        neg_evs = [e for e in evs if e["event_type"] in NEG_TYPES]
        pos_evs = [e for e in evs if e["event_type"] in POS_TYPES]
        # 正事件按回目均匀抽样
        quotes = [{
            "回": e["chapter"], "类型": e["event_type"],
            "原文": strip_quote(e.get("quote_text", ""))[:120],
        } for e in neg_evs]
        if len(pos_evs) > MAX_POS_QUOTES:
            step = len(pos_evs) / MAX_POS_QUOTES
            pick = [pos_evs[int(i * step)] for i in range(MAX_POS_QUOTES)]
        else:
            pick = pos_evs
        quotes += [{
            "回": e["chapter"], "类型": e["event_type"],
            "原文": strip_quote(e.get("quote_text", ""))[:120],
        } for e in pick]
        stats = " / ".join(
            f"{t} {sum(1 for e in evs if e['event_type'] == t)}"
            for t in ("對話", "衝突", "贈予/傳話", "幫助/合作")
            if any(e["event_type"] == t for e in evs)) or "（无统计）"
        payload.append({
            "id": f"{a}|{b}",
            "人物对": f"{cid2name.get(a, a)}—{cid2name.get(b, b)}",
            "统计": stats,
            "证据": quotes,
        })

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

    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    for old in list(BATCH_DIR.glob("prompt_*.txt")) + list(BATCH_DIR.glob("out_*.json")):
        old.unlink()
    manifest = {"budget": BUDGET, "n_pairs": len(payload), "batches": []}
    for i, chunk in enumerate(batches, start=1):
        prompt = PROMPT_HEAD + "【人物对】\n" + json.dumps(chunk, ensure_ascii=False, indent=0)
        f = BATCH_DIR / f"prompt_{i}.txt"
        f.write_text(prompt, encoding="utf-8")
        manifest["batches"].append({
            "batch": i, "prompt": f.name, "out": f"out_{i}.json",
            "n_pairs": len(chunk), "prompt_chars": len(prompt),
            "pair_ids": [x["id"] for x in chunk],
        })
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print("pairs:", len(payload), "batches:", len(batches))
    print("prompt chars max:", max(b["prompt_chars"] for b in manifest["batches"]))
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
    pos, neg, _, sel = load_pairs()
    valid_ids = {f"{a}|{b}" for (a, b) in sel}
    outs, dup, extra, bad_files = {}, [], [], []
    for f in sorted(BATCH_DIR.glob("out_*.json"), key=lambda p: int(p.stem.split("_")[-1])):
        try:
            arr = _parse_out(f)
        except Exception as exc:  # noqa: BLE001
            bad_files.append((f.name, str(exc)))
            continue
        for x in arr:
            if not isinstance(x, dict) or not x.get("id"):
                continue
            pid = str(x["id"]).strip()
            if pid not in valid_ids:
                extra.append(pid)
                continue
            if pid in outs:
                dup.append(pid)
            pol = str(x.get("极性") or x.get("polarity") or "").strip()
            outs[pid] = {
                "pair_id": pid,
                "polarity": pol if pol in ("友好", "敌对", "中性", "复杂") else "中性",
                "note": str(x.get("note") or "")[:160],
            }
    missing = [pid for pid in sorted(valid_ids) if pid not in outs]
    with open(JUDG, "w", encoding="utf-8") as fh:
        for pid in sorted(valid_ids):
            if pid in outs:
                fh.write(json.dumps(outs[pid], ensure_ascii=False) + "\n")
    rep = {
        "n_pairs": len(valid_ids), "n_judged": len(outs),
        "n_missing": len(missing), "missing_ids": missing[:30],
        "n_duplicates": len(dup), "n_extra": len(extra), "bad_files": bad_files,
        "polarity_counts": {k: sum(1 for v in outs.values() if v["polarity"] == k)
                            for k in ("友好", "敌对", "中性", "复杂")},
    }
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:2000])
    if missing:
        print("MISSING:", missing[:20])


def apply():
    judg = {}
    if JUDG.exists():
        judg = {x["pair_id"]: x for x in read_jsonl(JUDG)}
    import csv
    csv_path = RESULTS / "wide" / "signed_network" / "signed_edges.csv"
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        pid = f"{r['source']}|{r['target']}"
        j = judg.get(pid)
        r["llm_polarity"] = j["polarity"] if j else ""
        r["llm_note"] = j["note"] if j else ""
    write_csv(csv_path, rows, list(rows[0].keys()))
    from collections import Counter
    cnt = Counter(r["llm_polarity"] for r in rows if r.get("llm_polarity"))
    print("polarity applied:", dict(cnt), "of", len(rows), "rows")


def analyze():
    """LLM 极性层 vs 规则符号层一致性 + LLM 极化子图 Heider 平衡。"""
    import csv
    import itertools
    import networkx as nx

    csv_path = RESULTS / "wide" / "signed_network" / "signed_edges.csv"
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    g_rule, g_llm = nx.Graph(), nx.Graph()
    for r in rows:
        a, b = r["source"], r["target"]
        g_rule.add_edge(a, b, sign=int(r["sign"]))
        p = r["llm_polarity"]
        if p in ("友好", "敌对"):
            g_llm.add_edge(a, b, sign=1 if p == "友好" else -1)

    # ---- 1. 规则符号 vs LLM 极性 ----
    two_way = {"友好": 1, "敌对": -1, "中性": 0, "复杂": 2}
    agree = ambs = neu = 0
    conf = {"+": Counter(), "-": Counter()}
    for r in rows:
        p = r["llm_polarity"]
        if not p:
            continue
        s = "+" if int(r["sign"]) == 1 else "-"
        conf[s][p] += 1
        tw = two_way[p]
        if tw == 2:
            ambs += 1
        elif tw == 0:
            neu += 1
        elif tw == int(r["sign"]):
            agree += 1
    n_judged = sum(sum(c.values()) for c in conf.values())
    n_2way = sum(conf[k]["友好"] + conf[k]["敌对"] for k in conf)
    # 复杂率：混合事件对 vs 纯事件对
    mixed_c, pure_c = Counter(), Counter()
    for r in rows:
        p = r["llm_polarity"]
        if not p:
            continue
        key = "mixed" if r["mixed"] == "1" else "pure"
        (mixed_c if key == "mixed" else pure_c)[p] += 1

    # ---- 2. LLM 极化子图 Heider 平衡 vs 同三角规则层 ----
    def balance_frac(g, rule_src):
        bal = unbal = 0
        unbal_types = Counter()
        for t in nx.enumerate_all_cliques(g):
            if len(t) != 3:
                continue
            if not rule_src.has_edge(t[0], t[1]) or not rule_src.has_edge(t[1], t[2]) \
                    or not rule_src.has_edge(t[0], t[2]):
                continue
            s1 = g[t[0]][t[1]]["sign"] if g is not rule_src else rule_src[t[0]][t[1]]["sign"]
            s2 = g[t[1]][t[2]]["sign"]
            s3 = g[t[0]][t[2]]["sign"]
            if s1 * s2 * s3 > 0:
                bal += 1
            else:
                unbal += 1
                unbal_types["+".join("1" if x > 0 else "0" for x in (s1, s2, s3))] += 1
        tot = bal + unbal
        return bal, unbal, tot, unbal_types

    tri_set = set()
    for t in nx.enumerate_all_cliques(g_llm):
        if len(t) == 3:
            tri_set.add(tuple(sorted(t)))
    # 规则层在相同三角集上
    g_sub = nx.Graph()
    for (a, b, c) in tri_set:
        g_sub.add_edge(a, b, sign=g_rule[a][b]["sign"])
        g_sub.add_edge(a, c, sign=g_rule[a][c]["sign"])
        g_sub.add_edge(b, c, sign=g_rule[b][c]["sign"])
    llm_bal, llm_unbal, llm_tot, llm_types = balance_frac(g_llm, g_rule)
    rul_bal, rul_unbal, rul_tot, rul_types = balance_frac(g_sub, g_sub)

    # ---- 3. 敌对/复杂 Top 名单 ----
    foe = sorted([r for r in rows if r["llm_polarity"] == "敌对"],
                 key=lambda r: -(int(r["pos_events"]) + int(r["neg_events"])))
    foe_list = [{"pair": f"{r['source_name']}—{r['target_name']}",
                 "pos": int(r["pos_events"]), "neg": int(r["neg_events"]),
                 "note": r["llm_note"]} for r in foe]
    complex_list = [{"pair": f"{r['source_name']}—{r['target_name']}",
                     "pos": int(r["pos_events"]), "neg": int(r["neg_events"]),
                     "note": r["llm_note"]} for r in rows
                    if r["llm_polarity"] == "复杂"]
    rev = [{"pair": f"{r['source_name']}—{r['target_name']}",
            "rule_sign": int(r["sign"]), "llm": r["llm_polarity"],
            "pos": int(r["pos_events"]), "neg": int(r["neg_events"]),
            "note": r["llm_note"]}
           for r in rows if r["llm_polarity"] in ("友好", "敌对")
           and two_way[r["llm_polarity"]] != int(r["sign"])]

    rep = {
        "n_edges": len(rows), "n_llm_judged": n_judged,
        "agreement_2way": round(agree / n_2way, 4) if n_2way else None,
        "n_2way_judged": n_2way,
        "n_complex": ambs, "n_neutral": neu,
        "confusion_rule_sign_by_llm": {k: dict(v) for k, v in conf.items()},
        "complex_rate_by_mixedness": {
            "mixed_pairs": {
                "n": sum(mixed_c.values()),
                "rate_complex": round(mixed_c["复杂"] / sum(mixed_c.values()), 4)
                if sum(mixed_c.values()) else None,
            },
            "pure_pairs": {
                "n": sum(pure_c.values()),
                "rate_complex": round(pure_c["复杂"] / sum(pure_c.values()), 4)
                if sum(pure_c.values()) else None,
            },
        },
        "heider_llm_subgraph": {
            "n_triangles": llm_tot,
            "balanced": llm_bal, "unbalanced": llm_unbal,
            "frac_balanced": round(llm_bal / llm_tot, 4) if llm_tot else None,
            "unbalanced_types": dict(llm_types),
        },
        "heider_rule_same_triangles": {
            "n_triangles": rul_tot,
            "balanced": rul_bal, "unbalanced": rul_unbal,
            "frac_balanced": round(rul_bal / rul_tot, 4) if rul_tot else None,
            "unbalanced_types": dict(rul_types),
        },
        "foe_pairs_llm": foe_list,
        "complex_pairs_llm": complex_list,
        "llm_rule_disagreements": rev,
    }
    out = RESULTS / "wide" / "signed_network" / "polarity_summary.json"
    write_json(out, rep)
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:4000])
    print("->", out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    {"build": build, "merge": merge, "apply": apply, "analyze": analyze}[cmd]()
