# -*- coding: utf-8 -*-
"""阶段A：语料审计与文本单位切分

输入：corpus/正文/正文_八十回.jsonl、corpus/zhipi_extracted.jsonl、corpus/zhipi_normalized.jsonl
输出：
  data/corpus_manifest.csv
  data/text_units.jsonl        （正文段落单位 + 人物提及 + 出场机会量）
  data/comment_units.jsonl     （脂批单元 + 人物提及 + 正文锚点定位）
  data/comment_incidence.csv   （人物—批语关联，长表）
  data/audit/comment_split_sample.csv
  results/stage_a_summary.json
"""
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import (  # noqa: E402
    PROJECT_ZW, PROJECT_ZIPI, PROJECT_ZIPI_NORM, DATA, AUDIT, RESULTS,
    RANDOM_SEED, chapter_to_int, load_characters, build_matcher, match_text,
    read_jsonl, write_jsonl, write_csv, write_json, log_experiment,
)


def main():
    chars = load_characters()
    matcher = build_matcher(chars)
    simp2cid = {c["name_simp"]: c["cid"] for c in chars}
    cid2name = {c["cid"]: c["name_trad"] for c in chars}

    # ---------------- 正文 ----------------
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
    write_jsonl(DATA / "text_units.jsonl", units)

    # 出场机会量
    app_units = Counter()
    app_chaps = defaultdict(set)
    for u in units:
        for cid in u["mentions"]:
            app_units[cid] += 1
            app_chaps[cid].add(u["chapter"])

    # ---------------- 脂批 ----------------
    zhipi = read_jsonl(PROJECT_ZIPI)
    excluded_corrigenda = [z for z in zhipi if "校记" in z["version"]]
    zhipi = [z for z in zhipi if "校记" not in z["version"]]

    # 批语内人物提及 + 锚点定位
    comment_units, incidence = [], []
    anchor_located = 0
    for z in zhipi:
        ch = chapter_to_int(z["chapter"])
        _, agg = match_text(z["comment"], matcher, layer="comment")
        # 锚点定位：用锚点前缀在该回段落中做包含匹配（10/8/6字逐级放宽）
        anchor = (z.get("anchor_text") or "").strip()
        anchor_uid, anchor_len = "", 0
        if anchor:
            for L in (15, 10, 8, 6):
                probe = anchor[:L]
                if len(probe) < 4:
                    continue
                hit = next((u["unit_id"] for u in chapter_units.get(ch, [])
                            if probe in u["text"]), None)
                if hit:
                    anchor_uid, anchor_len = hit, L
                    break
        if anchor_uid:
            anchor_located += 1
        cu = {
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
        }
        comment_units.append(cu)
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
    write_jsonl(DATA / "comment_units.jsonl", comment_units)
    write_csv(DATA / "comment_incidence.csv", incidence,
              ["comment_id", "character_id", "character", "chapter",
               "surface_forms", "mention_count", "confirm"])

    # ---------------- 与 LLM 预标注的一致性（限定本项目30人，简体名） ----------------
    norm = {r["id"]: r for r in read_jsonl(PROJECT_ZIPI_NORM)}
    jac_num = jac_den = 0
    exact = both_empty = compared = llm_only = rule_only = 0
    for cu in comment_units:
        n = norm.get(cu["comment_id"])
        if not n:
            continue
        llm_raw = n.get("characters") or []
        llm_set = {simp2cid[x] for x in llm_raw if x in simp2cid}
        rule_set = set(cu["mentions"])
        compared += 1
        if not llm_set and not rule_set:
            both_empty += 1
            continue
        inter = len(llm_set & rule_set)
        union = len(llm_set | rule_set)
        jac_num += inter
        jac_den += union
        if llm_set == rule_set:
            exact += 1
        llm_only += len(llm_set - rule_set)
        rule_only += len(rule_set - llm_set)

    # ---------------- 批语切分抽样（人工核验用） ----------------
    rng = random.Random(RANDOM_SEED)
    strata = defaultdict(list)
    for cu in comment_units:
        pos = cu["position"]
        key = pos if pos in ("侧批", "双行夹批", "眉批", "回前总批") else "其他"
        strata[key].append(cu)
    sample = []
    for key in ("侧批", "双行夹批", "眉批", "回前总批", "其他"):
        pool = strata.get(key, [])
        k = min(7 if key != "其他" else 4, len(pool))
        sample += rng.sample(pool, k)
    sample.sort(key=lambda x: (x["chapter"], x["comment_id"]))
    sample_rows = [{
        "comment_id": c["comment_id"], "chapter": c["chapter"],
        "version": c["version"], "position": c["position"],
        "comment": c["comment"], "anchor_text": c["anchor_text"][:60],
        "n_mentions_rule": len(c["mentions"]), "verdict": "", "note": "",
    } for c in sample]
    write_csv(AUDIT / "comment_split_sample.csv", sample_rows,
              ["comment_id", "chapter", "version", "position", "comment",
               "anchor_text", "n_mentions_rule", "verdict", "note"])

    # ---------------- manifest 与摘要 ----------------
    manifest = [
        {
            "source_id": "zw_wikisource_80",
            "corpus": "正文",
            "version": "维基文库《紅樓夢》前八十回（庚辰本底本，繁体）",
            "chapters": "1-80 连续",
            "format": "JSONL(每回一行)",
            "encoding": "UTF-8",
            "units": f"{len(units)}段落",
            "notes": "第59/67回为维基文库配入文本；第67回列藏本无脂批；校注38条另存",
        },
        {
            "source_id": "zp_wikisource_hebi",
            "corpus": "脂批",
            "version": "维基文库《脂砚斋重评石头记》庚辰/己卯/甲戌合璧（繁体）",
            "chapters": "覆盖78回（缺第59、67回批语）",
            "format": "JSONL(每条批语一行)",
            "encoding": "UTF-8",
            "units": f"{len(zhipi)}条（已排除校记{len(excluded_corrigenda)}条）",
            "notes": "锚点254条为空；重复文本117份留存并记录；多数批语无批者署名",
        },
    ]
    write_csv(DATA / "corpus_manifest.csv", manifest,
              ["source_id", "corpus", "version", "chapters", "format",
               "encoding", "units", "notes"])

    summary = {
        "n_chapters": len(zw),
        "n_text_units": len(units),
        "n_text_chars": sum(u["n_chars"] for u in units),
        "n_comment_units": len(comment_units),
        "n_corrigenda_excluded": len(excluded_corrigenda),
        "comment_versions": dict(Counter(c["version"] for c in comment_units)),
        "comment_positions": dict(Counter(c["position"] for c in comment_units)),
        "n_comments_with_anchor": sum(1 for c in comment_units if c["anchor_text"]),
        "n_anchor_located": anchor_located,
        "n_comments_with_mentions": sum(1 for c in comment_units if c["mentions"]),
        "n_incidence_edges": len(incidence),
        "characters_in_narrative": {cid: {"units": app_units[cid],
                                          "chapters": len(app_chaps[cid])}
                                    for cid in cid2name},
        "llm_agreement_30chars": {
            "compared_comments": compared,
            "both_empty": both_empty,
            "exact_match": exact,
            "micro_jaccard": round(jac_num / jac_den, 4) if jac_den else None,
            "llm_only_mentions": llm_only,
            "rule_only_mentions": rule_only,
        },
        "seed": RANDOM_SEED,
    }
    write_json(RESULTS / "stage_a_summary.json", summary)
    log_experiment("01_stage_a_units.py", "A",
                   {"seed": RANDOM_SEED, "n_characters": len(chars)},
                   len(units) + len(comment_units),
                   "阶段A：语料审计与单位切分")

    print("正文单位:", len(units), "| 批语单元:", len(comment_units),
          "| incidence:", len(incidence), "| 锚点定位:", anchor_located)
    print("LLM一致性(30人):", summary["llm_agreement_30chars"])


if __name__ == "__main__":
    main()
