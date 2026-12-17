# -*- coding: utf-8 -*-
"""把 MGKS Explorer、多维分析页与带符号网络页融合为单文件站点 figures/site.html。

结构：
- 总览首页（KPI、社群缩略网络、模块地图、方法链、边界）
- 正文图谱 / 双视角 / 动力学 / 谱系 / 反事实 / 验证（来自 mgks_explorer.html）
- 关系强度 / 后四十回 / 脂批分层 / 外部研究（来自 analysis_v2.html）
- 带符号网络：敌友双属性 + Heider 平衡 + LLM 边极性（来自 signed_network.html）

实现要点：
- 保留三个原页面的 DOM 与脚本，脚本各自 IIFE 隔离；
- 分析页 CSS 作用域到 #suite-analysis、带符号网络 CSS 作用域到 #suite-signed，
  避免与 Explorer 的全局样式冲突（另加泄漏重置）；
- 统一路由：#home / #graph / #dual / … / #rel / #cont / #layers / #lit / #signed。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "figures"


# ---------------------------------------------------------------- CSS 作用域
def split_top_rules(css):
    """按顶层大括号切分 CSS，返回 [(prelude, body)]，保留嵌套结构。"""
    rules = []
    i, n = 0, len(css)
    buf = ""
    while i < n:
        c = css[i]
        if c == "{":
            depth, j = 1, i + 1
            while j < n and depth:
                if css[j] == "{":
                    depth += 1
                elif css[j] == "}":
                    depth -= 1
                j += 1
            rules.append((buf.strip(), css[i + 1:j - 1]))
            buf = ""
            i = j
        else:
            buf += c
            i += 1
    if buf.strip():
        rules.append((buf.strip(), None))
    return rules


def scope_selector(sel, scope):
    parts = [p.strip() for p in sel.split(",")]
    out = []
    for p in parts:
        if not p:
            continue
        if p in (":root", "body"):
            out.append(scope)
        elif p in ("*", "html", "body::before"):
            continue
        elif p.startswith(scope):
            out.append(p)
        else:
            out.append(scope + " " + p)
    return ", ".join(out)


def scope_css_inner(css, scope):
    out = []
    for sel, body in split_top_rules(css):
        if body is None:
            continue
        scoped = scope_selector(sel, scope)
        if scoped:
            out.append(scoped + "{" + body + "}")
    return "".join(out)


def scope_css(css, scope):
    css = re.sub(r"/\*[\s\S]*?\*/", "", css)
    out = []
    for sel, body in split_top_rules(css):
        if body is None:
            continue
        if sel.startswith("@media"):
            out.append(sel + "{" + scope_css_inner(body, scope) + "}")
        elif sel.startswith("@keyframes"):
            out.append(sel + "{" + body + "}")
        else:
            scoped = scope_selector(sel, scope)
            if scoped:
                out.append(scoped + "{" + body + "}")
    return "\n".join(out)


# ---------------------------------------------------------------- 抽取
def read(name):
    return (FIG / name).read_text(encoding="utf-8")


def extract_style(html):
    m = re.search(r"<style>([\s\S]*?)</style>", html)
    return m.group(1) if m else ""


def build():
    explorer = read("mgks_explorer.html")
    analysis = read("analysis_v2.html")

    ex_css = extract_style(explorer)
    ex_main = re.search(r'<main class="wrap">([\s\S]*?)</main>', explorer).group(1)
    ex_tooltip = '<div class="tooltip" id="tooltip"></div>'
    mgks_json = re.search(
        r'<script id="mgks-data" type="application/json">([\s\S]*?)</script>', explorer
    ).group(1)
    ex_script = re.search(r"<script>\n([\s\S]*?)</script>\s*</body>", explorer).group(1)
    cut = ex_script.rfind("})();")
    ex_script = (
        ex_script[:cut]
        + "window.MGKS = { setTab: setTab, state: state };\n"
        + ex_script[cut:]
    )

    an_css = scope_css(extract_style(analysis), "#suite-analysis")
    an_main = re.search(r"<main>([\s\S]*?)</main>", analysis).group(1)
    an_script = re.search(r"<script>\n([\s\S]*?)</script>\s*</body>", analysis).group(1)
    an_script = (
        "(function(){\n"
        + an_script
        + "\nwindow.ANALYSIS = { activate: activate, data: DATA };\n})();"
    )

    signed = read("signed_network.html")
    sg_css = scope_css(extract_style(signed), "#suite-signed")
    sg_main = re.search(r'<body>([\s\S]*?)<script id="sdata"', signed).group(1)
    sg_json = re.search(
        r'<script id="sdata" type="application/json">([\s\S]*?)</script>', signed
    ).group(1)
    sg_script = re.search(r"<script>\n([\s\S]*?)</script>\s*</body>", signed).group(1)

    html = (
        SHELL.replace("__EX_CSS__", ex_css)
        .replace("__AN_CSS__", an_css)
        .replace("__SG_CSS__", sg_css)
        .replace("__SHELL_CSS__", SHELL_CSS)
        .replace("__SITE_JS__", SITE_JS)
        .replace("__EX_MAIN__", ex_main)
        .replace("__EX_TOOLTIP__", ex_tooltip)
        .replace("__AN_MAIN__", an_main)
        .replace("__SG_MAIN__", sg_main)
        .replace("__MGKS_JSON__", mgks_json)
        .replace("__SG_JSON__", sg_json)
        .replace("__EX_SCRIPT__", ex_script)
        .replace("__AN_SCRIPT__", an_script)
        .replace("__SG_SCRIPT__", sg_script)
    )
    out = FIG / "site.html"
    out.write_text(html, encoding="utf-8")
    print("wrote", out, f"{out.stat().st_size/1024:.1f} KB")
    print("explorer main chars", len(ex_main), "| analysis main chars", len(an_main),
          "| signed main chars", len(sg_main))
    print("scoped analysis css chars", len(an_css), "| scoped signed css chars", len(sg_css))


# ---------------------------------------------------------------- 站点模板
SHELL = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>《红楼梦》社会网络研究台 · 正文 × 脂批 × 续书</title>
<style>
__EX_CSS__
</style>
<style>
__AN_CSS__
</style>
<style>
__SG_CSS__
</style>
<style>
__SHELL_CSS__
</style>
</head>
<body>

<div class="site-header">
  <div class="site-head-in">
    <div class="site-brand">
      <div class="site-seal">紅</div>
      <div>
        <h1 class="site-title">红楼梦社会网络研究台</h1>
        <div class="site-sub">HONGLOUMENG SOCIAL NETWORK LAB · 正文 × 脂批 × 续书</div>
      </div>
      <div class="site-head-meta">80 人 · 4,953 事件 · 4,054 条批语 · seed 20261212</div>
    </div>
    <nav class="site-nav" id="site-nav">
      <button data-view="home" class="active">总览</button>
      <span class="grp"></span>
      <button data-view="graph">正文图谱</button>
      <button data-view="dual">双视角对照</button>
      <span class="grp"></span>
      <button data-view="dynamics">动力学</button>
      <button data-view="spectral">谱系</button>
      <button data-view="counterfactual">反事实</button>
      <button data-view="validation">验证</button>
      <span class="grp"></span>
      <button data-view="rel">关系强度</button>
      <button data-view="cont">后四十回</button>
      <button data-view="layers">脂批分层</button>
      <button data-view="lit">外部研究</button>
      <span class="grp"></span>
      <button data-view="signed">带符号网络</button>
    </nav>
  </div>
</div>

<div class="site-home" id="site-home">
  <section class="site-hero">
    <div>
      <div class="site-kicker">A DUAL-PERSPECTIVE NETWORK STUDY</div>
      <h1>一部小说的两种世界，<br>一张可复核的关系网</h1>
      <p class="site-lede">正文里谁与谁互动、脂批里谁被反复谈论——两个观测通道给出的人物结构是否相同？本项目以庚辰本前八十回为底本，先把同段重复提及压成单元级互动，再合成可分解的关系强度；用 NCAG 测量两层的注意力差距，用版本分层与续书独立层检验边界。所有结论都标明等级：主结果、稳健性、负结果或探索。</p>
      <div class="site-chips">
        <span class="site-chip">庚辰本 1–80</span>
        <span class="site-chip">程甲本 81–120 · 独立层</span>
        <span class="site-chip">80 人固定表</span>
        <span class="site-chip">seed 20261212</span>
        <span class="site-chip">单文件离线</span>
      </div>
    </div>
    <div class="site-net-card">
      <svg id="site-net" viewBox="0 0 640 420" preserveAspectRatio="xMidYMid meet" aria-label="Top 60 关系边缩略网络"></svg>
      <div class="site-net-cap">Top 60 关系边 · 节点按 30-seed 共识社群着色 · 大小≈强度度</div>
      <div class="site-net-legend" id="site-net-legend"></div>
    </div>
  </section>

  <section class="site-kpis">
    <div class="site-kpi"><div class="k">人物固定表</div><div class="v" id="kpi-chars">80</div><div class="s">30 核心 + 50 扩展</div></div>
    <div class="site-kpi"><div class="k">二元事件</div><div class="v" id="kpi-events">4,953</div><div class="s" id="kpi-events-sub">對話 4,610 · 衝突 154 · 贈予/傳話 140 · 幫助/合作 49</div></div>
    <div class="site-kpi"><div class="k">关系对 / 边</div><div class="v" id="kpi-pairs">401</div><div class="s">单元去重后的书级边</div></div>
    <div class="site-kpi"><div class="k">脂批</div><div class="v">4,054</div><div class="s">甲戌 / 庚辰 / 蒙府 / 其他</div></div>
    <div class="site-kpi"><div class="k">共识社群</div><div class="v" id="kpi-groups">7</div><div class="s" id="kpi-groups-sub">模块度 0.2736 · 置换 p=0.002</div></div>
    <div class="site-kpi"><div class="k">续书 81–120 事件</div><div class="v" id="kpi-cont">2,389</div><div class="s" id="kpi-cont-sub">62 / 80 人活跃 · 不并入前八十回</div></div>
  </section>

  <div class="site-section-head"><span class="no">00 · RESEARCH LOGIC</span><h2>问题、主张与证据等级</h2><div class="line"></div></div>
  <p class="site-question"><b>研究问题</b>正文叙事互动与脂批评点关注，是否指向同一套人物结构？差异出现在哪里；机会校正、版本分层与续书对照后，还剩多少？</p>
  <section class="site-logic-grid">
    <button class="site-mod site-claim" data-goto="dual">
      <span class="no">主张 1 · 主结果</span><h3>双视角共享核心，但关注分配不同</h3>
      <p>正文度与批语关注的百分位相关：核心 30 人 ρ=0.7506（p&lt;0.001）、机会校正后 0.5754；宽口径 66 人 ρ=0.6509（校正 p=0.001）；两层边集 Jaccard 仅 0.2736。</p>
      <span class="metric">ρ 0.7506 / 0.6509 → 校正 0.5754</span><span class="go">看双视角对照 →</span>
    </button>
    <button class="site-mod site-claim" data-goto="rel">
      <span class="no">主张 2 · 稳健性 + 负结果</span><h3>关系排序稳定，但不主张“真实强度”</h3>
      <p>类型加权 AUC 0.7442，综合分 0.7416（基本持平，无实质增益）；奇偶回拆分 ρ=0.5384；30-seed 共识 7 群，模块度 0.2736（p=0.002）。</p>
      <span class="metric">AUC 0.7442 / 0.7416 · 7 群</span><span class="go">看关系强度 →</span>
    </button>
    <button class="site-mod site-claim" data-goto="cont">
      <span class="no">主张 3 · 探索 / 边界</span><h3>时间与版本层：方向可用，幅度克制</h3>
      <p>严格回测只支持方向（命中 0.708，水平 ρ≈0）；脂批同回目带内相关低至 0.15；81–120 独立层社群 ARI 0.1286。</p>
      <span class="metric">方向 0.708 · ARI 0.1286</span><span class="go">看后四十回与分层 →</span>
    </button>
  </section>
  <div class="site-grade"><b>证据等级</b><span><i class="dot main"></i>主结果：可复现且通过置换/CI</span><span><i class="dot robust"></i>稳健性：多口径方向一致</span><span><i class="dot neg"></i>负结果：未超过基线或明确不成立</span><span><i class="dot exp"></i>探索：小样本/描述性，不作因果</span></div>
  <div class="site-evidence"><b>证据底座</b><span>人工审计 46 条 52.2%（加权 63.8%）</span><span>受话判定 v3.2 评估 179 条 strict 78.8%（selective 91.2%）</span><span>随机盲审 160 条 98.12%</span><span>LLM 预标注 200 条 69.0%（κ 0.695）</span><span>别名 99/100 · 场景 22/24</span></div>

  <div class="site-section-head"><span class="no">01 · NARRATIVE &amp; COMMENTARY</span><h2>图文双视角</h2><div class="line"></div></div>
  <section class="site-mod-grid two">
    <button class="site-mod" data-goto="graph">
      <span class="no">GRAPH</span><h3>正文图谱</h3>
      <p>80 人、401 边的事件网络。点击人物进入自我网络，点连边查看“为什么相连”的原文证据；支持 5 回窗口与场景超边。</p>
      <span class="metric">ego · 5 回窗口 · 场景超边</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="dual">
      <span class="no">DUAL</span><h3>双视角对照</h3>
      <p>同一布局并置叙事事件网络与批语投射网络，节点颜色为 NCAG：红端脂批更关注，蓝端正文更活跃。两侧可同步聚焦同一人物。</p>
      <span class="metric">NCAG · 共享重排 · 证据卡</span><span class="go">进入 →</span>
    </button>
  </section>

  <div class="site-section-head"><span class="no">02 · MODEL &amp; VALIDATION</span><h2>模型与验证</h2><div class="line"></div></div>
  <section class="site-mod-grid">
    <button class="site-mod" data-goto="dynamics">
      <span class="no">KOOPMAN</span><h3>动力学</h3>
      <p>多阶图 Koopman–谱状态演化，371 维状态、rank 16 DMD；严格回测只支持方向，不主张水平预测。</p>
      <span class="metric">371 维 · rank 16 · 回测</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="spectral">
      <span class="no">SPECTRAL</span><h3>谱系</h3>
      <p>图拉普拉斯与超图原生谱通道，散射视图定位人物的谱系位置；与团扩展结果 ρ=0.986。</p>
      <span class="metric">超图原生谱 · 散射</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="counterfactual">
      <span class="no">INTERVENTION</span><h3>反事实</h3>
      <p>人物与事件干预的回溯验证：方向命中 0.708、水平 ρ≈0；只用于方向性推理，不用于幅度预测。</p>
      <span class="metric">回溯 · 方向 0.708</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="validation">
      <span class="no">VALIDATION</span><h3>验证</h3>
      <p>权重置换零模型、时间粒度敏感性、审计样本与已知边界；所有“稳”与“不稳”都在这页给出依据。</p>
      <span class="metric">置换 · 审计 · 边界</span><span class="go">进入 →</span>
    </button>
  </section>

  <div class="site-section-head"><span class="no">03 · MULTI-ANALYSIS</span><h2>多维分析</h2><div class="line"></div></div>
  <section class="site-mod-grid">
    <button class="site-mod" data-goto="rel">
      <span class="no">RELATION</span><h3>关系强度</h3>
      <p>受话判定 v3.2（协议化 LLM 全量复核）之上：单元去重、类型加权、重力残差、持续性、多样性、场景与互惠合成；新增跨社群弱连接桥接清单。</p>
      <span class="metric">AUC 0.7442 / 0.7416 · 7 群 · 桥接 Top8</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="cont">
      <span class="no">CONTINUATION</span><h3>后四十回</h3>
      <p>程甲本 81–120 作为独立层（v3.2c）：2,389 事件、244 边、62 人活跃；社群 ARI 0.1286，大观园圈解体；绝不与前八十回合并。</p>
      <span class="metric">度秩 ρ 0.5383 · ARI 0.1286</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="layers">
      <span class="no">COMMENT LAYERS</span><h3>脂批分层</h3>
      <p>版本层（甲戌/庚辰/蒙府）、批型层（双行/侧批/眉批/回前）与同回目带控制；Beta-Binomial 收缩端点。</p>
      <span class="metric">版本 ρ 0.52–0.90 · 带内控制</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="lit">
      <span class="no">EXTERNAL</span><h3>外部研究</h3>
      <p>Fan &amp; Li 2022、陈蕾等 2015、潘欣源 2015、Granovetter 1973：能用什么、不能用什么，以及无金标边界。</p>
      <span class="metric">4 项参照 · 无金标</span><span class="go">进入 →</span>
    </button>
    <button class="site-mod" data-goto="signed">
      <span class="no">SIGNED</span><h3>带符号网络</h3>
      <p>每条边拆成正向/负向事件两通道：401 对 = 319 纯正 / 8 纯负 / 74 混合；2,703 三角 92.12% 符合 Heider 平衡（p=0.002）；112 对边 LLM 读原文复核极性，与规则层 2-way 一致 80.3%。</p>
      <span class="metric">平衡 92.12% · 极性 80.3% · 分歧 15</span><span class="go">进入 →</span>
    </button>
  </section>

  <div class="site-section-head"><span class="no">04 · PIPELINE</span><h2>方法链</h2><div class="line"></div></div>
  <section class="site-chain">
    <div class="site-step"><b>语料审计</b><span>庚辰本 1–80 正文与脂批；程甲本 81–120 独立层</span></div>
    <div class="site-step"><b>单元切分</b><span>段落与对话单元，同一段重复提及只计一次互动</span></div>
    <div class="site-step"><b>事件抽取</b><span>對話 / 衝突 / 贈予·傳話 / 幫助·合作，保留原文证据</span></div>
    <div class="site-step"><b>关系建模</b><span>类型权重 × 重力残差 × 持续 / 多样 / 场景 / 互惠</span></div>
    <div class="site-step"><b>验证与分层</b><span>拆分稳定性、时序 AUC、置换、共识社群、版本/批型分层</span></div>
  </section>

  <div class="site-note"><b>读图边界：</b>没有公开的逐对人物关系金标，所有强度都是“可复核的排序”，不是真实关系潜变量；后四十回的差异同时含作者与底本因素，因此独立呈现（v3.2c 层，绝不合并）；脂批的“甲戌/庚辰/蒙府”是抄本来源，不是写作年代；综合分与纯类型加权基线基本持平（0.7416 vs 0.7442），页面如实保留这一负结果；带符号网络的规则符号是事件类型初值（多数定号），LLM 极性是第二通道且两者均非人工金标，敌对数高的人物同时是友好事件大户，不读作“坏人”；全站（正文图谱、双视角、动力学、谱系、反事实、验证、关系强度、后四十回、带符号网络）均已基于受话判定 v3.2 事件重算（协议化 LLM 全量复核，needs_llm 0）；正文图谱沿用 MGKS 基线社群标签，关系强度页使用 30-seed 共识社群，两处口径不同。事件层相对上一轮（v3.1→v3.2）结构守门：边权 Spearman 0.9384、社群 ARI 0.7419 通过；对更早基线（v2 / v3.0）社群边界持续重组（ARI 0.3869 / 0.6262），版本演进见研究总结附录 A。</div>
</div>

<div id="suite-explorer" class="suite-module">
__EX_MAIN__
__EX_TOOLTIP__
<div style="display:none"><span id="header-meta"></span><span id="footer-meta"></span></div>
</div>

<div id="suite-analysis" class="suite-module">
<main>
__AN_MAIN__
</main>
</div>

<div id="suite-signed" class="suite-module">
__SG_MAIN__
</div>

<div class="site-footer">
  <div class="site-foot-in">
    <div>《红楼梦》社会网络研究台 · 单文件离线页面 · 由 scripts/22_build_site.py 融合 mgks_explorer.html、analysis_v2.html 与 signed_network.html · seed 20261212</div>
    <div class="site-foot-links">
      <a href="../报告/研究总结_目标方法结果与价值.md">研究总结</a>
      <a href="../报告/关系强度_v2_多分量模型.md">关系强度多分量模型报告</a>
      <a href="../报告/后四十回模式对照.md">后四十回模式对照</a>
      <a href="../报告/脂批分层与NCAG稳健性.md">脂批分层</a>
      <a href="../报告/外部研究对照_理论支撑.md">外部研究</a>
      <a href="../报告/人物关系图算法评估与改进建议.md">算法评估</a>
      <a href="../报告/项目逻辑与创新点审计.md">逻辑审计</a>
      <a href="../报告/LLM预标注_200条事件.md">LLM 预标注</a>
      <a href="../README.md">README</a>
      <a href="annotation_events.html">200 条事件标注</a>
      <a href="signed_network.html">带符号网络独立页</a>
      <a href="mgks_explorer.html">旧版 Explorer</a>
      <a href="analysis_v2.html">旧版分析页</a>
    </div>
  </div>
</div>

<script id="mgks-data" type="application/json">__MGKS_JSON__</script>
<script>
__EX_SCRIPT__
</script>
<script>
__AN_SCRIPT__
</script>
<script id="sdata" type="application/json">__SG_JSON__</script>
<script>
__SG_SCRIPT__
</script>
<script>
__SITE_JS__
</script>
</body>
</html>
"""


SHELL_CSS = r"""
/* ===================== 站点外壳 ===================== */
.site-header{position:sticky;top:0;z-index:60;background:rgba(246,241,229,.93);backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}
.site-header::after{content:"";display:block;height:2px;background:linear-gradient(90deg,transparent,var(--gold) 18%,rgba(185,142,47,.22) 55%,transparent)}
.site-head-in{max-width:1480px;margin:0 auto;padding:10px 26px 0}
.site-brand{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:2px 0 8px}
.site-seal{width:38px;height:38px;flex:0 0 auto;border:1.5px solid var(--c);border-radius:5px;color:var(--c);font-family:var(--serif);font-size:21px;font-weight:600;display:grid;place-items:center;background:rgba(255,253,247,.6);box-shadow:inset 0 0 0 2px rgba(163,69,58,.08)}
.site-title{font-family:var(--serif);font-size:23px;font-weight:600;letter-spacing:.06em;margin:0;line-height:1.2}
.site-sub{font-size:10px;letter-spacing:.2em;color:var(--muted);text-transform:uppercase}
.site-head-meta{margin-left:auto;font-size:11px;color:var(--muted);letter-spacing:.03em;font-variant-numeric:tabular-nums}
.site-nav{display:flex;align-items:stretch;gap:1px;flex-wrap:wrap;padding:0 0 2px}
.site-nav button{position:relative;background:none;border:none;border-bottom:2px solid transparent;padding:9px 12px;font-size:12.5px;letter-spacing:.06em;color:var(--muted);cursor:pointer;transition:color .16s ease,background .16s ease}
.site-nav button:hover{color:var(--ink);background:rgba(255,253,247,.5)}
.site-nav button.active{color:var(--ink);border-bottom-color:var(--gold)}
.site-nav .grp{width:1px;background:var(--line);margin:7px;align-self:stretch}
.suite-module{display:none}
.suite-module.active{display:block}
#suite-explorer header,#suite-explorer footer{display:none!important}
/* Explorer 的 .seg 是分段控件，分析页的 .seg 是堆叠条段：重置冲突属性 */
#suite-analysis .seg{border:0;border-radius:0;background:none;box-shadow:none;overflow:visible}
/* Signed 模块：隔离 Explorer 全局样式泄漏（sticky header / 竖排 legend / 大写 sub / card 阴影） */
#suite-signed header{position:static;z-index:auto;background:none;backdrop-filter:none;border-bottom:none}
#suite-signed .legend{flex-direction:row}
#suite-signed .sub{text-transform:none}
#suite-signed .card{box-shadow:none}
#suite-signed .note{margin:0}

/* ===================== 首页 ===================== */
.site-home{max-width:1480px;margin:0 auto;padding:34px 26px 80px}
.site-hero{display:grid;grid-template-columns:minmax(0,1.06fr) minmax(0,.94fr);gap:30px;align-items:center}
.site-kicker{font-size:10.5px;letter-spacing:.3em;color:var(--gold);font-weight:700;margin-bottom:12px}
.site-hero h1{font-family:var(--serif);font-weight:600;font-size:clamp(30px,3.6vw,44px);line-height:1.22;margin:0 0 14px;letter-spacing:.02em}
.site-lede{margin:0;color:var(--muted);font-size:15px;line-height:1.85;max-width:760px}
.site-chips{display:flex;flex-wrap:wrap;gap:7px;margin-top:16px}
.site-chip{font-size:11px;color:#5A5142;border:1px solid var(--line);background:#FBF6E9;border-radius:999px;padding:2px 10px}
.site-net-card{background:linear-gradient(160deg,#FFFDF8,#F4EBD7);border:1px solid var(--line);border-radius:14px;padding:12px 12px 8px;box-shadow:var(--shadow)}
.site-net-card svg{width:100%;height:auto;display:block}
.site-net-cap{font-size:10.5px;color:var(--muted);text-align:center;padding:4px 0 2px;letter-spacing:.04em}
.site-net-legend{display:flex;flex-wrap:wrap;gap:4px 12px;justify-content:center;padding:2px 4px 6px}
.site-net-legend span{font-size:10px;color:var(--muted);display:inline-flex;align-items:center;gap:4px}
.site-net-legend i{width:7px;height:7px;border-radius:50%;display:inline-block}
.site-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin-top:28px}
.site-kpi{background:#FCF8EE;border:1px solid var(--line);border-radius:12px;padding:12px 14px;min-width:0}
.site-kpi .k{font-size:9.5px;letter-spacing:.12em;color:var(--muted)}
.site-kpi .v{font-family:var(--serif);font-size:24px;font-variant-numeric:tabular-nums;margin-top:2px;color:var(--ink);line-height:1.2}
.site-kpi .s{font-size:10.5px;color:var(--muted);line-height:1.5;margin-top:2px}
.site-section-head{display:flex;align-items:baseline;gap:12px;margin:42px 0 14px}
.site-section-head h2{font-family:var(--serif);font-size:22px;font-weight:600;margin:0}
.site-section-head .no{font-size:10px;letter-spacing:.24em;color:var(--gold);font-weight:700;white-space:nowrap}
.site-section-head .line{flex:1;height:1px;background:var(--line)}
.site-mod-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.site-mod-grid.two{grid-template-columns:repeat(2,minmax(0,1fr))}
.site-mod{text-align:left;background:#FCF8EE;border:1px solid var(--line);border-radius:12px;padding:14px 16px;cursor:pointer;font-family:inherit;color:inherit;transition:transform .16s ease,border-color .16s ease,box-shadow .16s ease;display:flex;flex-direction:column;min-height:156px}
.site-mod:hover{transform:translateY(-2px);border-color:var(--gold);box-shadow:0 8px 26px rgba(120,95,50,.12)}
.site-mod .no{font-size:9.5px;letter-spacing:.18em;color:var(--gold);font-weight:700}
.site-mod h3{font-family:var(--serif);font-size:17px;margin:5px 0 6px}
.site-mod p{font-size:12px;color:var(--muted);line-height:1.7;margin:0 0 10px;flex:1}
.site-mod .metric{font-size:10.5px;color:#6B4E12;background:rgba(185,142,47,.12);border-radius:999px;padding:2px 8px;align-self:flex-start;margin-bottom:8px}
.site-mod .go{font-size:11px;color:var(--c);letter-spacing:.04em}
.site-chain{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}
.site-step{background:#FBF6E9;border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.site-step b{display:block;font-family:var(--serif);font-size:14px;margin-bottom:3px}
.site-step span{font-size:10.5px;color:var(--muted);line-height:1.55}
.site-note{margin-top:34px;background:#F6E8E4;border-left:3px solid var(--c);border-radius:0 10px 10px 0;padding:12px 16px;font-size:12.5px;color:#4D4434;line-height:1.8}
.site-note b{color:var(--ink)}
.site-question{margin:0;background:#FBF6E9;border:1px solid var(--line);border-left:3px solid var(--gold);border-radius:0 10px 10px 0;padding:12px 16px;font-size:13.5px;line-height:1.85;color:#4D4434}
.site-question b{font-family:var(--serif);color:var(--ink);margin-right:8px}
.site-logic-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:12px}
.site-claim{min-height:172px}
.site-grade,.site-evidence{display:flex;flex-wrap:wrap;align-items:center;gap:5px 14px;margin-top:12px;font-size:10.5px;color:var(--muted);line-height:1.7}
.site-grade b,.site-evidence b{font-size:10px;letter-spacing:.14em;color:var(--ink)}
.site-grade span{display:inline-flex;align-items:center;gap:5px}
.site-grade .dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.site-grade .main{background:#A3453A}
.site-grade .robust{background:#42688C}
.site-grade .neg{background:#8B7A5E}
.site-grade .exp{background:#B98E2F}
.site-evidence span{border:1px solid var(--line);background:#FBF6E9;border-radius:999px;padding:2px 9px}
.site-footer{border-top:1px solid var(--line);margin-top:20px;padding:22px 0 40px;background:rgba(239,231,212,.35)}
.site-foot-in{max-width:1480px;margin:0 auto;padding:0 26px;font-size:11.5px;color:var(--muted)}
.site-foot-links{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 12px}
.site-foot-links a{font-size:11px;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:2px 9px;text-decoration:none;background:#FBF7EC}
.site-foot-links a:hover{color:var(--gold);border-color:var(--gold)}
@media(max-width:1240px){.site-kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:1180px){.site-mod-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.site-logic-grid{grid-template-columns:1fr}.site-chain{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:960px){.site-hero{grid-template-columns:1fr}.site-head-meta{display:none}}
@media(max-width:680px){.site-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.site-mod-grid,.site-mod-grid.two{grid-template-columns:1fr}.site-chain{grid-template-columns:1fr}.site-home{padding:22px 16px 60px}.site-head-in{padding:8px 16px 0}}
"""


SITE_JS = r"""
(function(){
  "use strict";
  var EXPLORER = ["graph","dual","dynamics","spectral","counterfactual","validation"];
  var ANALYSIS = ["rel","cont","layers","lit"];
  var SIGNED = ["signed"];
  var nav = document.getElementById("site-nav");
  var home = document.getElementById("site-home");
  var ex = document.getElementById("suite-explorer");
  var an = document.getElementById("suite-analysis");
  var sg = document.getElementById("suite-signed");

  function route(view, push){
    if(!view) view = "home";
    var inEx = EXPLORER.indexOf(view) >= 0;
    var inAn = ANALYSIS.indexOf(view) >= 0;
    var inSg = SIGNED.indexOf(view) >= 0;
    home.style.display = view === "home" ? "" : "none";
    ex.classList.toggle("active", inEx);
    an.classList.toggle("active", inAn);
    sg.classList.toggle("active", inSg);
    var btns = nav.querySelectorAll("button[data-view]");
    for(var i=0;i<btns.length;i++){
      btns[i].classList.toggle("active", btns[i].dataset.view === view);
    }
    try{
      if(inEx && window.MGKS) window.MGKS.setTab(view);
      if(inAn && window.ANALYSIS) window.ANALYSIS.activate(view, false);
    }catch(err){}
    if(push !== false){
      try{ history.replaceState(null, "", location.pathname + location.search + "#" + view); }catch(err){}
    }
    window.scrollTo(0, 0);
  }

  nav.addEventListener("click", function(e){
    var b = e.target.closest("button[data-view]");
    if(b) route(b.dataset.view, true);
  });
  document.addEventListener("click", function(e){
    var m = e.target.closest("[data-goto]");
    if(m) route(m.dataset.goto, true);
  });
  window.addEventListener("hashchange", function(){
    var h = (location.hash || "").replace("#", "");
    route(h || "home", true);
  });

  var boot = (location.hash || "").replace("#", "");
  if(EXPLORER.indexOf(boot) < 0 && ANALYSIS.indexOf(boot) < 0 && SIGNED.indexOf(boot) < 0) boot = "home";
  route(boot, false);

  /* ---------------- 首页：社群缩略网络 ---------------- */
  var PALETTE = ["#42688C","#A65B49","#6C855C","#A9834F","#776787","#8B7A5E","#B98E2F"];
  function esc(s){
    return String(s).replace(/[&<>"]/g, function(c){
      return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c];
    });
  }
  function fillKpis(){
    var d = window.ANALYSIS && window.ANALYSIS.data;
    if(!d) return;
    var set = function(id, val){ var el = document.getElementById(id); if(el) el.textContent = val; };
    set("kpi-chars", d.meta.n_characters);
    set("kpi-events", Number(d.meta.n_events).toLocaleString("zh-CN"));
    set("kpi-pairs", Number(d.meta.n_pairs).toLocaleString("zh-CN"));
    set("kpi-groups", d.rel.community_rosters.length);
    var tc = d.rel.type_counts || {};
    var esub = document.getElementById("kpi-events-sub");
    if(esub && tc["對話"] !== undefined){
      esub.textContent = "對話 " + Number(tc["對話"]).toLocaleString("zh-CN") +
        " · 衝突 " + Number(tc["衝突"]).toLocaleString("zh-CN") +
        " · 贈予/傳話 " + Number(tc["贈予/傳話"]).toLocaleString("zh-CN") +
        " · 幫助/合作 " + Number(tc["幫助/合作"]).toLocaleString("zh-CN");
    }
    var gsub = document.getElementById("kpi-groups-sub");
    if(gsub && d.rel.community && d.rel.community.consensus){
      gsub.textContent = "模块度 " + d.rel.community.consensus.modularity.toFixed(4) +
        " · 置换 p=" + d.rel.community.significance.p_weight_perm;
    }
    var r81 = d.cont.ranges["程本_81_120"];
    if(r81) set("kpi-cont", Number(r81.n_events).toLocaleString("zh-CN"));
    var csub = document.getElementById("kpi-cont-sub");
    var cmp = (d.cont.comparisons || []).filter(function(x){ return x.pair && x.pair[1] === "程本_81_120"; })[0];
    if(csub && cmp){
      csub.textContent = cmp.n_nodes_active_b + " / 80 人活跃 · 不并入前八十回";
    }
  }
  function drawNet(){
    var d = window.ANALYSIS && window.ANALYSIS.data;
    var svg = document.getElementById("site-net");
    if(!d || !svg) return;
    var rel = d.rel, edges = rel.edges || [], rosters = rel.community_rosters || [];
    var deg = new Map();
    edges.forEach(function(e){
      deg.set(e.a, (deg.get(e.a) || 0) + e.strength);
      deg.set(e.b, (deg.get(e.b) || 0) + e.strength);
    });
    if(!deg.size) return;
    var maxDeg = 0;
    deg.forEach(function(v){ if(v > maxDeg) maxDeg = v; });
    var groups = [];
    rosters.forEach(function(r){
      var mem = r.members.filter(function(m){ return deg.has(m); });
      if(mem.length) groups.push({label:r.label, title:r.title, mem:mem});
    });
    var W = 640, H = 420, cx = W/2, cy = H/2, R = 128;
    var pos = new Map();
    groups.forEach(function(g, gi){
      var ga = -Math.PI/2 + gi * 2 * Math.PI / groups.length;
      var gx = cx + Math.cos(ga) * R * 1.18;
      var gy = cy + Math.sin(ga) * R * 0.82;
      var rr = Math.min(56, 18 + g.mem.length * 3.2);
      g.mem.forEach(function(name, mi){
        var a = g.mem.length === 1 ? 0 : (-Math.PI/2 + mi * 2 * Math.PI / g.mem.length);
        pos.set(name, {
          x: gx + Math.cos(a) * rr,
          y: gy + Math.sin(a) * rr,
          color: PALETTE[(g.label || 0) % PALETTE.length],
          title: g.title
        });
      });
    });
    var maxS = 0;
    edges.forEach(function(e){ if(e.strength > maxS) maxS = e.strength; });
    var lines = [], nodes = [], labels = [];
    edges.forEach(function(e){
      var p = pos.get(e.a), q = pos.get(e.b);
      if(!p || !q) return;
      var t = maxS ? e.strength / maxS : 0;
      lines.push('<line x1="'+p.x.toFixed(1)+'" y1="'+p.y.toFixed(1)+'" x2="'+q.x.toFixed(1)+'" y2="'+q.y.toFixed(1)+'" stroke="#6B6354" stroke-opacity="'+(0.07+0.30*t).toFixed(2)+'" stroke-width="'+(0.5+1.9*t).toFixed(2)+'"/>');
    });
    var byDeg = Array.from(pos.keys()).sort(function(a,b){ return deg.get(a) - deg.get(b); });
    var top = new Set(byDeg.slice(-16));
    byDeg.forEach(function(name){
      var p = pos.get(name);
      var r = 3 + 6.5 * Math.sqrt(deg.get(name) / maxDeg);
      nodes.push('<circle cx="'+p.x.toFixed(1)+'" cy="'+p.y.toFixed(1)+'" r="'+r.toFixed(1)+'" fill="'+p.color+'" stroke="#FFFDF8" stroke-width="1.2"><title>'+esc(name)+' · '+esc(p.title)+'</title></circle>');
      if(top.has(name)){
        var lx = Math.max(14, Math.min(W-14, p.x));
        var ly = Math.max(12, Math.min(H-8, p.y - r - 3));
        labels.push('<text x="'+lx.toFixed(1)+'" y="'+ly.toFixed(1)+'" text-anchor="middle" font-size="9.5" fill="#3B352B" opacity=".78">'+esc(name)+'</text>');
      }
    });
    svg.innerHTML = lines.join("") + nodes.join("") + labels.join("");
    var legend = document.getElementById("site-net-legend");
    if(legend){
      legend.innerHTML = groups.map(function(g){
        var color = PALETTE[(g.label || 0) % PALETTE.length];
        return '<span><i style="background:'+color+'"></i>'+esc(g.title)+'</span>';
      }).join("");
    }
  }
  fillKpis();
  drawNet();
})();
"""


if __name__ == "__main__":
    build()
