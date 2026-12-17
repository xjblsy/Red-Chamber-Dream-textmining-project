# -*- coding: utf-8 -*-
"""抓取并清洗维基文库 120 回《紅樓夢》汇校本（1–120 回）。

底本说明（维基文库页头）：前八十回以庚辰本为底本，后四十回以程甲本为底本，
不带批语。因此 1–80 回可作为与现有庚辰本正文的版本控制，81–120 回为续书层。

输出：
  data/continuation/raw/chapter_NNN.wikitext
  data/continuation/正文_一百二十回.jsonl
  data/continuation/manifest.json
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "corpus" / "正文"))
import build_zhengwen as bz  # noqa: E402
from lib_honglou import DATA  # noqa: E402

API = "https://zh.wikisource.org/w/api.php?action=parse&format=json&prop=wikitext&page={}"
UA = {"User-Agent": "HonglouMeng-Research/0.1 (academic corpus collection; contact: local)"}
OUT = DATA / "continuation"
RAW = OUT / "raw"

CN_DIGIT = "零一二三四五六七八九"


def cn2int(s):
    s = s.strip()
    if "十" not in s and "百" not in s:
        # 维基文库 100 回以后用逐字写法：一零零=100、一一零=110、一二零=120
        if s and all(ch in CN_DIGIT for ch in s):
            n = 0
            for ch in s:
                n = n * 10 + CN_DIGIT.index(ch)
            return n
    s = s.replace("零", "")
    total, num = 0, 0
    for ch in s:
        if ch in CN_DIGIT:
            num = CN_DIGIT.index(ch)
        elif ch == "十":
            total += (num or 1) * 10
            num = 0
        elif ch == "百":
            total += (num or 1) * 100
            num = 0
        else:
            raise ValueError(f"bad numeral: {s}")
    return total + num


def fetch(page):
    url = API.format(urllib.parse.quote(page))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)
    if "parse" not in data:
        raise RuntimeError(f"missing parse: {page}: {str(data)[:200]}")
    return data["parse"]["wikitext"]["*"]


TITLE_RE = re.compile(r"'''第([零一二三四五六七八九十百]+)回[　 ]*(.*?)'''", re.S)


def parse_chapter(raw, want):
    clean, zhupi, notes, poems = bz.clean_wikitext(raw)
    paras = bz.build_paragraphs(clean, poems)
    # 去掉页首书名/导航残余，定位回目标题
    title_idx, n, title = None, None, None
    for i, p in enumerate(paras):
        m = TITLE_RE.search(p)
        if m:
            n = cn2int(m.group(1))
            title = m.group(2).strip()
            title_idx = i
            break
    if title_idx is None or n != want:
        raise ValueError(f"title mismatch want={want} got={n} idx={title_idx}")
    body = [p.replace("'''", "").strip() for p in paras[title_idx + 1:]]
    body = [p for p in body if p and p not in ("紅樓夢", "红楼梦", "----")]
    body = [p for p in body if p not in ("==注釋==", "==注释==")]
    return {
        "chapter": n,
        "title": title,
        "paragraphs": body,
        "zhupi_lines": zhupi,
        "notes": notes,
        "n_chars": len("\n".join(body)),
        "source": "维基文库《紅樓夢》120回汇校本；前八十回庚辰本，后四十回程甲本",
    }


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    records, failed = [], []
    for n in range(1, 121):
        page = f"紅樓夢/第{n:03d}回"
        path = RAW / f"chapter_{n:03d}.wikitext"
        if path.exists() and path.stat().st_size > 1000:
            raw = path.read_text(encoding="utf-8")
        else:
            raw = None
            for attempt in range(5):
                try:
                    raw = fetch(page)
                    path.write_text(raw, encoding="utf-8")
                    print(f"fetched {n:03d} ({len(raw)} chars)")
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"retry {n:03d} {attempt+1}: {e}")
                    time.sleep(4 * (attempt + 1))
            if raw is None:
                failed.append(n)
                continue
            time.sleep(1.2)
        try:
            rec = parse_chapter(raw, n)
        except Exception as e:  # noqa: BLE001
            print(f"parse failed {n:03d}: {e}")
            failed.append(n)
            continue
        if rec["n_chars"] < 2500:
            print(f"WARN short chapter {n:03d}: {rec['n_chars']}")
        if "{{" in "\n".join(rec["paragraphs"]) or "<ref" in "\n".join(rec["paragraphs"]):
            print(f"WARN markup residue {n:03d}")
        records.append(rec)

    out = OUT / "正文_一百二十回.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    manifest = {
        "source": "https://zh.wikisource.org/wiki/紅樓夢",
        "edition_note": "120回汇校本；前八十回庚辰本，后四十回程甲本；无批语",
        "n_chapters": len(records),
        "failed": failed,
        "chapter_chars": {str(r["chapter"]): r["n_chars"] for r in records},
        "n_paragraphs": {str(r["chapter"]): len(r["paragraphs"]) for r in records},
        "continuation_total_chars": sum(r["n_chars"] for r in records if r["chapter"] >= 81),
        "first80_total_chars": sum(r["n_chars"] for r in records if r["chapter"] <= 80),
    }
    with open(OUT / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"done: {len(records)} chapters -> {out}")
    print("failed:", failed)
    print("chars 1-80:", manifest["first80_total_chars"],
          "chars 81-120:", manifest["continuation_total_chars"])


if __name__ == "__main__":
    main()
