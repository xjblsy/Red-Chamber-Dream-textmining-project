# 《红楼梦》人物互动与评点关注的双视角网络分析 · 项目说明

本目录是按 [`研究方案.md`](研究方案.md) 与 [`实验计划.md`](实验计划.md) 完成的一次全流程实验：以《红楼梦》前八十回正文和脂砚斋批语为语料，分别构建"正文叙事互动网络"与"脂批人物—批语二部关注网络"，计算叙事—评点关注差异指数 **NCAG**（Narrative–Critical Attention Gap），并完成表示对照（E1）、主实验（E2）、时间粒度敏感性（E3）与质量核验。

在核心实验之上，按 [`拓展研究.md`](拓展研究.md) 的两条主线组织了 **双世界图模型（DWGM）** 架构：图 7 以"观测—状态—转移—读出"呈现正文人物网络的时间状态，图 8 以共享人物表比较正文与脂批两个观测通道。架构设计与文献检索见 [`报告/拓展_双世界图模型架构.md`](报告/拓展_双世界图模型架构.md)。

随后把架构落到可计算层面：**MGKS（多阶图谱 Koopman–谱系动力学）** 将人物、事件边、场景超边提升为 371 维状态序列，用 rank-16 DMD 学转移，用多尺度 heat-kernel 谱与 NCAG 对接脂批，并用反事实干预检验模型；人物扩到 **80 人**（30 核心 + 50 扩展），新增 **124 条场景超边**，仍严格限定前八十回。技术与结果见 [`报告/拓展_多阶图谱动力学.md`](报告/拓展_多阶图谱动力学.md)，交互入口为单文件离线页面 [`figures/mgks_explorer.html`](figures/mgks_explorer.html)：点击任一人物即可进入以其为中心的自我网络（1/2 跳切换、`?ego=` 深链），点击任一连边可展开"人物对"卡查看**边权依据**（正文事件条数与原文节选、批语 Jaccard 与共同批语原文），并新增 **对照 · Dual** 标签页把正文—脂批双视角图做成同布局双面板（`?dual=` 深链），另有超图原生谱与反事实回溯检验两个方法通道。

对第 59、67 回缺失脂批做了外部检索（[报告](报告/脂批补全检索.md)）：从《汇评脂批石头记》补得 6 条（戚序 2、靖藏 4），若并入仅新增核心 2 条、宽口径 4 条提及边（0.15%/0.26%）；因版本口径与庚辰/己卯/甲戌底本不同、且靖藏批真伪有争议，**只作覆盖度说明，不并入主口径**。

2026-12-14 的改进与拓展集中在五个方向（受话判定 v3 / 关系强度 v3 随后于 2026-12-15 升级为 v3.1、2026-12-17 升级为 v3.2 现行层；v2、v3.0、v3.1 产物均冻结保留作对照，见下三段）：① **受话判定 v3**：规则层统一节点、分开 hearer/target、在场≠参与，残余 2,714 条候选交 LLM 终审（fix 1,571 / keep 999 / unclear 144），二元事件 7,236→5,141、边 528→439；② **关系强度 v2 → v3**：多分量模型（当时口径 v3：5,141 事件 / 439 边 / 5 群，今为 v3.0 冻结层），v2 产物冻结在 `results/wide/relation_model_v2_frozen/` 专作对照；③ **后四十回独立对照**：抓取维基文库 120 回汇校本，把 81–120 作为独立层、不并入前八十回，并以“程本 1–80”作版本控制；④ **脂批历时分层**：按版本（甲戌/庚辰/蒙府/其他）、批型与同回目带检验 NCAG 稳健性；⑤ **外部研究检索**：确认无公开逐对金标，Fan & Li (2022)、陈蕾等 (2015)、潘欣源 (2015)、Granovetter (1973) 仅作理论与结论参照。四部分汇总在单文件页面 [`figures/analysis_v2.html`](figures/analysis_v2.html)，详细报告见文末索引。

2026-12-15 完成 **118 条人工复核回交**（`recipient_review_20261215_1242.json` → `scripts/28_recipient_human_review.py` → `results/wide/annotation/recipient_human_review.json`）：118/118 已答（agree 51、选 LLM 51、选 v3 7、自填 9）。在定向复核样本上，人工判定精确匹配：试点 LLM 86.4% > 预标注参照 62.7% > 生产合并 v3 61.9% > 规则层 49.1% > v2 33.9%；`needs_llm=False` 的 52 条中仍有 17 条人工选 LLM（试点 LLM 92.3% vs 规则层 61.5%），门槛存在假阴性；把复核子集替换进 200 条评估后 strict 75.4%→70.95%（−4.5pp，子集非随机、不外推）。

2026-12-15 当天在人工复核后落地 **受话判定 v3.1**（人工检验不再增加，转向全量 LLM 读原文复核；该层已于 2026-12-17 被 v3.2 取代并冻结，见下段）：把规则层全部 **6,694 条源事件**按 2,455 句组切 **57 批 prompt** 逐条交 LLM 读原文重审（替代 v3.0 仅复核 2,714 条 `needs_llm` 残差的生产合并层），并统一 `group_pronoun` / 非名册受话（`external`）/ 并列多人受话（拆边）三类口径。合并结果：keep 3,572 / fix 3,096 / unclear 26（missing 0 / dup 0 / extra 0 / bad 0），应用后全事件 **6,854**、person 事件 **4,735**、边 **411**（對話 4,407 / 衝突 141 / 贈予·傳話 140 / 幫助·合作 47）；`needs_llm` 语义重标定为“LLM 复核后仍未解决”（True 49 条）。验证：200 条冻结评估 strict **84.36%** / selective **88.30%**（v3.0 冻结 75.42% / 78.49%，同批 v2 64.25%）；新随机盲审 200 条（seed 20261215，clear 160）v3.1 一致 **156/160 = 97.50%**（CI 93.75–99.02%）vs v3.0 重放 **126/160 = 78.75%**（CI 71.78–84.38%），但盲审同时暴露 37 条说话人/事件不成立（`invalid`，v3.1 未改说话人层）。结构守门：v3.0→v3.1 边权 ρ=0.9197 过线、社群 ARI 0.7212 / NMI 0.7998（阈值 0.7，刚过闸）；v2→v3.1 ρ=0.8505 过线、ARI 0.3923 未过线（6 群 [23,18,17,11,10,1]）。技术报告见 [`报告/受话人判定_v3.1_全量LLM复核与统一口径.md`](报告/受话人判定_v3.1_全量LLM复核与统一口径.md)。

2026-12-16/17 落地 **受话判定 v3.2（现行层）**：对规则层全部 **6,694 条源事件**做说话人/事件成立性全量 LLM 读原文复核（**55 批 + 9 条补判**，keep 5,320 / fix 1,374 / invalid 49，missing 0 / dup 0 / extra 0），`needs_llm` 清零；应用后全事件 **6,800**（hearer 4,610 / target 343 / self 6 / group 592+240 / external 534+444 / none 31）、person 事件 **4,953**、边 **401**（對話 4,610 / 衝突 154 / 贈予·傳話 140 / 幫助·合作 49）。验证：200 条评估可评 184 条，strict **78.8%** / selective **91.19%**（v3.2 同时复核说话人与成立性，评估口径宽于 v3.1 的受话口径；受话可比子集 84.3% 与 v3.1 持平）；随机盲审 160 clear 中 v3.2 一致 **157/160 = 98.12%**；结构守门 v3.1→v3.2 边权 ρ=**0.9384**、社群 ARI **0.7419** 过线，v3.0→v3.2（0.8971/0.6262）与 v2→v3.2（0.8786/0.3869）未过线。同期完成：**后四十回升 v3.2c**（81–120 全量 LLM 复核，43 批；三范围统一口径：庚辰 1–80 = 程本 1–80 = 4,953 事件 / 401 边，Spearman 1.0；81–120 = **2,389 事件 / 244 边 / 62 人**，度秩 ρ=0.5383、社群 ARI 0.1286）；**带符号网络**（401 对 = 319 纯正 / 8 纯负 / 74 混合，2,703 三角 **92.12%** 符合 Heider 结构平衡 vs 符号置乱 86.44%，p=0.002；112 对高争议边 LLM 读原文判极性，与规则符号 2-way 一致 **80.3%**、15 条分歧，见 [`figures/signed_network.html`](figures/signed_network.html)）；**嵌入语义对齐**（bge-small-zh-v1.5：语义通道 ρ=**0.7667** 高于统计通道 0.6509；批语锚点同回 top1 检索 11.32% vs 随机 4.82%，p=3e-60）；**稳健性补强**（块长敏感性 + 多重检验校正 + 标注误差注入 → `results/wide/robustness_supplement.json`）。综合总结已重写为只呈现现行层的 [`报告/研究总结_目标方法结果与价值.md`](报告/研究总结_目标方法结果与价值.md)（版本迭代史入附录 A），并新增 [`报告/评委视角审视_存疑与补充.md`](报告/评委视角审视_存疑与补充.md)。

**统一站点入口**：[`figures/site.html`](figures/site.html) 把分析台、MGKS 交互浏览器与带符号网络三页融合为一个离线单文件网站（773.2 KB）：总览首页（研究问题 + 三条主张与证据等级 + 迷你社群网络 + KPI + 11 个模块入口）+ 正文图谱 / 双视角 Dual / 动力学 / 谱系 / 反事实 / 验证 + 关系强度 / 后四十回 / 脂批分层 / 外部研究 / 带符号网络共 12 个视图，统一导航与 `#hash` 深链；全站已按受话判定 v3.2 重算（后四十回对照升级为 v3.2c 统一口径），`#rel` 页含受话 v3/v3.1/v3.2 对照与守门、200 条评估与随机盲审区块。各页 CSS 分别作用域化到 `#suite-analysis` / `#suite-signed`，脚本以 IIFE + `window.MGKS` / `window.ANALYSIS` 暴露接口，互不污染。由 `scripts/22_build_site.py` 从三页自动拼装，不手工复制。

**在线部署（GitHub Pages）**：仓库根目录的 `index.html` 与伴生页（`analysis_v2.html` / `mgks_explorer.html` / `signed_network.html` / `annotation_events.html` / `recipient_review.html` / `presentation.html`）由 `scripts/37_deploy_pages.py` 从 `figures/` 生成——指向仓库文件的链接重写为 GitHub blob URL，并写 `.nojekyll` 禁用 Jekyll（静态文件原样提供）。在仓库 Settings → Pages 选择 Source: Deploy from a branch → main / (root)，站点即发布在 <https://xjblsy.github.io/Red-Chamber-Dream-textmining-project/>。

核心记号：`NCAG = percentile(C) − percentile(N)`，即人物在批语关注层的百分位减去在正文互动层的百分位；同时报告机会校正版 `NCAG_rate`（用出场单元/在场批语数归一后的 N_rate、C_rate 重算百分位）。

## 目录结构

```
社交网络架构/
├── 研究方案.md / 实验计划.md     研究设计与实验方案（原始文档，未改动）
├── README.md                      本文件
├── scripts/                       全流程脚本（按编号顺序运行）
│   ├── lib_honglou.py             共享库：路径、人物表加载、最长匹配、IO
│   ├── 00_build_wide_characters.py 宽口径 80 人表（30 核心 + 50 扩展）
│   ├── 01_stage_a_units.py        语料审计、段落/批语切分、人物提及与二部关联
│   ├── 02_stage_b_events.py       规则事件抽取（对话/冲突/赠予传话/帮助合作）
│   ├── 03_stage_c_networks.py     正文事件网络、段落共现网络、批语投影网络
│   ├── 04_e1_representation.py    E1 表示对照
│   ├── 05_e2_ncag.py              E2 NCAG 主实验（机会校正、置换、bootstrap）
│   ├── 06_e3_time.py              E3 时间粒度与逐回动态
│   ├── 07_figures.py              生成 figures/ 下 fig1–fig6
│   ├── 08_audit_metrics.py        质量核验指标汇总
│   ├── 09_expansion_figures.py    拓展图 7/8：世界模型状态图与双视角差异图
│   ├── 10_wide_pipeline.py        宽口径事件、场景超边、批语双通道
│   ├── 11_mgks.py                 MGKS：宽口径 NCAG / DMD / 超图原生谱 / 回溯 / 反事实
│   ├── 12_build_explorer.py       注入计算结果，生成单文件 HTML 浏览器
│   ├── 13_zhipi_supplement.py     检索第 59/67 回补充脂批并评估并入影响（不并入）
│   ├── 14_audit_wide_labels.py    宽口径事件/别名/场景审计标注与 Wilson 区间
│   ├── 15_build_annotation.py     生成 200 条事件双人标注工具（单文件 HTML）
│   ├── 16_interpretation_stats.py 图谱解读证据：社群、桥接、NCAG 端点、批语密度
│   ├── 17_fetch_120.py            抓取并清洗维基文库 120 回汇校本（1–120 回）
│   ├── 18_relation_model.py       关系强度（v3.2 层）：单元去重、类型加权、重力残差、共识社群（读 recipient_confidence）
│   ├── 19_comment_layers.py       脂批版本/批型/同回目带分层与 Beta 收缩 NCAG
│   ├── 20_continuation.py         后四十回独立层对照（81–120 vs 1–80，v3.2c 统一口径：读 speaker_v32c）
│   ├── 21_build_analysis_page.py  汇总四部分（含受话 v3/v3.1/v3.2 对照、评估与盲审区块），生成 figures/analysis_v2.html
│   ├── 22_build_site.py           融合分析台、Explorer 与带符号网络三页，生成 figures/site.html
│   ├── 23_llm_annotation.py       LLM 预标注汇总：200 条判定、校准、重测与可导入 JSON
│   ├── 24_recipient_llm.py        受话人 LLM 判定层（v3.0 历史）：候选批次（build-prod）/ 合并（merge-prod）
│   ├── 25_eval_recipient.py       200 条重抽评估：strict/selective/加权/分类型/分规则（支持 v3.2 / v3.1 / v3 / v3.0 冻结）
│   ├── 26_review_package.py       生成人工复核包 figures/recipient_review.html（118 条）
│   ├── 27_compare_recipient_versions.py  结构守门：v2 / v3.0 / v3.1 / v3.2 两两对照
│   ├── 28_recipient_human_review.py  人工复核结果统计（118 条回交 → recipient_human_review.json）
│   ├── 29_recipient_v31.py        受话判定 v3.1：全量 6,694 条读原文复核批次（build）/ 合并应用（merge；历史层）
│   ├── 30_recipient_v31_audit.py  源事件随机审计（含 v3.2 重放）：抽样（build）/ 合并（merge）
│   ├── 31_speaker_review.py       v3.2（现行层）：说话人/事件成立性全量复核（55 批 + 9 补判；build/merge）
│   ├── 32_continuation_v32.py     后四十回升 v3.2c：81–120 说话人/受话/成立性全量复核（43 批；build/merge）
│   ├── 32_robustness_supplement.py 稳健性补强：块长敏感性 + 多重检验校正 + 标注误差注入
│   ├── 33_signed_network.py       带符号网络：敌友双属性 + Heider 结构平衡（v3.2 终审层，零新增标注）
│   ├── 34_edge_polarity.py        LLM 边极性判定（112 对高争议边；build/merge）
│   ├── 35_embedding_alignment.py  嵌入语义对齐：正文↔脂批语义通道（bge-small-zh-v1.5）
│   ├── 36_signed_figure.py        生成带符号网络单文件可视化 figures/signed_network.html
│   ├── 37_deploy_pages.py         GitHub Pages 部署：figures/ 交付页 → 根目录 index.html 等（仓库链接重写 + .nojekyll）
│   ├── 38_gap_fill.py             评委缺漏补齐：测量误差代数界 / 种子稳定性 / 拆边敏感性 / LLM 调用量审计 -> results/wide/gap_fill.json
│   ├── 39_build_presentation.py   期末汇报单文件幻灯片（fig1–8 内嵌 base64）-> figures/presentation.html
│   ├── recipient_rules.py         受话人 v3/v3.1/v3.2 规则层（hearer/target、轮次继承、置信度）
│   ├── lib_recipient_eval.py      200 条评估对齐与解析工具
│   └── lib_recipient_llm.py       受话 LLM 批次/合并共享工具
├── data/                          派生的结构化数据（UTF-8 / CSV 为 UTF-8-sig）
│   ├── corpus_manifest.csv        语料清单与版本说明
│   ├── characters.csv             30 人规范名、别名、歧义形式（唯一权威表）
│   ├── text_units.jsonl           1,828 个正文段落单元
│   ├── events.jsonl               5,749 条叙事事件
│   ├── comment_units.jsonl        4,054 条批语单元
│   ├── comment_incidence.csv      批语—人物提及边（1,326 条）
│   ├── bipartite_edges.csv        二部图边表
│   ├── edges_narrative.csv        正文事件边（按回/5回/10回/全书窗口聚合）
│   ├── opportunity.csv            人物出场机会量（段落数/在场批语数）
│   ├── proj_direct.csv            批语二部直接投影 AA^T
│   ├── proj_jaccard.csv           批语 Jaccard 投影
│   ├── proj_cosine.csv            批语余弦投影
│   ├── supplement/                外部补充脂批 6 条（59/67 回）与页面快照（不并入主口径）
│   ├── continuation/              120 回汇校本正文、120 回文本单元与事件、manifest
│   ├── wide/                      宽口径派生数据：80 人表、事件、场景超边、批语关联
│   │   ├── audit/                 事件 46/别名 100/场景 24 条抽样，**全部已标注**
│   │   └── annotation/            200 条事件标注样本 + LLM 预标注/原始批次 + 受话人 LLM v3.0 生产批次（72 批：recipient_prod_batches/，recipient_llm_prod.jsonl）+ **v3.1 全量复核**（57 批：recipient_v31_batches/，recipient_llm_v31.jsonl，manifest 2,455 句组 / 6,694 事件）+ **v3.2 说话人/成立性复核**（55 批：speaker_v32_batches/，speaker_v32.jsonl + 补判 speaker_v32_fix9/）+ 边极性批次（edge_polarity_batches/，edge_polarity.jsonl）+ 随机审计批次（recipient_v31_audit/）
│   └── audit/                     核心 30 人人工核验抽样与判定（事件、批语切分、提及、段落漏检）
├── results/                       指标与中间结果
│   ├── stage_a_summary.json       阶段A汇总
│   ├── stage_b_summary.json       阶段B汇总
│   ├── network_overview.json      各网络规模/密度
│   ├── character_summary.csv      30 人分层指标总表
│   ├── audit_metrics.json         核心质量指标（精度/召回/F1/归一准确率/证据支持率）
│   ├── supplement_summary.json    补充脂批清单、争议标记与并入影响
│   ├── expansion_figure_stats.json 图 7/8 的社群、累积窗口、Top 边与 NCAG 端点统计
│   ├── experiment_log.csv         每次运行的脚本、参数、种子、记录数
│   ├── e1/                        E1 全部输出
│   ├── e2/                        E2 全部输出（含 case_details.json 案例证据）
│   ├── e3/                        E3 全部输出
│   ├── continuation/              后四十回独立层：character_compare.csv、edges_compare.csv、continuation_summary.json（v3.2c 层；判定在 data/continuation/annotation/speaker_v32c.jsonl）
│   └── wide/                      MGKS 与审计：ncag_wide.csv、mgks_results.json、mgks_bundle.json、audit_wide_metrics.json、robustness_supplement.json、gap_fill.json（评委缺漏补齐：误差界/种子/拆边/调用量）
│       ├── relation_model/        关系强度 v3.2：edges_relation.csv、relation_summary.json、communities_relation.json
│       ├── relation_model_v2_frozen/  v2 冻结基线（只读对照，不覆盖）
│       ├── relation_model_v3_frozen/  v3.0 冻结基线（只读对照，不覆盖）
│       ├── relation_model_v31_frozen/ v3.1 冻结基线（只读对照，不覆盖）
│       ├── mgks_v3_frozen/        v3.0 版 MGKS 结果冻结（只读对照）
│       ├── mgks_v31_frozen/       v3.1 版 MGKS 结果冻结（只读对照）
│       ├── annotation/            受话评估与审计：recipient_eval_v32.json、speaker_v32_merge_report.json、recipient_v32_random_audit.json、recipient_eval_v31.json、recipient_human_review.json 等
│       ├── recipient_v2_v3_compare.json、recipient_v3_v31_compare.json、recipient_v2_v31_compare.json、recipient_v31_v32_compare.json  结构守门对照
│       ├── signed_network/        带符号网络：signed_summary.json、signed_edges.csv、polarity_summary.json、edge_polarity_merge_report.json
│       ├── embedding_alignment/   语义对齐：embedding_summary.json、character_semantic_scores.csv、anchor_alignment_detail.csv
│       └── comment_layers/        脂批分层：comment_layers.json、character_layer_rates.csv、layer_summary.csv
├── figures/                       fig1–fig8（PNG 200/220 dpi；图 7/8 另提供 SVG）、site.html（统一站点 773.2 KB）、mgks_explorer.html（548.8 KB）、analysis_v2.html（138.0 KB）、signed_network.html（57.3 KB，带符号网络独立页）、presentation.html（期末汇报幻灯片，1,139.6 KB / 31 页）、annotation_events.html、recipient_review.html（交互）及 template
└── 报告/                          25 份文档（全清单见「报告与图表索引」）：阶段A审计、质量核验、E1–E3、案例核验、图谱解读、算法评估、DWGM、MGKS、脂批补全、完善建议、关系 v2、后四十回、脂批分层、外部研究、文献综述、LLM 预标注、项目逻辑审计、受话人判定 v3 与结构守门、受话人判定 v3.1（历史层）、评委视角审视、期末汇报缺漏、汇报讲稿、研究总结（现行层：目标方法结果与价值 + 附录 A 版本史）
```

原始语料位于项目外的 `D:\红楼梦\corpus\`（只读，未复制进本项目）：正文 `corpus/正文/正文_八十回.jsonl`，脂批 `corpus/zhipi_extracted.jsonl`、`corpus/zhipi_normalized.jsonl`。

## 语料与人物集

| 层 | 来源 | 规模 | 关键说明 |
|---|---|---|---|
| 正文 | 维基文库《紅樓夢》前八十回（庚辰本底本，繁体） | 80 回 / 1,828 段 / 586,870 字 | 第 59、67 回为维基文库配入文本 |
| 脂批 | 维基文库《脂砚斋重评石头记》庚辰/己卯/甲戌合璧 | 4,054 条，覆盖 78 回 | 缺第 59、67 回批语；254 条锚点为空；重复文本 117 份留存 |
| 补充 | 《汇评脂批石头记》（戚序/靖藏） | 6 条（59 回 2、67 回 4） | 外部检索，4 条靖藏批真伪有争议；不并入主口径 |
| 人物 | 手工整理 30 人（主子、丫鬟、亲戚）；宽口径另加 50 人 | 30 / 80 人 | 别名最长匹配优先，含排除规则（如"十二釵"不计薛宝钗、"眉顰"不计林黛玉）；宽口径复用同一校验 |

批语锚点匹配率 75.6%（2,872/3,800 条非空锚点）；批语分析以回目级关联为主，不跨回推断。

## 复现步骤

环境：Python 3.13.5；依赖 `pandas`、`numpy`、`scipy`、`networkx`、`matplotlib`（图内中文字体 Microsoft YaHei）。随机种子固定为 **20261212**（`scripts/lib_honglou.py` 中 `RANDOM_SEED`；E2 置换 1,000 次、章节块 bootstrap 1,000 次）。

```bash
cd D:/红楼梦/社交网络架构
python scripts/01_stage_a_units.py     # 语料审计、单元切分、提及与二部关联
python scripts/02_stage_b_events.py    # 事件抽取与边聚合
python scripts/03_stage_c_networks.py  # 构建 N1/N2/C0/C1/C2/C3
python scripts/04_e1_representation.py # E1
python scripts/05_e2_ncag.py           # E2（含置换与 bootstrap，约 1 分钟）
python scripts/06_e3_time.py           # E3
python scripts/07_figures.py           # figures/fig1–fig6
python scripts/08_audit_metrics.py     # 质量核验指标
python scripts/09_expansion_figures.py # figures/fig7–fig8（PNG + SVG）与图内统计
```

宽口径与 MGKS（在核心结果之上运行）：

```bash
python scripts/00_build_wide_characters.py  # data/wide/characters_wide.csv（80 人）
python scripts/10_wide_pipeline.py          # 宽口径事件、场景超边、批语关联（约 1 分钟）
python scripts/11_mgks.py                   # NCAG / DMD / 超图谱 / 回溯 / 反事实（3–5 分钟）
python scripts/12_build_explorer.py         # figures/mgks_explorer.html（548.8 KB 单文件）
```

补充与审计（可选，不改变主语料）：

```bash
python scripts/13_zhipi_supplement.py       # 读取 data/supplement/raw/ 快照；缺失时才联网
python scripts/14_audit_wide_labels.py      # 写入人工判定，计算精度与 Wilson 区间
python scripts/15_build_annotation.py       # 生成 data/wide/annotation/ + figures/annotation_events.html
python scripts/16_interpretation_stats.py   # 生成 results/wide/interpretation_evidence.json
```

改进与拓展（2026-12-14；17 需联网，已有 raw 缓存则离线复用；31/32/34 的 `merge` 离线复现，`build` 需在线 LLM）：

```bash
python scripts/17_fetch_120.py          # 120 回汇校本 -> data/continuation/
python scripts/24_recipient_llm.py merge-prod   # 受话人 LLM v3.0 历史终审：合并 72 批判定 -> recipient_llm_prod.jsonl（冻结层）
python scripts/29_recipient_v31.py merge       # 受话判定 v3.1：合并 57 批全量复核 -> recipient_llm_v31.jsonl（冻结层）
python scripts/31_speaker_review.py merge      # v3.2（现行层）：合并 55 批说话人/成立性复核 + 9 条补判 -> speaker_v32.jsonl
python scripts/32_continuation_v32.py merge    # v3.2c：合并 43 批续书复核 -> data/continuation/annotation/speaker_v32c.jsonl
python scripts/10_wide_pipeline.py      # 应用 v3.2 判定（优先读 speaker_v32.jsonl），重写 events_wide*.jsonl
python scripts/25_eval_recipient.py     # 200 条重抽评估 -> recipient_eval_v32.json（v3.2；历史层在 *_v31/_v3_frozen）
python scripts/27_compare_recipient_versions.py # 守门：v2/v3.0/v3.1/v3.2 两两对照（含 v3.1→v3.2）
python scripts/18_relation_model.py     # 关系强度 v3.2 -> results/wide/relation_model/
python scripts/19_comment_layers.py     # 脂批分层 -> results/wide/comment_layers/（数字与 v3 相同，规则层未变）
python scripts/11_mgks.py               # 须在 10 之后重跑 -> results/wide/mgks_*.json
python scripts/20_continuation.py       # 后四十回独立层 -> results/continuation/（v3.2c：读 speaker_v32c.jsonl）
python scripts/12_build_explorer.py     # 重建 figures/mgks_explorer.html
python scripts/32_robustness_supplement.py  # 稳健性补强 -> results/wide/robustness_supplement.json
python scripts/33_signed_network.py     # 带符号网络 -> results/wide/signed_network/signed_summary.json
python scripts/34_edge_polarity.py merge      # 合并 2 批 LLM 边极性判定 -> edge_polarity.jsonl、polarity_summary.json
python scripts/35_embedding_alignment.py # 嵌入语义对齐 -> results/wide/embedding_alignment/（需本地 bge-small-zh-v1.5）
python scripts/36_signed_figure.py      # 生成 figures/signed_network.html（依赖 33/34 产物）
python scripts/26_review_package.py     # 人工复核包 -> figures/recipient_review.html
python scripts/28_recipient_human_review.py # 人工回交统计 -> results/wide/annotation/recipient_human_review.json
python scripts/30_recipient_v31_audit.py merge  # 随机盲审合并（56+44+45+30+25 = 200；含 v3.2 重放）-> recipient_v32_random_audit.json
python scripts/21_build_analysis_page.py # -> figures/analysis_v2.html（v3.2 版）
python scripts/22_build_site.py         # 融合三页 -> figures/site.html（依赖 12、21、36 的产物）
python scripts/37_deploy_pages.py      # GitHub Pages 部署：figures/ -> 根目录 index.html 等（+ .nojekyll）
python scripts/38_gap_fill.py          # 评委缺漏补齐 -> results/wide/gap_fill.json（误差界/种子/拆边/调用量）
python scripts/39_build_presentation.py # 期末汇报幻灯片 -> figures/presentation.html（依赖 fig1–8 与 gap_fill）
python scripts/23_llm_annotation.py     # 汇总已落盘的 LLM 判定 -> 校准/重测/可导入 JSON
```

v3.2 全量复核的在线批次已固化为 55 个 `out_*.json`（`data/wide/annotation/speaker_v32_batches/`）+ 9 条补判（`speaker_v32_fix9/`），续书 v3.2c 的 43 批固化在 `data/continuation/annotation/speaker_v32c_batches/`，边极性 2 批固化在 `data/wide/annotation/edge_polarity_batches/`；`31/32/34` 的 `merge` 不依赖在线模型即可离线复现全部判定与统计。若只需重算下游，从 `31 merge → 32 merge → 10 → 25 → 27 → 18 → 11 → 20 → 12 → 32_robustness → 33 → 34 merge → 35 → 36 → 21 → 22` 即可。

说明：

- `03` 之后 `04`、`05`、`06` 相互独立，可任意顺序执行；`07` 依赖 `results/e1–e3`；`08` 读取 `data/audit/` 下的人工判定 JSON（这些是核验时的人工标注输入，不由脚本重新生成）；`09` 依赖 `data/` 与 `results/e2/`，布局种子同为 20261212。
- `13` 不修改主数据，只生成 `data/supplement/` 与 `results/supplement_summary.json`；`14` 读取 `data/wide/audit/` 中已标注的 CSV（人工判定不重新生成），输出 `results/wide/audit_wide_metrics.json` 与 `audit_wide_by_type.csv`。
- `10` 与 `15` 对人工样本做**冻结守卫**：`data/wide/audit/` 三份审计 CSV 与 `events_annot_200.json` 一旦存在就不再重抽样，只重建 HTML/派生结果，避免事件重编号后标签失配。如需重新抽样，先删除对应样本文件。
- 受话判定 v3.2 的事件分层（现行层）：`events_wide_all.jsonl`（6,694 条）是规则层原始事件；`events_wide_final.jsonl`（**6,800 条全事件**：hearer 4,610 / target 343 / self 6 / group 592+240 / external 534+444 / none 31）与 `events_wide.jsonl`（**4,953 条 person 事件**：hearer 4,610 + target 343，进关系模型 / MGKS，边 **401**）是 v3.2 说话人/事件成立性全量 LLM 读原文复核并应用后的层；`needs_llm` 已清零。历史层：v3.1（6,854 / 4,735 / 411）冻结在 `results/wide/relation_model_v31_frozen/` 与 `results/wide/mgks_v31_frozen/`，v3.0（6,748 / 5,141）冻结在 `relation_model_v3_frozen/` 与 `mgks_v3_frozen/`，v2 冻结在 `relation_model_v2_frozen/`，均只作对照。后四十回对照为 **v3.2c 统一口径**：庚辰 1–80 = 程本 1–80 = 4,953 事件 / 401 边（与主层逐位一致，Spearman 1.0），81–120 = 2,389 事件 / 244 边，与主层同口径可比。`31_speaker_review.py` 的 55 批 `out_*.json` 固化在 `data/wide/annotation/speaker_v32_batches/`、9 条补判在 `speaker_v32_fix9/`，`32_continuation_v32.py` 的 43 批固化在 `data/continuation/annotation/speaker_v32c_batches/`，`34_edge_polarity.py` 的 2 批固化在 `data/wide/annotation/edge_polarity_batches/`，`30_recipient_v31_audit.py` 的 5 批盲审 `out_*.json` 固化在 `recipient_v31_audit/`，`merge` 均不依赖在线模型即可复现。
- 复现时会向 `results/experiment_log.csv` 追加一行运行记录；数据/结果文件会被同名覆盖为相同内容（种子固定，结果确定）。
- 运行产物（如 `scripts/__pycache__`）已清理；当前 `data/`、`results/` 下所有文件都被脚本、报告或 HTML 引用，故未移动归档，以免破坏相对链接与复现链。
- Windows 控制台若出现中文乱码，是 CP936 显示问题，不影响 UTF-8 输出文件；直接查看 CSV/JSON 即可。

## 关键结果（2026-12-12/15 运行）

**脂批补全检索**（[报告](报告/脂批补全检索.md)）

- 检索《汇评脂批石头记》第 59、67 回页面，补得 6 条批语：59 回戚序 2 条、67 回靖藏 4 条；其中 4 条靖藏批真伪有争议，均标注 `disputed`。
- 并入影响：核心 30 人新增 2 条提及边（1,326→1,328，0.15%），宽口径 80 人新增 4 条（1,540→1,544，0.26%）；增量占比均 <0.3%，主口径未重算，结论仍以 78 回为准。补充层独立存放。

**E1 表示对照**（[报告](报告/E1_表示对照.md)）

- N1（段落共现）与 N2（事件网络）人物强度 Spearman ρ=0.8628；N2 与 C0（二部参与）ρ=0.7506；C0 与 C1（直接投影）ρ=0.9776；C1 与 C2（Jaccard）ρ=0.7796。
- 核心人物（寶玉、黛玉、熙鳳、寶釵、賈母）在各表示中稳定居前；二线人物与边缘人物（賈政、巧姐、李紈、妙玉、劉姥姥）对投影归一化方式敏感——賈政在 C1→C2 中从第 55.2 百分位跌至 3.4，巧姐从 20.7 升至 72.4。主实验采用 N2×C0，敏感性用 C2。

**E2 NCAG 主实验**（[报告](报告/E2_NCAG主实验.md)）

- 30 个共同覆盖人物；正文 5,749 事件（對話 5,398、衝突 157、贈予傳話 142、幫助合作 52）；批语提及边 1,326、含提及批语 960。
- 主结果：N 百分位与 C 百分位的观测相关 ρ=0.7506，置换检验 p<0.001（1,000 次置换，null 均值 −0.004、sd 0.189）；机会校正后 ρ(N_rate, C_rate)=0.5754（p=0.0009）；分层置换 p=0.025（未校正）/0.001（校正）。
- 两端案例（bootstrap 95% CI）：秦可卿 NCAG=+50.0 [29.3, 69.0]；香菱 +37.9 [10.3, 58.6]；賈環 +24.1 [3.4, 37.9]；薛姨媽 −46.6 [−67.2, −27.6]；尤氏 −46.6 [−55.2, −17.2]；李紈 −34.5 [−55.2, −1.7]。
- 极端值基线：`p_max=0.999`、`p_min=1.000`——整体对应关系显著，但单个极端 NCAG 值落在随机百分位差的正常范围内，不能当作统计离群点解释。
- 跨层边重合：叙事边与批语直接投影边交集 87 条，二元 Jaccard 0.2736（加权 0.4746）；两层共享核心但边集差异大。

**E3 时间粒度**（[报告](报告/E3_时间粒度.md)）

- 80 个逐回快照，平均 14.32 条边、密度 0.0329；第 40 回最高（0.0828）。
- 5 回窗与 10 回窗逐窗排名相关均值 0.7478（最低 0.541，最高 0.887）；相邻 5 回窗均值仅 0.3501，短期波动大。
- 识别 19 个"全书盲区"人物：全书排名靠前但在多个单回窗口中进不了前五（如尤氏全书第 12、13 回居前五；李紈第 11、12 回；賈璉第 16、12 回）。排名波动最大的是香菱（4.29）、賈政（4.10）、鴛鴦（3.91）。

**质量核验**（[阶段A审计](报告/阶段A_语料审计.md)、[核验记录](报告/输入质量核验.md)）

- 核心 30 人：事件精度 58.0%（分层抽样，加权 64.4%）；批语切分正确率 90.6%；人物归一准确率 97.5%（排除词修正后复核 39/39）。
- 宽口径复检（[指标](results/wide/audit_wide_metrics.json)）：46 条分层事件 24 条成立（52.2%，Wilson 95% CI 38.1–65.9%），按事件量加权 63.8%；分类型 對話 65%、衝突 50%、贈予/傳話 50%、幫助/合作 25%。别名 99/100（99.0%，CI 94.6–99.8%，唯一否定为第 53 回宁府"興兒"同名异人）；场景 22/24（91.7%，CI 74.2–97.7%）。
- 段落漏检召回：加权 83.1%、宏平均 65.6%（20 段中 5 段无事件且无漏检，仅 15 段提供有效信息）；F1=72.6%。
- 修正记录：排除词修复使批语提及边 1,349→1,326、投影边 174→170；事件与抽样未受影响，核验结论仍适用。

**MGKS 扩展 · 80 人宽口径**（[报告](报告/拓展_多阶图谱动力学.md)、[交互浏览器](figures/mgks_explorer.html)；以下为受话判定 v3.2 说话人/成立性复核层重跑数值，v3.1 冻结值在 `results/wide/mgks_v31_frozen/`、v3.0 冻结值在 `results/wide/mgks_v3_frozen/`）

- 规模：80 人（30 核心 + 50 扩展）、**4,953 条 person 事件**（對話 4,610 / 衝突 154 / 贈予·傳話 140 / 幫助·合作 49）、124 条场景超边（均长 4.55 人，最大 14 人）、4,054 条批语、**401 条全书叙事边**、337 条投影边、1,540 条人物—批语关联。
- 宽口径 NCAG：66 人双支撑，ρ=0.6509（p<0.001），机会校正 p=0.001，分层置换 p=0.015（校正 p=0.002）；端点置换 p_max=0.983、p_min=0.999，极端值不作离群点解释（最大 賈雨村 +69.23，最小 薛姨媽 −59.23）。
- 状态模型：371 维状态（80×3 节点 + 120 边对 + 11 场景），7 回因果滚动、log1p、方差下限 0.30、z 截断 ±2.5；rank-16 DMD 重构 R²=0.5545（|λ|max=0.9847）。严格回测（训练段词表/μσ + 内层选 rank）：1–70→71–80 RMSE **0.9658**（persistence 1.1163，+13.5%；mean 0.9549、AR1 1.0207），1–60→61–80 **1.1199**（1.1789，+5.0%；mean 0.9933、AR1 1.0116），1–50→51–80 **1.1225**（1.1507，+2.4%；mean 1.0218、AR1 1.0614）——**DMD 三段均优于 persistence，但不优于 mean 基线**，不主张稳定预测优势；泄漏口径参考值（+35%/+18.5% 虚高）说明抗泄漏设计本身有信息量。子空间漂移 top-8 最大 89.13°（均值 67.65°），只作短期结构描述。
- 超图原生谱：在 Zhou 归一化超图拉普拉斯（Δ = I − Dv^(−1/2) H W De^(−1) Hᵀ Dv^(−1/2)）上做 heat kernel。超图 NCAG 与团扩展 ρ=0.9853、与二元谱 ρ=0.5013，平均 |ΔNCAG| 29.63、最大 86.48；9,999 次 Mantel + 偏 Mantel + BH：hyper t=2 q=0.0291、t=4 q=0.0291、t=8 q=0.0435 显著，t=16 q=0.1063 不显著；团扩展 q=0.0024/0.0056/0.0141/0.0769。增益来自场景多体表示本身，而非拉普拉斯算术差异。
- 谱系 NCAG 端点：最高秦可卿 +48.13、妙玉 +44.07、賈寶玉 +41.54、襲人 +40.44；最低趙姨娘 −76.37、芳官 −56.59、薛姨媽 −50.33、賈蓉 −45.38（二元扩散谱四尺度 Mantel 均不显著：p=0.08/0.172/0.266/0.286，只作描述性对照）。
- 回溯检验（训练 ≤60 → 前推 61–70，严格口径）：人物活跃变化 ρ=0.6562、方向命中 70.8%（n=24，已出场人物子集 100%），top10 上升/下降重叠 7/6；绝对水平 ρ=−0.095（几乎不相关）。边层 ρ=−0.037、场景层 ρ=0.239，不支持强回溯结论：只能弱回溯"谁在变化、往哪变"，不能回溯绝对水平，也不能预测新入场人物。
- 反事实：第 70 回原始计数归零（z=−μ/σ）+ DMD 前推 10 回 + 200 次安慰剂。人物 8 例位于 87–100% 分位（6 例 100%）：尤氏 100%（node_effect 0.0607）、賈璉 100%（0.1288）、尤二姐 100%（0.0892）、尤三姐 100%（0.0674）、薛蟠 100%（0.0767）、林黛玉 100%（0.0799，raw/mean 5.16×）、薛姨媽 98.5%（0.0537）、平兒 87.0%（0.049）。场景中死亡/喪葬 100%、婚配/提親 88.5%、詩社/創作 81.0%、出行/離別 60.0% 最高；疾病/醫治 43.5%、宴飲/聚會 30.0%、偷竊/欺騙 27.5%、責罰/管束 14.5%；省親/典禮窗口状态为零，标为不可识别。
- 场景超边人工核验：24 条分层抽样 22 条成立（91.7%，Wilson 95% CI 74.2–97.7%），2 条锚词误触发（第 24 回家常场景误判宴饮、第 62 回"没了管束"误判责罚）；样本小，整体按 85–90% 保守解读。
- MGKS 基线社群（Louvain）：4 群 [35, 28, 10, 7]，与关系强度 v3.2 的 7 群共识社群维度不同，仅作对照。
- 交互浏览器：六个主视图（图谱/对照/动力学/谱系/反事实/验证）；图谱支持**自我中心视图**——点击任一人物进入 1 跳关系图，可切 2 跳、点邻居继续换中心、空白/返回/Esc 退出，URL 支持 `?ego=<character_id>`；侧栏可直接"以 TA 为中心"。**点击任一连边**弹出"人物对"卡：N2 给出事件条数、四类构成、首末回与 2–3 条原文节选，C2 给出 Jaccard 公式、共同提及/并集、共同批语原文，1 次共同提及会显式警告"不能据此推断关系"。
- **对照 · Dual**：正文与脂批两套网络共用同一人物布局的双面板，节点按 NCAG 着色、点击联动高亮，点击边可同时查看 N/C 两层证据；批语层默认只显示 ≥2 次共同提及（115/337 条），可切"含单次共现"；下方 NCAG 哑铃按核心/80 人筛选，点击行在两图中定位；`?dual=<character_id>` 深链。
- **Dual 切换中心**：与正文图谱一致，点击任一人物（或侧栏"在本页以 TA 为中心"）即以 TA 为中心重排两图，共享布局、虚线环、`?dfocus=<character_id>` 深链；点中心/返回按钮/Esc 回全网布局。
- **标注与解读**：[`figures/annotation_events.html`](figures/annotation_events.html) 是 200 条分层事件的双人标注工具（逆概率权重、加权精度、Cohen's κ、JSON/CSV 导出）；[图谱解读](报告/图谱解读_原文对照.md) 说明社群为何这样划分、与原文直读的一致与偏离；[算法评估](报告/人物关系图算法评估与改进建议.md) 给出十项不足与 P0–P3 改进优先级。

**改进与拓展 · 2026-12-14**（汇总页：[`figures/analysis_v2.html`](figures/analysis_v2.html)）

**改进与拓展 · 2026-12-14 → 2026-12-15**（汇总页：[`figures/analysis_v2.html`](figures/analysis_v2.html)；以下为 v3.1 历史层记录，v3.1 产物已冻结在 `relation_model_v31_frozen/` 与 `mgks_v31_frozen/`，现行层见下一段）

- **受话判定 v3.1**（[报告](报告/受话人判定_v3.1_全量LLM复核与统一口径.md)；v3.0 历史见 [报告](报告/受话人判定_v3_与结构守门对照.md)）：以 57 批 prompt 对规则层全部 **6,694 条源事件**（2,455 句组）逐条 LLM 读原文复核，替代 v3.0 只覆盖 2,714 条 `needs_llm` 残差的生产合并层；统一 `group_pronoun`、非名册受话（`external`）、并列多人受话（拆边）三类口径。合并 keep 3,572 / fix 3,096 / unclear 26（missing 0 / dup 0 / extra 0 / bad 0）；应用后全事件 **6,854**（hearer 4,496 / target 239 / self 810 / group 651 / external 576 / none 82），**person 事件 4,735 / 边 411**（對話 4,407 / 衝突 141 / 贈予·傳話 140 / 幫助·合作 47），`needs_llm` True 49。200 条冻结评估：**strict 84.36% / selective 88.30%**（v3.0 冻结 75.42% / 78.49%，同批 v2 64.25%）；分类型 selective：對話 0.9175、衝突 0.8571、幫助 0.8462、贈予 0.8077。**随机盲审** 200 条源事件（seed 20261215，5 批；状态 clear 160 / invalid 37 / unclear 3）：v3.1 一致 **156/160 = 97.50%**（CI 93.75–99.02%）vs v3.0 重放 **126/160 = 78.75%**（CI 71.78–84.38%）；person 子集 132 条全部有重合、130 条精确同集（98.48%）。**结构守门**：v3.0→v3.1 边权 ρ=0.9197 过线、社群 ARI 0.7212 / NMI 0.7998（阈值 0.7，刚过闸）；v2→v3.1 ρ=0.8505 过线、ARI 0.3923 未过线（6 群 [23,18,17,11,10,1]）；v2→v3.0 历史 ρ=0.8697 / ARI 0.3479。**118 条人工复核**（agree 51 / 选 LLM 51 / 选 v3 7 / 自填 9）保留为 v3.1 设计依据：定向样本上试点 LLM 86.4% > 预标注参照 62.7% > 生产合并 v3 61.9% > 规则层 49.1% > v2 33.9%；`needs_llm=False` 的 52 条中 17 条人工选 LLM（试点 LLM 92.3% vs 规则层 61.5%）。
- **关系强度 v3.1**（[报告](报告/关系强度_v2_多分量模型.md)，v2 冻结在 `results/wide/relation_model_v2_frozen/`，v3.0 冻结在 `results/wide/relation_model_v3_frozen/`）：4,735 事件 / 411 边；集中度 Gini 原始 0.6691 / 类型加权 0.6210 / 残差 0.3477（原始 top10 26.93% / 残差 8.07%）。时序 AUC：原始 0.7347、类型加权 0.7396、综合 0.7385、专属性 0.5797（综合略低于类型加权）；奇偶回拆分 ρ=0.5389（top20 重合 12）、1–40 vs 41–80 ρ=0.4934（11）；30-seed 共识 **6 群 [23, 18, 17, 11, 10, 1]**、模块度 0.2636、权重置换 p=0.005，合并阈值 min4 得 5 群 [22,20,16,12,10]；与 MGKS 基线社群（4 群 [34,28,12,6]）ARI 0.4932 / NMI 0.5889。类型层：對話 389 边 / 6 群 / 0.3019，衝突 77 / 36 / 0.5357，贈予·傳話 88 / 30 / 0.4209，幫助/合作 33 / 56 / 0.5337（小样本仅参考）。最专属性对：晴雯—麝月 0.877、柳湘蓮—薛蟠 0.865、賈蓉—賈珍 0.854、夏金桂—香菱 0.849、賈璉—尤二姐 0.845；置信度 high 1.0 1,726 / medium 0.6 3,009，`low_conf_share=0.0`、`known_case=None`。
- **后四十回独立层**（[报告](报告/后四十回模式对照.md)）：维基文库 120 回汇校本，1–80 庚辰本、81–120 程甲本；三个范围统一使用 v3 规则层事件（不随 v3.1 变），版本控制逐位一致（仅第 14 回 13 处异体字；庚辰 1–80 = 程本 1–80 = 4,813 事件 / 435 边 / Spearman 1.0）。81–120 独立层：**2,290 事件 / 281 边 / 62 活跃人物**；与 1–80 度秩 ρ=0.5344、共同边 166、共同边权 ρ=0.4687、top10 重合 7/10、社群 ARI 0.1014、NMI 0.377。分带衝突占比 1.8–3.2%（前八十回）→ 1.0%（81–100）→ 1.9%（101–120），幫助/合作在 101–120 升到 1.7%；對話占比 92.8–95.5%。注意：续书仍为规则层，与主层 v3.1（4,735/411）不同层，不可混用。
- **脂批历时分层**（[报告](报告/脂批分层与NCAG稳健性.md)，规则层未变）：版本层甲戌 1,493 / 庚辰 1,966 / 蒙府 559 / 其他 36 条；版本层 NCAG 相关 0.52–0.76，批型层 0.53–0.92，同回目带内 0.15–0.81。21–40 带庚辰 vs 蒙府“提及率一致、NCAG 不一致”（rate ρ=0.854、NCAG ρ=0.331），是“必须机会校正 + 分层”的直接证据。Beta-Binomial 收缩后核心端点稳（甄士隱、邢岫煙、賈雨村、秦可卿、賈芸），小样本端点翻（尤二姐 +36、薛寶琴 +35、邢岫煙 +10；妙玉 −20、智能兒 −19）。
- **外部研究**（[报告](报告/外部研究对照_理论支撑.md)）：未找到公开的逐对人物关系金标；Fan & Li (2022) 的 4 社群与小世界、陈蕾等 (2015) 的权势方向、潘欣源 (2015) 的社交圈传统、Granovetter (1973) 的关系强度多分量，均只作理论/结论参照。本项目 200 条标注是事件级，不是人物对级，验证边界已在报告与分析页写明。
- **弱连接桥接（Granovetter 落地）**：关系 v3.1 页保留“跨社群弱连接”候选清单——411 对中跨社群边 227 条，其中原始事件 ≤ 中位数 4 的弱连接候选 129 条，按 `spec01` 降序取 Top8 成表（芳官—趙姨娘 3 事件 / spec 0.724 / 强度 1.084、邢夫人—賈迎春 4 / 0.658、彩霞—賈環 2 / 0.651、金釧兒—周瑞家的 4 / 0.646、彩雲—王夫人 4 / 0.639、平兒—玉釧兒 4 / 0.625、智能兒—周瑞家的 3 / 0.617、鶯兒—玉釧兒 2 / 0.615）。把“弱连接承担跨群桥接”从理论命题变成可逐条核查的边列表，并附“怎么读”说明卡。
- **统一站点**：`scripts/22_build_site.py` 把 `mgks_explorer.html`（551.2 KB）与 `analysis_v2.html`（137.9 KB）拼装为 [`figures/site.html`](figures/site.html)（716.0 KB，11 视图 + 总览首页；微型社群网络按 v3.1 的 6 个共识社群布局，60 条最强边）。两页原有交互（自我中心、边依据、Dual 联动、反事实回放、排序搜索）全部保留并验证；首页 KPI 动态填充（4,735 事件 / 411 边 / 6 群 / 续书 2,290）。`#rel` 页新增“受话判定 v3 → v3.1”区块：8 个 KPI、三列守门表（v3→v3.1 / v2→v3.1 / v2→v3.0）、200 条评估卡与随机盲审卡。（以上为 v3.1 当值，现行层为三页融合的 773.2 KB / 12 视图版，见下一段。）
- **LLM 预标注**（[报告](报告/LLM预标注_200条事件.md)）：用 LLM 读原文句段判定 200 条事件的“人物—动作—对象—类型”。在 46 条人工审计样本上盲测：一致 39/46（84.8%）、κ=0.695；7 条分歧回读原文，6 条支持 LLM。200 条判成立 109 / 有错 91：未加权 54.5%（CI 47.6–61.3%）、设计加权 69.0%（CI 60.8–77.0%）；重测 40 条一致 90.0%、κ=0.80。91 条有错中 54 条受话人错、19 条双方都错——直接催生受话判定 v3。判定文件可用“导入预填”进入 `annotation_events.html` 逐条复核，也可用“导入他评”算一致率；只作第二标注通道，不替换主口径。
- **项目逻辑审计**（[报告](报告/项目逻辑与创新点审计.md)，已加 v3.2 更新横幅）：把全项目收为“一句话问题 → 三条主张 → 证据等级”。① 双视角相关但不等同（主结果：ρ 0.7506、校正 0.5754、Jaccard 0.2736）；② 关系排序稳定但不主张“真实强度”（稳健性 + 负结果：v3.1 综合 AUC 0.7385 vs 类型加权 0.7396，奇偶拆分 0.5389，6 群 p=0.005；v3.0→v3.1 守门 Spearman 0.9197 / ARI 0.7212 过线，v2→v3.1 0.8505 / 0.3923 未过线）；③ 时间/版本/续书差异只作探索（回溯方向 0.682、同回目带内 0.15–0.81、81–120 ARI 0.1014）。报告同时列出 v3.1 后的不足与“不做清单”、下一步，并已落为站点首页的 00 研究逻辑带。

**改进与拓展 · 2026-12-16 → 2026-12-17（现行层）**（汇总页：[`figures/analysis_v2.html`](figures/analysis_v2.html)、[`figures/signed_network.html`](figures/signed_network.html)、[`figures/site.html`](figures/site.html)；现行层全貌见重写后的 [研究总结](报告/研究总结_目标方法结果与价值.md)，版本迭代史入其附录 A）

- **受话判定 v3.2（现行层）**：把规则层全部 **6,694 条源事件**交 LLM 读原文做说话人/事件成立性全量复核（**55 批 + 9 条补判**；keep 5,320 / fix 1,374 / invalid 49，missing 0 / dup 0 / extra 0），`needs_llm` 清零。应用后全事件 **6,800**（hearer 4,610 / target 343 / self 6 / group 592+240 / external 534+444 / none 31）、person 事件 **4,953 / 边 401**（對話 4,610 / 衝突 154 / 贈予·傳話 140 / 幫助·合作 49）。验证：200 条评估可评 184 条 **strict 78.8% / selective 91.19%**（v3.2 同时复核说话人与成立性，口径宽于 v3.1 受话评估；受话可比子集 84.3% 与 v3.1 持平）；随机盲审 160 clear **157/160 = 98.12%**；**结构守门 v3.1→v3.2 边权 ρ=0.9384 / 社群 ARI 0.7419 过线**，v3.0→v3.2（0.8971/0.6262）与 v2→v3.2（0.8786/0.3869）未过线——主干延续、更早版本社群边界重组。
- **关系强度 v3.2**（v2/v3.0/v3.1 产物均冻结）：4,953 事件 / 401 边；集中度 Gini 原始 0.6654 → 类型加权 0.6263 → 综合 0.326（原始 top10 27.42% → 综合 7.63%）。时序 AUC：类型加权 **0.7442**、综合 **0.7416**（持平——综合分不提高预测精度，负结果如实保留，价值改述为表示质量）；奇偶回拆分 ρ=0.5384（top20 重合 11）、1–40 vs 41–80 ρ=0.4885（12）；30-seed 共识 **7 群 [27,18,16,11,6,1,1]**、模块度 0.2736、权重置换 p=0.002，合并单例得 5 群 [27,18,18,11,6]。弱连接桥接（Granovetter 落地）：401 对中跨社群候选 117 条，按专属性取 Top8（芳官—趙姨娘 spec 0.775、邢夫人—賈迎春 0.718、金釧兒—王夫人 0.714、彩霞—賈環 0.677、賈惜春—周瑞家的 0.668、智能兒—周瑞家的 0.665、賈瑞—李貴 0.646、鶯兒—玉釧兒 0.643）。
- **后四十回独立层 v3.2c**（[报告](报告/后四十回模式对照.md)）：三范围统一口径。庚辰 1–80 与程本 1–80 复用同一主链判定，**4,953 事件 / 401 边 / 8 群（mod 0.3252）逐位一致**（度秩 Spearman 1.0、ARI 1.0）——“换底本”本身可忽略。81–120 独立层（3,300 条源事件 43 批全量 LLM 复核：clear 3,253 / invalid 43 / unclear 4；keep 1,422 / fix 1,378）：**2,389 事件 / 244 边 / 62 活跃人物**；与 1–80 度秩 ρ=0.5383、共同边 153、共同边权 ρ=0.4249、top10 重合 8/10、社群 ARI 0.1286、NMI 0.4094——中心人物仍在中心、社群结构基本重组。**绝不与前八十回合并**。
- **带符号网络**（[独立页](figures/signed_network.html)，站点 `#signed` 视图）：401 对边拆正负两通道 = **319 纯正 / 8 纯负 / 74 混合**；全书 2,703 个三角 **92.12%** 符合 Heider 结构平衡，显著高于符号置乱 86.44%（95% 区间 82.24–90.34，**p=0.002**）——“朋友的朋友是朋友”在关系网中真实存在。第二层 LLM 边极性：112 对（82 条涉负边 + top30 正边）读原文 4 选 1 判定（友好 53 / 敌对 23 / 中性 11 / 复杂 25），与规则符号 2-way 一致 **80.3%（61/76）**；15 条分歧中 12 条“规则+→LLM 敌对”（对话计数掩盖敌意，如 賈瑞—王熙鳳），3 条“规则−→LLM 友好”（板兒—劉姥姥）；复杂率混合边 28.4% vs 纯边 10.5%，两层互相印证。敌对数最多：賈寶玉 46、王熙鳳 25、林黛玉 20——反映“戏份多、冲突也多”的中心性，不是坏人标签。
- **嵌入语义对齐**（#62，与统计 NCAG 作方法对照）：bge-small-zh-v1.5 把 1,828 正文单元与 4,054 条批语嵌入同一空间；锚点同回 top1 检索 **11.32%** vs 随机基线 4.82%（z=16.37，**p=3e-60**）。NCAG 同集合（66 人）：语义通道 ρ(N,C)=**0.7667** 高于统计通道 0.6509（+0.116）——两通道方向一致、语义更强，是“复核不是革命”；统计方案保留作方法对照。
- **稳健性补强**（`results/wide/robustness_supplement.json`）：章节块长敏感性 + 多重检验校正（BH）+ 标注误差注入，检验 NCAG 主结论对块长与标注噪声的稳健性。
- **统一站点**：`scripts/22_build_site.py` 把 `mgks_explorer.html`（548.8 KB）、`analysis_v2.html`（138.0 KB）与 `signed_network.html`（57.3 KB）拼装为 [`figures/site.html`](figures/site.html)（**773.2 KB，12 视图 + 总览首页**）。首页 KPI 动态填充（4,953 事件 / 401 边 / 7 群 / 续书 2,389），`#rel` 页含受话 v3/v3.1/v3.2 三层对照、守门表、200 条评估与随机盲审区块，`#signed` 页含规则符号/LLM 极性/分歧边三个视图与 Heider 平衡面板；三页交互全部保留并验证。
- **评委视角审视**（[报告](报告/评委视角审视_存疑与补充.md)）：按评委视角梳理存疑点与补充项（块长敏感性、多重检验、标注误差注入等已落为上面的稳健性补强）。

## 拓展：双世界图模型与两张核心图

为回应 [`拓展研究.md`](拓展研究.md) 的两条主线，`09_expansion_figures.py` 在现有 E1–E3 结果上生成两张出版级图（矢量 SVG + 220 dpi PNG 并列交付；站内交互视图见 site.html，重跑脚本可再生），并把图内关键统计写入 `results/expansion_figure_stats.json`。

**图 7 · 正文人物社交关系图（世界模型视角）**（[SVG](figures/fig7_world_model_social_graph.svg)；交互版见 [site.html](figures/site.html) 图谱视图）

- 顶部为"文本观测 O_t → 事件编码 E → 图状态 S_t → 动力学 F → 读出与回放 R"五步架构条；图中明确标注 L0 已实现、L1 样本不足、L2 需多作品语料。
- A 面板：全书状态 S80，30 人 / 235 条边 / 5,749 事件；Louvain 候选互动社群 11 / 13 / 6 人（种子 20261212），金环为加权度前五。
- B 面板：累积状态回放 S20（845 事件 / 75 边）→ S40（2,831 / 166，新增 91）→ S60（4,464 / 213，新增 47）→ S80（5,749 / 235，新增 22）；红色为本阶段最强 12 条新边。
- 底部为 80 回逐回事件量（第 40 回 245 条为峰值，第 1 回无事件）。

**图 8 · 正文 × 脂批双视角图**（[SVG](figures/fig8_dual_world_ncag.svg)；交互版见 [site.html](figures/site.html) 对照视图）

- 四步架构条：共享人物表 E → 双通道观测 O_N/O_C → 双世界状态 S_N/S_C → 差异与回放 Δ。
- A/C 面板使用完全相同的 30 人布局：A 为正文事件网络（节点大小 = 事件加权度），C 为批语 Jaccard 投影（节点大小 = 批语提及次数）；节点颜色统一映射 NCAG（蓝负红正），因此"正文中心"与"评点中心"可直接对读。
- B 面板为 NCAG 哑铃图，按 NCAG 排序；粗体表示 bootstrap 95% CI 不跨 0（賈環、李紈、香菱、薛姨媽、尤氏、秦可卿）。
- 三张结论卡：总体相关 ρ=0.7506；机会校正后 ρ=0.5754；极端缺口 秦可卿 +50.0。端点幅度仍落在置换零分布内（`p_max=0.999`、`p_min=1.000`），只作描述性排序差异。

## 报告与图表索引

| 文件 | 内容 |
|---|---|
| [报告/阶段A_语料审计.md](报告/阶段A_语料审计.md) | 语料来源/版本、对齐、30 人覆盖、核验与修正记录 |
| [报告/输入质量核验.md](报告/输入质量核验.md) | 抽样方案、判定标准、质量指标明细 |
| [报告/E1_表示对照.md](报告/E1_表示对照.md) | 六种表示的规模、相关、Top10、边权重变化 |
| [报告/E2_NCAG主实验.md](报告/E2_NCAG主实验.md) | 公式、主结果、置换/校正、稳健性、跨层边重合 |
| [报告/E3_时间粒度.md](报告/E3_时间粒度.md) | 逐回动态、5/10 回窗、盲区与波动、分类型网络 |
| [报告/案例核验.md](报告/案例核验.md) | 9 个高差异/边界/对照人物的证据回查与噪声说明 |
| [报告/拓展_双世界图模型架构.md](报告/拓展_双世界图模型架构.md) | 18 篇新文献、DWGM 形式化、L0/L1/L2 路线图、六项评估协议、图 7/8 读法 |
| [报告/拓展_多阶图谱动力学.md](报告/拓展_多阶图谱动力学.md) | MGKS：371 维状态、严格回测、二元/超图原生谱、回溯检验、反事实、边界与复现 |
| [报告/脂批补全检索.md](报告/脂批补全检索.md) | 第 59/67 回外部补批 6 条的来源、争议标记、并入影响与不并入决定 |
| [报告/项目完善建议.md](报告/项目完善建议.md) | 全项目检查后的 P0–P3 完善/拓展清单：数据标注、统计口径、工程复现、可视化与研究扩展 |
| [报告/关系强度_v2_多分量模型.md](报告/关系强度_v2_多分量模型.md) | 七分量关系强度、集中度、拆分稳定性、时序 AUC、共识社群、类型层与低可靠拦截（已加 v3.2 更新横幅；v2、v3.0、v3.1 数值冻结，现行层见研究总结 §4.4） |
| [报告/受话人判定_v3_与结构守门对照.md](报告/受话人判定_v3_与结构守门对照.md) | **v3.0 历史**：受话 v3 规则层 / LLM 终审 2,714 条 / 200 条评估 strict 75.4% / v2→v3 守门 0.8697 过线、ARI 0.3479 未过线 / 118 条人工复核回交（试点 LLM 86.4%、生产 v3 61.9%、规则层 49.1%、v2 33.9%；needs_llm 假阴性；敏感性 70.95%）/ 复现链；顶部已加 v3.2 更新横幅 |
| [报告/受话人判定_v3.1_全量LLM复核与统一口径.md](报告/受话人判定_v3.1_全量LLM复核与统一口径.md) | **v3.1 历史层**：57 批全量读原文复核 6,694/6,694（keep 3,572/fix 3,096/unclear 26）、三类口径统一、应用后全事件 6,854 / person 4,735 / 边 411、200 条评估 84.36%/88.30%、随机盲审 97.50% vs 78.75%（invalid 37）、v3→v3.1 与 v2→v3.1 守门、下游重算与 10 条不足局限、复现命令（已被 v3.2 取代并冻结） |
| [报告/后四十回模式对照.md](报告/后四十回模式对照.md) | 120 回汇校本、版本控制、分带类型构成、人物排名、强边/上升边、81–120 社群与 OOV 边界 |
| [报告/脂批分层与NCAG稳健性.md](报告/脂批分层与NCAG稳健性.md) | 版本层/批型层/同回目带控制、层间相关、Beta 收缩端点与阅读边界 |
| [报告/外部研究对照_理论支撑.md](报告/外部研究对照_理论支撑.md) | Fan & Li 2022、陈蕾等 2015、潘欣源 2015、Granovetter 1973 的方法/结论参照与“无金标”说明 |
| [报告/文献综述_研究现状与缺口.md](报告/文献综述_研究现状与缺口.md) | **补全版文献综述**：红学网络 5 篇 / 引语归属方法线 5 项 / 远读与脂评传统 / 方法底座的分层综述，五个缺口（共现、无受话归属、验证缺位、单层、远读无闭环）与逐条回应，逐条引用核验级别声明 |
| [报告/LLM预标注_200条事件.md](报告/LLM预标注_200条事件.md) | LLM 逐条判定协议、46 条盲测校准、7 条分歧回读、200 条成立率与错误形态、重测稳定性与使用边界 |
| [报告/项目逻辑与创新点审计.md](报告/项目逻辑与创新点审计.md) | 一句话问题、三条主张与证据等级、证据链表、不足、不做清单、下一步；首页 00 研究逻辑带的文字版（已加 v3.2 更新横幅） |
| [报告/图谱解读_原文对照.md](报告/图谱解读_原文对照.md) | 社群划分与原文直读的一致与偏离、证据回查 |
| [报告/人物关系图算法评估与改进建议.md](报告/人物关系图算法评估与改进建议.md) | 十项不足与 P0–P3 改进优先级 |
| [报告/研究总结_目标方法结果与价值.md](报告/研究总结_目标方法结果与价值.md) | **现行层总览（最终展现口径）**：一句话回答、三条主张与证据等级、协议化 LLM 标注通道（§2.2）、NCAG 与语义对齐、关系强度 v3.2、带符号网络（§4.5）、MGKS 严格回测/回溯/反事实、续书 v3.2c、脂批分层、负结果清单（§6.6）、不足与边界、复现链；版本迭代史（v2→v3→v3.1→v3.2）只在附录 A 作审计对照 |
| [报告/评委视角审视_存疑与补充.md](报告/评委视角审视_存疑与补充.md) | 按评委视角梳理的存疑点与补充项（块长敏感性、多重检验校正、标注误差注入、边界表述），已落为 `32_robustness_supplement.py` 与现行层文档 |
| [报告/期末汇报_缺漏补齐与论文结构.md](报告/期末汇报_缺漏补齐与论文结构.md) | **期末汇报支撑文档**：缺漏清单补齐状态（测量误差代数界、种子稳定性、拆边敏感性、LLM 调用量审计）、novelty 对照表、规则层演进消融表、模型卡片、NCAG 构念效度、续书口径、数据可用性声明、顶会论文故事线骨架；计算凭证 `results/wide/gap_fill.json` |
| [报告/汇报讲稿.md](报告/汇报讲稿.md) | **期末汇报逐页讲稿**（配套 presentation.html 31 页）：20/15 分钟两版时长分配、九段逐页口语化讲稿与过渡语、演示操作提示（F/T/深链）、10 条答辩问答预案、结尾明确立场 |
| [figures/analysis_v2.html](figures/analysis_v2.html) | 四标签页单文件分析台（138.0 KB）：关系强度 v3.2 / 后四十回 v3.2c / 脂批分层 / 外部研究，含受话 v3/v3.1/v3.2 对照区块（守门表、200 条评估、随机盲审）、排序、搜索、分层切换 |
| [figures/site.html](figures/site.html) | 统一站点（推荐入口，773.2 KB）：研究逻辑带 + 总览首页 + 图谱/对照/动力学/谱系/反事实/验证 + 关系强度/后四十回/脂批分层/外部研究/带符号网络 12 视图，`#hash` 深链，离线单文件 |
| [figures/signed_network.html](figures/signed_network.html) | 带符号网络独立页（57.3 KB）：规则符号/LLM 极性/分歧边三视图、正负混合边筛选、Heider 平衡面板、敌对数与分歧表（已并入站点 `#signed` 视图） |
| [figures/recipient_review.html](figures/recipient_review.html) | 受话人 v3 人工复核包（118 条：争议 73 + 抽检 20 + 边界 25），localStorage 保存、JSON 导出回交；2026-12-15 已回交并统计（作为 v3.1 设计依据） |
| [figures/mgks_explorer.html](figures/mgks_explorer.html) | 单文件交互浏览器（548.8 KB）：图谱（含自我中心与边依据）/对照 Dual/动力学/谱系/反事实/验证六视图，离线可开（v3.2 重算） |
| [figures/fig7_world_model_social_graph.svg](figures/fig7_world_model_social_graph.svg) | 正文人物社交关系图（矢量源图）：S80 状态 + S20→S80 累积回放 + 世界模型架构条 |
| [figures/fig8_dual_world_ncag.svg](figures/fig8_dual_world_ncag.svg) | 双世界图（矢量源图）：S_N/S_C 同布局对照 + NCAG 哑铃 + 结论卡 |
| [figures/presentation.html](figures/presentation.html) | **期末汇报幻灯片**（1,146.0 KB，单文件离线，31 页）：按九段结构组织（研究背景→研究问题→数据来源→数据处理方式→技术栈与技术创新→核心实验及结果→成果与意义→不足与展望→参考文献/仓库/复现链条 + 结语），内嵌 fig1–8（base64），页首章节标识 + 分组目录，←/→/空格翻页、T 目录、F 全屏、`#/n` 深链；配套逐页讲稿见 [报告/汇报讲稿.md](报告/汇报讲稿.md)；由 `scripts/39_build_presentation.py` 生成 |
| 图 1–6 PNG | 200 dpi 重跑再生（2026-12-17，`scripts/07_figures.py`）；站内交互视图见 [site.html](figures/site.html) |

计划中的"证据案例表"以 [`报告/案例核验.md`](报告/案例核验.md) 的表格与分节形式交付（每条结论可回查 `event_id` / `comment_id`）。

## 质量与使用边界

- 单一标注者完成全部人工核验，未做双人一致性；核心事件精度 58%（加权 64.4%），宽口径复检 52.2%（加权 63.8%）、别名 99%、场景 91.7%，事件精度是主要误差来源，E2/E3 与 MGKS 的结论应按"结构性趋势"而非"逐点精确值"解读。LLM 盲测与人工 46 条一致 84.8%（κ=0.695），7 条分歧回读 6 条支持 LLM；LLM 对 200 条判成立 109/200（未加权 54.5%，加权 69.0%），重测 κ=0.80。LLM 预标注只作第二通道，不替换上述人工精度。
- 受话判定 v3.2 的 **200 条重抽评估**与 **200 条随机盲审**都以 LLM 判定为参照（**不是人工金标**，参照本身含 κ=0.695 的误差）；评估可评 184 条，strict 78.8%、selective 91.19%（v3.2 同时复核说话人与事件成立性，评估口径宽于 v3.1 的受话口径；受话可比子集 84.3% 与 v3.1 持平）；随机盲审（seed 20261215）clear 160 条中 v3.2 一致 157 条 = 98.12%。盲审同时发现 **37/200 条 `invalid`**（说话人/事件不成立）与 3 条 unclear。守门：v3.1→v3.2 边权 Spearman 0.9384（≥0.8 过线）、社群 ARI 0.7419（阈值 0.7 过线）；v3.0→v3.2 0.8971/0.6262 与 v2→v3.2 0.8786/0.3869 未过线——只能表述为“v3.2 相对 v3.1 主干与社群均稳定，相对更早版本主干稳定、社群边界重组”。人工复核 118 条是争议/抽检/边界的**定向样本**、单一复核者，只作设计依据与门槛证据，不能当作全语料准确率。
- 受话判定 v3.2 有事件层差异：全事件 6,800（hearer 4,610 / target 343 / self 6 / group 592+240 / external 534+444 / none 31），**person 层 4,953 条 / 401 边**进入关系模型 v3.2 与 MGKS；`self` / `group` / `external` / `none` 不进边，与历史层（v3.1：6,854 / 4,735 / 411；v3.0：6,748 / 5,141 / 439）及规则层（6,694）口径不同，数字不可跨层混用。并列多人受话拆边会让同一事件在多个边上重复计量。后四十回对照为 v3.2c 统一口径（庚辰 1–80 = 程本 1–80 = 4,953 / 401 与主层逐位一致，81–120 = 2,389 / 244），与主层同口径可比。
- 事件抽取为规则法 + 受话 v3.2 全量 LLM 读原文复核（引语感知分句 + 说话动词 + 受话人证据规则）；对话类占 93.1%（4,610/4,953）；非对话事件样本少（衝突 154、幫助/合作 49、贈予·傳話 140），其网络仅作参考。`needs_llm` 在 v3.2 已清零（不再存在待人工分流队列）。LLM 复核批次的在线生成不可逐 bit 复现，但 55+9（主链）、43（续书）、2（边极性）批 `out_*.json` 已固化，离线 `merge` 与下游可完全复现。
- 批语主口径仅 78 回有数据（缺 59、67 回），且 24.4% 锚点无法定位；外部补得 6 条（戚序/靖藏，4 条真伪有争议）未并入，涉及这两回的批语结论仍按缺失处理；批语层分析以回目级为准。
- 极端 NCAG 值不作离群显著性宣称（见 E2 极端值基线）；案例解释均附噪声与反例（见案例核验报告）。
- MGKS 的场景超边由锚词+滑窗抽取，抽样核验 22/24 成立（CI 74.2–97.7%），但样本小、类型分布不均；场景层只用于状态特征与可视化，不用于因果断言。
- DMD 为线性近似且后段状态子空间漂移 top-8 最大 89.13°（均值 67.65°，top16 最大 89.98°）；严格回测下 DMD 三段均优于 persistence（+13.5% / +5.0% / +2.4%）但 **均不优于 mean 基线**（0.955 / 0.993 / 1.022），故不主张 DMD 具有稳定预测优势，只作结构性短期描述。
- 回溯检验只支持“变化方向/排序”（全样本方向 70.8%，n=24；变化 ρ=0.656），不支持绝对水平（ρ=−0.095）与新入场人物；超图原生谱与团扩展几乎同秩（ρ=0.9853），其价值在场景多体表示而非拉普拉斯算术；二元扩散谱四尺度 Mantel 均未达显著（p=0.08–0.286）。
- 关系强度 v3.2 的权重是理论驱动的设计，不是从数据拟合出的“真实关系强度”；综合分（AUC 0.7416）不再高于类型加权（0.7442），专属性单独只有 0.5565。它的价值在压缩 hub 优势（Gini 0.6654→0.326）、保留类型/持续/场景/互惠信息，而不是提高预测精度。
- 后四十回只作独立层对照，**不与前八十回合并**，且为 v3.2c 统一口径（与主层同为全量 LLM 复核层）。81–120 的差异同时包含续作者文风与程甲本编辑层；版本控制只能说明“换底本”本身可忽略（庚辰 1–80 与程本 1–80 逐位一致，Spearman 1.0），不能单独识别作者。事件类型仍以對話为主（92.6%），衝突/幫助的百分比变化只作弱信号。OOV 粗筛（便說/眾人/那人等）未进入人物表，只作覆盖率提示。
- 带符号网络的规则符号是事件类型的初值（多数定号），不是心理测量；LLM 极性是第二通道、与规则层 80.3% 一致，两者都不是人工金标。正负事件数受“事件能否被抽取”限制——敌对往往发生在私密场景，文本可观测性低于日常互动。敌对数高的人物同时是友好事件大户（如 賈寶玉 1,686 次友好事件），反映的是“戏份多、冲突也多”的中心性，而不是纯粹的坏人。
- 脂批版本层是“批语保存于哪种抄本”，不是写作年代；甲戌本集中在前二十回，版本与回目位置高度混淆，必须看同回目带控制。批型层是文本层次，不是严格时间序列。Beta 收缩后的端点排名仍受机会量与批语长度影响，小样本人物不进入主结论。
- 外部研究没有公开的逐对人物关系金标，所有“与外部一致”只表示方向一致，不表示数值可比；本项目 200 条标注是事件级，不是人物对级。原始语料与人工判定文件保持只读/原样，所有派生结果可由脚本重算。
