# -*- coding: utf-8 -*-
"""39_build_presentation.py — 课程期末汇报单文件 HTML 幻灯片

按顶会论文结构组织 14 张幻灯片：题目/一句话问题 → 背景动机 → 相关工作 novelty
→ 数据 → 方法（协议化 LLM 通道）→ 验证链与测量误差界 → 主结果 NCAG → 构念效度
与稳健性 → 关系强度与社群 → 带符号网络 → 动力学 MGKS → 续书对照 → 主张证据等级
与负结果 → 贡献与总结。

内嵌 fig1–8（PIL 降采样为 JPEG base64）；键盘 ←/→/空格导航、页码、进度条、TOC、
全屏；离线单文件。输出 figures/presentation.html。
"""
import base64
import io
import sys
from pathlib import Path

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "figures"
OUT = FIG / "presentation.html"

MAX_W = 1280
JPEG_Q = 82


def embed(name):
    p = FIG / name
    im = Image.open(p).convert("RGB")
    if im.width > MAX_W:
        im = im.resize((MAX_W, int(im.height * MAX_W / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=JPEG_Q, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    print(f"  {name}: {im.size} {len(b64)//1024} KB b64")
    return f"data:image/jpeg;base64,{b64}"


FIG1 = embed("fig1_pipeline.png")
FIG2 = embed("fig2_bipartite_projection.png")
FIG3 = embed("fig3_ncag_scatter.png")
FIG4 = embed("fig4_permutation.png")
FIG5 = embed("fig5_time_granularity.png")
FIG6 = embed("fig6_ncag_ci.png")
FIG7 = embed("fig7_world_model_social_graph.png")
FIG8 = embed("fig8_dual_world_ncag.png")

# ---------------------------------------------------------------- 幻灯片内容

def h(n, title, sub=""):
    return (f'<section class="slide" id="s{n}">'
            f'<h2>{title}</h2>'
            + (f'<p class="sub">{sub}</p>' if sub else "")
            )


slides = []

# 1 题目
slides.append(f'''
<section class="slide title-slide" id="s1">
  <p class="kicker">课程期末汇报 · 文本挖掘项目 · 2026-12-17</p>
  <h1>一个世界，两条观测通道</h1>
  <p class="title-sub">《红楼梦》正文互动 × 脂批关注的双视角网络测量</p>
  <p class="title-q">正文里的互动与评点里的关注，多大程度一致？差异集中在谁身上？</p>
  <p class="title-meta">前八十回 80 回 / 586,870 字正文 · 4,054 条脂批 · 80 人固定表 · 协议化 LLM 通道 20,587 条判定<br>
  单文件离线汇报（←/→ 翻页，T 目录，F 全屏）</p>
</section>''')

# 2 背景动机
slides.append(h(2, "背景与动机", "脂批 = 早期读者注意力的现场记录") + f'''
<div class="cols">
  <div class="card"><h3>两条独立的观测通道</h3>
    <ul>
      <li><b>正文事件网络</b>：谁与谁发生了对话、冲突、赠予、帮助——叙事层的事实。</li>
      <li><b>脂批关注网络</b>：评点者反复提到谁——批评行为层的注意力（从属/二部网络）。</li>
    </ul>
  </div>
  <div class="card"><h3>一个可证伪的假说</h3>
    <ul>
      <li>若两通道高度一致 → 情节本身决定人物重要性结构；</li>
      <li>若存在系统差异 → 差异本身就是<b>评点行为的量化指纹</b>。</li>
    </ul>
  </div>
</div>
<div class="card wide"><h3>为什么值得做</h3>
  <ul>
    <li>外部研究（Fan &amp; Li 2022、陈蕾等 2015、潘欣源 2015）只做正文单层静态图，无双视角、无零模型检验、无负结果报告；</li>
    <li>没有公开的逐对人物关系金标 → 必须自己解决"测量是否可靠"（Q1），才能回答研究问题（Q2）。</li>
  </ul>
</div>''')

# 3 相关工作
slides.append(h(3, "相关工作与 novelty", "三篇红学网络文献 + 两条方法学脉络") + f'''
<table class="nv">
  <tr><th>维度</th><th>陈蕾等 2015</th><th>Fan &amp; Li 2022</th><th>潘欣源 2015</th><th class="me">本项目</th></tr>
  <tr><td>抽取方式</td><td>句模 / 雪球</td><td>句子共现</td><td>共现 + 聚类</td><td class="me">四类事件 + 方向 + 受话归属，规则层 + 协议化 LLM 全量复核</td></tr>
  <tr><td>网络表示</td><td>最小树形图</td><td>无向相似</td><td>无向图</td><td class="me">有向多类型 + 场景超边 + 带符号</td></tr>
  <tr><td>双视角</td><td>无</td><td>无</td><td>无</td><td class="me"><b>正文 × 脂批双通道 NCAG</b></td></tr>
  <tr><td>统计验证</td><td>无公开标注</td><td>小世界指标</td><td>无</td><td class="me">人工锚 + 评估 + 盲审 + 置换 + 守门</td></tr>
  <tr><td>稳健性</td><td>无</td><td>无</td><td>无</td><td class="me">种子共识 / 拆边 / 分层 / 时间</td></tr>
  <tr><td>动力学 / 负结果</td><td>无</td><td>无</td><td>无</td><td class="me">MGKS + 反事实；负结果系统报告</td></tr>
</table>
<p class="note">方法学定位：批语通道 = 从属网络（Breiger 1974；Borgatti &amp; Everett 1997 的"投影丢信息"正是 E1 的发现）；整体 = 远读（Moretti）脉络下的测量型研究，承诺"远读—细读闭环"。</p>''')

# 4 数据
slides.append(h(4, "数据", "语料、人物表、现行事件层口径") + f'''
<table class="dt">
  <tr><th>层</th><th>来源</th><th>规模</th><th>说明</th></tr>
  <tr><td>正文</td><td>维基文库《紅樓夢》前八十回（庚辰本底本）</td><td>80 回 / 1,828 段 / 586,870 字</td><td>第 59、67 回为配入文本</td></tr>
  <tr><td>脂批</td><td>庚辰 / 己卯 / 甲戌合璧</td><td>4,054 条，覆盖 78 回</td><td>3,800 条有锚点中 2,872 条可定位</td></tr>
  <tr><td>人物表</td><td>手工整理 + 别名最长匹配</td><td>30 核心 + 50 扩展 = 80 人</td><td>别名审计 99/100</td></tr>
  <tr><td class="me">事件层 v3.2</td><td class="me">规则层 + 55 批 LLM 复核 + 9 补判</td><td class="me">全事件 6,800 / person 4,953 / 401 边</td><td class="me">對話 4,610 · 衝突 154 · 贈予傳話 140 · 幫助合作 49；needs_llm=0</td></tr>
  <tr><td>场景超边</td><td>锚词 + 滑窗</td><td>124 条，564 人次</td><td>人工核验 22/24 成立</td></tr>
  <tr><td>续书对照</td><td>维基文库 120 回汇校本</td><td>81–120：2,389 / 244</td><td>独立对照层，绝不与前八十回合并</td></tr>
</table>
<p class="note">口径纪律：一套现行层（v3.2）+ 一个独立对照层（v3.2c）；历史层（v2/v3.0/v3.1）只进版本史附录。</p>''')

# 5 方法
slides.append(h(5, "方法：协议化 LLM 标注通道", "把「无金标」的测量问题变成可审计的协议") + f'''
<div class="cols">
  <div class="card"><h3>通道四步</h3>
    <ol>
      <li><b>规则层候选</b>：6,694 条源事件（对话锚词、指代、受话归属规则）；</li>
      <li><b>全量 LLM 读原文复核</b>：55 批（keep 5,320 / fix 1,374）+ 9 条定向补判，事件成立性 + 施动者 + 受话三件套；</li>
      <li><b>merge 离线固化</b>：20,587 条判定全部落盘，下游可离线重放；</li>
      <li><b>结构守门</b>：边权 Spearman ≥0.90 且社群 ARI ≥0.70 才允许继承旧结论。</li>
    </ol>
  </div>
  <div class="card"><h3>为什么是"协议"而不是"黑箱"</h3>
    <ul>
      <li>每批判定固化在 out_*.json，可逐条回查原文与理由；</li>
      <li>固定种子（20261212 / 盲审 20261215）、冻结基线目录只读；</li>
      <li>复现链 31→32→…→22 全链可重算。</li>
    </ul>
  </div>
</div>
<div class="fig1"><img src="{FIG1}" alt="全流程管线"></div>''')

# 6 验证链与误差界
slides.append(h(6, "验证链与测量误差界", "LLM 参照不是金标——那就把误差钉在代数区间里") + f'''
<div class="cols">
  <div class="card"><h3>三线独立证据</h3>
    <ul>
      <li>人工锚：46 条盲测一致 <b>84.8%</b>（κ=0.695）；118 条复核回交：试点 LLM 86.4% &gt; 生产 61.9% &gt; 规则 49.1%；</li>
      <li>200 条评估：strict <b>78.8%</b> / selective <b>91.19%</b>（受话可比子集 84.3%）；</li>
      <li>160 条随机盲审：一致 <b>98.12%</b>（157/160，CI 94.63–99.36）。</li>
    </ul>
  </div>
  <div class="card"><h3>守门链（版本消融）</h3>
    <table class="mini">
      <tr><th>层</th><th>对 v3.2 边权 ρ / ARI</th><th>判定</th></tr>
      <tr><td>v2 规则层</td><td>0.8786 / 0.3869</td><td class="fail">FAIL</td></tr>
      <tr><td>v3.0 残差复核</td><td>0.8971 / 0.6262</td><td class="fail">FAIL</td></tr>
      <tr><td>v3.1 全量复核</td><td>0.9384 / 0.7419</td><td class="ok">PASS</td></tr>
    </table>
  </div>
</div>
<h3 class="mt">测量误差代数界（r = LLM–人工一致率锚 0.848 / 0.864）</h3>
<table class="dt">
  <tr><th>口径</th><th>观测一致 a</th><th>真实精度下界</th><th>上界</th><th>独立点估计</th><th>独立假设</th></tr>
  <tr><td>strict</td><td>78.8%</td><td class="ok"><b>0.636–0.652</b></td><td>0.924–0.940</td><td>0.896–0.914</td><td>可行</td></tr>
  <tr><td>selective</td><td>91.19%</td><td class="ok"><b>0.760–0.776</b></td><td>1.000</td><td>—</td><td class="fail">被数据拒绝</td></tr>
  <tr><td>盲审 clear</td><td>98.12%</td><td class="ok"><b>0.829–0.845</b></td><td>1.000</td><td>—</td><td class="fail">被数据拒绝</td></tr>
</table>
<p class="note">解读：最坏情况下主干证据链至少 64% 严格正确；高一致口径的独立误差假设被拒（盲审与评估 LLM 同族、共享系统偏差）→ 只引用下界，不宣称"98% 精度"。这是克制，也是可复核的诚实。</p>''')

# 7 主结果
slides.append(h(7, "主结果：NCAG 双视角相关但不等同", "Net Cross-channel Attention Gap：批语注意力 vs 正文活动量的百分位差") + f'''
<div class="cols">
  <div class="card"><h3>主数字（66 人宽口径）</h3>
    <ul>
      <li>人物强度排序跨通道相关：<b>ρ = 0.6509</b>（p&lt;0.001，1,000 次置换；分层置换 p=0.015/0.002；机会校正后 p=0.001）；</li>
      <li>核心 30 人 ρ = 0.7506 → 机会校正 0.5754（p=0.001）——不是纯戏份驱动；</li>
      <li>跨层共同边仅 87 条：<b>Jaccard = 0.2736</b>——排序相关 ≠ 边结构等同；</li>
      <li>端点：賈雨村 +69.23（p_max=0.983）、薛姨媽 −59.23（p_min=0.999）——<b>不宣称离群</b>。</li>
    </ul>
  </div>
  <div class="figs"><img src="{FIG3}" alt="NCAG 散点"><img src="{FIG4}" alt="置换分布"></div>
</div>
<p class="note">效应量锚点：置换零分布 95% 区间远离观测值；机会校正后仍显著；共同边 Jaccard 说明"相关"与"等同"是两回事。</p>''')

# 8 构念效度与稳健性
slides.append(h(8, "构念效度与稳健性", "ρ=0.65 到底在测什么？四个角度的效度证据") + f'''
<div class="cols">
  <div class="card"><h3>效度四角</h3>
    <ul>
      <li><b>表示选型（E1）</b>：直接投影 vs 二部参与 ρ=0.9776；Jaccard/余弦翻转边缘人物（賈政 55.2→3.4、巧姐 20.7→72.4）→ 主口径用 C0；</li>
      <li><b>收敛效度</b>：语义嵌入独立通道 ρ <b>0.7667</b> vs 统计 0.6509；锚点回收 top1 11.32% vs 随机 4.82%（z=16.37，p=3e-60）；</li>
      <li><b>判别效度</b>：机会校正后仍显著 → 不是纯戏份伪相关；</li>
      <li><b>已知组效度</b>：极端值不宣称离群（p_max=0.983）。</li>
    </ul>
  </div>
  <div class="card"><h3>稳健性清单</h3>
    <ul>
      <li>种子稳定性：30 次 Louvain pairwise ARI 0.5461（复现主口径共识）；模块度 0.2678±0.008；</li>
      <li>拆边敏感性：−130/4,953 记录，权重 ρ 0.9916–0.9941、度秩 0.9989、社群 ARI 0.9614；</li>
      <li>脂批分层：版本层 ρ 0.52–0.90、批型层 0.53–0.92；</li>
      <li>时间粒度（E3）与章节块零模型均不推翻主结论。</li>
    </ul>
  </div>
</div>
<div class="figs three"><img src="{FIG2}" alt="E1 表示对照"><img src="{FIG5}" alt="时间粒度"><img src="{FIG6}" alt="NCAG 置信区间"></div>''')

# 9 关系强度与社群
slides.append(h(9, "关系强度与社群", "从共现次数升级为多分量测量（Granovetter 操作化）") + f'''
<div class="cols">
  <div class="card"><h3>多分量设计</h3>
    <ul>
      <li>类型加权：對話 1.0 / 衝突 1.5 / 贈予傳話 1.4 / 幫助合作 1.8；</li>
      <li>重力残差（spec01）：以活动量零模型压低"枢纽必然共现"；</li>
      <li>持续性 / 类型多样性 / 场景超边 / 方向互惠。</li>
    </ul>
  </div>
  <div class="card"><h3>结果与负结果</h3>
    <ul>
      <li>时序 AUC：类型加权 <b>0.7442</b>、综合分 0.7416——<b>持平，负结果如实保留</b>；</li>
      <li>集中度 Gini 0.6654→0.326（Top10 份额 27%→7.6%）：压缩 hub 的表示公平性；</li>
      <li>共识 7 群 [27,18,16,11,6,1,1]：模块度 0.2736，权重置换 <b>p=0.002</b>。</li>
    </ul>
  </div>
</div>
<div class="fig1"><img src="{FIG7}" alt="世界模型社交图"></div>
<p class="note">主张口径："轴结构稳、群边界漂"——不主张 7 群唯一解。</p>''')

# 10 带符号网络
slides.append(h(10, "带符号网络：敌友双属性与 Heider 平衡", "401 对 = 319 纯正 / 8 纯负 / 74 混合") + f'''
<div class="cols">
  <div class="card"><h3>结构平衡检验</h3>
    <ul>
      <li>2,703 个三角中 <b>92.12%</b> 符合 Heider 平衡（朋友的朋友是朋友…）；</li>
      <li>符号置乱零模型 86.44% → <b>p=0.002</b>——平衡结构显著超出随机；</li>
      <li>LLM 边极性复核：112 对 4 选 1，与规则符号 2-way 一致 <b>80.3%</b>（61/76），15 条反转。</li>
    </ul>
  </div>
  <div class="card"><h3>为什么有意义</h3>
    <ul>
      <li>平衡率是社交世界"认知一致性"的可测量指纹；</li>
      <li>与双视角主结论同向：叙事世界内部存在稳定的结构约束。</li>
    </ul>
  </div>
</div>
<div class="fig1"><img src="{FIG8}" alt="双世界 NCAG"></div>''')

# 11 MGKS
slides.append(h(11, "动力学：多阶图 Koopman–谱（MGKS）", "371 维状态 + rank-16 DMD：可解释模态 + 严格回测 + 反事实") + f'''
<div class="cols">
  <div class="card"><h3>严格验证</h3>
    <ul>
      <li>重构 R²=0.5545；主导周期 81.41 / 47.52 回；</li>
      <li>三段回测 0.966/1.120/1.123：优于 persistence（+13.5%/+5.0%/+2.4%），<b>但不优于 mean 基线</b>——负结果如实报告；</li>
      <li>回溯方向 70.8%（n=24）、水平 ρ=−0.095："能回溯方向、不能回溯水平"。</li>
    </ul>
  </div>
  <div class="card"><h3>反事实与边界</h3>
    <ul>
      <li>8 人反事实 87–100% 分位（6×100%）：结构敏感性证据，<b>不是因果证据</b>（安慰剂 200 次、干预 8 例）；</li>
      <li>超图谱 vs 团扩展 0.9853、vs 二元扩散 0.5013；</li>
      <li>子空间漂移 top8 89.13°/67.65°——线性近似的边界已量化。</li>
    </ul>
  </div>
</div>
<p class="note">价值定位：DMD 的价值不在预测（不主张预测优势），在可解释模态与可做干预实验的线性算子。</p>''')

# 12 续书
slides.append(h(12, "续书对照：管线敏感性基准", "后四十回独立层（v3.2c），只做结构描述、不做作者判定") + f'''
<div class="cols">
  <div class="card"><h3>口径统一</h3>
    <ul>
      <li>庚辰 1–80 = 程本 1–80 = 4,953 / 401（Spearman 1.0，仅 13 处异体字）；</li>
      <li>81–120 = 2,389 事件 / 244 边 / 62 人，43 批同协议 LLM 复核。</li>
    </ul>
  </div>
  <div class="card"><h3>结构差异</h3>
    <ul>
      <li>度秩 ρ=0.5383、边权 ρ=0.4249、Top10 重叠 8、社群 ARI 0.1286 / NMI 0.4094；</li>
      <li>衝突占比 3.0%→1.6%；家族轴上升；大观园圈解体。</li>
    </ul>
  </div>
</div>
<div class="card wide"><h3>这组数字说明什么</h3>
  <p>同一管线在不同文本输入上产生<b>有意义的差异信号</b>——证明的是测量系统的区分力，不是对续书作者的检验。差异同时含续作者文风与程甲本编辑层，两因素不分离。</p></div>''')

# 13 主张与负结果
slides.append(h(13, "三条主张的证据等级与负结果清单", "正结果与负结果同等对待") + f'''
<table class="dt">
  <tr><th>主张</th><th>证据等级</th><th>支撑</th></tr>
  <tr><td>双视角相关但不等同（NCAG）</td><td class="ok"><b>最高</b></td><td>E1 表示选型、E2 主检验、多套零模型、语义通道复核同向</td></tr>
  <tr><td>关系排序稳定、不主张"真实强度"</td><td class="ok">高</td><td>综合分与类型加权持平（负结果）、DMD 不敌 mean（负结果）、回溯只支持方向</td></tr>
  <tr><td>时间/版本/续书差异只作结构描述</td><td class="ok">中</td><td>后四十回不合并、版本不当年代、外部研究不当金标</td></tr>
</table>
<h3 class="mt">负结果清单（节选）</h3>
<ul class="two">
  <li>关系综合分不优于类型加权（AUC 0.7416 vs 0.7442）→ 主口径用类型加权；</li>
  <li>DMD 三段回测不优于 mean 基线 → 不主张预测优势；</li>
  <li>回溯只能回方向（70.8%）、不能回水平（ρ=−0.095）；</li>
  <li>极端 NCAG 值不构成统计离群（p_max=0.983）；</li>
  <li>独立误差假设在 selective/盲审口径被数据拒绝 → 只引用精度下界；</li>
  <li>社群群边界随种子漂移（ARI 0.25–0.74）→ 只主张轴结构。</li>
</ul>''')

# 14 总结
slides.append(f'''
<section class="slide final-slide" id="s14">
  <h2>结论</h2>
  <p class="final">评点者对人物世界的关注与叙事互动<b>显著相关（ρ=0.6509）但远不等同（Jaccard 0.2736）</b>；
  差异集中在賈雨村、秦可卿等叙事边缘而评点高密的人物——这构成<b>脂批作为一种批评行为的可量化指纹</b>。</p>
  <div class="cols">
    <div class="card"><h3>方法贡献</h3><p>协议化 LLM 标注通道：无金标条件下的可审计测量协议（20,587 条判定固化、误差有界、守门可重放）。</p></div>
    <div class="card"><h3>发现贡献</h3><p>双视角相关—不等同的结构刻画 + 带符号 Heider 平衡（92.12%，p=0.002）+ 语义通道收敛验证（ρ 0.767 vs 0.651）。</p></div>
    <div class="card"><h3>工程贡献</h3><p>全链可复算：37 个编号脚本、冻结基线、固定种子、单文件离线交付（site.html / presentation.html），已开源。</p></div>
  </div>
  <p class="title-meta">仓库：github.com/xjblsy/Red-Chamber-Dream-textmining-project · 支撑文档：报告/期末汇报_缺漏补齐与论文结构.md</p>
</section>''')

# ---------------------------------------------------------------- 模板

CSS = '''
:root{--bg:#17131a;--ink:#ece5d8;--muted:#9a9084;--red:#b5433a;--gold:#c9a35c;--card:#221c26;--line:#3a3140;--ok:#7fb069;--fail:#d1615a}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%}
body{background:var(--bg);color:var(--ink);font-family:"Noto Sans SC","Source Han Sans SC","PingFang SC","Microsoft YaHei",sans-serif;overflow:hidden}
.deck{height:100vh;position:relative}
.slide{position:absolute;inset:0;padding:6vh 7vw 5vh;display:none;flex-direction:column;overflow:auto}
.slide.active{display:flex;animation:fade .35s ease}
@keyframes fade{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
h1{font-size:clamp(2.2rem,5.2vw,4.2rem);font-family:"STSong","SimSun",serif;color:var(--gold);letter-spacing:.04em;margin:.4em 0 .3em}
h2{font-size:clamp(1.5rem,3.2vw,2.6rem);font-family:"STSong","SimSun",serif;color:var(--gold);border-left:5px solid var(--red);padding-left:.6em;margin-bottom:.35em}
h3{font-size:1.05rem;color:var(--gold);margin-bottom:.5em}
.sub{color:var(--muted);margin-bottom:2.2vh;font-size:1.02rem}
.kicker{color:var(--red);letter-spacing:.25em;font-size:.85rem}
.title-slide{justify-content:center;text-align:center;align-items:center}
.title-sub{font-size:clamp(1.1rem,2.4vw,1.7rem);color:var(--ink);margin-bottom:1em}
.title-q{font-size:clamp(.95rem,1.9vw,1.3rem);color:var(--muted);max-width:46em;margin:0 auto 2em;line-height:1.9}
.title-meta{color:var(--muted);font-size:.82rem;line-height:1.9}
.cols{display:flex;gap:1.6vw;margin-bottom:2vh}
.cols>*{flex:1}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1.4em 1.5em}
.card.wide{margin-top:2vh}
ul,ol{padding-left:1.3em;line-height:1.85;font-size:.98rem}
ul.two{columns:2;column-gap:3em}
li{margin-bottom:.35em}
b{color:var(--gold)}
table{width:100%;border-collapse:collapse;font-size:.88rem;margin:1vh 0}
th,td{border:1px solid var(--line);padding:.5em .7em;text-align:left;line-height:1.6}
th{background:#2a2333;color:var(--gold);font-weight:600}
td.me,th.me{background:#2d2330}
.ok{color:var(--ok);font-weight:600}
.fail{color:var(--fail);font-weight:600}
table.mini{width:100%}
.note{margin-top:1.6vh;color:var(--muted);font-size:.86rem;line-height:1.8;border-top:1px dashed var(--line);padding-top:.8em}
.mt{margin-top:2.5vh}
.figs{flex:1.15;display:flex;flex-direction:column;gap:1.2vh}
.figs img{width:100%;border-radius:8px;border:1px solid var(--line);background:#000}
.figs.three{flex-direction:row;flex:none;margin:1.5vh 0 0}
.figs.three img{flex:1;min-width:0;max-height:30vh;object-fit:contain}
.fig1{margin-top:1.5vh;text-align:center}
.fig1 img{max-width:min(860px,100%);max-height:38vh;border-radius:8px;border:1px solid var(--line);background:#000}
.final-slide{justify-content:center;text-align:center}
.final{font-size:clamp(1.05rem,2.2vw,1.55rem);line-height:2;max-width:52em;margin:1em auto 1.5em;font-family:"STSong","SimSun",serif}
.final b{color:var(--red)}
/* chrome */
#bar{position:fixed;top:0;left:0;height:3px;background:linear-gradient(90deg,var(--red),var(--gold));z-index:60;transition:width .25s}
#pg{position:fixed;bottom:14px;right:18px;color:var(--muted);font-size:.8rem;z-index:60}
#nav{position:fixed;bottom:10px;left:50%;transform:translateX(-50%);display:flex;gap:8px;z-index:60}
#nav button{background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:6px 14px;cursor:pointer;font-size:.85rem}
#nav button:hover{border-color:var(--gold);color:var(--gold)}
#toc{position:fixed;inset:0;background:rgba(10,8,12,.92);z-index:70;display:none;padding:6vh 8vw;overflow:auto}
#toc.open{display:block}
#toc h2{font-size:1.4rem}
#toc a{display:block;color:var(--ink);text-decoration:none;padding:.55em 0;border-bottom:1px solid var(--line);font-size:.98rem}
#toc a:hover{color:var(--gold)}
#toc a span{color:var(--muted);margin-right:1em;font-size:.8rem}
#toc button{position:absolute;top:4vh;right:5vw;background:none;border:1px solid var(--line);color:var(--muted);border-radius:6px;padding:6px 14px;cursor:pointer}
@media (max-width:900px){.cols{flex-direction:column}.figs.three{flex-direction:column}.figs.three img{max-height:none}ul.two{columns:1}.slide{padding:5vh 5vw}}
'''

JS = '''
var slides=[...document.querySelectorAll('.slide')],i=0,titles=[];
slides.forEach((s,k)=>{titles.push((s.querySelector('h2')||s.querySelector('h1')||{}).textContent||('幻灯片 '+k))});
function show(k){k=(k+slides.length)%slides.length;i=k;slides.forEach((s,j)=>s.classList.toggle('active',j===k));
document.getElementById('pg').textContent=(k+1)+' / '+slides.length;
document.getElementById('bar').style.width=((k+1)/slides.length*100)+'%';location.hash='#/'+(k+1);}
function buildToc(){var t=document.getElementById('toc');t.innerHTML='<h2>目录</h2><button onclick="toggleToc()">关闭 Esc</button>';
titles.forEach((x,k)=>{var a=document.createElement('a');a.href='#/'+(k+1);
a.innerHTML='<span>'+(k+1)+'</span>'+x;a.onclick=function(){toggleToc();};t.appendChild(a);});}
function toggleToc(){var t=document.getElementById('toc');if(!t.dataset.built){buildToc();t.dataset.built='1';}t.classList.toggle('open');}
document.addEventListener('keydown',function(e){
if(e.key==='ArrowRight'||e.key===' '||e.key==='PageDown'){e.preventDefault();show(i+1);}
else if(e.key==='ArrowLeft'||e.key==='PageUp'){e.preventDefault();show(i-1);}
else if(e.key==='Home')show(0);else if(e.key==='End')show(slides.length-1);
else if(e.key==='t'||e.key==='T')toggleToc();
else if(e.key==='Escape')document.getElementById('toc').classList.remove('open');
else if(e.key==='f'||e.key==='F'){if(!document.fullscreenElement)document.documentElement.requestFullscreen();else document.exitFullscreen();}});
document.getElementById('prev').onclick=()=>show(i-1);
document.getElementById('next').onclick=()=>show(i+1);
document.getElementById('tocBtn').onclick=()=>{buildToc();toggleToc();};
document.getElementById('toc').addEventListener('click',function(e){if(e.target===this)this.classList.remove('open');});
var h=parseInt((location.hash||'').replace('#/',''))||1;show(h-1);
'''

# 各正文幻灯片未闭合 section：统一补闭合（标题页与总结页已自带）
slides = [s if s.rstrip().endswith("</section>") else s + "\n</section>" for s in slides]

html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>期末汇报 · 一个世界，两条观测通道 ——《红楼梦》双视角网络测量</title>
<style>{CSS}</style>
</head>
<body>
<div id="bar"></div>
<div class="deck">{''.join(slides)}</div>
<div id="pg"></div>
<div id="nav">
  <button id="prev">←</button><button id="tocBtn">目录 T</button><button id="next">→</button>
</div>
<div id="toc"></div>
<script>{JS}</script>
</body>
</html>'''

OUT.write_text(html, encoding="utf-8")
print(f"written {OUT} ({OUT.stat().st_size/1024:.1f} KB)")
