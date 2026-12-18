# -*- coding: utf-8 -*-
"""生成单文件多维分析页 figures/analysis_v2.html。

整合四个部分：
- 关系强度 v3.1（受话判定层全量 LLM 读原文复核 + 统一口径；results/wide/relation_model/）
- 后四十回独立对照（results/continuation/）
- 脂批版本/批型/回目带分层（results/wide/comment_layers/）
- 外部研究参照（报告/外部研究对照_理论支撑.md）

所有数据裁剪后内嵌，页面离线可用。
"""
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
REL_DIR = RESULTS / "wide" / "relation_model"
CONT_DIR = RESULTS / "continuation"
LAYER_DIR = RESULTS / "wide" / "comment_layers"


def read_csv(path):
    with open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def fnum(x, d=2):
    return round(float(x), d)


def inum(x):
    return int(float(x))


def community_title(members):
    s = set(members)
    if "賈寶玉" in s and "襲人" in s:
        return "怡紅院與近侍"
    if "林黛玉" in s and "薛寶釵" in s:
        return "大觀園女兒與薛家" if "薛蟠" in s else "大觀園女兒"
    if "王熙鳳" in s and "賈母" in s:
        return "榮府內務與長輩"
    if "王熙鳳" in s and "賈璉" in s:
        return "寧府與管家"
    if "賈政" in s and "賈環" in s:
        return "榮府宗法與外官"
    if "薛蟠" in s:
        return "薛家與外路"
    if "劉姥姥" in s:
        return "鄉鄰與僕役"
    return "單例" if len(members) == 1 else "其他"


def cont_community_title(members):
    s = set(members)
    if "王熙鳳" in s and "賈母" in s:
        return "榮府內務"
    if "賈寶玉" in s and "林黛玉" in s:
        return "怡紅與大觀園"
    if "賈璉" in s and "賈政" in s:
        return "寧榮男主"
    if "史湘雲" in s and "賈探春" in s:
        return "大觀園女兒"
    if "薛寶釵" in s and "香菱" in s:
        return "薛家"
    return "單例" if len(members) == 1 else "其他"


def build_payload():
    rel_raw = json.loads((REL_DIR / "relation_summary.json").read_text(encoding="utf-8"))
    cont_raw = json.loads((CONT_DIR / "continuation_summary.json").read_text(encoding="utf-8"))
    lay_raw = json.loads((LAYER_DIR / "comment_layers.json").read_text(encoding="utf-8"))
    cmp_raw = json.loads((RESULTS / "wide" / "recipient_v2_v3_compare.json").read_text(encoding="utf-8"))
    cmp_v3_v31_raw = json.loads((RESULTS / "wide" / "recipient_v3_v31_compare.json").read_text(encoding="utf-8"))
    cmp_v2_v31_raw = json.loads((RESULTS / "wide" / "recipient_v2_v31_compare.json").read_text(encoding="utf-8"))
    eval_raw = json.loads((RESULTS / "wide" / "annotation" / "recipient_eval_v31.json").read_text(encoding="utf-8"))
    eval_v3_frozen_raw = json.loads((RESULTS / "wide" / "annotation" / "recipient_eval_v3_frozen.json").read_text(encoding="utf-8"))
    audit_raw = json.loads((RESULTS / "wide" / "annotation" / "recipient_v31_random_audit.json").read_text(encoding="utf-8"))
    merge_raw = json.loads((RESULTS / "wide" / "annotation" / "recipient_v31_merge_report.json").read_text(encoding="utf-8"))
    stage_raw = json.loads((RESULTS / "wide" / "stage_summary_wide.json").read_text(encoding="utf-8"))
    hr_raw = json.loads((RESULTS / "wide" / "annotation" / "recipient_human_review.json").read_text(encoding="utf-8"))

    def _cmp_block(c, base_sizes, cur_sizes):
        rel_c = c["communities"]["relation_strength"]
        tw_c = c["communities"]["type_weighted"]
        return {
            "events": c["event_count"],
            "pairs": c["pair_count"],
            "edge_spearman": c["edge_spearman"]["common_pairs"],
            "union_spearman": c["edge_spearman"]["union_zero_filled"],
            "topk": c["top_k_overlap"],
            "degree_spearman": c["degree_spearman"],
            "community": {
                "relation_strength": {
                    "ari": rel_c["ari"], "nmi": rel_c["nmi"],
                    "sizes_base": base_sizes, "sizes_cur": cur_sizes,
                },
                "type_weighted": {
                    "ari": tw_c["ari"], "nmi": tw_c["nmi"],
                    "sizes_base": tw_c.get("sizes_base"),
                    "sizes_cur": tw_c.get("sizes_cur"),
                },
            },
            "gate": c["gate"],
        }

    v31_consensus = rel_raw["communities"]["relation_strength"]["consensus"]["sizes"]
    v2_sizes = cmp_raw["communities"]["relation_strength"]["sizes_v2"]
    v3_sizes = cmp_raw["communities"]["relation_strength"]["sizes_v3"]
    cmp_v2_v3 = _cmp_block(cmp_raw, v2_sizes, v3_sizes)
    cmp_v3_v31 = _cmp_block(cmp_v3_v31_raw, v3_sizes, v31_consensus)
    cmp_v2_v31 = _cmp_block(cmp_v2_v31_raw, v2_sizes, v31_consensus)
    # v2→v3.0 历史 JSON 无 type_weighted sizes 键，_cmp_block 已用 .get 兼容

    chars = read_csv(DATA / "wide" / "characters_wide.csv")
    names = [c["name_trad"] for c in chars]

    rel_events = [json.loads(line) for line in
                  (DATA / "wide" / "events_wide.jsonl").read_text(encoding="utf-8").splitlines()
                  if line.strip()]
    rel_type_counts = Counter(e["event_type"] for e in rel_events)

    # ---------- 关系强度（v3 受话判定层） ----------
    labels = rel_raw["community_labels"]["relation_strength"]
    groups = defaultdict(list)
    for name, lab in zip(names, labels):
        groups[lab].append(name)
    rosters = []
    for lab, mem in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        rosters.append({
            "label": int(lab),
            "size": len(mem),
            "members": mem,
            "title": community_title(mem),
        })

    edge_rows = read_csv(REL_DIR / "edges_relation.csv")
    label_of = {n: int(l) for n, l in zip(names, labels)}
    title_of = {r["label"]: r["title"] for r in rosters}

    # 弱连接桥接（Granovetter）：跨社群且原始事件数不超过中位数，按专属性排序
    raws_sorted = sorted(float(r["raw_events"]) for r in edge_rows)
    median_raw = raws_sorted[len(raws_sorted) // 2]
    cross_edges = []
    for r in edge_rows:
        a, b = r["source_name"], r["target_name"]
        la, lb = label_of.get(a), label_of.get(b)
        if la is None or lb is None or la == lb:
            continue
        cross_edges.append({
            "a": a, "b": b, "ca": la, "cb": lb,
            "ca_title": title_of.get(la, "—"), "cb_title": title_of.get(lb, "—"),
            "raw": inum(r["raw_events"]),
            "spec": fnum(r["spec01"], 3),
            "strength": fnum(r["relation_strength"], 3),
        })
    weak_cross = [x for x in cross_edges if x["raw"] <= median_raw]
    weak_cross.sort(key=lambda x: (-x["spec"], -x["strength"]))
    bridges = {
        "median_raw": median_raw,
        "n_cross": len(cross_edges),
        "n_weak_cross": len(weak_cross),
        "items": weak_cross[:8],
    }

    edge_rows.sort(key=lambda r: -float(r["relation_strength"]))
    edges = []
    for r in edge_rows[:60]:
        edges.append({
            "a": r["source_name"],
            "b": r["target_name"],
            "raw": inum(r["raw_events"]),
            "tw": fnum(r["type_weighted"], 2),
            "spec": fnum(r["spec01"], 3),
            "persist": inum(r["chapters"]),
            "scene": inum(r["scene_shared"]),
            "strength": fnum(r["relation_strength"], 3),
            "rank": inum(r["rank_strength"]),
            "rank_raw": inum(r["rank_raw"]),
            "change": inum(r["rank_change"]),
        })

    stability = []
    for key, label in (("odd_even", "奇偶回拆分"), ("half_40", "1–40 vs 41–80")):
        d = rel_raw["stability"][key]
        stability.append({
            "split": label,
            "n": d["n_common_pairs"],
            "rho_raw": d["spearman_raw_events"],
            "rho_tw": d["spearman_type_weighted"],
            "rho_rel": d["spearman_relation_strength"],
            "top20": d["top20_overlap_relation_strength"],
        })

    type_layers = {}
    for t, d in rel_raw["type_layers"].items():
        type_layers[t] = {
            "n_edges": d["n_edges"],
            "n_communities": d["n_communities"],
            "modularity": d["modularity"],
            "top_edges": d["top_edges"][:3],
        }

    conf = rel_raw["confidence"]
    known = dict(conf["known_case"]) if conf.get("known_case") else None
    if known is not None:
        pair_set = set(known["pair"])
        for r in edge_rows:
            if {r["source_name"], r["target_name"]} == pair_set:
                known["rank_raw"] = inum(r["rank_raw"])
                known["rank_strength"] = inum(r["rank_strength"])
                break
    rel = {
        "meta": rel_raw["meta"],
        "type_counts": dict(rel_type_counts),
        "concentration": rel_raw["concentration"],
        "temporal": rel_raw["temporal_holdout"],
        "community": {
            "consensus": rel_raw["communities"]["relation_strength"]["consensus"],
            "significance": rel_raw["communities"]["relation_strength"]["significance"],
            "ari_vs_baseline": rel_raw["communities"]["relation_strength"]["ari_vs_baseline"],
            "nmi_vs_baseline": rel_raw["communities"]["relation_strength"]["nmi_vs_baseline"],
        },
        "community_rosters": rosters,
        "edges": edges,
        "bridges": bridges,
        "stability": stability,
        "type_layers": type_layers,
        "top_specific": rel_raw["top_specific"],
        "movers": rel_raw["movers"],
        "confidence": {
            "n_events": conf["n_events"],
            "dist": conf.get("dist", {}),
            "low_conf_share": conf["low_conf_share"],
            "known_case": known,
        },
        "v31": {
            "layer_counts": {
                "n_events_all": stage_raw["n_events_all"],
                "n_events_person": stage_raw["n_events"],
                "n_events_group": stage_raw["n_events_group"],
                "n_events_self": stage_raw["n_events_self"],
                "n_events_external": stage_raw["n_events_external"],
                "n_events_unresolved": stage_raw["n_events_unresolved"],
                "n_events_needs_llm": stage_raw["n_events_needs_llm"],
                "n_scenes": stage_raw["n_scenes"],
                "confidence": stage_raw.get("recipient_confidence", {}),
            },
            "merge": {
                "n_rule_events": merge_raw["n_rule_events"],
                "n_judged": merge_raw["n_judged"],
                "n_missing": merge_raw["n_missing"],
                "n_duplicates": merge_raw["n_duplicates"],
                "n_extra": merge_raw["n_extra"],
                "verdict_counts": merge_raw["verdict_counts"],
                "has_external": merge_raw["has_external"],
                "multi_recipient_events": merge_raw["multi_recipient_events"],
                "group_recipient_events": merge_raw["group_recipient_events"],
                "fix_empty": merge_raw["fix_empty"],
            },
            "eval": {
                "layer": eval_raw["summary"].get("layer", "v3.1"),
                "n": eval_raw["summary"]["evaluable_n"],
                "strict": eval_raw["summary"]["strict_accuracy"],
                "selective": eval_raw["summary"]["selective_accuracy"],
                "v2_same": eval_raw["summary"]["v2_recipient_accuracy_same"],
                "status": eval_raw["summary"]["status_counts"],
                "by_type": {t: {"n": d["n"], "strict": d["strict"], "selective": d.get("selective")}
                            for t, d in eval_raw["summary"]["by_type"].items()},
            },
            "eval_hist_v3": {
                "n": eval_v3_frozen_raw["summary"]["evaluable_n"],
                "strict": eval_v3_frozen_raw["summary"]["strict_accuracy"],
                "selective": eval_v3_frozen_raw["summary"]["selective_accuracy"],
                "v2_same": eval_v3_frozen_raw["summary"]["v2_recipient_accuracy_same"],
            },
            "audit": {
                "seed": audit_raw["summary"]["seed"],
                "n": audit_raw["summary"]["n"],
                "status": audit_raw["summary"]["blind_status_counts"],
                "valid_false": audit_raw["summary"]["blind_valid_false"],
                "unclear": audit_raw["summary"]["blind_unclear"],
                "n_clear": audit_raw["summary"]["n_clear_evaluable"],
                "v31_match": audit_raw["summary"]["v31_match"],
                "v31_rate": audit_raw["summary"]["v31_rate"],
                "v31_ci95": audit_raw["summary"]["v31_ci95"],
                "v30_match": audit_raw["summary"]["v30_match"],
                "v30_rate": audit_raw["summary"]["v30_rate"],
                "v30_ci95": audit_raw["summary"]["v30_ci95"],
                "by_type_v31": audit_raw["summary"]["v31_by_type"],
                "by_type_v30": audit_raw["summary"]["v30_by_type"],
                "person_subset": audit_raw["summary"]["person_subset"],
                "direct_same": audit_raw["summary"]["v31_vs_v30_direct"]["same_sig"],
                "direct_common": audit_raw["summary"]["v31_vs_v30_direct"]["n_common"],
            },
            "cmp_v3_v31": cmp_v3_v31,
            "cmp_v2_v31": cmp_v2_v31,
            "cmp_v2_v3": cmp_v2_v3,
        },
        "human_review": {
            "coverage": hr_raw["coverage"],
            "choices": hr_raw["choice_counts"],
            "candidates": hr_raw["candidate_vs_human"]["all"],
            "by_category": {
                c: {
                    "n": d["n"],
                    "choices": d["choices"],
                    "exact": {k: {"exact": v["exact"], "rate": v["exact_rate"], "f1": v["f1"]}
                              for k, v in d["candidates"].items()},
                }
                for c, d in hr_raw["by_category"].items()
            },
            "by_event_type": {
                t: {"n": d["n"], "exact": d["exact"]}
                for t, d in hr_raw["by_event_type"].items()
            },
            "needs_llm": {
                gate: {
                    "n": d["n"],
                    "choices": d["choices"],
                    "exact": d["exact"],
                    "exact_rate": d["exact_rate"],
                }
                for gate, d in hr_raw["needs_llm_gate"].items()
            },
            "sensitivity": hr_raw["sensitivity_eval200"],
            "customs": [
                {"rid": x["rid"], "sample_id": x["sample_id"], "category": x["category"],
                 "custom": x["custom"], "normalized": x["normalized"]}
                for x in hr_raw["custom_answers"]
            ],
        },
    }

    # ---------- 后四十回 ----------
    cont_rosters = []
    group_of = {}
    for idx, g in enumerate(cont_raw["community_rosters"]["程本_81_120"], 1):
        title = cont_community_title(g["members"])
        cont_rosters.append({"id": idx, "size": g["size"], "members": g["members"], "title": title})
        for name in g["members"]:
            group_of[name] = idx

    char_rows = read_csv(CONT_DIR / "character_compare.csv")
    cont_chars = []
    for r in char_rows:
        name = r["character"]
        cont_chars.append({
            "name": name,
            "deg80": fnum(r["庚辰_1_80_degree"], 1),
            "rank80": inum(r["庚辰_1_80_rank"]),
            "deg8120": fnum(r["程本_81_120_degree"], 1),
            "rank8120": inum(r["程本_81_120_rank"]),
            "active": inum(r["程本_81_120_active_chapters"]),
            "perchap": fnum(r["程本_81_120_degree_per_chapter"], 2),
            "change": inum(r["rank_change_81_120_vs_1_80"]),
            "group": group_of.get(name, 0),
        })

    ranges = {}
    for tag, d in cont_raw["ranges"].items():
        ranges[tag] = {
            "n_events": d["n_events"],
            "n_edges": d["n_edges"],
            "n_communities": d["n_communities"],
            "sizes": d["sizes"],
            "modularity": d["modularity"],
            "top_degree": d["top_degree"][:10],
            "type_mix": d["type_mix"],
        }

    cont = {
        "meta": cont_raw["meta"],
        "ranges": ranges,
        "comparisons": cont_raw["comparisons"],
        "band_type_mix": cont_raw["band_type_mix"],
        "characters": cont_chars,
        "communities": cont_rosters,
        "top_edges": cont_raw["top_edges"]["程本_81_120"][:15],
        "edge_survival": cont_raw["edge_survival"],
        "edge_risers": cont_raw["edge_risers_common"][:10],
        "oov": cont_raw["oov_speaker_candidates"][:8],
        "coverage": {
            "min": min(cont_raw["coverage_81_120"].values()),
            "max": max(cont_raw["coverage_81_120"].values()),
        },
    }

    # ---------- 脂批分层 ----------
    def strip_layer(d):
        return {k: v for k, v in d.items() if k != "rows"}

    version_layers = {k: strip_layer(v) for k, v in lay_raw["version_layers"].items()}
    position_layers = {k: strip_layer(v) for k, v in lay_raw["position_layers"].items()}

    band_controlled = {}
    for band, rec in lay_raw["band_controlled"].items():
        band_controlled[band] = {}
        for k, v in rec.items():
            if isinstance(v, dict) and "rows" in v:
                v = {kk: vv for kk, vv in v.items() if kk != "rows"}
            band_controlled[band][k] = v

    bayes = lay_raw["bayes_ncag"]
    layers = {
        "version_layers": version_layers,
        "position_layers": position_layers,
        "version_stability": lay_raw["version_stability"],
        "position_stability": lay_raw["position_stability"],
        "band_controlled": band_controlled,
        "bayes": {
            "prior_mean": bayes["prior_mean"],
            "prior_strength": bayes["prior_strength"],
            "n_common": bayes["n_common"],
            "n_ranked": bayes["n_ranked"],
            "min_count": bayes["min_count"],
            "min_opportunity": bayes["min_opportunity"],
            "top10": bayes["top10"],
            "bottom10": bayes["bottom10"],
            "largest_shifts": bayes["largest_shifts"][:10],
        },
        "caveats": lay_raw["caveats"],
    }

    # ---------- 外部研究 ----------
    lit = {
        "studies": [
            {
                "tag": "2022",
                "title": "Network Extraction and Analysis of Character Relationships in Chinese Literary Works",
                "authors": "Chao Fan, Yu Li",
                "venue": "Computational Intelligence and Neuroscience, 2022: 7295834",
                "link": "https://pmc.ncbi.nlm.nih.gov/articles/PMC9124099/",
                "method": "句子/段落共现抽取，Ochiai 系数归一化为相似度矩阵，再做层次聚类；比较《红楼梦》《三国演义》《水浒传》《西游记》。",
                "findings": [
                    "265 个抽取人物，33 个主要人物进入聚类树。",
                    "四个社群：荣国府贾家、宁国府贾家、薛家、贵族群体。",
                    "平均聚类系数 0.7209、平均最短路径 1.9512、平均度 35.83，判为小世界网络。",
                ],
                "can": [
                    "四社群与本项目“薛家独立、荣宁两府分开”的方向一致，支持家族/府邸是一级结构。",
                    "小世界结论提示 439 边 / 80 人图不应期待很长的路径。",
                ],
                "cannot": [
                    "层次聚类在共现矩阵上的切分，不能与 Louvain 加权事件图直接对表。",
                    "265 人包含大量低频人物，与本项目 80 人固定表召回口径不同。",
                    "没有公开逐对标签，不能作为精度基准。",
                ],
            },
            {
                "tag": "2015",
                "title": "《红楼梦》中社会权势关系的提取及网络构建",
                "authors": "陈蕾, 胡亦旻, 艾苇, 胡俊峰",
                "venue": "中文信息学报, 2015, 29(5): 189–197+207",
                "link": "",
                "method": "Snowball 算法抽取候选语言模式与人物关系对，模式—关系对互相定位与加权；最小树形图组织网络，关注权势、等级、人际交往与亲密度。",
                "findings": [
                    "用树形图表达等级/权势方向性，说明人物关系不是无向等权图。",
                    "“亲密度”与本项目“关系强度”目标相近，但证据来源是称谓、动词、句式等语言模式。",
                ],
                "can": [
                    "支持“方向互惠”分量的必要性：主仆、长幼、嫡庶确有稳定等级结构。",
                    "本项目独立统计：事件数 ≥5 的 260 对中，21 对（8.1%）单向占比 ≥80%，涉及 2.17% 的成对事件。",
                    "对等与不对称并存：寶玉—黛玉 208:209、寶玉—襲人 158:163 几乎对等；鳳姐—平兒 74:44、賈母—鳳姐 122:97 明显不对称。",
                ],
                "cannot": [
                    "Snowball 抽取的模式与关系对未公开标注，无法复现其精度。",
                    "最小树形图不是社群划分，不能拿来与本项目 Louvain 社群对照。",
                ],
            },
            {
                "tag": "2015",
                "title": "计算机时代下的大观园——通过复杂网络研究红楼梦人物关系",
                "authors": "潘欣源",
                "venue": "科技资讯, 2015(26): 259–260",
                "link": "",
                "method": "把人物关系建成复杂网络，用聚类/社群识别分析社交圈，讨论中心人物与圈层结构。",
                "findings": [
                    "较早的“复杂网络读红楼”尝试。",
                    "结论层面（存在若干社交圈、中心人物突出）与本项目一致。",
                ],
                "can": [
                    "作为“社交圈识别”研究传统的引用锚点。",
                    "说明本项目社群分析延续了复杂网络红学的一条线，不是凭空设计。",
                ],
                "cannot": [
                    "未报告归一化、显著性检验或稳定性分析。",
                    "全文 2 页，没有可复用数据或代码，不能作定量对照。",
                ],
            },
            {
                "tag": "1973",
                "title": "The Strength of Weak Ties",
                "authors": "Mark S. Granovetter",
                "venue": "American Journal of Sociology, 1973, 78(6): 1360–1380",
                "link": "https://doi.org/10.1086/225469",
                "method": "关系强度由互动频率、情感强度、亲密程度与互惠性共同构成，不能化约为单一频率。",
                "findings": [
                    "弱关系在信息传播中具有独特作用。",
                    "关系强度是多维构念，而非单一计数。",
                ],
                "can": [
                    "为“不只共现次数”提供社会学理论支撑。",
                    "对应本项目五个操作化分量：频率→类型加权 y；情感→衝突/幫助权重；亲密/专属→重力残差 spec01；互惠→mutuality；时间→persist。",
                    "已落地：关系 v2 页新增“跨社群弱连接桥接”候选清单（跨群且低频，按 spec01 排序），把弱连接从理论命题变成可核查的边列表。",
                ],
                "cannot": [
                    "理论区分不等于可拟合的“真实强度”；本项目权重是理论驱动的设计，不是从数据估计出的潜变量。",
                ],
            },
        ],
        "compare": [
            ["关系定义", "句子/段落共现", "事件（對話/衝突/贈予/幫助）+ 场景超边"],
            ["归一化", "Ochiai 系数", "类型加权 + 重力残差 + 持续性/多样性/互惠"],
            ["人物规模", "265 抽取 / 33 聚类", "80 人固定表（30 核心 + 50 扩展）"],
            ["社群", "4 个（荣/宁/薛/贵族）", "6 个共识群（5 个非单例群 + 單例張華；合并小群后 5 群）"],
            ["验证", "小世界指标、可视化", "拆分稳定性、时序 AUC、置换检验、30-seed 共识"],
        ],
        "questions": [
            ["正文与脂批是否关注同一批人？", "外部研究几乎只做正文单层。本项目 NCAG 与分层检验显示：核心端点（賈雨村、秦可卿、賈芸、賈環）跨层稳健，边缘端点受层构成影响大。"],
            ["关系强度能否在时间上外推？", "Fan & Li 只做静态网络。本项目用时序 AUC（0.7385，v3.1）与半书拆分（ρ≈0.493）给出边界：能排序，不能精确预测。"],
            ["后四十回与前八十回的人物模式是否不同？", "外部研究通常合并 120 回或只做前 80 回。本项目把 81–120 作为独立层：衝突占比 2.6%→1.4%，家族轴上升，大观园圈解体（社群 ARI 0.1014）。"],
            ["版本/批型分层会不会推翻 NCAG？", "外部研究没有讨论脂批异质性。本项目给出层间相关矩阵与 Beta 收缩端点：核心结论稳，小样本端点会翻。"],
        ],
        "boundary": "未找到公开的、可逐条对照的《红楼梦》人物关系标注数据集。外部研究只能提供方法与结论参照，不能作为精度基准；本项目自己的 200 条标注是事件级，不是人物对级。",
    }

    return {
        "meta": {
            "date": date.today().isoformat(),
            "n_characters": len(chars),
            "n_events": rel_raw["meta"]["n_events"],
            "n_pairs": rel_raw["meta"]["n_pairs"],
            "seed": rel_raw["meta"]["seed"],
        },
        "rel": rel,
        "cont": cont,
        "layers": layers,
        "lit": lit,
    }


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>《红楼梦》人物网络 · 多维分析台</title>
<style>
:root{
  --paper:#F6F1E5; --paper2:#EFE7D4; --card:#FCF8EE; --ink:#211E18; --muted:#6F6759;
  --line:#D9CEB6; --gold:#B98E2F; --gold-soft:#E7D3A4; --n:#365E7D; --c:#A3453A;
  --green:#5E7D5A; --shadow:0 10px 30px rgba(63,48,22,.07);
  --serif:"Noto Serif SC","Source Han Serif SC","Songti SC",STSong,SimSun,serif;
  --sans:"Noto Sans SC","Source Han Sans SC","PingFang SC","Microsoft YaHei",sans-serif;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0;color:var(--ink);font-family:var(--sans);font-size:15px;line-height:1.65;
  background:
    radial-gradient(1100px 560px at 12% -8%, #FFFBF0 0, transparent 62%),
    radial-gradient(900px 480px at 102% 0, #F1E7CF 0, transparent 56%),
    var(--paper);
}
body::before{
  content:"";position:fixed;inset:0;pointer-events:none;z-index:0;opacity:.5;
  background-image:repeating-linear-gradient(0deg,rgba(120,95,50,.018) 0 1px,transparent 1px 4px);
}
a{color:var(--n);text-decoration:none;border-bottom:1px solid rgba(54,94,125,.28)}
a:hover{color:var(--c);border-bottom-color:rgba(163,69,58,.45)}
.masthead{position:relative;z-index:1;max-width:1240px;margin:0 auto;padding:52px 28px 22px}
.kicker{font-size:11px;letter-spacing:.34em;color:var(--gold);font-weight:700;margin-bottom:14px}
.masthead h1{font-family:var(--serif);font-weight:600;font-size:clamp(30px,4.2vw,48px);line-height:1.15;margin:0 0 12px;letter-spacing:.02em}
.lede{margin:0;font-size:16px;color:var(--muted);max-width:780px}
.meta{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:18px;font-size:12px;color:var(--muted)}
.meta span{position:relative;padding-left:14px}
.meta span::before{content:"";position:absolute;left:0;top:.58em;width:5px;height:5px;background:var(--gold);border-radius:50%}
.tabs{
  position:sticky;top:0;z-index:30;background:rgba(246,241,229,.94);
  backdrop-filter:blur(10px);border-bottom:1px solid var(--line);
}
.tabs-inner{max-width:1240px;margin:0 auto;padding:0 28px;display:flex;gap:4px;overflow:auto}
.tab{
  appearance:none;border:0;background:transparent;color:var(--muted);cursor:pointer;
  font-family:var(--sans);font-size:14px;font-weight:600;padding:15px 18px 13px;
  border-bottom:2px solid transparent;white-space:nowrap;
}
.tab:hover{color:var(--ink)}
.tab.active{color:var(--ink);border-bottom-color:var(--gold)}
main{position:relative;z-index:1;max-width:1240px;margin:0 auto;padding:8px 28px 90px}
.panel{display:none;animation:fade .28s ease}
.panel.active{display:block}
@keyframes fade{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.section-head{margin:34px 0 16px}
.section-head:first-child{margin-top:22px}
.eyebrow{font-size:10.5px;letter-spacing:.28em;color:var(--gold);font-weight:700}
.section-head h2{font-family:var(--serif);font-size:clamp(22px,2.5vw,31px);font-weight:600;margin:6px 0 6px}
.section-head h3{font-family:var(--serif);font-size:20px;font-weight:600;margin:0 0 4px}
.section-head p{margin:0;color:var(--muted);font-size:13.5px;max-width:900px}
.section-head.sub{margin-top:32px}
.grid{display:grid;gap:12px}
.g4{grid-template-columns:repeat(4,minmax(0,1fr))}
.g3{grid-template-columns:repeat(3,minmax(0,1fr))}
.g2{grid-template-columns:repeat(2,minmax(0,1fr))}
@media(max-width:980px){.g4{grid-template-columns:repeat(2,minmax(0,1fr))}.g3{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.g4,.g3,.g2{grid-template-columns:1fr}.masthead,.tabs-inner,main{padding-left:18px;padding-right:18px}}
.kpi{
  background:linear-gradient(160deg,var(--card),#F7F0DE);border:1px solid var(--line);
  border-radius:14px;padding:16px 18px 14px;box-shadow:var(--shadow);min-height:110px;
}
.kpi .k{font-size:10.5px;letter-spacing:.1em;color:var(--muted);text-transform:uppercase}
.kpi .v{font-family:var(--serif);font-size:31px;line-height:1.2;margin:7px 0 2px;font-variant-numeric:tabular-nums}
.kpi .s{font-size:11.5px;color:var(--muted);line-height:1.45}
.kpi.tone-n .v{color:var(--n)} .kpi.tone-c .v{color:var(--c)}
.kpi.tone-gold .v{color:var(--gold)} .kpi.tone-green .v{color:var(--green)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;box-shadow:var(--shadow)}
.card h3,.card h4{font-family:var(--serif);margin:0 0 8px}
.formula{margin-top:14px;font-size:13px;line-height:1.8;background:linear-gradient(150deg,#FBF5E6,#F4EBD6)}
.formula code{font-family:"SFMono-Regular",Consolas,monospace;font-size:12.5px;background:rgba(185,142,47,.12);padding:1px 5px;border-radius:4px;color:#6B4E12}
.formula .note{color:var(--muted);font-size:12px;margin-top:8px}
.comm-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
@media(max-width:980px){.comm-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.comm-grid{grid-template-columns:1fr}}
.comm{border:1px solid var(--line);border-left:3px solid var(--gold);border-radius:12px;background:var(--card);padding:14px 16px}
.comm-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.comm-head h4{font-family:var(--serif);font-size:16px;margin:0;flex:1}
.comm .idx{font-size:10px;letter-spacing:.12em;color:var(--gold);font-weight:700}
.chip{display:inline-block;font-size:10.5px;color:#6B4E12;background:rgba(185,142,47,.13);border:1px solid rgba(185,142,47,.28);border-radius:999px;padding:1px 8px;white-space:nowrap}
.comm p{margin:8px 0 0;font-size:12.5px;color:var(--muted);line-height:1.7}
.toolbar{display:flex;align-items:center;gap:10px;margin:12px 0 8px;flex-wrap:wrap}
.toolbar label{font-size:12px;color:var(--muted)}
input[type=search]{
  font-family:var(--sans);font-size:13px;padding:7px 11px;border:1px solid var(--line);
  border-radius:9px;background:#FBF7EC;color:var(--ink);min-width:220px;outline:none;
}
input[type=search]:focus{border-color:var(--gold);box-shadow:0 0 0 3px rgba(185,142,47,.12)}
.table-wrap{max-height:64vh;overflow:auto;border:1px solid var(--line);border-radius:12px;background:var(--card);box-shadow:var(--shadow)}
table{width:100%;border-collapse:collapse;font-size:12.5px}
thead th{
  position:sticky;top:0;z-index:2;background:#F1E8D5;color:#4D4434;text-align:left;
  font-weight:700;padding:9px 10px;border-bottom:1px solid var(--line);white-space:nowrap;cursor:pointer;
  user-select:none;
}
thead th[data-kind=num]{text-align:right}
thead th:hover{color:var(--gold)}
tbody td{padding:7px 10px;border-bottom:1px solid #E7DDC8;vertical-align:top}
tbody tr:nth-child(even){background:rgba(239,231,212,.34)}
tbody tr:hover{background:rgba(185,142,47,.08)}
td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.strong{font-weight:700;color:var(--c)}
td.up{color:var(--green);font-weight:600}
td.down{color:var(--n)}
.gid{display:inline-block;font-size:10.5px;border:1px solid var(--line);border-radius:999px;padding:0 7px;color:var(--muted);background:#F8F2E2}
.gid.g0{opacity:.5}
.two-col{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media(max-width:900px){.two-col{grid-template-columns:1fr}}
.mini-title{font-size:10.5px;letter-spacing:.14em;color:var(--gold);font-weight:700;margin:4px 0 6px}
.mini-list{list-style:none;margin:0;padding:0;font-size:12.5px}
.mini-list li{display:flex;justify-content:space-between;gap:10px;padding:3px 0;border-bottom:1px dashed #E4DAC4}
.mini-list li:last-child{border-bottom:0}
.mini-list .nm{font-weight:600}
.mini-list .vv{color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}
.pos{color:var(--c)} .neg{color:var(--n)} .neutral{color:var(--muted)}
.type-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
@media(max-width:980px){.type-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.type-grid{grid-template-columns:1fr}}
.type-card{border:1px solid var(--line);border-radius:12px;background:var(--card);padding:13px 15px}
.type-head{display:flex;align-items:center;gap:8px}
.type-head h4{font-family:var(--serif);font-size:15px;margin:0;flex:1}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.type-meta{font-size:11.5px;color:var(--muted);margin:4px 0 8px}
.type-top{font-size:12px;line-height:1.8;color:#4D4434}
.band-legend{display:flex;gap:16px;flex-wrap:wrap;font-size:11.5px;color:var(--muted);margin:6px 0 12px}
.band-legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.band-chart{display:grid;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:var(--shadow)}
.band-row{display:grid;grid-template-columns:74px 92px 1fr;gap:10px;align-items:center}
.band-label{font-size:12px;font-weight:700;color:#4D4434;font-variant-numeric:tabular-nums}
.band-num{font-size:11px;color:var(--muted);line-height:1.3;font-variant-numeric:tabular-nums}
.band-num span{font-size:10.5px}
.band-track{display:flex;height:19px;border-radius:5px;overflow:hidden;background:#E8DFCA;min-width:120px}
.seg{display:block;height:100%}
.seg:hover{filter:brightness(1.12)}
.callout{background:#F4ECD9;border-left:3px solid var(--gold);border-radius:0 10px 10px 0;padding:11px 15px;font-size:12.5px;color:#4D4434;margin:12px 0}
.callout.warn{border-left-color:var(--c);background:#F6E8E4}
.callout b{color:var(--ink)}
.layer-toggle{display:flex;gap:6px;margin:6px 0 14px}
.pill{
  appearance:none;border:1px solid var(--line);background:#FBF7EC;color:var(--muted);
  font-family:var(--sans);font-size:12px;font-weight:600;padding:6px 13px;border-radius:999px;cursor:pointer;
}
.pill.active{background:var(--ink);color:#F8F2E2;border-color:var(--ink)}
.layer-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
@media(max-width:900px){.layer-grid{grid-template-columns:1fr}}
.layer-card{border:1px solid var(--line);border-radius:14px;background:var(--card);padding:15px 17px;box-shadow:var(--shadow)}
.layer-head{display:flex;align-items:center;gap:8px}
.layer-head h4{font-family:var(--serif);font-size:17px;margin:0;flex:1}
.layer-meta{font-size:11.5px;color:var(--muted);margin:3px 0 8px}
.mini-band{display:flex;gap:3px;margin:6px 0 12px}
.mini-band span{height:7px;border-radius:2px;background:var(--gold-soft)}
.mini-band span:nth-child(2){background:#CDB37A}
.mini-band span:nth-child(3){background:#9C8352}
.mini-band span:nth-child(4){background:#6F6247}
.layer-cols{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media(max-width:640px){.layer-cols{grid-template-columns:1fr}}
.bayes-tabs{display:flex;gap:6px;margin:8px 0 10px}
.study-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
@media(max-width:900px){.study-grid{grid-template-columns:1fr}}
.study{border:1px solid var(--line);border-radius:14px;background:var(--card);padding:17px 19px;box-shadow:var(--shadow)}
.study .year{font-size:10.5px;letter-spacing:.18em;color:var(--gold);font-weight:700}
.study h4{font-family:var(--serif);font-size:17px;line-height:1.4;margin:5px 0 3px}
.study .cite{font-size:11.5px;color:var(--muted);margin-bottom:9px}
.study .method{font-size:12.5px;margin:0 0 9px;color:#4D4434}
.study ul{margin:4px 0 8px;padding-left:18px;font-size:12.5px}
.study li{margin:2px 0}
.study .kv{font-size:10.5px;letter-spacing:.12em;font-weight:700;margin:8px 0 3px}
.study .kv.ok{color:var(--green)} .study .kv.no{color:var(--c)}
.refs{font-size:12px;color:var(--muted);line-height:1.9}
.refs li{margin:3px 0}
footer{
  position:relative;z-index:1;max-width:1240px;margin:0 auto;padding:24px 28px 60px;
  border-top:1px solid var(--line);color:var(--muted);font-size:12px;
}
.links{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.links a{font-size:11.5px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;background:#FBF7EC;border-bottom:1px solid var(--line)}
.links a:hover{border-color:var(--gold);color:var(--gold)}
</style>
</head>
<body>
<header class="masthead">
  <div class="kicker">HONGLOUMENG · SOCIAL NETWORK ANALYSIS</div>
  <h1>人物网络的多维分析台</h1>
  <p class="lede">关系强度 v3.1 · 后四十回独立对照 · 脂批历时分层 · 外部研究参照</p>
  <div class="meta">
    <span>前八十回 · 庚辰本正文与脂批</span>
    <span>120 回汇校本 · 81–120 独立层</span>
    <span>80 人固定表 · seed 20261212</span>
    <span>2026-12-15</span>
  </div>
</header>

<nav class="tabs"><div class="tabs-inner" id="tabs">
  <button class="tab active" data-panel="rel">关系强度 v3.1</button>
  <button class="tab" data-panel="cont">后四十回</button>
  <button class="tab" data-panel="layers">脂批分层</button>
  <button class="tab" data-panel="lit">外部研究</button>
</div></nav>

<main>
  <!-- ================= 关系强度 v3.1 ================= -->
  <section id="panel-rel" class="panel active">
    <div class="section-head">
      <span class="eyebrow">01 · RELATION MODEL</span>
      <h2>从“共现次数”到多分量关系强度</h2>
      <p>先把同一段里的重复提及压成单元级互动，再按事件类型、重力残差、跨章持续性、类型多样性、场景共现与方向互惠合成关系强度。共现次数仍然保留，但只作为证据量的一项输入。</p>
    </div>
    <div class="grid g4" id="rel-kpis"></div>
    <div class="card formula">
      <b>关系强度公式</b><br>
      <code>relation_strength = log1p(type_weighted) × (0.35 + 0.30·spec01 + 0.10·persist01 + 0.10·diversity01 + 0.10·scene01 + 0.05·mutuality)</code>
      <div class="note">类型权重：對話 1.0 · 衝突 1.5 · 贈予/傳話 1.4 · 幫助/合作 1.8。重力零模型 <code>e_ij = a_i a_j / T</code>，<code>spec01 = 0.5 + 0.5·tanh(shrink/2)</code>，<code>ALPHA=0.5</code>、<code>SHRINK_K=3.0</code>；组内互动再乘 0.5 阻尼。权重的意义是“同一段内谁与谁发生了可类型化的互动”，不是把事件简单相加。</div>
    </div>

    <div class="section-head sub"><h3>30-seed 共识社群</h3><p>Louvain 在 30 次随机种子下取 medoid；6 群规模 [23, 18, 17, 11, 10, 1]，模块度 0.2636，权重置换 p=0.005。与固定人物表的 MGKS 基线社群相比 ARI 0.4932、NMI 0.5889——主干保留（榮府內務與長輩、大觀園女兒與薛家、怡紅院與近侍、榮府宗法與外官），单例为張華；把少于 4 人的小群并入最近社群后为 5 群 [22, 20, 16, 12, 10]。注：v3.1 全量 LLM 读原文复核并统一口径后，与 v3.0 的社群 ARI 0.7212（阈值 0.7，刚过闸）。</p></div>
    <div class="comm-grid" id="rel-communities"></div>

    <div class="section-head sub"><h3>Top 60 关系边</h3><p>“较原始排名”= 原始事件数排名 − 综合强度排名；正值为综合模型上调，负值为下调。小样本、单回爆发的关系会被重力残差与持续性压低。</p></div>
    <div class="toolbar"><label>搜索人物对</label><input type="search" data-search="rel-edges-table" placeholder="输入人物名，如 黛玉 / 襲人"></div>
    <div class="table-wrap">
      <table id="rel-edges-table">
        <thead><tr>
          <th data-kind="num">综合排名</th><th>人物对</th><th data-kind="num">原始事件</th>
          <th data-kind="num">类型加权</th><th data-kind="num">专属 spec01</th>
          <th data-kind="num">持续回</th><th data-kind="num">场景</th>
          <th data-kind="num">关系强度</th><th data-kind="num">较原始排名</th>
        </tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="section-head sub"><h3>稳定性与时序验证</h3><p>拆分后共同边上计算 Spearman；时序验证用 1–60 回训练、61–80 回正负例，比较四种打分。AUC 只说明“能否把后段更强的关系排在前面”，不说明绝对强度可预测。</p></div>
    <div class="two-col">
      <div class="table-wrap" style="max-height:none">
        <table id="rel-stability-table">
          <thead><tr><th>拆分</th><th data-kind="num">共同边</th><th data-kind="num">原始 ρ</th><th data-kind="num">类型加权 ρ</th><th data-kind="num">综合 ρ</th><th data-kind="num">top20 重合</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="card" id="rel-auc"></div>
    </div>

    <div class="section-head sub"><h3>分类型网络</h3><p>把边拆到四种事件类型后，社群结构差异很大：對話层接近整体图（389 边、6 群、模块度 0.302），衝突层碎裂成 36 个小组（模块度 0.536），贈予/傳話 88 边、30 群（0.421），幫助/合作仅 33 边，样本最少，只作参考。</p></div>
    <div class="type-grid" id="rel-types"></div>

    <div class="section-head sub"><h3>专属性、排名变动与证据置信度</h3><p>专属性高不等于关系持久：柳湘蓮—薛蟠 spec01=0.865、persist01=0.25，只在 2 回出现（32 条事件占该对 64%）。反过来，賈寶玉—藕官这类低频关系会被重力残差与专属性分量压到队尾（原始排名 176 → 综合 339）。</p></div>
    <div class="two-col">
      <div class="card"><h4>专属性 Top（spec01）</h4><table class="mini-table" id="rel-spec-table"><thead><tr><th>人物对</th><th data-kind="num">原始</th><th data-kind="num">spec01</th><th data-kind="num">持续回</th><th data-kind="num">强度</th></tr></thead><tbody></tbody></table></div>
      <div class="card"><h4>排名下调最多（综合 vs 原始）</h4><table class="mini-table" id="rel-movers-table"><thead><tr><th>人物对</th><th data-kind="num">原始排名</th><th data-kind="num">综合排名</th><th data-kind="num">变化</th><th data-kind="num">强度</th></tr></thead><tbody></tbody></table></div>
    </div>

    <div class="section-head sub"><h3>弱连接桥接（Granovetter）</h3><p>跨社群、且原始事件数不超过全集的中位数者视为弱连接候选，按专属性 spec01 排序。理论预期是低频跨群边更容易携带圈层外信息；这里只是候选清单，不主张信息流已被证实。</p></div>
    <div class="two-col">
      <div class="card"><h4>跨社群弱连接 Top 8</h4><table class="mini-table" id="rel-bridges-table"><thead><tr><th>人物对</th><th>社群跨度</th><th data-kind="num">原始</th><th data-kind="num">spec01</th><th data-kind="num">强度</th></tr></thead><tbody></tbody></table></div>
      <div class="card" id="rel-bridge-note"></div>
    </div>

    <div class="section-head sub"><h3>受话判定 v3 → v3.1（全量 LLM 读原文复核与统一口径）</h3><p>v3.1 以试点式 LLM 读原文复核规则层全部 6,694 条源事件（按句组 2,455 组、57 批），取代 v3.0 只覆盖 2,714 条 needs_llm 残差的合并层；统一 group_pronoun、非名册受话、多人受话口径，并重标定 needs_llm（= LLM 复核后仍未解决）。下表以 v3.0 冻结基线与 v2 冻结基线作双重守门：v3→v3.1 边权 ρ 与社群 ARI 均过阈（阈值 0.8 / 0.7）；v2→v3.1 边权过阈、社群 ARI 不过，与 v2→v3.0 历史结果同型——主干稳定，社群边界已重组。</p></div>
    <div class="grid g4" id="v31-kpis"></div>
    <div class="two-col">
      <div class="table-wrap" style="max-height:none">
        <table id="v31-gate-table">
          <thead><tr><th>指标</th><th data-kind="num">v3 → v3.1</th><th data-kind="num">v2 → v3.1</th><th data-kind="num">v2 → v3.0</th><th>阈值 / 判读</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="card" id="v31-eval"></div>
    </div>
    <div class="card" id="v31-audit" style="margin-top:12px"></div>

    <div class="section-head sub"><h3>人工复核回交（118/118，2026-12-15；v3.1 设计依据）</h3><p>人工逐条复核 118 条定向样本（争议 73 / 抽检 20 / 边界 25）：51 条确认“v3 与试点 LLM 一致正确”、51 条选试点 LLM、7 条选 v3 规则层、9 条自填。复核发现 needs_llm=False 子集规则/生产层精确率仅 61.5%、而试点 LLM 92.3%——这直接促成了 v3.1 的全量 LLM 读原文复核。复核包展示的是 LLM 生产合并前的规则层与试点 LLM；且该样本为定向抽样，不能当作全语料准确率。</p></div>
    <div class="grid g4" id="hr-kpis"></div>
    <div class="two-col">
      <div class="table-wrap" style="max-height:none">
        <table id="hr-table">
          <thead><tr><th>候选判定</th><th data-kind="num">全体 118（精确）</th><th data-kind="num">争议 73</th><th data-kind="num">抽检 20</th><th data-kind="num">边界 25</th><th data-kind="num">F1（元素级）</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="card" id="hr-note"></div>
    </div>

    <div class="callout" id="rel-confidence"></div>
  </section>

  <!-- ================= 后四十回 ================= -->
  <section id="panel-cont" class="panel">
    <div class="section-head">
      <span class="eyebrow">02 · CONTINUATION</span>
      <h2>后四十回：独立层，不并入前八十回</h2>
      <p>语料是维基文库 120 回汇校本：前八十回以庚辰本为底本，后四十回以程甲本为底本。因此同时抽取“程本 1–80”作版本控制，把“续书差异”与“版本差异”分开。人物表固定为现有 80 人，保证可比。</p>
    </div>
    <div class="grid g4" id="cont-kpis"></div>
    <div class="callout"><b>版本控制结果：</b>程本 1–80 与现有庚辰 1–80 逐字相同（仅第 14 回 13 处异体字），4,813 事件、435 边、Spearman 1.0、ARI 1.0。因此 81–120 的差异不能归因于“换底本”本身，但仍同时包含续作者文风与程甲本编辑层，不能单独识别作者。三个范围统一使用受话判定 v3 规则层事件（与前版一致、可复现），与主层 v3.1 的全量 LLM 层口径不同，不可混用。</div>

    <div class="section-head sub"><h3>事件类型构成：分带比较</h3><p>每 20 回一带，堆叠条按事件占比。前八十回衝突占比 2.3–3.7%；81–100 降到 1.1%，101–120 为 1.4%；幫助/合作在 101–120 升到 3.4%（前八十回 0.8–1.2%）。类型整体仍以對話为绝对主体（90.5–94.1%），百分比变化应看作弱信号。</p></div>
    <div class="band-legend">
      <span><i style="background:#365E7D"></i>對話</span>
      <span><i style="background:#A3453A"></i>衝突</span>
      <span><i style="background:#B98E2F"></i>贈予/傳話</span>
      <span><i style="background:#5E7D5A"></i>幫助/合作</span>
    </div>
    <div class="band-chart" id="cont-bands"></div>

    <div class="section-head sub"><h3>人物排名：前八十回 vs 81–120</h3><p>默认按 81–120 加权度排名。排名变化 = 1–80 排名 − 81–120 排名，正值为续书层相对上升。未在 81–120 出现的人物度为 0、排名 80。搜索可快速定位单个人物。</p></div>
    <div class="toolbar"><label>搜索人物</label><input type="search" data-search="cont-char-table" placeholder="输入人物名，如 賈政 / 香菱"></div>
    <div class="table-wrap">
      <table id="cont-char-table">
        <thead><tr>
          <th>人物</th><th data-kind="num">1–80 度</th><th data-kind="num">1–80 排名</th>
          <th data-kind="num">81–120 度</th><th data-kind="num">81–120 排名</th>
          <th data-kind="num">活跃回</th><th data-kind="num">每回强度</th>
          <th data-kind="num">排名变化</th><th>81–120 社群</th>
        </tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="section-head sub"><h3>81–120 的社群划分</h3><p>在同一 80 人表、同一事件管线上重跑 Louvain。大观园女儿群仍在，但怡紅院与长辈/宗法群合并成“榮府內務”，宁府管家轴弱化，出现大量单例——这是“大观园圈解体”的直接表现。</p></div>
    <div class="comm-grid" id="cont-communities"></div>

    <div class="section-head sub"><h3>强边与上升边</h3><p>左表为 81–120 事件数最高的 15 对；右表为“1–80 与 81–120 都出现、但 81–120 每回强度比最高”的共同边。每回强度比做了 +1 平滑，低基数对的比值会被放大，只作方向提示。</p></div>
    <div class="two-col">
      <div class="card"><h4>81–120 Top 15 边</h4><div class="table-wrap" style="max-height:none"><table id="cont-top-edges"><thead><tr><th>人物对</th><th data-kind="num">事件数</th></tr></thead><tbody></tbody></table></div></div>
      <div class="card"><h4>共同边中上升最快</h4><div class="table-wrap" style="max-height:none"><table id="cont-risers"><thead><tr><th>人物对</th><th data-kind="num">1–80</th><th data-kind="num">81–120</th><th data-kind="num">每回强度比</th></tr></thead><tbody></tbody></table></div></div>
    </div>

    <div class="section-head sub"><h3>量化现象 × 文学解读：五组互证</h3><p>上面是数字，下面把它们放回续书情节。互证的方向是：量化差异应当与文学解读中的人物命运走向一致——一致不代表证明了什么，只说明事件网络捕捉到的结构变化能对应到可复核的情节机制。</p></div>
    <div class="card">
      <h4>一 · 中心仍在中心 ↔ 主线有始有终</h4>
      <p>度秩 ρ=0.5383（全 80 人），top10 重合 8/10：寶玉、賈母、王熙鳳、王夫人、襲人、黛玉、寶釵这些前八十回的中心在续书中仍是中心。续书是“后传”不是“新传”，宝玉的婚事与出家、贾母之丧、凤姐之死三条主线都要落在原有中心人物上收束——中心人物不换，排序大体就保住了。</p>
      <h4>二 · 社群重组 ↔ 大观园圈解体</h4>
      <p>社群 ARI 仅 0.1286（版本控制对为 1.0，说明不是管线误差），NMI 0.4094，且出现大量单例。文学对应是大观园作为共同生活空间的消失：诗社散、诸芳流散——迎春死、探春嫁、湘云寡、惜春出家、妙玉被劫。人物各自进入“婚事—病亡—抄家—出家”的单线命运，共享场景没有了，聚类自然碎开。</p>
      <h4>三 · 排名升降 ↔ 人物命运结算</h4>
      <p>上升端：巧姐 +53（刘姥姥救巧姐）、寶蟾 +47（夏金桂毒计）、雪雁 +43（掉包计）、賈蘭 +37（中举）、甄士隱 +35（详说太虚情收束全书）、賈赦 +30（抄家风波）、惜春与妙玉 +24（出家 / 被劫）、紫鵑 +14（侍疾，黛玉—紫鵑 85 条边居全书第三）。下降端：柳湘蓮 −49、興兒 −48、尤氏 −40、薛蟠 −37、芳官 −34、晴雯 −33、香菱 −27、湘雲 −18——死亡、出嫁、出家、入狱与离府。续书的功能就是给前八十回人物“结算”命运：被结算的人才有事件，已死已走的人自然退场。</p>
      <h4>四 · 衝突降、幫助升 ↔ 从口角试探到婚丧善后</h4>
      <p>衝突占比从前八十回的 2.3–3.7% 降到 81–100 的 1.1%（101–120 为 1.4%）；幫助/合作从 0.8–1.2% 升到 101–120 的 3.4%。前八十回的情节引擎是试探、误会、口角（金玉之争、抄检大观园），后四十回的引擎是婚礼、病亡、丧仪、抄家善后——这些场景天然产出传话、服侍、料理后事，而不是争吵。</p>
      <h4>五 · 上升边 ↔ 从多中心到单中心 + 家族轴</h4>
      <p>共同边中上升最快：賈璉—賈政 2→63（家政外务轴）、寶蟾—夏金桂 1→26（毒计）、黛玉—雪雁 2→15（临终服侍）、賈雨村—賈政 1→7（官场线）、賈母—襲人 1→7（内务）。前八十回的多中心（诗社、怡红院、学堂、外路男性圈）收束为“贾府家族事务”单轴 + 宝玉婚事与黛玉之死两条主线。</p>
      <p style="margin:12px 0 0;font-size:12.5px;color:var(--muted)">互证边界：以上只说明量化差异与文学解读方向一致，不是作者判定证据；81–120 的差异同时含续作者文风与程甲本编辑层（版本控制只能排除“换底本”本身）。</p>
    </div>

    <div class="section-head sub"><h3>边界与误读警告</h3></div>
    <div class="callout warn" id="cont-warnings"></div>
  </section>

  <!-- ================= 脂批分层 ================= -->
  <section id="panel-layers" class="panel">
    <div class="section-head">
      <span class="eyebrow">03 · COMMENT LAYERS</span>
      <h2>脂批的版本层、批型层与同回目带控制</h2>
      <p>脂批不是同质语料：甲戌、庚辰、蒙府对应不同抄本；双行夹批、侧批、眉批、回前总批是不同文本层次。这里检验 NCAG 与“批语提及率”在这些层之间是否稳定，并用同回目带控制版本与回目位置的混淆。</p>
    </div>
    <div class="grid g4" id="layer-kpis"></div>

    <div class="section-head sub"><h3>分层构成与端点</h3><p>切换版本层/批型层，查看各层的批语量、覆盖回数、人物数与 top/bottom 端点。端点为该层内部 NCAG 的上下各 8 人（小样本层不足 16 人时 bottom 为空）。</p></div>
    <div class="layer-toggle">
      <button class="pill active" data-layer-mode="version">版本层</button>
      <button class="pill" data-layer-mode="position">批型层</button>
    </div>
    <div class="layer-grid" id="layer-cards"></div>

    <div class="section-head sub"><h3>层间稳定性</h3><p>只比较两层都达到样本门槛的人物。`rate ρ` 是批语提及率相关，`NCAG ρ` 是关注差异相关，`top8 Jaccard` 是端点名单重合。注意：提及率一致不等于 NCAG 一致——21–40 带庚辰 vs 蒙府 rate ρ=0.854，但 NCAG ρ 只有 0.331。</p></div>
    <div class="table-wrap">
      <table id="layer-stability-table">
        <thead><tr><th>层对</th><th data-kind="num">共同人物</th><th data-kind="num">rate ρ</th><th data-kind="num">NCAG ρ</th><th data-kind="num">top8 Jaccard</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="section-head sub"><h3>同回目带控制</h3><p>甲戌本集中在前二十回，版本层与回目位置高度混淆。把比较限制在同一 20 回带内，才能把“版本差异”从“前后期差异”里分出来。</p></div>
    <div class="table-wrap">
      <table id="layer-band-table">
        <thead><tr><th>回目带</th><th>层对</th><th data-kind="num">共同人物</th><th data-kind="num">rate ρ</th><th data-kind="num">NCAG ρ</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="section-head sub"><h3>Beta-Binomial 收缩后的端点</h3><p>小样本层的极端 NCAG 主要由低机会量造成。以 Beta(prior_mean, prior_strength=20) 收缩后的后验率重算 NCAG，并同时看原始 NCAG 与收缩 NCAG 的排名变化。</p></div>
    <div class="bayes-tabs">
      <button class="pill active" data-bayes="top">高关注 Top 10</button>
      <button class="pill" data-bayes="bottom">低关注 Bottom 10</button>
    </div>
    <div class="table-wrap">
      <table id="bayes-table">
        <thead><tr><th data-kind="num">#</th><th>人物</th><th data-kind="num">批语</th><th data-kind="num">机会</th><th data-kind="num">后验率</th><th data-kind="num">原 NCAG</th><th data-kind="num">收缩 NCAG</th><th data-kind="num">Δ排名</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>
    <div class="callout warn" id="layer-caveats"></div>
  </section>

  <!-- ================= 外部研究 ================= -->
  <section id="panel-lit" class="panel">
    <div class="section-head">
      <span class="eyebrow">04 · EXTERNAL LITERATURE</span>
      <h2>外部研究：方法、结论与“无金标”边界</h2>
      <p>检索中英文期刊论文、开放获取论文与公开数据集后确认：没有可逐条对照的《红楼梦》人物关系标注。外部研究因此只作理论/结论参照，不作精度基准。</p>
    </div>
    <div class="callout" id="lit-boundary"></div>
    <div class="section-head sub"><h3>四篇关键参照</h3></div>
    <div class="study-grid" id="lit-studies"></div>

    <div class="section-head sub"><h3>与 Fan &amp; Li (2022) 的口径对照</h3><p>两边的“社群”不是同一种切分，规模与召回口径也不同；只比较设计维度，不比较数值。</p></div>
    <div class="table-wrap">
      <table id="lit-compare">
        <thead><tr><th>维度</th><th>Fan &amp; Li 2022</th><th>本项目</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="section-head sub"><h3>外部研究没有回答、本项目可以回答的问题</h3></div>
    <div class="grid g2" id="lit-questions"></div>

    <div class="section-head sub"><h3>参考文献</h3></div>
    <div class="card refs" id="lit-refs"></div>
  </section>
</main>

<footer>
  <div>数据与结果文件：关系模型 <a href="../results/wide/relation_model/relation_summary.json">relation_summary.json</a> · 后四十回 <a href="../results/continuation/continuation_summary.json">continuation_summary.json</a> · 脂批分层 <a href="../results/wide/comment_layers/comment_layers.json">comment_layers.json</a></div>
  <div class="links">
    <a href="../报告/关系强度_v2_多分量模型.md">关系强度多分量模型报告</a>
    <a href="../报告/后四十回模式对照.md">后四十回模式对照</a>
    <a href="../报告/脂批分层与NCAG稳健性.md">脂批分层与 NCAG 稳健性</a>
    <a href="../报告/外部研究对照_理论支撑.md">外部研究对照</a>
    <a href="../报告/人物关系图算法评估与改进建议.md">算法评估与改进建议</a>
    <a href="../README.md">README</a>
    <a href="mgks_explorer.html">MGKS 交互浏览器</a>
    <a href="annotation_events.html">200 条事件标注</a>
  </div>
  <div style="margin-top:14px">单文件离线页面 · 数据由 scripts/21_build_analysis_page.py 生成 · 随机种子 20261212</div>
</footer>

<script>
const DATA = __PAYLOAD__;
const $ = (s, root=document) => (root||document).querySelector(s);
const $$ = (s, root=document) => Array.from((root||document).querySelectorAll(s));
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num = (x, d=0) => (x===null||x===undefined||Number.isNaN(Number(x))) ? '—' : Number(x).toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
const pct = (x, d=1) => (x===null||x===undefined||Number.isNaN(Number(x))) ? '—' : (Number(x)*100).toFixed(d)+'%';
const signed = (x, d=0) => x===null||x===undefined ? '—' : ((x>0?'+':'') + num(x,d));
const ncolor = v => v===null||v===undefined ? 'neutral' : (v>0?'pos':(v<0?'neg':'neutral'));

const TYPE_COLORS = {'對話':'#365E7D','衝突':'#A3453A','贈予/傳話':'#B98E2F','幫助/合作':'#5E7D5A'};
const BAND_LAYERS = ['1-20','21-40','41-60','61-80','81-100','101-120'];

function kpi(k, v, s, tone=''){
  return `<div class="kpi ${tone}"><div class="k">${esc(k)}</div><div class="v">${v}</div><div class="s">${s||''}</div></div>`;
}

function activate(panel, push=true){
  $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.panel === panel));
  $$('.panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + panel));
  if (push && location.hash !== '#' + panel) history.replaceState(null, '', '#' + panel);
}
$$('.tab').forEach(t => t.addEventListener('click', () => activate(t.dataset.panel)));
if (location.hash) {
  const h = location.hash.slice(1);
  if (['rel','cont','layers','lit'].includes(h)) activate(h, false);
}

// 通用排序：委托到 document，动态表格也可用
document.addEventListener('click', e => {
  const th = e.target.closest('th[data-kind]');
  if (!th) return;
  const table = th.closest('table');
  if (!table || !table.tBodies.length) return;
  const idx = Array.from(th.parentNode.children).indexOf(th);
  const kind = th.dataset.kind;
  const first = th.dataset.dir === undefined;
  const dir = first ? (kind === 'num' ? -1 : 1) : (th.dataset.dir === 'asc' ? -1 : 1);
  Array.from(th.parentNode.children).forEach(x => delete x.dataset.dir);
  th.dataset.dir = dir === 1 ? 'asc' : 'desc';
  const rows = Array.from(table.tBodies[0].rows);
  rows.sort((a,b) => {
    const av = a.cells[idx] ? (a.cells[idx].dataset.v ?? a.cells[idx].textContent.trim()) : '';
    const bv = b.cells[idx] ? (b.cells[idx].dataset.v ?? b.cells[idx].textContent.trim()) : '';
    if (kind === 'num') return (parseFloat(av)-parseFloat(bv))*dir;
    return String(av).localeCompare(String(bv),'zh-Hans-CN')*dir;
  });
  rows.forEach(r => table.tBodies[0].appendChild(r));
});

// 搜索
$$('input[data-search]').forEach(inp => {
  const table = document.getElementById(inp.dataset.search);
  if (!table) return;
  inp.addEventListener('input', () => {
    const q = inp.value.trim().toLowerCase();
    Array.from(table.tBodies[0].rows).forEach(r => {
      r.style.display = !q || r.textContent.toLowerCase().includes(q) ? '' : 'none';
    });
  });
});

// ================= 关系强度 v3 =================
(function renderRel(){
  const r = DATA.rel;
  $('#rel-kpis').innerHTML = [
    kpi('人物对 / 边', num(r.meta.n_pairs), '80 人固定表 · 全书前八十回'),
    kpi('二元事件', num(r.meta.n_events), `對話 ${num(r.type_counts['對話'])} · 衝突 ${num(r.type_counts['衝突'])} · 贈予/傳話 ${num(r.type_counts['贈予/傳話'])} · 幫助/合作 ${num(r.type_counts['幫助/合作'])}`),
    kpi('时序 AUC · 类型加权', r.temporal.auc_type_weighted.toFixed(4), `原始共现 ${r.temporal.auc_raw_events.toFixed(4)} · 综合 ${r.temporal.auc_relation_strength.toFixed(4)}`, 'tone-gold'),
    kpi('共识社群', r.community.consensus.n_communities + ' 群', `模块度 ${r.community.consensus.modularity.toFixed(4)} · 置换 p=${r.community.significance.p_weight_perm}`, 'tone-n')
  ].join('');

  $('#rel-communities').innerHTML = r.community_rosters.map((c,i) => `
    <article class="comm">
      <div class="comm-head"><span class="idx">C${i+1}</span><h4>${esc(c.title)}</h4><span class="chip">${c.size} 人</span></div>
      <p>${c.members.map(esc).join(' · ')}</p>
    </article>`).join('');

  $('#rel-edges-table tbody').innerHTML = r.edges.map(e => `
    <tr>
      <td class="num" data-v="${e.rank}">${e.rank}</td>
      <td><b>${esc(e.a)}</b> — ${esc(e.b)}</td>
      <td class="num" data-v="${e.raw}">${num(e.raw)}</td>
      <td class="num" data-v="${e.tw}">${num(e.tw,1)}</td>
      <td class="num" data-v="${e.spec}">${e.spec.toFixed(3)}</td>
      <td class="num" data-v="${e.persist}">${e.persist}</td>
      <td class="num" data-v="${e.scene}">${e.scene}</td>
      <td class="num strong" data-v="${e.strength}">${e.strength.toFixed(3)}</td>
      <td class="num ${e.change>0?'up':(e.change<0?'down':'')}" data-v="${e.change}">${signed(e.change)}</td>
    </tr>`).join('');

  $('#rel-stability-table tbody').innerHTML = r.stability.map(s => `
    <tr><td>${esc(s.split)}</td><td class="num" data-v="${s.n}">${s.n}</td>
    <td class="num" data-v="${s.rho_raw}">${s.rho_raw.toFixed(3)}</td>
    <td class="num" data-v="${s.rho_tw}">${s.rho_tw.toFixed(3)}</td>
    <td class="num strong" data-v="${s.rho_rel}">${s.rho_rel.toFixed(3)}</td>
    <td class="num" data-v="${s.top20}">${s.top20}</td></tr>`).join('');

  const t = r.temporal;
  $('#rel-auc').innerHTML = `<h4>时序验证 AUC</h4>
    <table class="mini-table"><thead><tr><th>打分</th><th data-kind="num">AUC</th></tr></thead><tbody>
      <tr><td>原始共现</td><td class="num" data-v="${t.auc_raw_events}">${t.auc_raw_events.toFixed(4)}</td></tr>
      <tr><td>类型加权</td><td class="num" data-v="${t.auc_type_weighted}">${t.auc_type_weighted.toFixed(4)}</td></tr>
      <tr><td>专属性 spec01</td><td class="num" data-v="${t.auc_spec01}">${t.auc_spec01.toFixed(4)}</td></tr>
      <tr><td>综合关系强度</td><td class="num strong" data-v="${t.auc_relation_strength}">${t.auc_relation_strength.toFixed(4)}</td></tr>
    </tbody></table>
    <div class="note" style="font-size:11.5px;color:var(--muted);margin-top:8px">正例 ${t.n_pos} 对（后段更强）、负例 ${t.n_neg} 对。类型加权略优于原始共现，但综合分的增益被“专属性”分量稀释；专属性单独只有 ${t.auc_spec01.toFixed(4)}，不能当持久性用。</div>`;

  $('#rel-types').innerHTML = Object.entries(r.type_layers).map(([name,v]) => `
    <article class="type-card">
      <div class="type-head"><span class="dot" style="background:${TYPE_COLORS[name]||'#B98E2F'}"></span><h4>${esc(name)}</h4><span class="chip">${v.n_edges} 边</span></div>
      <div class="type-meta">社群 ${v.n_communities} · 模块度 ${v.modularity.toFixed(3)}</div>
      <div class="type-top">${v.top_edges.map(e => `${esc(e.pair[0])}—${esc(e.pair[1])} <b>${num(e.weight,1)}</b>`).join('<br>')}</div>
    </article>`).join('');

  $('#rel-spec-table tbody').innerHTML = r.top_specific.slice(0,8).map(e => `
    <tr><td><b>${esc(e.pair[0])}</b> — ${esc(e.pair[1])}</td>
    <td class="num" data-v="${e.raw_events}">${num(e.raw_events)}</td>
    <td class="num" data-v="${e.spec01}">${e.spec01.toFixed(3)}</td>
    <td class="num" data-v="${e.persist}">${e.persist}</td>
    <td class="num strong" data-v="${e.relation_strength}">${e.relation_strength.toFixed(3)}</td></tr>`).join('');

  $('#rel-movers-table tbody').innerHTML = r.movers.slice(0,8).map(e => `
    <tr><td><b>${esc(e.pair[0])}</b> — ${esc(e.pair[1])}</td>
    <td class="num" data-v="${e.rank_raw}">${e.rank_raw}</td>
    <td class="num" data-v="${e.rank_strength}">${e.rank_strength}</td>
    <td class="num ${e.rank_change>0?'up':'down'}" data-v="${e.rank_change}">${signed(e.rank_change)}</td>
    <td class="num" data-v="${e.relation_strength}">${e.relation_strength.toFixed(3)}</td></tr>`).join('');

  const br = r.bridges;
  $('#rel-bridges-table tbody').innerHTML = br.items.map(x => `
    <tr><td><b>${esc(x.a)}</b> — ${esc(x.b)}</td>
    <td><span class="gid g${x.ca}">${esc(x.ca_title)}</span> ↔ <span class="gid g${x.cb}">${esc(x.cb_title)}</span></td>
    <td class="num" data-v="${x.raw}">${num(x.raw)}</td>
    <td class="num" data-v="${x.spec}">${x.spec.toFixed(3)}</td>
    <td class="num strong" data-v="${x.strength}">${x.strength.toFixed(3)}</td></tr>`).join('');
  const firstBridge = br.items.length ? `<b>${esc(br.items[0].a)}—${esc(br.items[0].b)}</b> 横跨“${esc(br.items[0].ca_title)}”与“${esc(br.items[0].cb_title)}”，需要回原文核对是否存在实际的传话、婚配或人情往来。` : '';
  $('#rel-bridge-note').innerHTML = `<h4>怎么读</h4><p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.7">全集 ${num(r.meta.n_pairs)} 对中跨社群边 ${br.n_cross} 条，其中原始事件 ≤ 中位数 ${br.median_raw} 的弱连接候选 ${br.n_weak_cross} 条。榜单按 spec01 排序，只看“谁跨出了自己的社群、且不是靠高频堆出来的”。Granovetter 的弱连接命题与陈蕾等（2015）的权势/等级方向性都提醒：跨群低频边要单列观察，不能并入强度排名。${firstBridge}</p>`;

  const rv = r.v31;
  const cm = rv.cmp_v3_v31, cm2 = rv.cmp_v2_v31, cmOld = rv.cmp_v2_v3;
  const ev = rv.eval, evh = rv.eval_hist_v3, au = rv.audit, mg = rv.merge, lc = rv.layer_counts;
  const byTypeTxt = Object.entries(ev.by_type).map(([t, d]) =>
    `${esc(t)} ${(d.strict*100).toFixed(1)}%（n=${d.n}）`).join(' · ');
  const pctTxt = (x) => (x*100).toFixed(1) + '%';
  $('#v31-kpis').innerHTML = [
    kpi('v3 → v3.1 边权 ρ', cm.gate.spearman_relation_strength.toFixed(4), `共同 ${num(cm.pairs.common)} 边 · 阈值 ≥0.8 · 通过`, 'tone-gold'),
    kpi('v3 → v3.1 社群 ARI', cm.gate.ari_relation_strength.toFixed(4), `阈值 ≥0.7 · 通过 · NMI ${cm.community.relation_strength.nmi.toFixed(4)}`, 'tone-green'),
    kpi('v2 → v3.1 守门', `${cm2.gate.spearman_relation_strength.toFixed(4)} / ${cm2.gate.ari_relation_strength.toFixed(4)}`, '边权过阈 · 社群 ARI 未过（与 v2→v3.0 同型）', 'tone-c'),
    kpi('事件 / 边', `${num(cm.events.v31)} / ${num(cm.pairs.v31)}`, `v3.0 ${num(cm.events.v3)} / ${num(cm.pairs.v3)} · Jaccard ${cm.pairs.jaccard.toFixed(4)}`, 'tone-n'),
    kpi('受话评估 strict', pctTxt(ev.strict), `n=${ev.n} · v3.0 冻结 ${pctTxt(evh.strict)} · v2 ${pctTxt(ev.v2_same)} · selective ${pctTxt(ev.selective)}`, 'tone-green'),
    kpi('随机盲审一致率', pctTxt(au.v31_rate), `clear n=${au.n_clear} · v3.0 ${pctTxt(au.v30_rate)} · 同模型族非人工金标`),
    kpi('全量 LLM 复核', `${num(mg.n_judged)} / ${num(mg.n_rule_events)}`, `keep ${num(mg.verdict_counts.keep)} · fix ${num(mg.verdict_counts.fix)} · unclear ${num(mg.verdict_counts.unclear)} · 缺失 ${mg.n_missing}`, 'tone-gold'),
    kpi('全事件 / 进边', `${num(lc.n_events_all)} / ${num(lc.n_events_person)}`, `group ${num(lc.n_events_group)} · self ${num(lc.n_events_self)} · external ${num(lc.n_events_external)} · unresolved ${num(lc.n_events_unresolved)}（needs_llm ${num(lc.n_events_needs_llm)}）`, 'tone-n')
  ].join('');

  const fmtEv = (c, a, b) => `${num(c.events[a])} → ${num(c.events[b])}（${signed(c.events.delta)}）`;
  const fmtPair = (c, a, b) => `${num(c.pairs[a])} → ${num(c.pairs[b])} · J ${c.pairs.jaccard.toFixed(3)}`;
  const vrows = [
    ['事件数（person 层）', fmtEv(cm,'v3','v31'), fmtEv(cm2,'v2','v31'), fmtEv(cmOld,'v2','v3'), 'LLM 复核后统一受话口径'],
    ['边对数', fmtPair(cm,'v3','v31'), fmtPair(cm2,'v2','v31'), fmtPair(cmOld,'v2','v3'), `仅 v3.1 ${cm.pairs.only_v31} · 仅 v3.0 ${cm.pairs.only_v3}`],
    ['边权 ρ（综合 · 共同边）', cm.gate.spearman_relation_strength.toFixed(4), cm2.gate.spearman_relation_strength.toFixed(4), cmOld.gate.spearman_relation_strength.toFixed(4), `阈值 ≥0.8 · 均通过 · v3→v3.1 原始 ${cm.edge_spearman.raw_events.toFixed(4)} / 类型加权 ${cm.edge_spearman.type_weighted.toFixed(4)}`],
    ['边权 ρ（并集补零 · 综合）', cm.union_spearman.relation_strength.toFixed(4), cm2.union_spearman.relation_strength.toFixed(4), cmOld.union_spearman.relation_strength.toFixed(4), '不设阈值，只看方向一致'],
    ['Top-K 重合（20 / 50 / 100）', `${cm.topk.top20_overlap}/20 · ${cm.topk.top50_overlap}/50 · ${cm.topk.top100_overlap}/100`, `${cm2.topk.top20_overlap}/20 · ${cm2.topk.top50_overlap}/50 · ${cm2.topk.top100_overlap}/100`, `${cmOld.topk.top20_overlap}/20 · ${cmOld.topk.top50_overlap}/50 · ${cmOld.topk.top100_overlap}/100`, '综合强度排序'],
    ['人物度 ρ', cm.degree_spearman.value.toFixed(4), cm2.degree_spearman.value.toFixed(4), cmOld.degree_spearman.value.toFixed(4), '80 人表'],
    ['社群 ARI / NMI', `${cm.community.relation_strength.ari.toFixed(4)} / ${cm.community.relation_strength.nmi.toFixed(4)}`, `${cm2.community.relation_strength.ari.toFixed(4)} / ${cm2.community.relation_strength.nmi.toFixed(4)}`, `${cmOld.community.relation_strength.ari.toFixed(4)} / ${cmOld.community.relation_strength.nmi.toFixed(4)}`, '阈值 ARI ≥0.7 · v3→v3.1 通过；v2→两版均不过（社群重组）'],
    ['社群规模', `[${cm.community.relation_strength.sizes_base.join(', ')}] → [${cm.community.relation_strength.sizes_cur.join(', ')}]`, `[${cm2.community.relation_strength.sizes_base.join(', ')}] → [${cm2.community.relation_strength.sizes_cur.join(', ')}]`, `[${cmOld.community.relation_strength.sizes_base.join(', ')}] → [${cmOld.community.relation_strength.sizes_cur.join(', ')}]`, '综合强度社群，按规模降序'],
    ['类型加权社群 ARI', cm.community.type_weighted.ari.toFixed(4), cm2.community.type_weighted.ari.toFixed(4), cmOld.community.type_weighted.ari.toFixed(4), '参考指标，不单独设阈'],
    ['验收闸门', cm.gate.pass ? '通过' : '未通过', cm2.gate.pass ? '通过' : '未通过', cmOld.gate.pass ? '通过' : '未通过', 'ρ≥0.8 且 ARI≥0.7 才通过'],
  ];
  $('#v31-gate-table tbody').innerHTML = vrows.map(x =>
    `<tr><td>${esc(x[0])}</td><td class="num strong">${esc(x[1])}</td><td class="num">${esc(x[2])}</td><td class="num">${esc(x[3])}</td><td>${esc(x[4])}</td></tr>`).join('');

  $('#v31-eval').innerHTML = `<h4>200 条冻结评估（v3.1 vs v3.0）</h4>
    <p style="margin:0 0 8px;font-size:12.5px;color:var(--muted);line-height:1.7">可评估 ${ev.n} 条：v3.1 strict ${pctTxt(ev.strict)}、selective ${pctTxt(ev.selective)}；同一批样本上 v3.0 冻结层 strict ${pctTxt(evh.strict)}、selective ${pctTxt(evh.selective)}，v2 口径 ${pctTxt(ev.v2_same)}。分类型 strict（v3.1）：${byTypeTxt}。评估状态：${Object.entries(ev.status).map(([k,n]) => `${esc(k)} ${n}`).join(' · ')}。注：200 条 truth 来自旧 LLM 预标注/修正口径，非人工金标；v3.1 的增益主要来自把规则层全部送 LLM 读原文，而不是只审 needs_llm 残差。</p>`;

  const bstat = au.status, pt = au.person_subset;
  const aTypeV31 = Object.entries(au.by_type_v31).map(([t, d]) => `${esc(t)} ${d.match}/${d.n}`).join(' · ');
  const aTypeV30 = Object.entries(au.by_type_v30).map(([t, d]) => `${esc(t)} ${d.match}/${d.n}`).join(' · ');
  const ci = (x) => `[${(x[0]*100).toFixed(1)}%, ${(x[1]*100).toFixed(1)}%]`;
  $('#v31-audit').innerHTML = `<h4>随机盲审：规则层 200 条简单随机源事件（seed ${au.seed}）</h4>
    <p style="margin:0 0 8px;font-size:12.5px;color:var(--muted);line-height:1.75">盲审只给原句/上下文/事件类型/说话人/引语，不给任何规则或 v3.1 判定；样本为规则层 6,694 条源事件简单随机 200 条（同一源事件拆出的多条二元边按 1 条计）。盲审状态：clear ${bstat.clear ?? 0} · invalid ${au.valid_false} · unclear ${au.unclear}。在 clear 可比的 ${au.n_clear} 条上：v3.1 一致 ${au.v31_match}/${au.n_clear} = ${pctTxt(au.v31_rate)}（Wilson 95% CI ${ci(au.v31_ci95)}），重放的 v3.0 生产层一致 ${au.v30_match}/${au.n_clear} = ${pctTxt(au.v30_rate)}（CI ${ci(au.v30_ci95)}）；全部 ${num(au.direct_common)} 条源事件中 v3.0→v3.1 判定签名相同 ${num(au.direct_same)} 条（${pctTxt(au.direct_same/au.direct_common)}）。人物受话子集 ${pt.n} 条中，任一受话人重合 ${pt.match_any_overlap} 条（${pctTxt(pt.match_rate_any_overlap)}）、集合完全一致 ${pt.exact_same_set} 条（${pctTxt(pt.exact_same_set_rate)}）。分类型（一致/可比）：v3.1 ${aTypeV31}；v3.0 ${aTypeV30}。边界：同模型族 LLM 盲审，不是独立人工金标；invalid ${au.valid_false}/${au.n} 多为规则层说话人错标——v3.1 只复核受话人，未改说话人。</p>`;

  const hr = r.human_review;
  const hrCands = [
    ['production_v3', '生产合并 v3（当前）'],
    ['rule_v3', 'v3 规则层（复核包展示）'],
    ['pilot_llm', '试点 LLM 判定'],
    ['pre_annotation_truth', '预标注参照（200 条口径）'],
    ['v2', 'v2 冻结基线']
  ];
  const hrEx = (cat, k) => `${hr.by_category[cat].exact[k].exact}/${hr.by_category[cat].n}（${pct(hr.by_category[cat].exact[k].rate,1)}）`;
  $('#hr-kpis').innerHTML = [
    kpi('复核完成度', `${hr.coverage.answered}/${hr.coverage.total_items}`, `agree 51 · 选 LLM 51 · 选 v3 7 · 自填 ${hr.choices.other} · 跳过 ${hr.coverage.unclear}`, 'tone-gold'),
    kpi('人工确认 · 试点 LLM', pct(hr.candidates.pilot_llm.exact_rate,1), `精确匹配 ${hr.candidates.pilot_llm.exact}/118 · 元素级 F1 ${hr.candidates.pilot_llm.f1.toFixed(3)} · P ${hr.candidates.pilot_llm.precision.toFixed(3)} / R ${hr.candidates.pilot_llm.recall.toFixed(3)}`, 'tone-green'),
    kpi('人工确认 · 生产 v3', pct(hr.candidates.production_v3.exact_rate,1), `规则层 ${pct(hr.candidates.rule_v3.exact_rate,1)} · 预标注参照 ${pct(hr.candidates.pre_annotation_truth.exact_rate,1)} · v2 ${pct(hr.candidates.v2.exact_rate,1)}`, 'tone-c'),
    kpi('needs_llm=False 漏检', `${hr.needs_llm.false.choices.llm} 条`, `人工选 LLM ${hr.needs_llm.false.choices.llm}/${hr.needs_llm.false.n} · 试点 LLM ${pct(hr.needs_llm.false.exact_rate.pilot_llm,1)} vs 规则层 ${pct(hr.needs_llm.false.exact_rate.rule_v3,1)}`, 'tone-n')
  ].join('');
  $('#hr-table tbody').innerHTML = hrCands.map(([k, label]) => {
    const a = hr.candidates[k];
    return `<tr><td>${esc(label)}</td><td class="num strong">${a.exact}/${a.n}（${pct(a.exact_rate,1)}）</td><td class="num">${hrEx('contest', k)}</td><td class="num">${hrEx('spot', k)}</td><td class="num">${hrEx('edge', k)}</td><td class="num">${a.f1.toFixed(3)}</td></tr>`;
  }).join('');
  const ng = hr.needs_llm, sn = hr.sensitivity;
  const deltaPp = ((sn.new_strict_accuracy - sn.old_strict_accuracy) * 100);
  const deltaTxt = (deltaPp >= 0 ? '+' : '') + deltaPp.toFixed(1) + 'pp';
  $('#hr-note').innerHTML = `<h4>复核发现与下一步</h4>
    <p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.75">① 试点 LLM 在定向样本上精确匹配 ${pct(hr.candidates.pilot_llm.exact_rate,1)}，明显高于生产合并 v3 的 ${pct(hr.candidates.production_v3.exact_rate,1)} 与规则层 ${pct(hr.candidates.rule_v3.exact_rate,1)}；差距主要来自 LLM 覆盖范围（needs_llm 门槛）与生产合并输出差异，不是同一层的公平比较。<br>② needs_llm=False 的 ${ng.false.n} 条里人工仍有 ${ng.false.choices.llm} 条选 LLM：该组试点 LLM 精确率 ${pct(ng.false.exact_rate.pilot_llm,1)}、规则层仅 ${pct(ng.false.exact_rate.rule_v3,1)}，门槛存在假阴性，是下一版最明确的扩展点。<br>③ 把 ${sn.reviewed_in_evaluable} 条复核子集的人工裁决替换进 200 条评估，strict 从 ${pct(sn.old_strict_accuracy,1)} 变为 ${pct(sn.new_strict_accuracy,1)}（${sn.new_correct}/${sn.n_evaluable}，${deltaTxt}）；子集非随机，不能外推为全语料准确率。<br>④ ${hr.customs.length} 条自填多为“众人/群体代词”与多受话情形，v3 与 LLM 均会漏判或误配——v3.1 已按统一口径重新处理 group_pronoun、非名册受话（external）与明确并列多受话（拆为多条二元边），并在 200 条随机盲审中复核。</p>`;

  const cf = r.confidence, k = cf.known_case;
  const confLabel = {'1.0': 'high (1.0)', '0.6': 'medium (0.6)', '0.3': 'low (0.3)'};
  const distTxt = Object.entries(cf.dist || {}).map(([conf, n]) => `${confLabel[conf] || conf}：${num(n)} 条`).join(' · ');
  $('#rel-confidence').innerHTML = (cf.low_conf_share > 0 && k)
    ? `<b>低可靠拦截：</b>低可靠事件占 ${pct(cf.low_conf_share,2)}；典型是 ${esc(k.pair[0])}—${esc(k.pair[1])}，${k.raw_events} 条事件全部低可靠，类型加权仅 ${k.type_weighted.toFixed(2)}，综合强度 ${k.relation_strength.toFixed(3)}，排名从 ${k.rank_raw} 降到 ${k.rank_strength}。这类边在图上仍保留证据，但不进入强关系叙述。`
    : `<b>证据置信度（v3.1 全量 LLM 受话复核层）：</b>${num(cf.n_events)} 条二元事件由 LLM 读原文复核后的受话判定层给出（${distTxt}）；规则层 6,694 条源事件中 keep ${num(mg.verdict_counts.keep)}、fix ${num(mg.verdict_counts.fix)}、unclear ${num(mg.verdict_counts.unclear)}、fix 空 ${mg.fix_empty}。外部受话 ${num(lc.n_events_external)} 条（kind=external，保留原文称谓）与 unresolved ${num(lc.n_events_unresolved)} 条（其中 needs_llm=${num(lc.n_events_needs_llm)}）不进入边权；多人受话 ${mg.multi_recipient_events} 条按原文明确并列拆为多条二元边；group ${num(lc.n_events_group)} 条、self ${num(lc.n_events_self)} 条单列。`;
})();

// ================= 后四十回 =================
(function renderCont(){
  const c = DATA.cont;
  const cmp = c.comparisons.find(x => x.pair[1] === '程本_81_120') || c.comparisons[c.comparisons.length-1];
  const r81 = c.ranges['程本_81_120'];
  $('#cont-kpis').innerHTML = [
    kpi('81–120 事件 / 边', `${num(r81.n_events)} / ${num(r81.n_edges)}`, `${r81.n_communities} 个社群 · 模块度 ${r81.modularity}`, 'tone-gold'),
    kpi('活跃人物', `${cmp.n_nodes_active_b} / 80`, '至少 1 条事件；1–80 为 79 / 80'),
    kpi('度排名相关', cmp.spearman_degree_all80.toFixed(4), `top10 重合 ${cmp.top10_degree_overlap}/10 · 共同边 ${cmp.n_common_edges}`, 'tone-n'),
    kpi('社群 ARI', cmp.community_ari.toFixed(4), `NMI ${cmp.community_nmi.toFixed(4)} · 边权 ρ ${cmp.spearman_edge_weight_common.toFixed(4)}`, 'tone-c')
  ].join('');

  $('#cont-bands').innerHTML = BAND_LAYERS.map(b => {
    const d = c.band_type_mix[b];
    if (!d) return '';
    const segs = Object.entries(TYPE_COLORS).map(([t,color]) => {
      const v = d[t] || 0;
      return `<span class="seg" style="width:${(v*100).toFixed(3)}%;background:${color}" title="${t} ${pct(v,2)}"></span>`;
    }).join('');
    return `<div class="band-row">
      <div class="band-label">${b}</div>
      <div class="band-num">${num(d.n_events)} 事件<br><span>${d.per_chapter}/回</span></div>
      <div class="band-track">${segs}</div>
    </div>`;
  }).join('');

  $('#cont-char-table tbody').innerHTML = c.characters.map(x => `
    <tr>
      <td><b>${esc(x.name)}</b></td>
      <td class="num" data-v="${x.deg80}">${num(x.deg80,1)}</td>
      <td class="num" data-v="${x.rank80}">${x.rank80}</td>
      <td class="num" data-v="${x.deg8120}">${num(x.deg8120,1)}</td>
      <td class="num" data-v="${x.rank8120}">${x.rank8120}</td>
      <td class="num" data-v="${x.active}">${x.active}</td>
      <td class="num" data-v="${x.perchap}">${x.perchap.toFixed(2)}</td>
      <td class="num ${x.change>0?'up':(x.change<0?'down':'')}" data-v="${x.change}">${signed(x.change)}</td>
      <td>${x.group ? `<span class="gid">G${x.group}</span>` : '<span class="gid g0">—</span>'}</td>
    </tr>`).join('');

  $('#cont-communities').innerHTML = c.communities.map(g => `
    <article class="comm">
      <div class="comm-head"><span class="idx">G${g.id}</span><h4>${esc(g.title)}</h4><span class="chip">${g.size} 人</span></div>
      <p>${g.members.map(esc).join(' · ')}</p>
    </article>`).join('');

  $('#cont-top-edges tbody').innerHTML = c.top_edges.map(e => `
    <tr><td><b>${esc(e.pair[0])}</b> — ${esc(e.pair[1])}</td><td class="num" data-v="${e.weight}">${num(e.weight)}</td></tr>`).join('');

  $('#cont-risers tbody').innerHTML = c.edge_risers.map(e => `
    <tr><td><b>${esc(e.pair[0])}</b> — ${esc(e.pair[1])}</td>
    <td class="num" data-v="${e.w_1_80}">${num(e.w_1_80)}</td>
    <td class="num" data-v="${e.w_81_120}">${num(e.w_81_120)}</td>
    <td class="num strong" data-v="${e.ratio_per_chapter}">${num(e.ratio_per_chapter,1)}×</td></tr>`).join('');

  const oov = c.oov.map(x => `${esc(x.name)}（${x.count}）`).join('、');
  $('#cont-warnings').innerHTML = `<b>1. 底本与作者的混淆：</b>81–120 的差异同时包含续作者文风与程甲本编辑层。版本控制显示 1–80 与庚辰本逐字相同（仅第 14 回 13 处异体字），所以“换底本”本身可忽略，但“作者—底本”仍无法完全分离。<br>
  <b>2. OOV 只是粗筛：</b>后四十回用同一 80 人表，未入表人物只统计覆盖率。发言动词窗口的 OOV 候选包括 ${oov} 等，多数是“便說/眾人/那人”这类叙述词，不是人物名，未进入任何网络。<br>
  <b>3. 事件类型以對話为主：</b>81–120 對話占 91.3–93.8%，衝突/幫助的百分比变化虽然方向清楚，但绝对量小，不能单独支撑“续书更平和/更温情”的结论。<br>
  <b>4. 每回强度比有平滑：</b>上升边用 +1 平滑后的每回比值，低基数对（如 1 vs 45）会被放大；应结合 1–80 的绝对量一起读。<br>
  <b>5. 覆盖率：</b>81–120 段落人物命中率 ${pct(c.coverage.min,1)}–${pct(c.coverage.max,1)}，与人物表规模一致；未命中段落多为纯叙述/诗词。`;
})();

// ================= 脂批分层 =================
(function renderLayers(){
  const L = DATA.layers;
  const vStats = Object.values(L.version_layers);
  const pStats = Object.values(L.position_layers);
  const totalV = vStats.reduce((a,b) => a+b.n_comments, 0);
  const totalP = pStats.reduce((a,b) => a+b.n_comments, 0);
  $('#layer-kpis').innerHTML = [
    kpi('版本层批语', num(totalV), `甲戌 ${num(L.version_layers['甲戌本'].n_comments)} · 庚辰 ${num(L.version_layers['庚辰本'].n_comments)} · 蒙府 ${num(L.version_layers['蒙府本'].n_comments)}`),
    kpi('批型层批语', num(totalP), `侧批 ${num(L.position_layers['侧批'].n_comments)} · 双行夹批 ${num(L.position_layers['双行夹批'].n_comments)}`, 'tone-n'),
    kpi('版本层 NCAG 相关', L.version_stability['甲戌本 vs 庚辰本'].spearman_ncag.toFixed(3), '甲戌 vs 庚辰；蒙府参与时降到 0.52–0.54', 'tone-gold'),
    kpi('批型层 NCAG 相关', L.position_stability['侧批 vs 眉批'].spearman_ncag.toFixed(3), '侧批 vs 眉批；双行夹批 vs 回前总批 0.554', 'tone-green')
  ].join('');

  let layerMode = 'version';
  let bayesMode = 'top';

  function layerCard(d){
    const top = d.top || [];
    const bottom = d.bottom || [];
    const bands = ['1-20','21-40','41-60','61-80'];
    const total = Object.values(d.band_dist).reduce((a,b)=>a+b,0) || 1;
    const mini = bands.map(b => `<span style="flex:${(d.band_dist[b]||0)/total}" title="${b}: ${d.band_dist[b]||0} 条"></span>`).join('');
    const list = (rows, pos) => rows.length ? rows.map(x => `<li><span class="nm">${esc(x.name)}</span><span class="vv">${x.count} 条 · <span class="${ncolor(x.ncag_layer)}">${x.ncag_layer.toFixed(1)}</span></span></li>`).join('') : '<li><span class="nm" style="color:var(--muted)">样本不足，未列</span></li>';
    return `<article class="layer-card">
      <div class="layer-head"><h4>${esc(d.name)}</h4><span class="chip">${num(d.n_comments)} 条</span></div>
      <div class="layer-meta">${d.n_chapters} 回 · 平均第 ${d.mean_chapter} 回 · 提及 ${d.n_characters_mentioned} 人 · 先验均值 ${d.prior_mean}</div>
      <div class="mini-band">${mini}</div>
      <div class="layer-cols">
        <div><div class="mini-title">高关注端点</div><ul class="mini-list">${list(top,true)}</ul></div>
        <div><div class="mini-title">低关注端点</div><ul class="mini-list">${list(bottom,false)}</ul></div>
      </div>
    </article>`;
  }

  function renderLayerCards(){
    const set = layerMode === 'version' ? L.version_layers : L.position_layers;
    $('#layer-cards').innerHTML = Object.values(set).map(layerCard).join('');
    const stab = layerMode === 'version' ? L.version_stability : L.position_stability;
    $('#layer-stability-table tbody').innerHTML = Object.entries(stab).map(([k,v]) => `
      <tr><td>${esc(k)}</td><td class="num" data-v="${v.n_common}">${v.n_common}</td>
      <td class="num" data-v="${v.spearman_rate}">${v.spearman_rate.toFixed(3)}</td>
      <td class="num" data-v="${v.spearman_ncag}">${v.spearman_ncag.toFixed(3)}</td>
      <td class="num" data-v="${v.top8_jaccard}">${v.top8_jaccard.toFixed(3)}</td></tr>`).join('');
  }

  $$('.pill[data-layer-mode]').forEach(btn => btn.addEventListener('click', () => {
    layerMode = btn.dataset.layerMode;
    $$('.pill[data-layer-mode]').forEach(b => b.classList.toggle('active', b === btn));
    renderLayerCards();
  }));

  renderLayerCards();

  const bandRows = [];
  Object.entries(L.band_controlled).forEach(([band, rec]) => {
    Object.entries(rec).forEach(([k,v]) => {
      if (k.includes(' vs ') && v && v.spearman_ncag !== undefined) {
        bandRows.push(`<tr><td>${esc(band)}</td><td>${esc(k)}</td>
          <td class="num" data-v="${v.n_common}">${v.n_common}</td>
          <td class="num" data-v="${v.spearman_rate}">${v.spearman_rate.toFixed(3)}</td>
          <td class="num" data-v="${v.spearman_ncag}">${v.spearman_ncag.toFixed(3)}</td></tr>`);
      }
    });
  });
  $('#layer-band-table tbody').innerHTML = bandRows.join('');

  function renderBayes(){
    const rows = bayesMode === 'top' ? L.bayes.top10 : L.bayes.bottom10;
    $('#bayes-table tbody').innerHTML = rows.map(x => `
      <tr><td class="num" data-v="${x.rank_bayes}">${x.rank_bayes}</td>
      <td><b>${esc(x.name)}</b></td>
      <td class="num" data-v="${x.c}">${x.c}</td>
      <td class="num" data-v="${x.opp}">${num(x.opp)}</td>
      <td class="num" data-v="${x.p_post}">${x.p_post.toFixed(3)}</td>
      <td class="num ${ncolor(x.ncag_orig)}" data-v="${x.ncag_orig}">${x.ncag_orig.toFixed(1)}</td>
      <td class="num strong ${ncolor(x.ncag_bayes)}" data-v="${x.ncag_bayes}">${x.ncag_bayes.toFixed(1)}</td>
      <td class="num ${x.rank_change>0?'up':(x.rank_change<0?'down':'')}" data-v="${x.rank_change}">${signed(x.rank_change)}</td></tr>`).join('');
  }
  $$('.pill[data-bayes]').forEach(btn => btn.addEventListener('click', () => {
    bayesMode = btn.dataset.bayes;
    $$('.pill[data-bayes]').forEach(b => b.classList.toggle('active', b === btn));
    renderBayes();
  }));
  renderBayes();

  $('#layer-caveats').innerHTML = `<b>四条边界：</b><br>${L.caveats.map((x,i) => `${i+1}. ${esc(x)}`).join('<br>')}<br><b>怎么读：</b>版本层的“甲戌/庚辰/蒙府”是批语保存于哪种抄本，不是写作年代；甲戌本集中在前二十回，必须看同回目带控制。批型层是文本层次，不是严格时间序列。机会校正只按人物出场回目的批语数，未控制批语长度与批者身份。`;
})();

// ================= 外部研究 =================
(function renderLit(){
  const L = DATA.lit;
  $('#lit-boundary').innerHTML = `<b>无金标边界：</b>${esc(L.boundary)}`;
  $('#lit-studies').innerHTML = L.studies.map(s => `
    <article class="study">
      <div class="year">${esc(s.tag)}</div>
      <h4>${esc(s.title)}</h4>
      <div class="cite">${esc(s.authors)} · ${esc(s.venue)}${s.link ? ` · <a href="${esc(s.link)}" target="_blank" rel="noopener">原文</a>` : ''}</div>
      <p class="method"><b>方法：</b>${esc(s.method)}</p>
      <ul>${s.findings.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
      <div class="kv ok">能用什么</div>
      <ul>${s.can.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
      <div class="kv no">不能用什么</div>
      <ul>${s.cannot.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
    </article>`).join('');

  $('#lit-compare tbody').innerHTML = L.compare.map(row => `<tr><td><b>${esc(row[0])}</b></td><td>${esc(row[1])}</td><td>${esc(row[2])}</td></tr>`).join('');
  $('#lit-questions').innerHTML = L.questions.map(([q,a]) => `<article class="card"><h4>${esc(q)}</h4><p style="margin:0;font-size:12.5px;color:var(--muted)">${esc(a)}</p></article>`).join('');
  $('#lit-refs').innerHTML = `<ol style="margin:0;padding-left:20px">
    <li>Fan C, Li Y. Network Extraction and Analysis of Character Relationships in Chinese Literary Works. <i>Computational Intelligence and Neuroscience</i>, 2022: 7295834. <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC9124099/" target="_blank" rel="noopener">PMC9124099</a></li>
    <li>陈蕾, 胡亦旻, 艾苇, 胡俊峰. 《红楼梦》中社会权势关系的提取及网络构建. <i>中文信息学报</i>, 2015, 29(5): 189–197+207.</li>
    <li>潘欣源. 计算机时代下的大观园——通过复杂网络研究红楼梦人物关系. <i>科技资讯</i>, 2015(26): 259–260.</li>
    <li>Granovetter M S. The Strength of Weak Ties. <i>American Journal of Sociology</i>, 1973, 78(6): 1360–1380. <a href="https://doi.org/10.1086/225469" target="_blank" rel="noopener">doi</a></li>
  </ol>`;
})();
</script>
</body>
</html>
"""


def main():
    payload = build_payload()
    json_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    html = TEMPLATE.replace("__PAYLOAD__", json_text)
    out = FIGURES / "analysis_v2.html"
    out.write_text(html, encoding="utf-8")
    print("wrote", out, f"{out.stat().st_size/1024:.1f} KB")
    print("payload chars", len(json_text))
    print("edges", len(payload["rel"]["edges"]),
          "characters", len(payload["cont"]["characters"]),
          "communities", len(payload["rel"]["community_rosters"]))


if __name__ == "__main__":
    main()
