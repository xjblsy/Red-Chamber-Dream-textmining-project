# -*- coding: utf-8 -*-
"""红楼梦双视角网络项目 · 共享工具库

约定：
- 路径常量统一从本文件定位，脚本在 scripts/ 下运行。
- 人物匹配以 data/characters.csv 为唯一权威表，别名不得跨人物重复。
- 匹配返回字符级 span，供事件抽取判断"说话人/受话人/动词邻近人物"。
"""
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]          # 社交网络架构/
HLM_ROOT = ROOT.parent                              # D:\红楼梦\
CORPUS = HLM_ROOT / "corpus"
DATA = ROOT / "data"
SCRIPTS = ROOT / "scripts"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
REPORTS = ROOT / "报告"
AUDIT = DATA / "audit"

for p in (DATA, RESULTS, FIGURES, REPORTS, AUDIT,
          RESULTS / "e1", RESULTS / "e2", RESULTS / "e3"):
    p.mkdir(parents=True, exist_ok=True)

RANDOM_SEED = 20261212
PROJECT_ZIPI = CORPUS / "zhipi_extracted.jsonl"
PROJECT_ZW = CORPUS / "正文" / "正文_八十回.jsonl"
PROJECT_ZIPI_NORM = CORPUS / "zhipi_normalized.jsonl"
CHAR_TABLE = DATA / "characters.csv"

# ---------------------------------------------------------------- IO helpers

def read_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 回目转换

_CN_DIGITS = "零一二三四五六七八九"


def chapter_to_int(s: str) -> int:
    """'第七十一回' -> 71；纯数字原样返回。"""
    s = str(s).strip()
    if s.isdigit():
        return int(s)
    s = s.replace("第", "").replace("回", "")
    if s == "十":
        return 10
    if "十" in s:
        a, b = s.split("十")
        tens = _CN_DIGITS.index(a) if a else 1
        ones = _CN_DIGITS.index(b) if b else 0
        return tens * 10 + ones
    return _CN_DIGITS.index(s)


def chapter_label(n: int) -> str:
    """1 -> '第一回'，用于报告。"""
    if n <= 10:
        return "第" + _CN_DIGITS[n] + "回"
    if n < 20:
        return "第十" + _CN_DIGITS[n % 10] + "回" if n % 10 else "第十回"
    tens, ones = divmod(n, 10)
    return "第" + _CN_DIGITS[tens] + "十" + (_CN_DIGITS[ones] if ones else "") + "回"


# ---------------------------------------------------------------- 人物匹配

def load_characters(path=CHAR_TABLE):
    chars = read_csv(path)
    out = []
    for c in chars:
        aliases = [a.strip() for a in c["aliases"].split(";") if a.strip()]
        exclusions = [e.strip() for e in c.get("exclusions", "").split(";") if e.strip()]
        out.append({
            "cid": c["character_id"].strip(),
            "name_trad": c["name_trad"].strip(),
            "name_simp": c["name_simp"].strip(),
            "aliases": aliases,
            "exclusions": exclusions,
            "notes": (c.get("notes") or "").strip(),
        })
    # 唯一性校验：同一别名不得指向两个人物
    seen = {}
    for c in out:
        for a in c["aliases"]:
            if a in seen and seen[a] != c["cid"]:
                raise ValueError(f"别名重复: {a} -> {seen[a]} / {c['cid']}")
            seen[a] = c["cid"]
    return out


def build_matcher(chars=None):
    chars = chars or load_characters()
    alias2cid = {}
    exclusions = set()
    for c in chars:
        for a in c["aliases"]:
            alias2cid[a] = c["cid"]
        exclusions.update(c["exclusions"])
    aliases_sorted = sorted(alias2cid, key=len, reverse=True)
    exclusions_sorted = sorted(exclusions, key=len, reverse=True)
    alias_re = re.compile("|".join(re.escape(a) for a in aliases_sorted))
    excl_re = re.compile("|".join(re.escape(a) for a in exclusions_sorted)) if exclusions_sorted else None
    return {
        "chars": chars,
        "alias2cid": alias2cid,
        "alias_re": alias_re,
        "excl_re": excl_re,
        "cid2char": {c["cid"]: c for c in chars},
    }


# 批语层单字特例（正文层不用）：脂批常以单字"釵""顰"指人
_COMMENT_SINGLE = {"釵": "baochai", "顰": "daiyu"}
_SINGLE_BLACK_PREV = {"釵": set("金翠銀寶玉裙"), "顰": set("效")}
_SINGLE_BLACK_NEXT = {"釵": set("環釧"), "顰": set("蹙")}

# 正文层短语遮蔽：整词为器物/石头自称，不能拆出"寶玉"计作人物。
# 「通靈寶玉」是玉而非賈寶玉；「石兄」是空空道人對石頭的稱呼（第1回）。
# 脂批层「石兄」多指寶玉本人，故只在 narrative 层遮蔽。
_NARRATIVE_MASK = ("通靈寶玉", "石兄")


def match_text(text, matcher, layer="narrative"):
    """返回 (spans, agg)。

    spans: [(cid, surface, start, end)]，按出现位置排序。
    agg:   {cid: {"count": n, "forms": {surface: n}}}
    """
    if not text:
        return [], {}
    work = text
    if layer == "narrative":
        for phrase in _NARRATIVE_MASK:
            if phrase in work:
                work = work.replace(phrase, "※" * len(phrase))
    if matcher["excl_re"] is not None:
        work = matcher["excl_re"].sub(lambda m: "※" * len(m.group(0)), work)
    spans = []
    for m in matcher["alias_re"].finditer(work):
        spans.append((matcher["alias2cid"][m.group(0)], m.group(0), m.start(), m.end()))
    if layer == "comment":
        covered = [False] * len(work)
        for _, _, s, e in spans:
            for i in range(s, e):
                covered[i] = True
        for ch, cid in _COMMENT_SINGLE.items():
            start = 0
            while True:
                i = work.find(ch, start)
                if i < 0:
                    break
                start = i + 1
                if covered[i]:
                    continue
                prev = work[i - 1] if i > 0 else ""
                nxt = work[i + 1] if i + 1 < len(work) else ""
                if prev in _SINGLE_BLACK_PREV[ch] or nxt in _SINGLE_BLACK_NEXT[ch]:
                    continue
                spans.append((cid, ch, i, i + 1))
        spans.sort(key=lambda x: x[2])
    agg = {}
    for cid, surface, _, _ in spans:
        a = agg.setdefault(cid, {"count": 0, "forms": {}})
        a["count"] += 1
        a["forms"][surface] = a["forms"].get(surface, 0) + 1
    return spans, agg


def matcher_names(matcher):
    return {c["cid"]: c["name_trad"] for c in matcher["chars"]}


# ---------------------------------------------------------------- 句子切分

_OPEN_QUOTES = {"“": "”", "「": "」", "『": "』"}
_CLOSE_QUOTES = {v: k for k, v in _OPEN_QUOTES.items()}


def split_sentences(paragraph):
    """按句末标点切句，但不切引号内部（引号可嵌套）。"""
    parts, buf, depth = [], [], 0
    for ch in paragraph:
        buf.append(ch)
        if ch in _OPEN_QUOTES:
            depth += 1
        elif ch in _CLOSE_QUOTES:
            depth = max(0, depth - 1)
        if ch in "。！？；\n" and depth == 0:
            seg = "".join(buf).strip()
            if seg:
                parts.append(seg)
            buf = []
    seg = "".join(buf).strip()
    if seg:
        parts.append(seg)
    return parts


# ---------------------------------------------------------------- 实验日志

def log_experiment(script, stage, params, n_records, notes=""):
    path = RESULTS / "experiment_log.csv"
    fields = ["run_at", "script", "stage", "python", "params_json", "n_records", "notes"]
    rows = []
    if path.exists():
        rows = read_csv(path)
    rows.append({
        "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "script": script,
        "stage": stage,
        "python": sys.version.split()[0],
        "params_json": json.dumps(params, ensure_ascii=False),
        "n_records": n_records,
        "notes": notes,
    })
    write_csv(path, rows, fields)


# ---------------------------------------------------------------- 绘图字体

def setup_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 150
    return plt
