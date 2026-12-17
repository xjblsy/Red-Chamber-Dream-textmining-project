# -*- coding: utf-8 -*-
"""P0 事件人工标注样本（200 条，分层随机，供双人独立标注）。

设计
----
- 总体：data/wide/events_wide.jsonl（前八十回宽口径 7,236 条事件）。
- 分层：事件类型 × 回目四段（1–20 / 21–40 / 41–60 / 61–80）。
- 配额：對話 100、衝突 45、贈予/傳話 35、幫助/合作 20，合计 200。
  类型内按层规模比例分配（最大余数法，每层至少 1 条）。
- 排除既有 46 条单标注审计样本（data/wide/audit/event_sample_wide.csv），
  使第二轮双人标注保持盲评，并可和第一轮结果分开报告。
- 每条记录给出抽样权重 weight = 层总体 / 层样本，用于加权精度估计。

输出
----
- data/wide/annotation/events_annot_200.json   标注工具内嵌数据
- data/wide/annotation/events_annot_200.csv    供快速浏览
- figures/annotation_events.html               单文件离线标注工具
"""
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    DATA, FIGURES, RANDOM_SEED, read_csv, read_jsonl, write_csv,
    write_json, split_sentences, log_experiment,
)

WIDE = DATA / "wide"
ANNOT = WIDE / "annotation"
ANNOT.mkdir(parents=True, exist_ok=True)

QUOTA = {"對話": 100, "衝突": 45, "贈予/傳話": 35, "幫助/合作": 20}
BANDS = [(1, 20), (21, 40), (41, 60), (61, 80)]
BAND_LABEL = ["第 1–20 回", "第 21–40 回", "第 41–60 回", "第 61–80 回"]
FIELDS = ["sample_id", "event_id", "chapter", "unit_id", "sentence_idx",
          "event_type", "subtype", "actor", "actor_name", "recipient",
          "recipient_name", "stratum", "weight", "evidence_text", "sentence",
          "paragraph"]


def band_index(ch):
    return min(3, max(0, (int(ch) - 1) // 20))


def allocate(total, sizes):
    """最大余数法按规模分配配额，每层至少 1（total >= 层数）。"""
    n = len(sizes)
    if total <= n:
        return [1 if i < total else 0 for i in range(n)]
    s = sum(sizes)
    raw = [total * x / s for x in sizes]
    base = [max(1, int(x)) for x in raw]
    while sum(base) > total:
        # 从超出份额最多且 >1 的层回退
        cand = max((i for i in range(n) if base[i] > 1),
                   key=lambda i: base[i] - raw[i])
        base[cand] -= 1
    rem = total - sum(base)
    order = sorted(range(n), key=lambda i: (raw[i] - int(raw[i])), reverse=True)
    for i in order:
        if rem <= 0:
            break
        base[i] += 1
        rem -= 1
    return base


def clip_para(para, sentence, limit=1400):
    s = " ".join(str(para or "").split())
    if len(s) <= limit:
        return s
    i = s.find(sentence[:40])
    if i < 0:
        return s[:limit] + "…"
    lo = max(0, i - (limit - len(sentence)) // 2)
    hi = min(len(s), lo + limit)
    lead = "…" if lo > 0 else ""
    tail = "…" if hi < len(s) else ""
    return lead + s[lo:hi] + tail


def rebuild_html(bundle: dict) -> None:
    template = (FIGURES / "annotation_events.template.html").read_text(encoding="utf-8")
    payload = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = template.replace("__ANNOT_DATA__", payload)
    out_html = FIGURES / "annotation_events.html"
    out_html.write_text(html, encoding="utf-8")
    print("wrote", out_html, f"({out_html.stat().st_size/1024:.0f} KB)")


def main():
    bundle_path = ANNOT / "events_annot_200.json"
    if bundle_path.exists():
        # 抽样一旦生成即冻结：重跑只重建 HTML，避免事件重编号后样本漂移。
        # 如需重新抽样，先删除 events_annot_200.json。
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
        print("keep frozen annotation sample:", bundle_path.name,
              f"({len(bundle['items'])} items); rebuild HTML only")
        rebuild_html(bundle)
        return

    events = read_jsonl(WIDE / "events_wide.jsonl")
    units = {u["unit_id"]: u for u in read_jsonl(WIDE / "text_units_wide.jsonl")}
    chars = read_csv(WIDE / "characters_wide.csv")
    cid2name = {c["character_id"]: c["name_trad"] for c in chars}
    audit_path = WIDE / "audit" / "event_sample_wide.csv"
    prior = {r["event_id"] for r in read_csv(audit_path)} if audit_path.exists() else set()

    # 分层帧：类型 × 回目段；先排除既有审计样本
    frames = defaultdict(list)
    pop_type = Counter()
    for ev in events:
        if ev["event_id"] in prior:
            continue
        t = ev["event_type"]
        b = band_index(ev["chapter"])
        frames[(t, b)].append(ev)
        pop_type[t] += 1

    rng = random.Random(RANDOM_SEED)
    sampled, design = [], []
    for t, quota in QUOTA.items():
        sizes = [len(frames[(t, b)]) for b in range(4)]
        alloc = allocate(quota, sizes)
        for b in range(4):
            pool = frames[(t, b)]
            k = min(alloc[b], len(pool))
            if k <= 0:
                continue
            picked = rng.sample(sorted(pool, key=lambda e: e["event_id"]), k)
            weight = len(pool) / k
            design.append({
                "event_type": t,
                "band": BAND_LABEL[b],
                "population": len(pool),
                "sample": k,
                "weight": round(weight, 2),
            })
            for ev in picked:
                unit = units.get(ev["unit_id"], {})
                sents = split_sentences(unit.get("text", "")) if unit else []
                si = int(ev.get("sentence_idx", 1))
                sentence = sents[si - 1] if 0 < si <= len(sents) else ev.get("evidence_text", "")
                sampled.append({
                    "event_id": ev["event_id"],
                    "chapter": int(ev["chapter"]),
                    "unit_id": ev["unit_id"],
                    "sentence_idx": si,
                    "event_type": t,
                    "subtype": ev.get("subtype", ""),
                    "actor": ev["actor"],
                    "actor_name": cid2name.get(ev["actor"], ev["actor"]),
                    "recipient": ev["recipient"],
                    "recipient_name": cid2name.get(ev["recipient"], ev["recipient"]),
                    "stratum": f"{t} × {BAND_LABEL[b]}",
                    "weight": round(weight, 2),
                    "evidence_text": ev.get("evidence_text", ""),
                    "sentence": sentence,
                    "paragraph": clip_para(unit.get("text", ""), sentence),
                })

    sampled.sort(key=lambda x: (x["chapter"], x["event_id"]))
    for i, row in enumerate(sampled, start=1):
        row["sample_id"] = f"S{i:03d}"

    meta = {
        "schema": "hlm-event-annotation/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "seed": RANDOM_SEED,
        "population_total": len(events),
        "population_by_type": dict(pop_type),
        "prior_audit_excluded": len(prior),
        "quota": QUOTA,
        "sample_total": len(sampled),
        "design": design,
        "protocol": [
            "事件成立：该句确实发生 actor 对 recipient 的一次互动，且说话人/受话人判断正确。",
            "說話人：优先取引语前最近的主语与说话动词；多人同段时不要被更早的人名带偏。",
            "受话人：必须是话语/动作的指向对象，而不是仅仅同场出现；群体受话时选主要对象，并在备注说明。",
            "类型：對話=中性交谈；衝突=责骂/争吵/威胁/动手；贈予/傳話=赠礼、传话、吩咐、回话；幫助/合作=帮助、安慰、照应。",
            "不确定：上下文不足以判断时选择“不确定”，不要勉强判对。",
        ],
    }
    bundle = {"meta": meta, "items": sampled,
              "chars": [{"id": c["character_id"], "name": c["name_trad"],
                         "tier": "core" if i < 30 else "ext"} for i, c in enumerate(chars)]}

    out_json = ANNOT / "events_annot_200.json"
    write_json(out_json, bundle)
    write_csv(ANNOT / "events_annot_200.csv",
              [{k: r[k] for k in FIELDS} for r in sampled], FIELDS)

    rebuild_html(bundle)
    log_experiment("15_build_annotation.py", "ANNOT",
                   {"seed": RANDOM_SEED, "quota": QUOTA, "exclude_prior": len(prior)},
                   len(sampled), "P0 事件标注样本：200 条分层随机，单文件 HTML")
    print("sampled:", len(sampled), "| population:", len(events), "| excluded prior:", len(prior))
    for t in QUOTA:
        n = sum(1 for r in sampled if r["event_type"] == t)
        print(f"  {t}: {n}")
    print("wrote", out_json)


if __name__ == "__main__":
    main()
