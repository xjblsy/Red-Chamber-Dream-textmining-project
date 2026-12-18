# -*- coding: utf-8 -*-
"""39_build_presentation.py — 课程期末汇报单文件 HTML 幻灯片（全项目版）

按汇报九段结构组织 31 张幻灯片，覆盖《研究总结_目标方法结果与价值.md》全部内容：
01 研究背景 → 02 研究问题 → 03 数据来源 → 04 数据处理方式 → 05 技术栈与创新 →
06 核心实验与结果（E1/E2/E3、注意力偏移、稳健性、关系强度、带符号、MGKS、续书）→
07 成果与意义 → 08 不足与展望 → 09 参考文献、仓库与复现链 → 结论。

内嵌 fig1–8（PIL 降采样 JPEG base64）；键盘 ←/→/空格/Home/End 导航、页码、进度条、
T 目录（按九段分组）、F 全屏、左上角九段面包屑；离线单文件。输出 figures/presentation.html。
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


F1, F2 = embed("fig1_pipeline.png"), embed("fig2_bipartite_projection.png")
F3, F4 = embed("fig3_ncag_scatter.png"), embed("fig4_permutation.png")
F5, F6 = embed("fig5_time_granularity.png"), embed("fig6_ncag_ci.png")
F7, F8 = embed("fig7_world_model_social_graph.png"), embed("fig8_dual_world_ncag.png")

slides = []


def slide(sec, n, title, sub, body, cls=""):
    slides.append(
        f'<section class="slide {cls}" id="s{n}" data-sec="{sec}">'
        f'<p class="kicker">{sec}</p><h2>{title}</h2>'
        + (f'<p class="sub">{sub}</p>' if sub else "")
        + body + "</section>"
    )


S01, S02 = "01 · 研究背景", "02 · 研究问题"
S03, S04 = "03 · 数据来源", "04 · 数据处理方式"
S05, S06 = "05 · 技术栈与技术创新", "06 · 核心实验及实验结果"
S07, S08 = "07 · 研究的成果和意义", "08 · 研究的不足局限与展望"
S09 = "09 · 参考文献、代码仓库与复现链条"

# ================================================================ 01 研究背景

slides.append(f'''
<section class="slide title-slide" id="s1" data-sec="课程期末汇报">
  <div class="seal">石<br>頭<br>記</div>
  <p class="kicker">文本挖掘项目 · 课程期末汇报</p>
  <h1>一个世界，两条观测通道</h1>
  <p class="title-sub">《红楼梦》正文互动 × 脂批关注的双视角网络文本挖掘</p>
  <p class="title-q">正文里的互动与评点里的关注，多大程度一致？差异又落在谁身上？</p>
  <p class="epigraph">「字字看来皆是血，十年辛苦不寻常」</p>
  <p class="title-meta">前八十回 80 回 · 586,870 字 · 4,054 条脂批 · 80 人固定表 · 20,587 条 LLM 判定<br>
  ←/→ 翻页 · T 目录 · F 全屏 · <a href="site.html" target="_blank">总展示站（12 视图，点击边可回查原文）</a> · 讲稿：报告/汇报讲稿.md</p>
</section>''')

slide(S01, 2, "研究背景：脂批是早期读者注意力的现场记录", "为什么值得把正文与脂批放进同一张网络里对照", f'''
<div class="cols">
  <div class="card"><h3>两条独立的观测通道</h3>
    <ul>
      <li><b>正文事件网络</b>：谁与谁发生了对话、冲突、赠予、帮助——叙事层的事实；</li>
      <li><b>脂批关注网络</b>：评点者反复提到谁、把谁与谁放在一起提——批评行为层的注意力；</li>
      <li>脂砚斋评点（4,054 条，覆盖 78 回）是离文本最近的读者反应：它记录的不是"书里发生了什么"，而是<b>"读者在看什么"</b>。</li>
    </ul>
  </div>
  <div class="card"><h3>一个可证伪的假说</h3>
    <ul>
      <li>若两通道高度一致 → 情节本身决定人物重要性结构；</li>
      <li>若存在系统差异 → 差异本身就是<b>评点行为的量化指纹</b>；</li>
      <li>两个结果都可以被零模型检验——这就是本项目要做的测量。</li>
    </ul>
  </div>
</div>
<div class="card wide"><h3>直觉先行</h3>
  <p>贾宝玉、林黛玉戏份最多，批语也提得最多——这谁都知道。真正的科学问题是：<b>去掉"戏份"这个机械相关之后，评点者还在额外关注谁？</b>答案是结构人物（贾雨村、甄士隐、秦可卿）而非日常高频人物（薛姨妈、芳官）——这个差异需要用数据钉住，而不是凭印象说。</p></div>''')

slide(S01, 3, "研究现状与缺口：五条文献线、五个缺口", "补全检索后的图景：红学网络研究止于共现，引语归属研究止于识别——交叉点无人站", f'''
<div class="cols">
  <div class="card"><h3>红学网络研究（5 篇，代表性 3 篇）</h3>
    <table class="mini">
      <tr><th>研究</th><th>建网方式</th><th>验证</th></tr>
      <tr><td>陈蕾等 2015（中文信息学报）</td><td>Snowball 句模抽取权势关系</td><td>无公开标注，精度不可复现</td></tr>
      <tr><td>潘欣源 2015（科技资讯）</td><td>共现建网 + 聚类</td><td>未报告归一化/显著性/稳定性</td></tr>
      <tr><td>Fan &amp; Li 2022（CIN）</td><td>句子/段落共现，Ochiai 归一</td><td>仅网络指标，无精度/显著性</td></tr>
    </table>
    <p>另 2 篇（石家庄铁道大学学报 2018、现代信息科技 2021）模式相同。共同模式：<b>关系=共现、只做正文单层、无金标无零模型</b>。</p>
  </div>
  <div class="card"><h3>引语归属方法线（4 项）——成熟但止步</h3>
    <ul>
      <li><b>Yan et al. 2024（NLPCC）</b>：首个中文引语语料，字段含说话人+受话人——受话归属是 2024 年才被正视的字段；</li>
      <li><b>Su et al. 2024（AAAI，SIG）</b>：文学说话人识别的提示生成法（PDNC 数据集）；</li>
      <li><b>Elson et al. 2010（ACL）</b>："对话即关系"的小说社会网络抽取范式；</li>
      <li><b>中文信息学报 2022（36(3)）</b>：Rule-BertAtten 对话人物识别。</li>
    </ul>
    <p>共同局限：全部<b>止于识别准确率</b>，无人把归属后的对话网络用于第二通道（评点层）对照。</p>
  </div>
</div>
<div class="card wide"><h3>缺口：从"三个"升级为"五个"——本项目逐条回应</h3>
  <table class="mini">
    <tr><th>#</th><th>缺口（文献证据）</th><th>本项目的回应</th></tr>
    <tr><td>1</td><td>关系定义=共现（红学网络研究全部 5 篇）</td><td>四类事件 + 方向 + 受话归属的有向事件网络（4,953 条 / 401 边）</td></tr>
    <tr><td>2</td><td>无受话归属（引语归属研究止于识别）</td><td>协议化 LLM 标注通道：盲审一致 98.12%、误差有代数界</td></tr>
    <tr><td>3</td><td>验证缺位（无金标/零模型/稳定性）</td><td>五重验证：人工锚 + LLM 参照评估 + 随机盲审 + 置换零模型 + 结构守门</td></tr>
    <tr><td>4</td><td>单层（评点层从未进入计算视野）</td><td>正文 × 脂批双通道 NCAG + 脂批分层 + 语义对齐独立复核</td></tr>
    <tr><td>5</td><td>远读无闭环（Moretti 式分析停在描述）</td><td>每个计算发现回原文取证；负结果与边界同等报告</td></tr>
  </table></div>
<p class="note">全局事实（检索再次确认）：<b>没有公开的逐对人物关系金标</b>——验证必须自建协议，这是难点，也是方法贡献的起点。完整分层综述与逐条核验级别见 `报告/文献综述_研究现状与缺口.md`。下文的 NCAG 是本组自建指标，全称「批语—正文注意力差」（Net–Comment Attention Gap）= 批语关注百分位 − 正文互动百分位，第 15 页给出正式定义。</p>''')

slide(S01, 4, "方法学定位：站在哪条文献线上", "从属网络 × 远读 × 人物网络抽取", f'''
<div class="cols">
  <div class="card"><h3>三条方法脉络</h3>
    <ul>
      <li><b>从属网络（affiliation / 2-mode）</b>：Breiger (1974) 的"人员—群体对偶"；Borgatti &amp; Everett (1997) 证明<b>直接投影会丢信息、会翻转边缘人物排名</b>——这正是本项目 E1 的实验发现（賈政百分位 55.2→3.4）；</li>
      <li><b>远读（distant reading）</b>：Moretti (2005/2013) 用大规模可计算方式观察文学结构；本项目承诺"远读—细读闭环"，每个计算发现都回原文取证；</li>
      <li><b>小说人物网络抽取</b>：Labatut &amp; Bost (2019) 综述的四环节（人物识别 / 关系检测 / 网络构建 / 网络分析），本项目每环对应、且在前两环做了增量。</li>
    </ul>
  </div>
  <div class="card"><h3>一句话定位</h3>
    <p>本项目 = <b>从属网络（批语二部图）× 事件网络（正文，带方向与受话归属）的双通道测量</b>，在人物网络抽取与远读两条方法线之间，以"零模型检验 + 负结果报告 + 原文回查"为方法论承诺。</p>
    <p>换言之：不画"又一张人物关系图"，而是做一套<b>可证伪的测量协议</b>。</p>
  </div>
</div>''')

# ================================================================ 02 研究问题

slide(S02, 5, "研究问题：一个主问题 + 四个子问题", "测量问题先行，研究问题才有答案", f'''
<div class="card wide"><h3>主问题（一句话）</h3>
  <p class="big-q">同一部书的两条观测通道——正文里的互动与评点里的关注——<b>在多大程度上一致，差异又集中在谁身上？</b></p></div>
<div class="cols">
  <div class="card"><h3>Q1 测量问题</h3>
    <p>在无公开逐对人物关系金标、文本抽取本身有噪声的条件下，如何把"正文互动"与"评点关注"变成<b>可比较、可做零模型检验</b>的结构量？</p></div>
  <div class="card"><h3>Q2 主结果问题</h3>
    <p>两个通道的人物强度排序是否相关？相关有多稳健？<b>差异集中在哪些人身上</b>？</p></div>
</div>
<div class="cols">
  <div class="card"><h3>Q3 结构与表示问题</h3>
    <p>人物关系能否从"共现次数"升级为带类型、方向、专属性、持续性、<b>甚至敌友极性</b>的多分量表示？能否推进到状态空间与动力学，做严格回溯与反事实检验？</p></div>
  <div class="card"><h3>Q4 时间与版本问题</h3>
    <p>逐回动态、脂批版本/批型分层、<b>后四十回独立层</b>分别揭示什么？哪些差异是文本本身的，哪些是底本或分层混杂造成的？</p></div>
</div>
<p class="note">问题—章节映射：Q1 → S9–S12（协议通道与误差界）与 S17（表示选型）；Q2 → S18–S19（主结果与注意力偏移）+ S20（稳健性）+ S16（语义复核）；Q3 → S21–S23（关系强度、带符号、动力学）；Q4 → S20（时间粒度与脂批分层）+ S8（版本控制）+ S24（后四十回）。</p>''')

slide(S02, 6, "三条主张的证据等级与「不做清单」", "先立边界，再讲发现", f'''
<table class="dt">
  <tr><th>主张</th><th>证据等级</th><th>支撑</th></tr>
  <tr><td>双视角相关但不等同（NCAG）</td><td class="ok"><b>最高</b></td><td>表示选型（E1）、主检验（E2）、多套零模型、跨层边重合、语义通道复核同向</td></tr>
  <tr><td>关系排序稳定、但不主张"真实关系强度"</td><td class="ok">高</td><td>综合分与类型加权持平（负结果）、DMD 不优于 mean 基线（负结果）、回溯只支持方向</td></tr>
  <tr><td>时间 / 版本 / 续书差异只作结构描述</td><td class="ok">中</td><td>后四十回不合并、版本不当年代、外部研究不当金标</td></tr>
</table>
<h3 class="mt">不做清单（节选，全部 7+ 条见研究总结 §1.4）</h3>
<ul class="two">
  <li>不主张权重是拟合出的"真实关系强度"（主口径用类型加权）；</li>
  <li>不把场景超边用于因果断言（软超边，22/24 成立）；</li>
  <li>不宣称 DMD 有稳定预测优势（三段回测不优于 mean）；</li>
  <li>不对极端 NCAG 作离群显著性宣称（p_max=0.983）；</li>
  <li>不把脂批版本当写作年代；不把 LLM 判定当人工金标；</li>
  <li>后四十回绝与前八十回合并（独立对照层）。</li>
</ul>
<p class="note">这些"不做"不是示弱：每一条都对应一个曾被检验、最终被数据拒绝的期待（负结果清单 §6.6）。</p>''')

# ================================================================ 03 数据来源

slide(S03, 7, "数据来源：语料、人物表与现行事件层", "三份语料 + 一张 80 人表 + 一套现行层", f'''
<table class="dt">
  <tr><th>层</th><th>来源</th><th>规模</th><th>关键说明</th></tr>
  <tr><td>正文</td><td>维基文库《紅樓夢》前八十回（庚辰本底本，繁体）</td><td>80 回 / 1,828 段 / 586,870 字</td><td>第 59、67 回为维基文库配入文本</td></tr>
  <tr><td>脂批</td><td>维基文库《脂砚斋重评石头记》庚辰/己卯/甲戌合璧</td><td>4,054 条，覆盖 78 回</td><td>3,800 条有锚点中 2,872 条可定位（75.6%）</td></tr>
  <tr><td>续书对照</td><td>维基文库 120 回汇校本</td><td>81–120 回</td><td>1–80 庚辰本、81–120 程甲本；仅作独立层</td></tr>
  <tr><td>人物表</td><td>手工整理核心 30 人 + 扩展 50 人</td><td>80 人固定表</td><td>别名最长匹配 + 歧义排除；别名审计 99/100</td></tr>
  <tr><td class="me">现行事件层</td><td class="me">规则层候选 + 55 批 LLM 复核 + 9 条补判</td><td class="me">全事件 6,800 / person 4,953 / 401 边</td><td class="me">對話 4,610 · 衝突 154 · 贈予傳話 140 · 幫助合作 49；needs_llm=0</td></tr>
</table>
<div class="cols">
  <div class="card"><h3>批语构成</h3>
    <p>版本：甲戌 1,493 / 庚辰 1,920+46 / 蒙府 559 / 己卯 14 / 多本 18 / 其他 4。<br>批位：侧批 2,055 / 双行夹批 1,397 / 眉批 257 / 回前总批 133 / 其他 212。</p></div>
  <div class="card"><h3>覆盖缺口（如实登记）</h3>
    <p>正文对话人物 78 人（叙事孤点：巧姐、張華）；批语孤点 12 人（寶蟾、藕官、雪雁等）；批语缺 59、67 回，外部补 6 条另放 supplement/ 不入主口径。</p></div>
</div>''')

slide(S03, 8, "版本与底本控制：把「换底本」的影响量化到可忽略", "后四十回对照前必须先回答底本纯不纯", f'''
<div class="cols">
  <div class="card"><h3>版本控制实验（三范围统一口径）</h3>
    <ul>
      <li>庚辰本 1–80 与程本 1–80 复用同一主链判定：<b>4,953 事件 / 401 边 / 8 群逐位一致</b>；</li>
      <li>度秩 Spearman <b>1.0</b>、社群 ARI 1.0、Top10 重合 10/10——"换底本"本身可忽略；</li>
      <li>仅第 14 回 13 处异体字；第 59、67 回为配入文本按缺失处理。</li>
    </ul>
  </div>
  <div class="card"><h3>为什么这是严谨性而不是洁癖</h3>
    <ul>
      <li>81–120 与前八十回的任何差异，都可能被"底本不同"这一解释打折扣；</li>
      <li>先证明"同一判定管线在两种底本上输出相同"，再谈续书差异，<b>差异才真正可归因</b>；</li>
      <li>边界：81–120 差异仍同时含续作者文风与程甲本编辑层——版本控制只排除"换底本"本身，不排除这两者。</li>
    </ul>
  </div>
</div>
<p class="note">脂批版本层（甲戌/庚辰/蒙府）是"保存于哪种抄本"而非写作年代，且甲戌本集中前 20 回、与回目位置高度混淆——因此版本分层只做稳健性检验，不做年代推断（不做清单第 5 条）。</p>''')

# ================================================================ 04 数据处理方式

slide(S04, 9, "数据处理：全流程管线", "从 58 万字原文到可检验的结构量，十一步全程留痕", f'''
<div class="fig1"><img src="{F1}" alt="全流程管线"></div>
<div class="cols">
  <div class="card"><h3>管线十一环节</h3>
    <p>语料审计与切分 → 人物归一与提及识别 → 事件抽取（说话人/受话人/类型/对象）→ <b>协议化 LLM 标注通道</b> → 多层图构建（事件网络、批语二部投影、场景超边）→ 统计检验（NCAG、机会校正、置换、bootstrap、分层控制）→ 多分量关系模型与带符号网络 → 嵌入语义对齐 → 状态空间动力学（DMD、回溯、反事实）→ 后四十回 / 脂批分层 / 外部研究独立对照 → 单文件离线交付与全链复算。</p></div>
  <div class="card"><h3>两个工程原则</h3>
    <ul>
      <li><b>逐层留痕</b>：每个阶段输出可回查的中间产物与报告；错误修正记录对下游的影响（如排除词修复使批语提及边 1,349→1,326）；</li>
      <li><b>冻结与重放</b>：全部 LLM 批次输出固化，merge 模式离线重放；固定种子（20261212 / 盲审 20261215）；冻结基线目录只读。</li>
    </ul>
  </div>
</div>''')

slide(S04, 10, "数据处理核心：协议化 LLM 标注通道", "「谁对谁说话」是最大误差源——把它变成可复核的四步协议", f'''
<div class="cols">
  <div class="card"><h3>第一步 · 规则层候选（22 类规则）</h3>
    <ul>
      <li>以引语与叙述句为单元抽取事件，归一到 80 人固定表；</li>
      <li>hearer（言语受话人）与 target（动作对象）分开；</li>
      <li>对话轮次继承、呼语/明示称谓、第二人称给高把握候选；群体代词、名册外人物、多人受话显式标记。</li>
    </ul>
  </div>
  <div class="card"><h3>第二步 · 全量 LLM 读原文复核（不挑残差）</h3>
    <ul>
      <li>6,694 条源事件按 2,455 句组切 <b>55 批</b>逐条读原文判定 + 9 条定向补判；</li>
      <li>输出：成立性 clear/invalid/unclear、说话人/受话 keep/fix、判定依据 note；</li>
      <li>合并：n_judged 6,694（missing 0 / duplicates 0）；valid 6,645 / invalid 49；keep 5,320 / fix 1,374（其中 778 条修正施动者）。</li>
    </ul>
  </div>
</div>
<div class="cols">
  <div class="card"><h3>第三步 · 统一口径 + 随机盲审</h3>
    <ul>
      <li>群体受话 → group（832 条）、名册外 → external（978 条），均不进 person 边；多人受话拆边（122 条 → 272 边）；</li>
      <li>盲审：种子 20261215 抽 200 条，独立 LLM 只读原文（不看生产判定）：clear 160 / invalid 37 / unclear 3；</li>
      <li>clear 子集上一致 <b>157/160 = 98.12%</b>（上一轮 97.50%，更早 78.75%）。</li>
    </ul>
  </div>
  <div class="card"><h3>第四步 · 结构守门</h3>
    <ul>
      <li>新层必须通过"边权 Spearman ≥0.8 且社群 ARI ≥0.7"才可替换生产层；</li>
      <li>现行层对上一轮：边权 <b>0.9384</b>（raw 0.9709）、度 0.9951、社群 ARI 0.7419 / NMI 0.7951——<b>过闸</b>；对更早基线 ARI 未过闸（附录 A 留痕）。</li>
    </ul>
  </div>
</div>
<p class="note">为什么不是"LLM 说啥是啥"：(1) LLM 只做逐条、读原文、带理由的判定；(2) 结果用独立盲审估计一致性、用冻结评估估计对错；(3) 替换必须过结构守门；(4) needs_llm（复核后仍未解决）归零——不存在"规则残差未经复核就进网"的口子。</p>''')

slide(S04, 11, "质量核验底座：能数出来的可信度", "人工审计 + LLM 参照 + 盲审 + 守门，全部登记在案", f'''
<table class="dt">
  <tr><th>核验项</th><th>样本</th><th>结果</th><th>备注</th></tr>
  <tr><td>核心事件精度（人工，早期规则层）</td><td>50</td><td>58.0%（加权 64.45%）</td><td>分类型 對話 65% / 衝突 66.7% / 贈予 50% / 幫助 40%</td></tr>
  <tr><td>宽口径事件精度（人工）</td><td>46</td><td>52.17%（加权 63.81%）</td><td>Wilson 95% CI 38.14–65.88%</td></tr>
  <tr><td>批语切分 / 人物提及归一 / 别名</td><td>32 / 40 / 100</td><td>90.62% / 97.5% / 99.0%</td><td>段落漏检召回 83.08%（F1 72.59%）</td></tr>
  <tr><td>场景超边精确率（人工）</td><td>24</td><td>22/24 = 91.67%</td><td>CI 74.15–97.68%</td></tr>
  <tr><td>LLM 预标注盲测校准（人工）</td><td>46</td><td>39/46 = 84.78%</td><td>κ=0.6945</td></tr>
  <tr class="me"><td>受话/说话人 200 条评估（LLM 参照）</td><td>184 可评估</td><td><b>strict 78.8% / selective 91.19%</b></td><td>分类型 對話 90.8% → 幫助合作 47.1%（叙述型最难）</td></tr>
  <tr class="me"><td>随机盲审（LLM 参照）</td><td>200（clear 160）</td><td><b>157/160 = 98.12%</b></td><td>CI 94.63–99.36；非人工金标</td></tr>
</table>
<p class="note">读法：早期规则事件精度 52–64% 说明<b>事件层是噪声最大的一层</b>，所以图结论按"结构性趋势"解读；协议化通道把受话/说话人归属提升到盲审一致 98.12%，但验证参照本身是 LLM——两点必须一起读。</p>
<p class="go"><a href="site.html#validation" target="_blank">站内演示：验证视图（评估 / 盲审 / 守门数据面板）→</a></p>''')

slide(S04, 12, "验证链的误差边界与复现机制", "LLM 参照不是金标——就把误差钉在代数区间里", f'''
<h3 class="mt">测量误差代数界（以人工锚 r=0.848/0.864 定参照准确率）</h3>
<table class="dt">
  <tr><th>口径</th><th>观测一致 a</th><th>真实精度下界</th><th>上界</th><th>独立点估计</th><th>独立假设</th></tr>
  <tr><td>strict（184 条）</td><td>78.8%</td><td class="ok"><b>0.636–0.652</b></td><td>0.924–0.940</td><td>0.896–0.914</td><td class="ok">可行</td></tr>
  <tr><td>selective（184 条）</td><td>91.19%</td><td class="ok"><b>0.760–0.776</b></td><td>1.000</td><td>—</td><td class="fail">被数据拒绝</td></tr>
  <tr><td>盲审 clear（160 条）</td><td>98.12%</td><td class="ok"><b>0.829–0.845</b></td><td>1.000</td><td>—</td><td class="fail">被数据拒绝</td></tr>
</table>
<div class="cols">
  <div class="card"><h3>这组数字的诚实读法</h3>
    <ul>
      <li>最坏情况下主干证据链至少 <b>64% 严格正确</b>；若误差独立则约 91%；</li>
      <li>高一致口径的独立误差假设被数据拒绝（盲审与评估 LLM 同族、共享系统偏差）→ <b>只引用下界，不宣称"98% 精度"</b>。</li>
    </ul>
  </div>
  <div class="card"><h3>复现与冻结机制</h3>
    <ul>
      <li>40 个编号脚本 + 4 共享库 + 1 回归测试；固定种子；</li>
      <li>人工样本冻结守卫（存在即不重抽样，防标签失配）；</li>
      <li>20,587 条 LLM 判定全部固化，merge 离线可重放。</li>
    </ul>
  </div>
</div>''')

# ================================================================ 05 技术栈与创新

slide(S05, 13, "核心技术栈总览", "一屏看懂本项目用了什么、每样东西解决什么问题", f'''
<table class="dt">
  <tr><th>环节</th><th>技术栈</th><th>解决什么</th></tr>
  <tr><td>语料与抽取</td><td>Python 规则层（22 类引语/受话规则）+ 别名最长匹配</td><td>把 58 万字原文变成带归属的句级事件</td></tr>
  <tr><td>标注通道</td><td>协议化 LLM 判读（55+9+43+2 批，逐条读原文）</td><td>无金标场景下"谁对谁说话"的可审计判定</td></tr>
  <tr><td>图构建</td><td>networkx：有向多类型事件网络、批语二部图、场景超边</td><td>双通道多层图表示</td></tr>
  <tr><td>指标与检验</td><td>NCAG 百分位差 + 机会校正 + 1,000 次置换/分层置换/章节块 bootstrap</td><td>把"双视角差异"变成可做零模型检验的量</td></tr>
  <tr><td>关系测量</td><td>多分量强度（类型加权 + 重力残差 + 持续性/多样性/互惠）+ Louvain 30-seed 共识</td><td>去纯共现、压缩 hub、社群稳定性</td></tr>
  <tr><td>带符号网络</td><td>规则符号 + Heider 结构平衡 + 符号置乱零模型 + LLM 边极性</td><td>敌友双属性的可检验表示</td></tr>
  <tr><td>语义通道</td><td>bge-small-zh-v1.5（512 维）嵌入 + top-k 检索 + 重标号零模型</td><td>独立于词频的"提及语义"复核</td></tr>
  <tr><td>动力学</td><td>371 维状态空间 + rank-16 DMD（Koopman 谱）+ 抗泄漏回测 + 反事实</td><td>可解释模态、严格回溯与干预实验</td></tr>
  <tr><td>交付</td><td>单文件离线 HTML（无 CDN/无服务端）+ 全链复算脚本 + git/GitHub Pages</td><td>结论可看、可查、可重算</td></tr>
</table>''')

slide(S05, 14, "技术创新 1：协议化 LLM 标注通道", "把最大的误差源变成可估一致性的字段——无金标场景的可迁移协议", f'''
<div class="cols">
  <div class="card"><h3>问题有多痛</h3>
    <ul>
      <li>早期规则层受话错误占全部错误的 <b>80.2%</b>；</li>
      <li>只复核残差的早期版本被 118 条人工回交证明门槛假阴性 17/52（残差里看不出错误）；</li>
      <li>没有公开逐对金标，"标注对不对"本身要自己证。</li>
    </ul>
  </div>
  <div class="card"><h3>协议的四重设计</h3>
    <ol>
      <li><b>规则层候选</b>：高把握规则 + 困难情形显式标记，不假装全会；</li>
      <li><b>全量读原文复核</b>：不挑残差——挑残差正是假阴性来源；</li>
      <li><b>独立盲审 + 冻结评估</b>：一致性与对错分开估；</li>
      <li><b>结构守门</b>：任何修订必须量化对网络的下游影响，过闸才替换。</li>
    </ol>
  </div>
</div>
<div class="cols">
  <div class="card"><h3>量化效果</h3>
    <ul>
      <li>盲审一致：78.75%（早期只挑残差）→ 97.50%（全量复核）→ <b>98.12%</b>（现行）；</li>
      <li>selective 评估 91.19% 为历轮最高；受话可比子集两轮持平 84.3%（说明 strict 下降是施动者重锚定口径变化，不是受话回归）；</li>
      <li>needs_llm 归零；49 条 invalid 出清（保留在 dropped 清单）。</li>
    </ul>
  </div>
  <div class="card"><h3>为什么是可迁移的贡献</h3>
    <p>这套"候选 + 全量复核 + 盲审 + 守门"协议不依赖《红楼梦》：任何"叙事层 + 评点/注释层"双通道语料（世情小说、史传、书信集）在没有金标时都可以照搬，且每一步都可独立复算。</p></div>
</div>''')

slide(S05, 15, "技术创新 2：NCAG 指标与「先选表示、再谈差异」", "差异不是画出来的，是定义出来、检验出来的", f'''
<div class="cols">
  <div class="card"><h3>E1 表示选型：六种表示先互比（核心 30 人）</h3>
    <ul>
      <li>事件网络 × 批语二部参与：ρ=0.7506（主实验选择）；</li>
      <li>批语二部参与 vs 直接投影 ρ=0.9776——直接投影几乎不改排序，但 <b>Jaccard/余弦投影把边缘人物大幅翻转</b>（賈政 55.2→3.4、巧姐 20.7→72.4）；</li>
      <li>选二部参与的理由正是从属网络文献的标准建议：能留在二部表示就留在二部表示；</li>
      <li>附带发现：<b>69.69% 的批语对边贡献来自多人批语</b>——批语层天然是多体而非成对。</li>
    </ul>
  </div>
  <div class="card"><h3>NCAG（批语—正文注意力差）= 批语百分位 − 正文百分位</h3>
    <ul>
      <li>对度量单调变换稳健（量纲不同的两通道可直接相减）；</li>
      <li><b>机会校正</b>：按"出场段落数/在场批语数"归一后重算百分位，剥离"戏份多→提及多"的机械相关；</li>
      <li><b>三套零模型</b>：标签置换（1,000 次）、按机会量分层置换、章节块 bootstrap；</li>
      <li><b>极端值基线</b>：p_max/p_min 防止把"最大差值"误读为离群——这是很多双视角研究忽略的一步。</li>
    </ul>
  </div>
</div>
<p class="note">四步合起来，把"两个视角的差异"从描述性词频对比升级为<b>可做零模型检验的度量协议</b>。</p>''')

slide(S05, 16, "技术创新 3：多分量关系强度、带符号网络与语义对齐", "三个升级回答同一个问题：还有哪些结构信息被共现计数漏掉了？", f'''
<div class="cols">
  <div class="card"><h3>多分量关系强度（Granovetter 操作化）</h3>
    <p>relation_strength = log1p(类型加权) × (0.35 + 0.30·专属性 + 0.10·持续性 + 0.10·多样性 + 0.10·场景 + 0.05·互惠)</p>
    <ul>
      <li>专属性 = 重力零模型残差——"关系强度 ≠ 互动频率"：枢纽天然高频，专属低频边反而可能是强关系；</li>
      <li>权重是理论驱动的设计选择（如实说明），不是拟合出的"真实强度"。</li>
    </ul>
  </div>
  <div class="card"><h3>带符号网络（敌友双属性）</h3>
    <ul>
      <li>规则符号（冲突计负）+ Heider 结构平衡检验 + LLM 边极性第二层；</li>
      <li>把"敌友"从描述变成可做 p 值的结构量。</li>
    </ul>
  </div>
</div>
<div class="card wide"><h3>嵌入语义对齐（方法选择的并置对照）</h3>
  <p>用 bge-small-zh-v1.5 把 1,828 个叙事段与 4,054 条批语各自嵌入，按语义相似度重算"关注强度"，与统计通道同口径并置——回答"词频/共现统计是否漏掉了语义"。结果：语义通道给出<b>同向更强</b>的正文—批语一致性（ρ 0.767 vs 0.651），构成对主结果的独立复核；同时如实报告语义注意力与字面频次相关 0.77–0.78——语义通道是复核，不是革命。</p></div>''')

# ================================================================ 06 核心实验与结果

slide(S06, 17, "实验 E1：网络表示对照", "主结论必须不依赖某一种建模选择", f'''
<div class="cols">
  <div class="figs"><img src="{F2}" alt="E1 表示对照"></div>
  <div class="card"><h3>六种表示两两 Spearman ρ（核心 30 人）</h3>
    <table class="mini">
      <tr><th>表示对</th><th>ρ</th><th>读法</th></tr>
      <tr><td>段落共现 vs 事件网络（正文侧）</td><td>0.8628</td><td>两种正文表示高度一致</td></tr>
      <tr><td>事件网络 vs 批语二部参与</td><td class="ok"><b>0.7506</b></td><td>主实验选择</td></tr>
      <tr><td>批语二部参与 vs 直接投影</td><td>0.9776</td><td>直接投影几乎不改排序</td></tr>
      <tr><td>批语二部参与 vs Jaccard 投影</td><td>0.6719</td><td>归一化影响边缘人物</td></tr>
      <tr><td>事件网络 vs Jaccard 投影</td><td>0.5660</td><td>归一化后相关下降</td></tr>
      <tr><td>事件网络 vs 余弦投影</td><td>0.4510</td><td>余弦投影最弱</td></tr>
    </table>
  </div>
</div>
<p class="note">六种表示：正文侧两种（段落共现、事件网络），批语侧四种（二部参与不投影、直接投影、Jaccard 投影、余弦投影）。选型结论：核心人物各表示稳定居前；二线/边缘人物对投影归一化敏感——<b>主实验用事件网络 × 批语二部参与</b>，投影只作敏感性。这张表是后面所有结论的"表示前提"。</p>''')

slide(S06, 18, "实验 E2（主实验）：NCAG 双视角相关但不等同", "人物重要性排序显著相关，但边结构大不相同", f'''
<div class="cols">
  <div class="card"><h3>主数字</h3>
    <table class="mini">
      <tr><th>指标</th><th>核心 30 人</th><th>宽口径 66 人</th></tr>
      <tr><td>观测 ρ（N vs C 百分位）</td><td class="ok"><b>0.7506</b></td><td class="ok"><b>0.6509</b></td></tr>
      <tr><td>标签置换 p</td><td>&lt;0.001</td><td>p=0.000</td></tr>
      <tr><td>机会校正 ρ / p</td><td>0.5754 / 0.001</td><td>p=0.001</td></tr>
      <tr><td>分层置换 p（未校/校）</td><td>0.025 / 0.001</td><td>0.015 / 0.002</td></tr>
      <tr><td>极端值基线 p_max / p_min</td><td>0.999 / 1.000</td><td>0.983 / 0.999</td></tr>
      <tr><td>跨层共同边</td><td colspan="2">87 条；Jaccard 0.2736（加权 0.4746）</td></tr>
    </table>
  </div>
  <div class="figs"><img src="{F3}" alt="NCAG 散点"><img src="{F4}" alt="置换分布"></div>
</div>
<p class="note">结论三句：总体相关<b>经过机会校正、分层置换、章节块零模型全部存活</b>；但共同边只有 87 条——两个视角看的是同一批核心人物、连的边很不一样；极端值（核心 秦可卿 +50.0、薛姨媽 −46.55；宽口径 賈雨村 +69.23、薛姨媽 −59.23）不作离群宣称。效应量锚点：置换零分布 95% 区间核心 [−0.38, 0.36]、宽口径 [−0.23, 0.25]，观测值远在其外。</p>
<p class="go"><a href="site.html#dual" target="_blank">站内演示：双视角对照视图（正文 × 脂批并排，点击人物看两侧差异）→</a></p>''')

slide(S06, 19, "双视角注意力偏移：评点者额外关注谁、忽略谁", "宽口径 66 人 NCAG（现行事件层）——每个端点都回原文取证", f'''
<div class="cols">
  <div class="card"><h3>正端（批语关注 &gt; 正文戏份）：结构与伏笔人物</h3>
    <ul>
      <li>賈雨村 +69.2（全书结构线起点）、甄士隱 +53.1（《好了歌》注评点密度极高）；</li>
      <li>秦可卿 +51.5（判词、葬礼、天香楼）、賈元春 +40.8（省亲/大观园）；</li>
      <li>賈蘭 +40.8（"兰桂齐芳"伏笔）、秦鍾 +29.2、北靜王 +27.7、賈芸 +23.9。</li>
      <li>读法：脂批关心"此书如何起结、如何伏线"——<b>它是评点者的元话语，不是社交记录</b>。</li>
    </ul>
  </div>
  <div class="card"><h3>负端（批语关注 &lt; 正文戏份）：日常高频人物</h3>
    <ul>
      <li>薛姨媽 −59.2、趙姨娘 −51.5、芳官 −48.5、周瑞家的 −46.2、紫鵑 −44.6、尤氏 −36.2；</li>
      <li>读法：不是人物不重要，而是<b>批语不需要评论每一次日常来往</b>。</li>
      <li>三种混杂必须声明：后段批语稀疏（1–20 回 4.24 条/单位 vs 61–80 回 0.83）、版本与回目位置混淆、小样本（元春事件仅 7 条）。<b>不能把 NCAG 排名当作人物重要性排名。</b></li>
    </ul>
  </div>
</div>
<div class="fig1"><img src="{F8}" alt="双世界 NCAG"><p class="fig-note">双世界图以核心 30 人着色；上方清单为宽口径 66 人口径（现行层）。<br><a href="site.html#dual" target="_blank">站内演示：双视角对照视图</a></p></div>''')

slide(S06, 20, "稳健性：时间粒度、脂批分层、种子与拆边敏感性", "主结论在五类扰动下全部存活", f'''
<div class="cols">
  <div class="card"><h3>时间粒度（E3）与脂批分层</h3>
    <ul>
      <li>相邻 5 回窗相关仅 0.35，5–10 回窗稳定到 <b>0.75</b>——短期波动大、需足够窗口；</li>
      <li>對話主导排序（0.8523）；19 个"盲区人物"全书排名高但多回进不了前五；</li>
      <li>脂批分层：版本层 0.52–0.90、批型层 0.53–0.92、同回目带内 0.15–0.81；</li>
      <li>机会校正必要性的直接证据：21–40 带提及率相关 0.854、NCAG 相关仅 0.331。</li>
    </ul>
  </div>
  <div class="card"><h3>种子稳定性与拆边敏感性（gap_fill.json）</h3>
    <ul>
      <li>30-seed Louvain：pairwise ARI 均值 <b>0.5461</b>、各运行 vs 共识 ARI <b>0.6563</b>（独立复现与主口径共识框架逐位一致），模块度 0.2678±0.008——"轴结构稳、群边界漂"；</li>
      <li>拆边（并列受话只留首条）：−130/4,953 记录、−11/401 对；权重 ρ <b>0.9916–0.9941</b>、度秩 0.9989、社群 ARI 0.9614——拆边设计无害；</li>
      <li>另加语义通道复核：正文—批语一致性 ρ 0.767 vs 0.651，方向一致且更强。</li>
    </ul>
  </div>
</div>
<div class="figs three"><img src="{F5}" alt="时间粒度"><img src="{F6}" alt="NCAG 置信区间"></div>
<p class="go"><a href="site.html#lit" target="_blank">站内演示：脂批分层视图（版本层 / 批型层切换）→</a></p>''')

slide(S06, 21, "关系强度与社群：从共现到多分量测量", "主结果用类型加权；综合分是表示质量的负结果", f'''
<div class="cols">
  <div class="card"><h3>分量对照（时序 holdout AUC）</h3>
    <table class="mini">
      <tr><th>分量</th><th>AUC</th><th>Gini / Top10</th></tr>
      <tr><td>原始事件计数</td><td>0.7362</td><td>0.6654 / 27.4%</td></tr>
      <tr><td>类型加权</td><td class="ok"><b>0.7442</b></td><td>0.6263 / 26.8%</td></tr>
      <tr><td>专属性 spec01</td><td>0.5565</td><td>—</td></tr>
      <tr><td>综合分</td><td>0.7416</td><td class="ok">0.326 / 7.6%</td></tr>
    </table>
    <p>综合分<b>并未提高预测 AUC</b>（负结果）；价值在把 hub 份额从 27% 压到 7.6% 的表示公平性。排名变动最大：寶玉—劉姥姥 −147、柳湘蓮—薛姨媽 +124。</p>
  </div>
  <div class="card"><h3>共识社群与"两轴三附"</h3>
    <ul>
      <li>共识 7 群 [27,18,16,11,6,1,1]，模块度 0.2736，权重置换 <b>p=0.002</b>；</li>
      <li>图恢复的不是派系，是两条主轴：<b>权力轴</b>（鳳姐—賈母—王夫人—平兒）与<b>情感轴</b>（寶玉—黛玉—寶釵—怡紅院丫鬟）+ 三个弱残余（政房庶支、薛蟠外路、理家诗社）；</li>
      <li>与文学解读 <b>4 处一致 / 3 处系统偏离</b>（賈政制度权威被降级、宁荣府界被抹平、探春李紈被压成弱社群——口径差异，不是算错）。</li>
    </ul>
  </div>
</div>
<div class="fig1"><img src="{F7}" alt="世界模型社交图"></div>
<p class="go"><a href="site.html#rel" target="_blank">站内演示：关系强度视图（点击边看证据、排序切换）→</a></p>''')

slide(S06, 22, "带符号网络：敌友双属性与 Heider 结构平衡", "92.12% 的三角平衡显著高于随机——敌意不闭合、矛盾在最亲密处", f'''
<div class="cols">
  <div class="card"><h3>第一层：规则符号（零新标注）</h3>
    <ul>
      <li>401 对 = <b>319 纯正 / 8 纯负 / 74 混合</b>（正负事件并存）；</li>
      <li>2,703 个三角 <b>92.12% 结构平衡</b>，显著高于符号置乱 86.44%（95% 区间 82.24–90.34，<b>p=0.002</b>）；</li>
      <li>213 个失衡三角<b>全部是"两友一敌"（++−）型</b>，"两敌"型为零——敌意是孤立的、不结成敌意联盟；</li>
      <li>矛盾对 top：寶玉—黛玉 332 正 / 10 负、寶玉—襲人 245/12——最亲密的关系同时是打闹口角最多的地方。</li>
    </ul>
  </div>
  <div class="card"><h3>第二层：LLM 边极性（112 对）</h3>
    <ul>
      <li>4 选 1 判定：友好 53 / 敌对 23 / 中性 11 / 复杂 25；与规则符号 2-way 一致 <b>80.3%</b>（61/76）；</li>
      <li>15 条分歧中 12 条"规则+ → LLM 敌对"——对话计数掩盖了敌意（賈瑞—王熙鳳 31 次对话 0 冲突，LLM 判敌对）；</li>
      <li>复杂率：混合边 28.4% vs 纯边 10.5%——两层互相印证。</li>
    </ul>
  </div>
</div>
<p class="note">边界：规则符号是事件类型的结构化近似（低估打闹/管教中的亲情），LLM 判定是同模型族参照且只覆盖 112/401 对——两层只作结构探索，不作"真实情感关系"宣称。</p>
<p class="go"><a href="site.html#signed" target="_blank">站内演示：带符号网络视图（正负边 / Heider 平衡面板 / 分歧边）→</a></p>''')

slide(S06, 23, "动力学：把 80 回串成一条时间线", "回答第三个问题——这个关系网络如何随时间演化：能检验、能解释、能干预", f'''
<div class="card wide"><h3>为什么做动力学：前两问在回答"两个视角对谁一致"，这里回答的是网络自己的变化规律</h3>
  <ul class="two">
    <li><b>检验</b>：把 80 回逐回状态串成时间线，用严格回测问"线性动力学到底有没有信息量"——答：优于 naive 基线、不优于均值基线（负结果，如实报告）；</li>
    <li><b>解释</b>：谱分解把波动的节奏拆成可命名的模态——主导周期约 97.84 回（全书级的"起—合"节奏）与 31.70 回（中段"起落"节奏）；</li>
    <li><b>干预</b>：反事实实验（假设某人不出现/某事件不发生，网络会怎样）检验结构敏感性——这是"模型是否真的学到了结构"的可失败检验，不是因果宣称。</li>
  </ul></div>
<div class="cols">
  <div class="card"><h3>严格回测（抗泄漏设计）</h3>
    <table class="mini">
      <tr><th>切分</th><th>DMD RMSE</th><th>persistence</th><th>mean</th></tr>
      <tr><td>1–70 → 71–80</td><td class="ok">0.9658</td><td>1.1163</td><td>0.9549</td></tr>
      <tr><td>1–60 → 61–80</td><td class="ok">1.1199</td><td>1.1789</td><td>0.9933</td></tr>
      <tr><td>1–50 → 51–80</td><td class="ok">1.1225</td><td>1.1507</td><td>1.0218</td></tr>
    </table>
    <p>三段均优于 persistence（+13.5%/+5.0%/+2.4%），<b>但不优于 mean 基线</b>——不主张预测优势（负结果）；泄漏口径参考值 +35% 虚高，说明抗泄漏设计本身有信息量。</p>
  </div>
  <div class="card"><h3>回溯、反事实与边界</h3>
    <ul>
      <li>回溯方向 <b>70.8%</b>（n=24；已出场人物 100%）、变化 ρ=0.656；绝对水平 ρ=−0.095——"能回溯方向、不能回溯水平"；</li>
      <li>反事实 8 人位于 87–100% 分位（6×100%）；场景：死亡/丧葬 100%、婚配 88.5%、诗社 81%——结构敏感性证据，<b>不是因果证据</b>；</li>
      <li>主导周期 97.84/31.70 回；重构 R²=0.5545；|λ|max=0.9847；子空间漂移 top8 89.13°（均值 67.65°）——线性近似只在短期有效。</li>
    </ul>
  </div>
</div>
<p class="note">超图谱旁支：超图原生谱 vs 团扩展 ρ=0.9853（价值在场景超边表示）、vs 二元扩散 0.5013；与批语通道的 Mantel 对齐四尺度不显著（p=0.08–0.286）——如实记为负结果。</p>
<p class="go"><a href="mgks_explorer.html" target="_blank">站内演示：MGKS 动力学浏览器（模态回放 / 回溯 / 反事实）→</a></p>''')

slide(S06, 24, "后四十回对照：同一管线的敏感性基准", "管线在新文本上产生有意义的结构差异——证明的是测量系统的区分力", f'''
<div class="cols">
  <div class="card"><h3>三范围统一口径</h3>
    <ul>
      <li>庚辰 1–80 = 程本 1–80 = 4,953 / 401（Spearman 1.0、ARI 1.0、Top10 重合 10/10）；</li>
      <li>81–120：3,300 条源事件 43 批全量复核（clear 3,253 / invalid 43）→ <b>2,389 事件 / 244 边 / 62 人</b>。</li>
    </ul>
  </div>
  <div class="card"><h3>与前八十回的量化差异</h3>
    <table class="mini">
      <tr><th>指标</th><th>数值</th><th>读法</th></tr>
      <tr><td>人物度秩相关</td><td>0.5383</td><td>中心人物仍在中心</td></tr>
      <tr><td>共同边权 ρ</td><td>0.4249</td><td>边结构大部分重连</td></tr>
      <tr><td>社群 ARI / NMI</td><td class="fail">0.1286 / 0.4094</td><td>社群结构基本重组</td></tr>
      <tr><td>衝突占比（1–20 → 81–100）</td><td>.0297 → .0106</td><td>冲突型互动显著下降</td></tr>
      <tr><td>幫助合作占比（101–120）</td><td>.0339（前段 .0083–.0119）</td><td>互助型互动上升</td></tr>
    </table>
  </div>
</div>
<p class="note">定性读法：后四十回是"家族轴上升、大观园圈解体、冲突减少、帮助增多"的结构。边界：差异同时含续作者文风与程甲本编辑层，版本控制只排除"换底本"——<b>只做结构描述，不做作者判定</b>；该层是独立对照层，绝不与主层合并。</p>
<p class="go"><a href="site.html#cont" target="_blank">站内演示：后四十回对照视图 →</a></p>''')

# ================================================================ 07 成果与意义

slide(S07, 25, "成果：完成度矩阵与交付物清单", "不是一张图，是一套可重算的数据资产", f'''
<table class="dt">
  <tr><th>阶段 / 目标</th><th>关键产出</th><th>状态</th></tr>
  <tr><td>语料审计与单元切分</td><td>1,828 段 / 4,054 批语 / 1,540 提及边</td><td class="ok">完成</td></tr>
  <tr><td>规则事件抽取与人物归一</td><td>5,749 事件（核心实验集）/ 80 人别名表</td><td class="ok">完成</td></tr>
  <tr><td>协议化 LLM 标注通道</td><td>6,694 条 55 批复核 + 9 补判 + 200 评估 + 200 盲审 + 守门</td><td class="ok">完成（needs_llm=0）</td></tr>
  <tr><td>多层网络构建</td><td>六种表示对照（正文：段落共现/事件网络；批语：二部参与/直接/Jaccard/余弦投影）+ 401 边事件网络</td><td class="ok">完成</td></tr>
  <tr><td>E1/E2/E3</td><td>表示选型、ρ 0.7506→0.6509（校正后仍显著）、逐回动态</td><td class="ok">完成</td></tr>
  <tr><td>关系强度与敌友双属性</td><td>多分量模型、共识 7 群、弱连接、带符号网络 + LLM 极性</td><td class="ok">完成</td></tr>
  <tr><td>嵌入语义对齐</td><td>语义通道 ρ 0.7667 vs 统计 0.6509、锚点 p=3e-60</td><td class="ok">完成</td></tr>
  <tr><td>后四十回独立层 / 脂批分层 / 外部研究</td><td>三范围统一口径（81–120 = 2,389/244）、三层重算、4 组文献对照</td><td class="ok">完成</td></tr>
  <tr><td>状态空间动力学</td><td>371 维状态、DMD、超图谱、回溯、反事实</td><td class="ok">完成</td></tr>
  <tr><td>统一站点与工程清理</td><td>12 视图站点 + 带符号交互图、冻结守卫、回归测试</td><td class="ok">完成</td></tr>
</table>
<p class="note">交付物：25 份报告、7 个单文件离线 HTML、8 PNG + 2 SVG、40 个编号脚本 + 4 共享库 + 1 回归测试、data/ 全部固化批次、results/ 全部指标 JSON/CSV（含冻结基线）。</p>
<p class="go"><a href="site.html" target="_blank">总展示站（12 视图）：本页的每一项都可以点开站点直接看 →</a></p>''')

slide(S07, 26, "意义：五个层面的价值 + 负结果清单", "正结果与负结果同等对待，这是研究规范的体现", f'''
<div class="cols">
  <div class="card"><h3>五层价值</h3>
    <ol>
      <li><b>数据资产</b>：可复算、层层可追溯，每一层可回查原文片段；</li>
      <li><b>方法学</b>：无金标场景的可迁移测量协议（协议化通道 + 零模型 + 守门）；</li>
      <li><b>领域发现</b>：双视角共享核心、边结构显著不同；脂批关注结构/伏笔人物；Heider 平衡 p=0.002；</li>
      <li><b>可复核与教育</b>：点击边看原文证据、固定种子、回归测试——结论能看、能查、能重算；</li>
      <li><b>研究规范</b>：约 15 条负结果与 10 条边界写进报告与站点。</li>
    </ol>
  </div>
  <div class="card"><h3>负结果清单（节选）</h3>
    <ul>
      <li>关系综合分不优于类型加权（AUC 0.7416 vs 0.7442）→ 主口径用类型加权；</li>
      <li>DMD 三段不优于 mean 基线 → 不主张预测优势；</li>
      <li>回溯只能回方向（70.8%）、不能回水平（ρ=−0.095）；</li>
      <li>极端 NCAG 不构成统计离群（p_max=0.983）；</li>
      <li>超图谱与团扩展几乎同秩（0.9853）；Mantel 对齐不显著；</li>
      <li>语义通道不是革命（与字面频次相关 0.77–0.78）；</li>
      <li>独立误差假设在 selective/盲审口径被拒 → 只引用精度下界。</li>
    </ul>
  </div>
</div>
<p class="note">"不用'显著'掩盖样本小、不用'综合分'掩盖与基线的持平、不用'LLM 复核'冒充人工金标"——这套组合是文本挖掘任务完整性与可信度的核心。</p>''')

# ================================================================ 08 不足与展望

slide(S08, 27, "不足与局限：十条边界（必须与结果一起读）", "每一个漂亮数字旁边都写着它的适用边界", f'''
<table class="dt">
  <tr><th>#</th><th>边界</th><th>关键数字</th></tr>
  <tr><td>1</td><td>人工核验有限且不再新增（人力约束）</td><td>早期人工精度 52–64%（加权）</td></tr>
  <tr><td>2</td><td>现行层验证全部以 LLM 为参照，非人工金标</td><td>不宣称人工金标准确率</td></tr>
  <tr><td>3</td><td>说话人问题靠剔除收口，非对话事件样本少</td><td>invalid 49 剔除；衝突 154 等仅参考</td></tr>
  <tr><td>4</td><td>带符号是结构化近似，LLM 极性只覆盖 112/401 对</td><td>2-way 一致 80.3%</td></tr>
  <tr><td>5</td><td>语义通道增量集中在正文—批语一致性；锚点回指仍难</td><td>top1 11.32%</td></tr>
  <tr><td>6</td><td>后四十回只作独立层，差异含文风×编辑层双因素</td><td>不合并、不做作者判定</td></tr>
  <tr><td>7</td><td>脂批版本层是抄本来源不是年代；24.4% 锚点无法定位</td><td>批语仅 78 回</td></tr>
  <tr><td>8</td><td>极端 NCAG 不作离群；场景超边是软超边；DMD 是线性近似</td><td>p_max=0.983</td></tr>
  <tr><td>9</td><td>综合分 AUC 仍略低；共识 7 群模块度仅 0.2736</td><td>两套社群口径不可互换</td></tr>
  <tr><td>10</td><td>无公开逐对金标；"可复现"=离线重放已固化输出</td><td>重新调用 LLM 不保证逐条一致</td></tr>
</table>''')

slide(S08, 28, "展望：后续计划（按优先级）", "都是已知开放项，不是未交付项", f'''
<table class="dt">
  <tr><th>优先级</th><th>事项</th><th>目的</th></tr>
  <tr><td>P0</td><td><b>独立金标（开放项）</b>：若人力条件允许，从现行 person 事件随机抽 ≥200 条做独立（最好双标注者）标注</td><td>把 LLM 参照换成真人 gold 的唯一路径</td></tr>
  <tr><td>P1</td><td>LLM 极性扩展到全部 401 对，或对涉负/混合边做双裁判</td><td>解决 112/401 覆盖率限制</td></tr>
  <tr><td>P1</td><td>站点融合语义对齐图表（带符号视图已融合，语义对齐待并入）</td><td>把全部发现并入统一站点</td></tr>
  <tr><td>P1</td><td>修补残余薄弱面：叙述型事件（幫助合作 strict 47.1%）与 missing_actor</td><td>补齐边界 3</td></tr>
  <tr><td>P2</td><td>多标注者一致性；跨作品复现（其他世情小说）；场景超边独立审核</td><td>检验方法可迁移性与外部效度</td></tr>
  <tr><td>P2</td><td>为 Fan &amp; Li 的小世界/聚类系数、亲缘层增加对照指标</td><td>把外部研究从方向参照推进到可对照统计量</td></tr>
</table>
<p class="note">本汇报的全部结论在以上边界内成立；边界的诚实程度本身也是评分项。</p>''')

# ================================================================ 09 参考文献与复现

slide(S09, 29, "参考文献、代码仓库与在线部署", "全部可查、全部公开（逐条核验级别见文献综述报告 §4）", f'''
<h3 class="mt">参考文献（14 组）</h3>
<ul class="two refs">
  <li>Fan C, Li Y. Network Extraction and Analysis of Character Relationships in Chinese Literary Works. <i>Comput. Intell. Neurosci.</i>, 2022.</li>
  <li>陈蕾, 胡亦旻, 艾苇, 胡俊峰. 《红楼梦》中社会权势关系的提取及网络构建. <i>中文信息学报</i>, 2015, 29(5).</li>
  <li>潘欣源. 计算机时代下的大观园——通过复杂网络研究红楼梦人物关系. <i>科技资讯</i>, 2015(26).</li>
  <li>《红楼梦》文本的社会网络结构分析. <i>石家庄铁道大学学报（社科版）</i>, 2018(1).</li>
  <li>基于复杂网络的人物关系建模研究——以《红楼梦》为例. <i>现代信息科技</i>, 2021.</li>
  <li>Elson D K, Dames N, McKeown K R. Extracting Social Networks from Literary Fiction. <i>ACL</i>, 2010.</li>
  <li>Su et al. SIG：文学说话人识别的提示生成法（PDNC 数据集）. <i>AAAI</i>, 2024.</li>
  <li>Yan et al. 首个中文引语语料（含说话人与受话人标注）. <i>NLPCC</i>, 2024.</li>
  <li>基于 Rule-BertAtten 的中文小说对话人物识别方法. <i>中文信息学报</i>, 2022, 36(3).</li>
  <li>Moretti F. Network Theory, Plot Analysis. <i>New Left Review</i> 68, 2011；Graphs, Maps, Trees (2005)；Distant Reading (2013).</li>
  <li>孙逊. 红楼梦脂评初探. 上海古籍出版社, 1981.</li>
  <li>Labatut V, Bost X. Extraction and Analysis of Fictional Character Networks: A Survey. <i>ACM Computing Surveys</i>, 2019, 52(5).</li>
  <li>方法底座：Granovetter 1973；Breiger 1974；Borgatti &amp; Everett 1997；Latapy et al. 2008.</li>
  <li>语料：维基文库《紅樓夢》前八十回与《脂砚斋重评石头记》；工具：bge-small-zh-v1.5、networkx、SciPy（置换/统计）、PIL/matplotlib（图）。</li>
</ul>
<p class="note">三条中文论文（石家庄铁道 2018、现代信息科技 2021、中文信息学报 2022）的作者信息未从开放网络获取，按核验纪律不写作者名；需要精确引文格式时按文献综述报告 §4 的路径补充。</p>
<div class="cols">
  <div class="card"><h3>代码仓库（MIT 开源）</h3>
    <p><a href="https://github.com/xjblsy/Red-Chamber-Dream-textmining-project" target="_blank"><b>github.com/xjblsy/Red-Chamber-Dream-textmining-project</b></a><br>
    40 个编号脚本 + 4 共享库 + 回归测试；全部数据、结果与冻结基线；README 含复现链与口径说明。</p></div>
  <div class="card"><h3>在线部署</h3>
    <p>GitHub Pages：<a href="site.html" target="_blank"><b>统一站点 12 视图</b></a> + 本汇报等 7 个离线单文件页；站点内点击边可回查原文证据。</p></div>
</div>''')

slide(S09, 30, "复现链条：从原始语料到全部结论", "固定种子、冻结批次、离线重放——三句话讲清怎么复现", f'''
<div class="card wide"><h3>现行层最短复现链</h3>
  <p class="code">31 merge → 10 → 25 → 30 merge → 27 → 18 → 19 → 20 → 11 → 12 → 21 → 22<br>
  （带符号旁支：33 → 34 merge → 36；语义旁支：35；缺口补齐：38 → 39；部署：37）</p>
  <ul>
    <li><b>merge 模式离线重放</b>：55+9 批说话人/事件成立性、57 批受话全量复核（沿入现行层）、43 批续书、2 批极性、5 批盲审的 LLM 输出全部固化——离线即可复现全部判定与统计；build 模式才调用 LLM；</li>
    <li><b>固定种子</b>：20261212（抽样/置换/bootstrap/Louvain/布局/置乱/重标号）、盲审 20261215；</li>
    <li><b>冻结守卫</b>：人工样本存在即不重抽样；早期版本基线目录只读，仅作守门对照。</li>
  </ul></div>
<div class="cols">
  <div class="card"><h3>证据链索引（举例）</h3>
    <p>E1–E3 → results/e1–e3/；质量 → audit_metrics.json；现行层 → events_wide_final.jsonl；评估 → recipient_eval_v32.json；盲审 → recipient_v32_random_audit.json；守门 → recipient_v31_v32_compare.json；关系强度 → relation_summary.json；带符号 → signed_summary.json；语义 → embedding_summary.json；MGKS → mgks_results.json；续书 → continuation_summary.json；缺口补齐 → gap_fill.json。</p></div>
  <div class="card"><h3>一句话声明</h3>
    <p>所有结论都能从原始语料出发、按仓库内的脚本顺序重新算出；LLM 判定已固化，重新调用 LLM 不保证逐条一致（边界 10）。</p></div>
</div>''')

slides.append(f'''
<section class="slide final-slide" id="s31" data-sec="结语">
  <h2>结论</h2>
  <p class="final">评点者对人物世界的关注与叙事互动<b>显著相关（ρ=0.6509，校正 p=0.001）但远不等同（共同边 Jaccard 0.2736）</b>；
  差异集中在賈雨村、甄士隱、秦可卿等叙事边缘而评点高密的结构人物——这构成<b>脂批作为一种批评行为的可量化指纹</b>。
  这一结论经过了表示选型、机会校正、三套零模型、脂批分层、拆边与种子敏感性、语义通道六重检验，且全程在十条明示边界内成立。</p>
  <div class="cols">
    <div class="card"><h3>方法贡献</h3><p>协议化 LLM 标注通道：无金标条件下的可审计测量协议（20,587 条判定固化、误差有界、守门可重放）。</p></div>
    <div class="card"><h3>发现贡献</h3><p>双视角相关—不等同的结构刻画 + Heider 平衡 92.12%（p=0.002）+ 语义通道收敛验证（ρ 0.767 vs 0.651）。</p></div>
    <div class="card"><h3>工程贡献</h3><p>全链可复算：40 个脚本、冻结基线、固定种子、单文件离线交付，已开源并部署。</p></div>
  </div>
  <p class="title-meta">汇报完毕 · 感谢聆听 · 欢迎按研究总结、README 与仓库代码逐项核查<br>github.com/xjblsy/Red-Chamber-Dream-textmining-project</p>
</section>''')

# ---------------------------------------------------------------- 模板

CSS = '''
:root{--bg:#FBF7F0;--ink:#22262E;--muted:#7A7163;--red:#B5342A;--gold:#B8863B;--teal:#2E5A63;--card:#FFFDF8;--line:#D8CDB8;--ok:#2E5A63;--fail:#B5342A}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%}
body{background:var(--bg);color:var(--ink);font-family:"KaiTi","STKaiti","Kaiti SC","Noto Serif SC","SimSun","Microsoft YaHei",serif;overflow:hidden;background-image:radial-gradient(circle at 12% 18%,rgba(181,52,42,.05),transparent 34%),radial-gradient(circle at 88% 82%,rgba(184,134,59,.06),transparent 36%),radial-gradient(circle at 70% 12%,rgba(46,90,99,.04),transparent 30%)}
.deck{height:100vh;position:relative}
.slide{position:absolute;inset:0;padding:5vh 6vw 4.5vh;display:none;flex-direction:column;overflow:auto}
.slide.active{display:flex;animation:fade .35s ease}
@keyframes fade{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
h1{font-size:clamp(2rem,4.8vw,3.9rem);font-family:"STKaiti","KaiTi","SimSun",serif;color:var(--ink);letter-spacing:.06em;margin:.35em 0 .3em}
h2{font-size:clamp(1.3rem,2.8vw,2.2rem);font-family:"STKaiti","KaiTi","SimSun",serif;color:var(--ink);margin-bottom:.3em}
h2::before{content:"";display:inline-block;width:.52em;height:.52em;background:var(--red);margin-right:.45em;transform:rotate(45deg);box-shadow:0 0 0 3px rgba(181,52,42,.15)}
h3{font-size:1rem;color:var(--red);margin-bottom:.45em;letter-spacing:.03em}
.sub{color:var(--muted);margin-bottom:1.8vh;font-size:.95rem}
.kicker{color:var(--red);letter-spacing:.32em;font-size:.78rem;margin-bottom:.5em}
.big-q{font-size:clamp(1.05rem,2.2vw,1.5rem);font-family:"STKaiti","KaiTi","SimSun",serif;line-height:1.9;margin:.5em 0}
.title-slide{justify-content:center;text-align:center;align-items:center}
.title-sub{font-size:clamp(1.05rem,2.4vw,1.55rem);color:var(--ink);margin-bottom:1em;font-family:"STKaiti","KaiTi","SimSun",serif}
.title-q{font-size:clamp(.92rem,1.9vw,1.2rem);color:var(--muted);max-width:46em;margin:0 auto 1.6em;line-height:1.9}
.epigraph{color:var(--gold);font-family:"STKaiti","KaiTi",serif;font-size:.9rem;letter-spacing:.3em;margin-bottom:1.4em}
.title-meta{color:var(--muted);font-size:.78rem;line-height:2}
.title-meta a{color:var(--teal)}
.seal{position:absolute;top:7vh;right:7vw;width:4.4em;height:4.4em;border:2px solid var(--red);color:var(--red);font-family:"STKaiti","KaiTi","SimSun",serif;font-size:1.15rem;line-height:1.28;display:flex;flex-direction:column;align-items:center;justify-content:center;transform:rotate(8deg);letter-spacing:.1em;opacity:.92}
.seal::after{content:"";position:absolute;inset:3px;border:1px solid rgba(181,52,42,.5)}
.wm{position:absolute;right:2.2vw;bottom:1.4vh;font-family:"STKaiti","KaiTi","SimSun",serif;font-size:5.5vh;color:rgba(181,52,42,.10);z-index:0;user-select:none;pointer-events:none}
.cols{display:flex;gap:1.4vw;margin-bottom:1.6vh}
.cols>*{flex:1;min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:0;padding:1.1em 1.3em;box-shadow:0 2px 10px rgba(34,38,46,.05);border-top:3px double var(--line)}
.card.wide{margin-top:1.4vh}
ul,ol{padding-left:1.25em;line-height:1.78;font-size:.9rem}
ul.two{columns:2;column-gap:2.5em}
ul.refs{font-size:.8rem;line-height:1.6}
li{margin-bottom:.3em}
b{color:var(--red)}
a{color:var(--teal);text-decoration:none;border-bottom:1px dotted var(--teal)}
a:hover{color:var(--red);border-bottom-color:var(--red)}
table{width:100%;border-collapse:collapse;font-size:.8rem;margin:1vh 0}
th,td{border:1px solid var(--line);padding:.42em .6em;text-align:left;line-height:1.55}
th{background:#F1E7D2;color:var(--ink);font-weight:600;letter-spacing:.05em}
tr:nth-child(even) td{background:#FCF8EF}
td.me,th.me{background:#FAF0E2}
.ok{color:var(--ok);font-weight:600}
.fail{color:var(--fail);font-weight:600}
table.mini{width:100%;font-size:.78rem}
.note{margin-top:1.4vh;color:var(--muted);font-size:.8rem;line-height:1.78;border-top:1px dashed var(--line);padding-top:.7em}
.go{margin-top:1.2vh}
.go a{display:inline-block;color:var(--teal);border:1px dashed var(--teal);padding:.35em .9em;font-size:.8rem;background:rgba(46,90,99,.05)}
.go a:hover{color:var(--red);border-color:var(--red);background:rgba(181,52,42,.05)}
.mt{margin-top:1.8vh}
.code{font-family:Consolas,"Courier New",monospace;font-size:.88rem;color:#5C4A2F;background:#F6F0E2;border:1px solid var(--line);border-radius:0;padding:.9em 1.1em;margin:.6em 0}
.figs{flex:1.1;display:flex;flex-direction:column;gap:1vh;justify-content:center}
.figs img{width:100%;border-radius:0;border:1px solid var(--line);background:#fff;box-shadow:0 2px 12px rgba(34,38,46,.08);padding:3px}
.figs.three{flex-direction:row;flex:none;margin:1.2vh 0 0}
.figs.three img{flex:1;min-width:0;max-height:26vh;object-fit:contain}
.fig1{margin-top:1.2vh;text-align:center}
.fig1 img{max-width:min(840px,100%);max-height:32vh;border-radius:0;border:1px solid var(--line);background:#fff;padding:3px;box-shadow:0 2px 12px rgba(34,38,46,.08)}
.fig-note{margin-top:.5em;color:var(--muted);font-size:.74rem;line-height:1.7}
.final-slide{justify-content:center;text-align:center}
.final{font-size:clamp(.98rem,2vw,1.35rem);line-height:2;max-width:54em;margin:1em auto 1.4em;font-family:"STKaiti","KaiTi","SimSun",serif}
.final b{color:var(--red)}
/* chrome */
#bar{position:fixed;top:0;left:0;height:3px;background:linear-gradient(90deg,var(--red),var(--gold));z-index:60;transition:width .25s}
#crumb{position:fixed;top:10px;left:16px;color:var(--gold);font-size:.76rem;letter-spacing:.22em;z-index:60}
#pg{position:fixed;bottom:14px;right:18px;color:var(--muted);font-size:.78rem;z-index:60;font-family:Georgia,serif}
#nav{position:fixed;bottom:10px;left:50%;transform:translateX(-50%);display:flex;gap:8px;z-index:60}
#nav button{background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:0;padding:6px 14px;cursor:pointer;font-size:.84rem;font-family:"KaiTi","STKaiti","Microsoft YaHei",serif}
#nav button:hover{border-color:var(--gold);color:var(--gold)}
#toc{position:fixed;inset:0;background:rgba(251,247,240,.97);z-index:70;display:none;padding:5vh 7vw;overflow:auto}
#toc.open{display:block}
#toc h2{font-size:1.3rem;margin-bottom:.6em}
#toc .grp{color:var(--red);font-size:.78rem;letter-spacing:.24em;margin-top:1.2em;margin-bottom:.2em}
#toc a{display:block;color:var(--ink);text-decoration:none;padding:.4em 0 .4em 1em;border-bottom:1px solid var(--line);font-size:.92rem}
#toc a:hover{color:var(--red)}
#toc a span{color:var(--gold);margin-right:1em;font-size:.78rem}
#toc button{position:absolute;top:4vh;right:5vw;background:none;border:1px solid var(--line);color:var(--muted);border-radius:0;padding:6px 14px;cursor:pointer}
@media (max-width:900px){.cols{flex-direction:column}.figs.three{flex-direction:column}.figs.three img{max-height:none}ul.two{columns:1}.slide{padding:4vh 5vw}.seal{display:none}}
'''

JS = '''
var slides=[...document.querySelectorAll('.slide')],i=0,titles=[];
slides.forEach((s,k)=>{titles.push((s.querySelector('h2')||s.querySelector('h1')||{}).textContent||('幻灯片 '+k));});
var CN=['零','壹','貳','叁','肆','伍','陸','柒','捌','玖'];
function cn(n){if(n<10)return CN[n];if(n<20)return '拾'+(n%10?CN[n%10]:'');return CN[Math.floor(n/10)]+'拾'+(n%10?CN[n%10]:'');}
slides.forEach((s,k)=>{var w=document.createElement('div');w.className='wm';w.textContent=cn(k+1);s.appendChild(w);});
function show(k){k=(k+slides.length)%slides.length;i=k;slides.forEach((s,j)=>s.classList.toggle('active',j===k));
document.getElementById('pg').textContent=(k+1)+' / '+slides.length;
document.getElementById('bar').style.width=((k+1)/slides.length*100)+'%';
document.getElementById('crumb').textContent=slides[k].dataset.sec||'';
location.hash='#/'+(k+1);}
function buildToc(){var t=document.getElementById('toc');t.innerHTML='<h2>目录（31 页 / 九段）</h2><button onclick="toggleToc()">关闭 Esc</button>';
var last=null;
titles.forEach((x,k)=>{var sec=slides[k].dataset.sec||'';var g=t.querySelector('[data-grp="'+sec+'"]');
if(!g){g=document.createElement('div');g.className='grp';g.dataset.grp=sec;g.textContent=sec;t.appendChild(g);}
var a=document.createElement('a');a.href='#/'+(k+1);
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
window.addEventListener('hashchange',function(){var h=parseInt((location.hash||'').replace('#/',''))||1;if(h-1!==i)show(h-1);});
var h=parseInt((location.hash||'').replace('#/',''))||1;show(h-1);
'''

html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>期末汇报 · 一个世界，两条观测通道 ——《红楼梦》双视角网络文本挖掘（31 页完整版）</title>
<style>{CSS}</style>
</head>
<body>
<div id="bar"></div>
<div id="crumb"></div>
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
print(f"written {OUT} ({OUT.stat().st_size/1024:.1f} KB, {len(slides)} slides)")
