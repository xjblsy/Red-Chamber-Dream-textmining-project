# -*- coding: utf-8 -*-
"""全链复现脚本 run_all.py：按依赖顺序执行 00–30 号脚本（LLM 批次为冻结重放）。

用法：
  python -X utf8 run_all.py            # 全部（含 LLM 判定层的离线 merge 重放）
  python -X utf8 run_all.py --no-llm   # 跳过所有 LLM 相关步骤（纯规则层复现）
  python -X utf8 run_all.py --from 20  # 从指定编号脚本开始
  python -X utf8 run_all.py --dry      # 只打印将执行的命令，不运行

说明：
- 需要联网/LLM API 的步骤只有「生成批次后的判定」环节，且该项目把全部判定
  输出固化在 data/wide/annotation/ 下：
  · v3.1：57 批受话人复核（recipient_v31_batches 历史冻结，out 已并入判定文件）；
  · v3.2：55 批说话人/事件成立性复核（speaker_v32_batches/out_1..55.json）+ 9 条
    定向补判（speaker_v32_fix9/out.json，已回写批次文件）；
  · 盲审：5 批（recipient_v31_audit/out_1..5.json）。
  merge 步骤（24 merge-prod / 29 merge / 30 merge / 31 merge）离线可重放；
- 本脚本本身不调用任何 LLM；如需重做判定，须另行重建批次并回填 out_N.json；
- 17 号脚本需要联网抓取维基文库 120 回汇校本（数据已固化在 data/continuation/，
  离线环境下可跳过 17 直接跑 20）。
"""
import subprocess
import sys

SCRIPTS = [
    ("00", "build_wide_characters.py", []),
    ("01", "stage_a_units.py", []),
    ("02", "stage_b_events.py", []),
    ("03", "stage_c_networks.py", []),
    ("04", "e1_representation.py", []),
    ("05", "e2_ncag.py", []),
    ("06", "e3_time.py", []),
    ("07", "figures.py", []),
    ("08", "audit_metrics.py", []),
    ("09", "expansion_figures.py", []),
    ("10", "wide_pipeline.py", []),
    ("11", "mgks.py", []),
    ("12", "build_explorer.py", []),
    ("13", "zhipi_supplement.py", []),
    ("14", "audit_wide_labels.py", []),
    ("15", "build_annotation.py", []),
    ("16", "interpretation_stats.py", []),
    ("17", "fetch_120.py", []),
    ("18", "relation_model.py", []),
    ("19", "comment_layers.py", []),
    ("20", "continuation.py", []),
    ("21", "build_analysis_page.py", []),
    ("22", "build_site.py", []),
    ("23", "llm_annotation.py", []),
    ("24", "recipient_llm.py", ["merge-prod"]),
    ("25", "eval_recipient.py", []),
    ("26", "review_package.py", []),
    ("27", "compare_recipient_versions.py", []),
    ("28", "recipient_human_review.py", []),
    ("29", "recipient_v31.py", ["merge"]),
    ("30", "recipient_v31_audit.py", ["merge"]),
    ("31", "speaker_review.py", ["merge"]),
]

LLM_ONLY = {"23", "24", "28", "29", "30", "31"}


def main():
    args = set(sys.argv[1:])
    dry = "--dry" in args
    no_llm = "--no-llm" in args
    start = 0
    for a in args:
        if a.startswith("--from"):
            start = int(a.split("=")[1])

    ok, failed = [], []
    for num, name, extra in SCRIPTS:
        if int(num) < start:
            continue
        if no_llm and num in LLM_ONLY:
            print(f"[skip llm] {num}_{name}")
            continue
        cmd = [sys.executable, "-X", "utf8", f"scripts/{num}_{name}"] + extra
        print("$ " + " ".join(cmd), flush=True)
        if dry:
            continue
        r = subprocess.run(cmd)
        if r.returncode != 0:
            failed.append(num)
            print(f"[FAILED] {num}_{name}", flush=True)
        else:
            ok.append(num)

    print(f"\ndone: {len(ok)} ok, {len(failed)} failed",
          f"({', '.join(failed)})" if failed else "")


if __name__ == "__main__":
    main()
