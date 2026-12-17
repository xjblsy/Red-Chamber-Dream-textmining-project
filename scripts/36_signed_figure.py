# -*- coding: utf-8 -*-
"""生成带符号网络可视化单文件 figures/signed_network.html。

数据源：
- results/wide/signed_network/signed_edges.csv（33_signed_network.py 输出，401 对）
- results/wide/signed_network/signed_summary.json（结构平衡 + 子图 + 敌对数）
- results/wide/signed_network/polarity_summary.json（34_edge_polarity.py 输出，LLM 极性）

视图：规则符号 / LLM 极性 / 分歧边；SVG 力导向布局（seeded 确定性）；
侧栏：平衡统计、敌友分布、LLM 一致性、敌对数 Top12、分歧 15 边、复杂 25 对。
"""
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "wide" / "signed_network"


def load():
    rows = list(csv.DictReader(
        open(RES / "signed_edges.csv", encoding="utf-8-sig")))
    nodes = {}
    for r in rows:
        for key in ("source", "target"):
            cid = r[key]
            nodes[cid] = r[f"{key}_name"]
    n_idx = {cid: i for i, cid in enumerate(sorted(nodes))}
    edges = []
    for r in rows:
        edges.append({
            "s": n_idx[r["source"]], "t": n_idx[r["target"]],
            "p": int(r["pos_events"]), "n": int(r["neg_events"]),
            "sign": int(r["sign"]), "mix": int(r["mixed"]),
            "llm": r.get("llm_polarity") or "",
            "llmnote": r.get("llm_note") or "",
        })
    ssum = json.load(open(RES / "signed_summary.json", encoding="utf-8"))
    psum = json.load(open(RES / "polarity_summary.json", encoding="utf-8"))
    data = {
        "nodes": [{"id": i, "name": nodes[cid]}
                  for i, cid in enumerate(sorted(nodes))],
        "edges": edges,
        "balance": ssum["balance"],
        "sub": {k: v for k, v in ssum["subgraphs"].items()
                if k in ("positive_only", "negative_only")},
        "foe": ssum["foe_top12"],
        "amb": ssum["ambivalent_pairs"][:10],
        "pol": {k: psum[k] for k in
                ("n_llm_judged", "agreement_2way", "n_2way_judged",
                 "n_complex", "n_neutral", "complex_rate_by_mixedness",
                 "heider_llm_subgraph", "heider_rule_same_triangles")},
        "dis": psum["llm_rule_disagreements"],
        "complex": psum["complex_pairs_llm"],
    }
    return data


HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>带符号网络 · 敌友双属性与结构平衡 · 红楼梦</title>
<style>
:root{--ink:#2E2920;--muted:#7A7060;--line:#E4D9C3;--paper:#F6F1E2;--card:#FCF8EE;
--pos:#4E7A54;--neg:#A3453A;--mix:#B98E2F;--neu:#8B8B8B;--cpl:#7B5EA7;--gold:#A9834F}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);
font-family:"Noto Serif SC","Songti SC",STSong,serif;line-height:1.7}
header{max-width:1400px;margin:0 auto;padding:26px 26px 0}
h1{font-size:27px;margin:0 0 6px;letter-spacing:.04em}
.sub{font-size:12px;color:var(--muted);letter-spacing:.05em}
.lede{margin:12px 0 0;font-size:13.5px;color:#4D4434;max-width:960px}
.kpis{max-width:1400px;margin:20px auto 0;padding:0 26px;display:grid;
grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:13px 16px}
.kpi .k{font-size:10.5px;letter-spacing:.14em;color:var(--muted)}
.kpi .v{font-size:26px;font-variant-numeric:tabular-nums;line-height:1.25}
.kpi .v small{font-size:13px;color:var(--muted);font-weight:400}
.kpi .s{font-size:11px;color:var(--muted)}
main{max-width:1400px;margin:18px auto 0;padding:0 26px;display:grid;
grid-template-columns:minmax(0,1fr) 400px;gap:16px;align-items:start}
.panel{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}
.viewtab{background:none;border:1px solid var(--line);border-radius:999px;padding:5px 14px;
font-size:12.5px;font-family:inherit;color:var(--muted);cursor:pointer}
.viewtab.active{background:var(--ink);color:#F6F1E2;border-color:var(--ink)}
.ftab{border:1px dashed var(--line)}
.ftab.on{border-style:solid}
.ftab.on.f-pos{color:var(--pos);border-color:var(--pos)}
.ftab.on.f-neg{color:var(--neg);border-color:var(--neg)}
.ftab.on.f-mix{color:var(--mix);border-color:var(--mix)}
svg{width:100%;height:640px;display:block;background:radial-gradient(circle at 50% 42%,#FFFDF8 0%,#F1E8D3 100%);
border:1px solid var(--line);border-radius:10px;cursor:grab}
svg.drag{cursor:grabbing}
.node circle{stroke:#FFFDF8;stroke-width:1.4}
.edge{stroke-linecap:round}
.tip{position:fixed;z-index:50;pointer-events:none;background:#2E2920;color:#F6F1E2;
font-size:11.5px;padding:6px 10px;border-radius:8px;max-width:330px;display:none;
box-shadow:0 6px 20px rgba(0,0,0,.25);line-height:1.6}
.tip b{color:#E8C87E}
.legend{display:flex;flex-wrap:wrap;gap:5px 14px;font-size:11px;color:var(--muted);margin-top:8px}
.legend span{display:inline-flex;align-items:center;gap:5px}
.legend i{width:16px;height:3px;border-radius:2px;display:inline-block}
aside{display:flex;flex-direction:column;gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
.card h3{margin:0 0 4px;font-size:15px}
.card .no{font-size:9.5px;letter-spacing:.2em;color:var(--gold);font-weight:700}
.card p{font-size:12px;color:#4D4434;margin:6px 0 0}
.bar{display:flex;height:9px;border-radius:5px;overflow:hidden;margin:8px 0 4px}
.bar i{display:block}
.bar-label{font-size:10.5px;color:var(--muted);display:flex;justify-content:space-between}
table{width:100%;border-collapse:collapse;font-size:11.5px;margin-top:6px}
th{text-align:left;font-weight:600;color:var(--muted);font-size:10px;letter-spacing:.08em;
border-bottom:1px solid var(--line);padding:4px 6px;white-space:nowrap}
td{border-bottom:1px dashed var(--line);padding:4px 6px;vertical-align:top}
tr:last-child td{border-bottom:none}
td.pair{white-space:nowrap;font-weight:600}
.tag{font-size:9.5px;border-radius:999px;padding:1px 7px;white-space:nowrap}
.t-pos{background:rgba(78,122,84,.14);color:var(--pos)}
.t-neg{background:rgba(163,69,58,.13);color:var(--neg)}
.t-mix{background:rgba(185,142,47,.15);color:#7A5C1C}
.t-cpl{background:rgba(123,94,167,.13);color:var(--cpl)}
.t-neu{background:rgba(120,120,120,.12);color:#555}
.note{font-size:11px;color:var(--muted)}
.foot{max-width:1400px;margin:26px auto 0;padding:0 26px 60px}
.bound{background:#F6E8E4;border-left:3px solid var(--neg);border-radius:0 10px 10px 0;
padding:12px 16px;font-size:12px;color:#4D4434}
.bound b{color:var(--ink)}
@media(max-width:1100px){main{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<header>
  <h1>带符号网络 · 敌友双属性与结构平衡</h1>
  <div class="sub">SIGNED NETWORK · v3.2 终审层（events_wide_final）· 前八十回 · seed 20261212</div>
  <p class="lede">人物关系不再只有一个正向强度：每条书级边拆成<b>正向事件</b>（對話 / 贈予·傳話 / 幫助·合作）与<b>负向事件</b>（衝突）两个通道，得到敌友双重属性；再按 Heider 结构平衡检验三角闭合是否倾向于「友友友 / 友敌敌」。规则的符号初值由事件类型决定，112 对高争议边再由 LLM 读原文判定极性作为第二层。</p>
</header>
<section class="kpis">
  <div class="kpi"><div class="k">书级边</div><div class="v">401 <small>对</small></div><div class="s">319 纯正 · 8 纯负 · 74 混合</div></div>
  <div class="kpi"><div class="k">结构平衡（Heider）</div><div class="v">92.12<small>%</small></div><div class="s">2,703 三角 · 零模型 86.44% · p=0.002</div></div>
  <div class="kpi"><div class="k">LLM 极性二分类一致</div><div class="v">80.26<small>%</small></div><div class="s">61/76 对 · 112 对判定</div></div>
  <div class="kpi"><div class="k">敌对数最多</div><div class="v">46</div><div class="s">賈寶玉 46 · 王熙鳳 25 · 林黛玉 20</div></div>
</section>
<main>
  <div class="panel">
    <div class="toolbar">
      <button class="viewtab active" data-v="rule">规则符号</button>
      <button class="viewtab" data-v="llm">LLM 极性</button>
      <button class="viewtab" data-v="diff">分歧边</button>
      <span style="flex:1"></span>
      <button class="viewtab ftab f-pos on" data-f="pos">正边</button>
      <button class="viewtab ftab f-neg on" data-f="neg">负边</button>
      <button class="viewtab ftab f-mix on" data-f="mix">混合边</button>
    </div>
    <svg id="net" viewBox="0 0 920 640"></svg>
    <div class="legend" id="legend"></div>
  </div>
  <aside>
    <div class="card">
      <div class="no">HEIDER BALANCE</div><h3>结构平衡</h3>
      <div class="bar" id="balbar"></div>
      <div class="bar-label"><span>平衡 2,490</span><span>失衡 213（全为「两友一敌」）</span></div>
      <p>符号重排零模型均值 86.44%（95% 区间 82.24–90.34），观测 92.12% 显著偏高（p=0.002）：敌对关系以「敌共同之友」的方式嵌入，而不是形成封闭的敌对三角。</p>
      <p>纯负子图仅 <b>8 边 / 70 分量</b>——敌对几乎不相互闭合，无「三负」三角。</p>
    </div>
    <div class="card">
      <div class="no">LLM POLARITY</div><h3>LLM 边极性（第二层）</h3>
      <p>112 对（全部混合边 + 正向事件 top30）逐对读原文判定：友好 53 / 敌对 23 / 中性 11 / 复杂 25。与规则符号二分类一致 61/76 = <b>80.26%</b>。</p>
      <p>复杂率：混合边 28.38% vs 纯边 10.53%——「又亲又疏」的双重关系集中在事件本身正负混杂的对上。</p>
      <p>LLM 极性下三角平衡 20/22 = 90.91%（同 22 个三角上规则符号为 86.36%）。</p>
    </div>
    <div class="card">
      <div class="no">TOP FOES</div><h3>敌对数 Top 8</h3>
      <table><thead><tr><th>人物</th><th>敌对数</th><th>友好事件</th></tr></thead>
      <tbody id="foe-t"></tbody></table>
    </div>
    <div class="card">
      <div class="no">DISAGREEMENTS</div><h3>规则 × LLM 分歧 15 对</h3>
      <table><thead><tr><th>人物对</th><th>规则</th><th>LLM</th><th>+/-</th></tr></thead>
      <tbody id="dis-t"></tbody></table>
      <p class="note">12 对规则+→LLM 敌对：对话计数掩盖了敌意（如 賈瑞—王熙鳳 31 正 0 负）；3 对规则−→LLM 友好：管教打骂中含情（如 板兒—劉姥姥）。</p>
    </div>
    <div class="card">
      <div class="no">AMBIVALENT</div><h3>混合边之最（正/负并存）</h3>
      <table><thead><tr><th>人物对</th><th>正</th><th>负</th></tr></thead>
      <tbody id="amb-t"></tbody></table>
    </div>
  </aside>
</main>
<div class="foot">
  <div class="bound"><b>读图边界：</b>规则符号是事件类型的初值（多数定号），不是心理测量；LLM 极性是第二通道、与规则层 80% 一致，两者都不是人工金标。正负事件数受「事件能否被抽取」限制——敌对往往发生在私密场景，文本可观测性低于日常互动。敌对数高的人物同时是友好事件大户（如 賈寶玉 1,686 次），反映的是「戏份多、冲突也多」的中心性，而不是纯粹的坏人。</div>
</div>
<div class="tip" id="tip"></div>
<script id="sdata" type="application/json">__DATA__</script>
<script>
(function(){
"use strict";
var D = JSON.parse(document.getElementById("sdata").textContent);
var N = D.nodes, E = D.edges;
var C = {pos:"#4E7A54", neg:"#A3453A", mix:"#B98E2F", neu:"#8B8B8B", cpl:"#7B5EA7"};

/* ---------- seeded 力导向布局 ---------- */
function mulberry32(a){return function(){a|=0;a=a+0x6D2B79F5|0;var t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}}
var rnd = mulberry32(20261212);
var W=920, H=640;
var pos = N.map(function(){return {x:W/2+(rnd()-.5)*160, y:H/2+(rnd()-.5)*160}});
var deg = new Array(N.length).fill(0);
var adj = {}; E.forEach(function(e){deg[e.s]++;deg[e.t]++;adj[e.s+"_"+e.t]=1;adj[e.t+"_"+e.s]=1});
var i,j,k,dx,dy,d2,fx,fy;
for(k=0;k<420;k++){
  var t=k/420, cool=Math.max(.02, .6*(1-t));
  for(i=0;i<N.length;i++){
    fx=W/2-pos[i].x; fy=H/2-pos[i].y;
    fx*=.006*(deg[i]*.12+1); fy*=.006*(deg[i]*.12+1);
    pos[i].x+=fx; pos[i].y+=fy;
  }
  for(i=0;i<N.length;i++)for(j=i+1;j<N.length;j++){
    dx=pos[i].x-pos[j].x; dy=pos[i].y-pos[j].y; d2=dx*dx+dy*dy;
    if(d2<1)d2=1;
    var f=(adj[i+"_"+j]? -2800/Math.sqrt(d2)+140 : -2200/d2)*cool;
    fx=dx/Math.sqrt(d2)*f; fy=dy/Math.sqrt(d2)*f;
    pos[i].x+=fx; pos[i].y+=fy; pos[j].x-=fx; pos[j].y-=fy;
  }
}
var minx=1e9,maxx=-1e9,miny=1e9,maxy=-1e9;
pos.forEach(function(p){minx=Math.min(minx,p.x);maxx=Math.max(maxx,p.x);miny=Math.min(miny,p.y);maxy=Math.max(maxy,p.y)});
var pad=34, sx=(W-2*pad)/(maxx-minx||1), sy=(H-2*pad)/(maxy-miny||1), sc=Math.min(sx,sy,1);
pos.forEach(function(p){p.x=pad+(p.x-minx)*sc; p.y=pad+(p.y-miny)*sc});

/* ---------- 视图状态 ---------- */
var view="rule", flt={pos:true,neg:true,mix:true}, ego=null;
var svg=document.getElementById("net"), tip=document.getElementById("tip");
var LLM2C={"友好":"pos","敌对":"neg","中性":"neu","复杂":"cpl"};
function edgeState(e){
  if(view==="llm"){
    if(!e.llm)return {hide:true};
    var c=LLM2C[e.llm]||"neu";
    var hide=(c==="pos"&&!flt.pos)||(c==="neg"&&!flt.neg)||((c==="cpl"||c==="neu")&&!flt.mix);
    return {c:C[c], label:e.llm, note:e.llmnote, hide:hide};
  }
  if(view==="diff"){
    if(!e.llm)return {hide:true};
    var agree= (e.sign===1&&(e.llm==="友好"||e.llm==="复杂"||e.llm==="中性"))||
               (e.sign===-1&&(e.llm==="敌对"||e.llm==="复杂"||e.llm==="中性"));
    return agree?{hide:true}:{c:C.cpl, label:"分歧", note:e.llmnote, hide:false};
  }
  if(e.sign===1&&!e.mix)return {c:C.pos,label:"纯正",hide:!flt.pos};
  if(e.sign===-1&&!e.mix)return {c:C.neg,label:"纯负",hide:!flt.neg};
  return {c:C.mix,label:"混合",hide:!flt.mix};
}
function draw(){
  var vis=new Array(N.length).fill(true);
  if(ego!==null)vis=N.map(function(_,i){return i===ego||!!adj[i+"_"+ego]});
  var lg=[], ln=[], g=document.createElementNS("http://www.w3.org/2000/svg","g");
  E.forEach(function(e){
    var st=edgeState(e);
    if(st.hide)return;
    if(!vis[e.s]||!vis[e.t])return;
    var w=e.mix&&view==="rule"?2.2:(view==="diff"?2.6:1.6);
    var o=e.mix&&view==="rule"?.45:.55;
    if(view==="rule"&&e.mix){
      var mx=(pos[e.s].x+pos[e.t].x)/2, my=(pos[e.s].y+pos[e.t].y)/2;
      lg.push('<line class="edge" x1="'+pos[e.s].x+'" y1="'+pos[e.s].y+'" x2="'+mx+'" y2="'+my+'" stroke="'+C.pos+'" stroke-opacity="'+o+'" stroke-width="'+w+'"/>');
      lg.push('<line class="edge" x1="'+mx+'" y1="'+my+'" x2="'+pos[e.t].x+'" y2="'+pos[e.t].y+'" stroke="'+C.neg+'" stroke-opacity="'+o+'" stroke-width="'+w+'"/>');
    }else{
      lg.push('<line class="edge" x1="'+pos[e.s].x+'" y1="'+pos[e.s].y+'" x2="'+pos[e.t].x+'" y2="'+pos[e.t].y+'" stroke="'+st.c+'" stroke-opacity="'+o+'" stroke-width="'+w+'" data-s="'+e.s+'" data-t="'+e.t+'" data-label="'+st.label+'"/>');
    }
  });
  var maxD=Math.max.apply(null,deg);
  N.forEach(function(n,i){
    if(!vis[i])return;
    var r=3.2+7.2*Math.sqrt(deg[i]/maxD);
    var c=(view==="diff"&&ego!==null&&i===ego)?"#2E2920":"#5A5142";
    ln.push('<circle class="node" cx="'+pos[i].x+'" cy="'+pos[i].y+'" r="'+r+'" fill="'+c+'" data-n="'+i+'"><title>'+n.name+' · 度 '+deg[i]+'</title></circle>');
    if(deg[i]>=19||ego===i){
      ln.push('<text x="'+pos[i].x+'" y="'+(pos[i].y-r-4)+'" text-anchor="middle" font-size="11" fill="#3B352B" opacity=".85">'+n.name+'</text>');
    }
  });
  svg.innerHTML=lg.join("")+ln.join("");
  var lg2=document.getElementById("legend");
  if(view==="rule")lg2.innerHTML='<span><i style="background:'+C.pos+'"></i>纯正边（319）</span><span><i style="background:'+C.neg+'"></i>纯负边（8）</span><span><i style="background:linear-gradient(90deg,'+C.pos+' 50%,'+C.neg+' 50%)"></i>混合边（74）</span><span>节点大小≈度数 · 点击节点看自我网络，再点空白还原</span>';
  else if(view==="llm")lg2.innerHTML='<span><i style="background:'+C.pos+'"></i>友好 53</span><span><i style="background:'+C.neg+'"></i>敌对 23</span><span><i style="background:'+C.neu+'"></i>中性 11</span><span><i style="background:'+C.cpl+'"></i>复杂 25</span><span>仅显示 112 条 LLM 判定边 · 「混合边」开关控制中性/复杂</span>';
  else lg2.innerHTML='<span><i style="background:'+C.cpl+'"></i>规则与 LLM 分歧的 15 对</span><span>悬停看判语，点击节点看分歧邻域</span>';
}
svg.addEventListener("mousemove",function(ev){
  var el=ev.target, t;
  if(el.tagName==="line"&&el.dataset.s!==undefined){
    var e=E.filter(function(x){return ""+x.s===el.dataset.s&&""+x.t===el.dataset.t})[0];
    var sn=N[+el.dataset.s].name, tn=N[+el.dataset.t].name;
    t="<b>"+sn+" — "+tn+"</b><br>"+el.dataset.label;
    if(view==="rule")t+=" · 正 "+e.p+" / 负 "+e.n;
    if(e.llm)t+="<br>LLM："+e.llm+(e.llmnote?"（"+e.llmnote+"）":"");
  }else if(el.tagName==="circle"){
    t="<b>"+N[+el.dataset.n].name+"</b> · 度数 "+deg[+el.dataset.n];
  }else if(el.tagName==="text"){
    t="<b>"+el.textContent+"</b>";
  }
  if(t){tip.innerHTML=t;tip.style.display="block";
    tip.style.left=Math.min(ev.clientX+14,innerWidth-300)+"px";
    tip.style.top=(ev.clientY+14)+"px";}
  else tip.style.display="none";
});
svg.addEventListener("mouseleave",function(){tip.style.display="none"});
svg.addEventListener("click",function(ev){
  var el=ev.target;
  if(el.tagName==="circle"){ego=ego===+el.dataset.n?null:+el.dataset.n;draw();}
  else if(ego!==null){ego=null;draw();}
});
document.querySelectorAll(".viewtab[data-v]").forEach(function(b){
  b.addEventListener("click",function(){
    document.querySelectorAll(".viewtab[data-v]").forEach(function(x){x.classList.remove("active")});
    b.classList.add("active"); view=b.dataset.v; draw();
  });
});
document.querySelectorAll(".ftab").forEach(function(b){
  b.addEventListener("click",function(){
    var k=b.dataset.f; flt[k]=!flt[k]; b.classList.toggle("on",flt[k]); draw();
  });
});

/* ---------- 侧栏表格 ---------- */
function tab(id, rows){
  var el=document.getElementById(id);
  el.innerHTML=rows.map(function(r){return "<tr>"+r.map(function(c){return "<td>"+c+"</td>"}).join("")+"</tr>"}).join("");
}
var tg={"友好":'t-pos',"敌对":'t-neg',"中性":'t-neu',"复杂":'t-cpl'};
tab("foe-t", D.foe.slice(0,8).map(function(f){
  return ['<td class="pair">'+f.name+"</td>",'<td>'+f["敌对数"]+"</td>",'<td>'+f["友好数"]+"</td>"];
}));
tab("dis-t", D.dis.map(function(d){
  var rv=d.rule_sign===1?'<span class="tag t-pos">正</span>':'<span class="tag t-neg">负</span>';
  var lv='<span class="tag '+tg[d.llm]+'">'+d.llm+"</span>";
  return ['<td class="pair" title="'+d.note+'">'+d.pair+"</td>",'<td>'+rv+"</td>",'<td>'+lv+"</td>",'<td>'+d.pos+"/"+d.neg+"</td>"];
}));
tab("amb-t", D.amb.slice(0,10).map(function(a){
  return ['<td class="pair">'+a.source+" — "+a.target+"</td>",'<td>'+a.pos_events+"</td>",'<td>'+a.neg_events+"</td>"];
}));
var bal=D.balance;
document.getElementById("balbar").innerHTML=
  '<i style="width:'+(bal.frac_balanced*100).toFixed(1)+'%;background:#4E7A54"></i><i style="width:'+((1-bal.frac_balanced)*100).toFixed(1)+'%;background:#A3453A"></i>';
draw();
})();
</script>
</body>
</html>
"""


def build():
    data = load()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    out = ROOT / "figures" / "signed_network.html"
    out.write_text(HTML.replace("__DATA__", payload), encoding="utf-8")
    print("wrote", out, f"{out.stat().st_size/1024:.1f} KB")
    print("nodes", len(data["nodes"]), "edges", len(data["edges"]))


if __name__ == "__main__":
    build()
