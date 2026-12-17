# -*- coding: utf-8 -*-
"""构建宽口径人物表：30 位核心人物 + 50 位扩展人物（仍限前八十回）。

输出：data/wide/characters_wide.csv
规则：
- 核心 30 人原样保留（唯一权威表不变）。
- 扩展 50 人按正文表层频次≥20 或情节关键性纳入；别名不得与核心表冲突。
- 歧义称谓的处理写入 exclusions 与 notes，匹配器会先屏蔽 exclusions 再匹配。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib_honglou import DATA, read_csv, write_csv  # noqa: E402

WIDE = DATA / "wide"
WIDE.mkdir(parents=True, exist_ok=True)

EXTENDED = [
    # ---- 贾府男性与姻亲 ----
    dict(character_id="jiashe", name_trad="賈赦", name_simp="贾赦",
         aliases="賈赦;赦老爺", exclusions="",
         notes="「大老爺」在第4回等语境可指官员（原告称賈雨村），不收录"),
    dict(character_id="jiarong", name_trad="賈蓉", name_simp="贾蓉",
         aliases="賈蓉;蓉哥兒;蓉哥;小蓉大爺", exclusions="", notes=""),
    dict(character_id="jiaqiang", name_trad="賈薔", name_simp="贾蔷",
         aliases="賈薔;薔哥兒;薔哥", exclusions="", notes=""),
    dict(character_id="jiayun", name_trad="賈芸", name_simp="贾芸",
         aliases="賈芸;芸哥兒;芸哥", exclusions="", notes=""),
    dict(character_id="jiarui", name_trad="賈瑞", name_simp="贾瑞",
         aliases="賈瑞;瑞大爺", exclusions="", notes=""),
    dict(character_id="jialan", name_trad="賈蘭", name_simp="贾兰",
         aliases="賈蘭;蘭哥兒;蘭哥", exclusions="", notes=""),
    dict(character_id="jiajing", name_trad="賈敬", name_simp="贾敬",
         aliases="賈敬;敬老爺", exclusions="", notes=""),
    dict(character_id="yuanchun", name_trad="賈元春", name_simp="贾元春",
         aliases="賈元春;元春;元妃;賢德妃", exclusions="貴妃;娘娘",
         notes="「貴妃」可指吳貴妃，「娘娘」可指痘疹娘娘，均不收录"),
    dict(character_id="jiayucun", name_trad="賈雨村", name_simp="贾雨村",
         aliases="賈雨村;雨村;賈化", exclusions="", notes=""),
    dict(character_id="zhenshiyin", name_trad="甄士隱", name_simp="甄士隐",
         aliases="甄士隱;士隱", exclusions="", notes=""),
    dict(character_id="xuebaoqin", name_trad="薛寶琴", name_simp="薛宝琴",
         aliases="薛寶琴;寶琴;琴姑娘", exclusions="", notes="「琴」单字不收录"),
    dict(character_id="xingxiuyan", name_trad="邢岫煙", name_simp="邢岫烟",
         aliases="邢岫煙;岫煙", exclusions="", notes=""),
    dict(character_id="youerjie", name_trad="尤二姐", name_simp="尤二姐",
         aliases="尤二姐;尤二姐兒;二姐", exclusions="二姐姐",
         notes="「二姐姐」指迎春，已排除；「二姨」不收录"),
    dict(character_id="yousanjie", name_trad="尤三姐", name_simp="尤三姐",
         aliases="尤三姐;三姐", exclusions="三姐姐",
         notes="「三姐姐」指探春，已排除；「三姨」不收录"),
    dict(character_id="qinzhong", name_trad="秦鍾", name_simp="秦钟",
         aliases="秦鍾;秦鐘;鯨卿", exclusions="", notes="版本用字不一，鍾/鐘并收"),
    dict(character_id="xiajingui", name_trad="夏金桂", name_simp="夏金桂",
         aliases="夏金桂;金桂", exclusions="花如金桂",
         notes="「花如金桂」为花名描写，已排除"),
    dict(character_id="baochan", name_trad="寶蟾", name_simp="宝蟾",
         aliases="寶蟾", exclusions="", notes=""),
    dict(character_id="qiutong", name_trad="秋桐", name_simp="秋桐",
         aliases="秋桐", exclusions="", notes=""),
    # ---- 丫鬟与侍女 ----
    dict(character_id="xiaohong", name_trad="小紅", name_simp="小红",
         aliases="小紅;紅玉;林紅玉", exclusions="",
         notes="本名紅玉，因避寶玉諱改稱小紅"),
    dict(character_id="fangguan", name_trad="芳官", name_simp="芳官",
         aliases="芳官", exclusions="", notes=""),
    dict(character_id="lingguan", name_trad="齡官", name_simp="龄官",
         aliases="齡官", exclusions="", notes=""),
    dict(character_id="ouguan", name_trad="藕官", name_simp="藕官",
         aliases="藕官", exclusions="", notes=""),
    dict(character_id="siqi", name_trad="司棋", name_simp="司棋",
         aliases="司棋", exclusions="", notes=""),
    dict(character_id="yinger", name_trad="鶯兒", name_simp="莺儿",
         aliases="鶯兒;黃金鶯", exclusions="", notes=""),
    dict(character_id="xueyan", name_trad="雪雁", name_simp="雪雁",
         aliases="雪雁", exclusions="", notes=""),
    dict(character_id="sheyue", name_trad="麝月", name_simp="麝月",
         aliases="麝月", exclusions="", notes=""),
    dict(character_id="qiuwen", name_trad="秋紋", name_simp="秋纹",
         aliases="秋紋", exclusions="", notes=""),
    dict(character_id="liuwuer", name_trad="柳五兒", name_simp="柳五儿",
         aliases="柳五兒;五兒", exclusions="‘五兒’",
         notes="第21回「四兒五兒」为泛称，已排除"),
    dict(character_id="jinchuan", name_trad="金釧兒", name_simp="金钏儿",
         aliases="金釧兒;金釧", exclusions="",
         notes="「金釧」亦可能指饰物，逐处保留表层形式供抽查"),
    dict(character_id="yuchuan", name_trad="玉釧兒", name_simp="玉钏儿",
         aliases="玉釧兒;玉釧", exclusions="", notes=""),
    dict(character_id="caiyun", name_trad="彩雲", name_simp="彩云",
         aliases="彩雲", exclusions="彩雲易散",
         notes="「彩雲易散」为判词中的景物义，已排除；其余逐处保留表层形式供抽查"),
    dict(character_id="caixia", name_trad="彩霞", name_simp="彩霞",
         aliases="彩霞", exclusions="",
         notes="「彩霞」亦见于景物描写，逐处保留表层形式供抽查"),
    # ---- 管家与仆妇 ----
    dict(character_id="zhouruijia", name_trad="周瑞家的", name_simp="周瑞家的",
         aliases="周瑞家的;周瑞家", exclusions="",
         notes="周瑞之妻；「周瑞」单指其夫，不收录"),
    dict(character_id="wangshanbao", name_trad="王善保家的", name_simp="王善保家的",
         aliases="王善保家的;王善保家", exclusions="", notes=""),
    dict(character_id="linzhixiao", name_trad="林之孝家的", name_simp="林之孝家的",
         aliases="林之孝家的;林之孝家", exclusions="",
         notes="林之孝之妻；「林之孝」单指其夫，不收录"),
    dict(character_id="laida", name_trad="賴大", name_simp="赖大",
         aliases="賴大", exclusions="賴大家的;賴大奶奶",
         notes="「賴大家的」为其妻，已排除"),
    dict(character_id="limama", name_trad="李嬤嬤", name_simp="李嬷嬷",
         aliases="李嬤嬤;李奶奶", exclusions="",
         notes="寶玉乳母；与李貴（其子）分列"),
    # ---- 僧道、外人、仆役 ----
    dict(character_id="madapo", name_trad="馬道婆", name_simp="马道婆",
         aliases="馬道婆", exclusions="", notes=""),
    dict(character_id="baner", name_trad="板兒", name_simp="板儿",
         aliases="板兒", exclusions="", notes=""),
    dict(character_id="beijingwang", name_trad="北靜王", name_simp="北静王",
         aliases="北靜王;北靜郡王;水溶", exclusions="北靜王妃", notes=""),
    dict(character_id="fengziying", name_trad="馮紫英", name_simp="冯紫英",
         aliases="馮紫英", exclusions="", notes=""),
    dict(character_id="jiangyuhan", name_trad="蔣玉菡", name_simp="蒋玉菡",
         aliases="蔣玉菡;琪官", exclusions="", notes=""),
    dict(character_id="liuxianglian", name_trad="柳湘蓮", name_simp="柳湘莲",
         aliases="柳湘蓮;湘蓮;冷二郎", exclusions="",
         notes="「柳二郎」仅1见，不单列"),
    dict(character_id="zhanghua", name_trad="張華", name_simp="张华",
         aliases="張華", exclusions="", notes="尤二姐原聘；注意与同名典故区分"),
    dict(character_id="mingyan", name_trad="茗煙", name_simp="茗烟",
         aliases="茗煙;焙茗", exclusions="", notes="同一人前后异名"),
    dict(character_id="ligui", name_trad="李貴", name_simp="李贵",
         aliases="李貴", exclusions="", notes="李嬤嬤之子"),
    dict(character_id="xinger", name_trad="興兒", name_simp="兴儿",
         aliases="興兒", exclusions="", notes=""),
    dict(character_id="zhangdaoshi", name_trad="張道士", name_simp="张道士",
         aliases="張道士", exclusions="", notes=""),
    dict(character_id="wangtaiyi", name_trad="王太醫", name_simp="王太医",
         aliases="王太醫", exclusions="", notes=""),
    dict(character_id="zhineng", name_trad="智能兒", name_simp="智能儿",
         aliases="智能兒;智能", exclusions="", notes=""),
]

FIELDS = ["character_id", "name_trad", "name_simp", "aliases", "exclusions", "notes"]

core = read_csv(DATA / "characters.csv")
rows = [{k: r.get(k, "") for k in FIELDS} for r in core]
existing_ids = {r["character_id"] for r in rows}
for r in EXTENDED:
    if r["character_id"] in existing_ids:
        raise ValueError(f"重复 character_id: {r['character_id']}")
    rows.append({k: r[k] for k in FIELDS})

write_csv(WIDE / "characters_wide.csv", rows, FIELDS)
print("wide characters:", len(rows), "| core:", len(core), "| extended:", len(EXTENDED))
