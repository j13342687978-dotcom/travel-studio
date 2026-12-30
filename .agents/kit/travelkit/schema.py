"""片子.json、海报.json 的字段检查：名字写错、类型不对、漏填、占位没换，都用人话说清楚在哪、该怎么写。"""
from __future__ import annotations

import difflib
import re
import unicodedata

from .util import KitError

# 每个字段：（类型，应该写成什么样）
TEXT = ("text", "一句话")
NUM = ("num", "一个数字，不带单位")
POS = ("pos", "大于 0 的数字")
UNIT = ("unit", "0 到 1 之间的数字")
BOOL = ("bool", "true 或 false，不加引号")
FOCUS = ("focus", "[左右, 上下]，两个 0 到 1 的数，比如 [0.5, 0.4]")
TEXTS = ("texts", '["第一句", "第二句"]')
ANY = ("any", "")


def one(*v: str):
    return ("one", v)


SHOT = {"media": TEXT, "in": NUM, "speed": POS, "focus": FOCUS, "fit": one("cover", "blur"), "move": one("in", "out", "left", "right", "up", "down", "none"), "sound": UNIT,
        "stabilize": BOOL, "exact": BOOL, "look": ("look", '{"brightness": 0.04, "contrast": 1.05, "saturation": 1.1}'), "line": NUM}
SCENE = {**{k: v for k, v in SHOT.items() if k != "line"}, "shots": ("shots", '[{"media": "a.mp4"}, {"media": "b.mp4"}]'), "dur": POS, "beats": POS, "pause": NUM, "trans": one("cut", "fade"),
         "layout": one("full", "split", "paper"), "place": TEXT, "placePos": one("left", "right", "top"), "note": TEXT, "text": TEXT, "say": ("say", '一段话，或者 ["第一条，", "第二条。"]'), "head": TEXT, "card": ("card", ""), "source": TEXT,
         "end": BOOL, "lines": TEXTS, "cta": TEXT, "说明": ANY}
VOICE = {"engine": one("qwen3", "file", "silent"), "speaker": TEXT, "instruct": TEXT, "tempo": POS, "seed": NUM, "file": TEXT, "clean": BOOL, "model": TEXT}
MUSIC = {"file": TEXT, "in": NUM, "level": NUM}
COVER = {"scene": NUM, "at": NUM, "focus": FOCUS, "title": TEXTS, "en": TEXTS, "kicker": TEXT, "pos": one("top", "bottom"), "sizes": TEXTS}
BRAND = {k: ANY for k in ("name", "credit", "slogan", "logo", "logoOnDark", "licenseLabel", "license", "phone", "qr", "qrNote", "theme", "colors", "titleFont", "speaker", "loudness", "banned", "说明")}
VIDEO = {"说明": ANY, "template": one("mix", "voice", "photo", "guide"), "title": TEXTS, "kicker": TEXT, "column": TEXT, "titlePos": one("bottom", "center", "top"), "titleHold": POS,
         "pace": one("slow", "normal", "fast"), "music": ("music", '{"file": "歌.mp3", "in": 12.5}'), "snap": BOOL, "voice": ("voice", '{"engine": "qwen3", "speaker": "Serena"}'),
         "cover": ("cover", '{"scene": 3, "at": 0.8}'), "source": TEXT, "brand": ("brand", '{"theme": "手记"}'), "fps": ANY, "ratio": one("9:16"), "scenes": ("scenes", "[ 一场一项 ]")}

ROW = {"line": NUM}
CARDS = {
    "route": ({"stops": {"name": TEXT, "note": TEXT, "by": TEXT, **ROW}}, {"hint": BOOL}, ["name"]),
    "ways": ({"rows": {"name": TEXT, "time": TEXT, "price": TEXT, "last": TEXT, "best": one("time", "price", "last"), **ROW}}, {"cols": TEXTS}, ["name"]),
    "price": ({"rows": {"name": TEXT, "amount": ("money", "数字，或者「免费」"), "note": TEXT, **ROW}}, {"unit": TEXT, "total": ("total", '{"name": "一共大约"}，不要合计就写 false')}, ["name", "amount"]),
    "hours": ({"rows": {"name": TEXT, "open": ("clock", "09:00，或者「全天」"), "close": ("clock", "18:00"), "last": ("clock", "17:30"), "note": TEXT, **ROW}}, {"from": NUM, "to": NUM}, ["name", "open"]),
    "facts": ({"rows": {"n": TEXT, "unit": TEXT, "t": TEXT, **ROW}}, {}, ["n", "t"]),
    "day": ({"rows": {"time": TEXT, "t": TEXT, "d": TEXT, **ROW}}, {}, ["time", "t"]),
    "list": ({"rows": {"t": TEXT, "d": TEXT, **ROW}}, {}, ["t"]),
}

PHOTO = ("photo", '"照片.jpg"，或者 {"file": "海边.mp4", "at": 3.2}')
PRICE = {"amount": ("any", ""), "sign": TEXT, "unit": TEXT, "note": TEXT, "was": ("money", "数字"), "off": TEXT}
BASE = {"photo": PHOTO, "focus": FOCUS, "kicker": TEXT, "title": TEXTS, "sub": TEXT, "badge": TEXT, "source": TEXT}
POSTER = {
    "guide": {**BASE, "words": TEXTS, "big": TEXT, "pages": ("pages", '[{"head": "…", "card": {…}}]'), "cover": BOOL},
    "festival": {k: v for k, v in BASE.items() if k in ("photo", "focus", "title", "source")} | {"en": TEXTS, "date": TEXT, "lines": TEXTS, "layout": one("top", "bottom", "vertical"), "qr": BOOL},
    "social": {**{k: v for k, v in BASE.items() if k not in ("sub", "badge")}, "en": TEXTS, "pos": one("top", "bottom"), "back": PHOTO, "backFocus": FOCUS, "column": TEXT, "covers": TEXTS, "pages": ("pages", '[{"photo": "…", "head": "…", "points": ["…"]}]')},
}
ICONS = ("bed", "food", "bowl", "heart", "plane", "bus", "gift", "nobuy", "ok", "photo", "pin", "phone", "ship", "sun", "snow", "spa", "tent", "ticket", "group", "sim", "guide", "star", "camel", "wave", "no")
SPOT = {"photo": PHOTO, "focus": FOCUS, "t": TEXT, "d": TEXT}
# 旅行长图里能放的几种内容：{类型: (放条目的那一栏, 一条里能写什么, 必须写的, 最少几条, 另外能写的)}
HEAD = {"head": TEXT, "lead": TEXT}
PARTS = {
    "spots": ("photos", SPOT, ["photo", "t"], 2, HEAD),
    "cards": ("items", {**SPOT, "icon": one(*ICONS)}, ["t"], 2, HEAD),
    "strip": ("photos", {k: v for k, v in SPOT.items() if k != "d"}, ["photo"], 2, HEAD),
    "points": ("items", {"tag": TEXT, "t": TEXT}, ["t"], 1, HEAD),
    "days": ("items", {"t": TEXT, "d": TEXT, "photo": PHOTO, "focus": FOCUS, "items": ("items", '[{"time": "上午", "t": "…"}]'), "meals": TEXT, "stay": TEXT, "ride": TEXT}, ["t"], 1, {**HEAD, "from": NUM}),
    "prices": ("items", {"name": TEXT, "note": TEXT, "amount": ANY}, ["name", "amount"], 1, {**HEAD, "unit": TEXT}),
    "lists": ("cols", {"head": TEXT, "icon": one(*ICONS), "items": TEXTS}, ["head", "items"], 2, HEAD),
    "gift": ("items", None, [], 1, {**HEAD, "icon": one(*ICONS)}),
    "flights": ("items", {"way": TEXT, "day": TEXT, "no": TEXT, "from": TEXT, "to": TEXT, "dep": TEXT, "arr": TEXT}, ["from", "to", "dep", "arr"], 1, {"head": TEXT, "note": TEXT}),
}
POSTER["tour"] = {**{k: v for k, v in BASE.items() if k not in ("sub", "badge")}, "look": one("海岛", "喜庆", "大漠", "山水"), "titleArt": ("text", '"标题.png"，透明底'), "code": TEXT, "tags": TEXTS, "sticker": TEXTS, "gift": TEXTS, "route": TEXTS, "promo": TEXT,
                  "price": ("price", '{"amount": 2999, "unit": "元/人", "note": "两人平摊"}'), "dates": ("dates", '{"label": "日期", "items": ["1月9日", "1月16日"]}'), "badges": ("badges", '[{"icon": "nobuy", "t": "自由探索"}]'),
                  "sections": ("sections", '[{"type": "spots", "head": "必玩景点", "photos": [...]}]'), "end": TEXT, "qrNote": TEXT, "lanterns": BOOL, "versions": TEXTS, "sourceShort": TEXT}
SUBJECT = ("subject", "原图主体框 [左, 上, 右, 下]，从 0 到 1，左小于右、上小于下")
NOTE_SPOT = {"subject": SUBJECT, "photo": PHOTO, "focus": FOCUS, "t": TEXT, "d": TEXT}
NOTE_DAY = {"t": TEXT, "sub": TEXT, "stay": TEXT, "line": TEXT, "spots": ("items", '[{"photo": "…", "t": "…", "d": "…"}]'), "lines": TEXTS, "photos": BOOL, "page": BOOL}
POSTER["note"] = {"subject": SUBJECT, "look": one("晴空", "暖沙", "青山"), "photo": PHOTO, "focus": FOCUS, "back": PHOTO, "backFocus": FOCUS, "title": TEXTS, "en": TEXTS, "sub": TEXT, "time": TEXTS, "prices": ("prices", '[{"name": "人均花费", "amount": 4999}]'), "note": TEXT, "stops": TEXTS, "ride": one("飞机", "高铁", "大巴", "自驾", "轮船", "不画"),
                  "words": TEXTS, "points": ("points", '[{"t": "…", "d": ["…", "…"]}]'), "big": TEXT, "covers": TEXTS, "line": TEXT, "plan": ("plan", '"参考行程"，不要这一张就写 false'), "planTitle": TEXT, "days": ("days", '[{"t": "…", "spots": […]}]'), "source": TEXT, "sourceShort": TEXT}
for template in ("note", "social"):
    POSTER[template]["edition"] = one("画报", "经典")
POSTER["social"]["look"] = POSTER["note"]["look"]

COVER_SIZES = ("9:16", "3:4", "1:1", "4:3", "2.35:1")
PAGE = {"photo": PHOTO, "focus": FOCUS, "head": TEXT, "points": ("points", '["要点一", {"t": "要点二", "d": "补一句"}]'), "card": ("card", ""), "source": TEXT}


class Checker:
    def __init__(self):
        self.bad: list[str] = []
        self.warn: list[str] = []

    # ---- 一个值 ----
    def value(self, v, rule, where: str) -> None:
        kind, want = rule
        ok = True
        if kind == "text":
            ok = isinstance(v, (str, int, float)) and not isinstance(v, bool)
        elif kind == "num":
            ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        elif kind == "pos":
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0
        elif kind == "unit":
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1
        elif kind == "bool":
            ok = isinstance(v, bool)
        elif kind == "subject":
            ok = (isinstance(v, list) and len(v) == 4
                  and all(type(x) in (int, float) and 0 <= x <= 1 for x in v)
                  and v[0] < v[2] and v[1] < v[3])
        elif kind == "focus":
            ok = isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v)
            if ok and any(x > 1 or x < 0 for x in v):
                self.bad.append(f"{where}写的是 {v}，要在 0 到 1 之间" + ("，是不是写成百分数了？" if max(v) > 1 else ""))
        elif kind == "one":
            if v not in want:
                near = difflib.get_close_matches(str(v), want, 1, 0.65) if len(want) > 1 else []
                self.bad.append(f"{where}写的是「{v}」，只能写 {'、'.join(want)}" + (f"。是不是想写 {near[0]}？" if near else ""))
        elif kind == "texts":
            ok = isinstance(v, list) and all(isinstance(x, (str, int, float)) for x in v)
        elif kind == "say":
            ok = isinstance(v, str) or (isinstance(v, list) and all(isinstance(x, str) for x in v))
        elif kind == "money":
            if not (isinstance(v, (int, float)) and not isinstance(v, bool)) and not re.fullmatch(r"[\d,]+(\.\d+)?|免费|【.*】", str(v)):
                self.bad.append(f"{where}写的是「{v}」，合计算不了。只写数字，「约、起、元」写到名字或说明里")
        elif kind == "clock":
            t = str(v)
            if not re.fullmatch(r"\d{1,2}:\d{2}|全天|24 ?小时|【.*】", t):
                self.bad.append(f"{where}写的是「{v}」，要写成 {want}")
        elif kind == "look":
            ok = isinstance(v, dict) and all(k in ("brightness", "contrast", "saturation", "gamma") and isinstance(x, (int, float)) for k, x in v.items())
        elif kind == "photo":
            ok = v is None or isinstance(v, str) or (isinstance(v, dict) and isinstance(v.get("file"), str) and isinstance(v.get("at", 0), (int, float)))
        elif kind == "total":
            ok = v is False or isinstance(v, dict)
        if not ok:
            self.bad.append(f"{where}要写成：{want}。现在是 {str(v)[:40]}")

    # ---- 一组字段 ----
    def fields(self, d, rules: dict, where: str) -> bool:
        if not isinstance(d, dict):
            self.bad.append(f"{where}要用大括号包起来，里面是一个个字段。现在是 {str(d)[:40]}")
            return False
        for k, v in d.items():
            if k not in rules:
                near = difflib.get_close_matches(k, [x for x in rules if x.isascii()], 1, 0.6)
                self.bad.append(f"{where}里的「{k}」不认识" + (f"，是不是想写 {near[0]}？" if near else "。能写的有：" + "、".join(x for x in rules if x != "说明")))
            else:
                self.value(v, rules[k], f"{where}的 {k} ")
        return True

    def items(self, v, rules: dict, where: str, need: list[str] = (), least: int = 1) -> None:
        if not isinstance(v, list) or len(v) < least:
            self.bad.append(f"{where}要写成一个列表" + (f"，至少 {least} 项" if least else ""))
            return
        for i, x in enumerate(v, 1):
            if self.fields(x, rules, f"{where}第 {i} 项"):
                for k in need:
                    if x.get(k) in (None, ""):
                        self.bad.append(f"{where}第 {i} 项少了 {k}")

    def card(self, c, where: str) -> None:
        if not isinstance(c, dict) or c.get("type") not in CARDS:
            self.bad.append(f"{where}的卡片类型写的是「{c.get('type') if isinstance(c, dict) else c}」，只能写 {'、'.join(CARDS)}")
            return
        lists, extra, need = CARDS[c["type"]]
        key, row = next(iter(lists.items()))
        self.fields(c, {"type": ANY, key: ANY, "说明": ANY, **extra}, f"{where}的卡片")
        self.items(c.get(key), row, f"{where}的卡片 {key} ", need, 2 if c["type"] == "route" else 1)
        if isinstance(c.get("total"), dict):
            self.fields(c["total"], {"name": TEXT, "amount": ("money", ""), "note": TEXT}, f"{where}的合计")

    def done(self, name: str) -> None:
        if self.bad:
            raise KitError(f"{name} 有 {len(self.bad)} 处写得不对：\n" + "\n".join("  - " + x for x in self.bad), "照上面改 " + name + "，改完再跑")


def _clock(c) -> None:
    """时间里的中文冒号换成英文的。"""
    for r in (c.get("rows") or []) if isinstance(c, dict) and c.get("type") == "hours" else []:
        if isinstance(r, dict):
            for k in ("open", "close", "last"):
                if isinstance(r.get(k), str):
                    r[k] = r[k].replace("：", ":").strip()


def _texts(d: dict, *keys: str) -> None:
    for k in keys:
        if isinstance(d.get(k), (str, int, float)) and not isinstance(d.get(k), bool):
            d[k] = [str(d[k])]


def video(spec: dict) -> dict:
    """先把一看就懂的简写补成完整写法，再逐项检查。"""
    if isinstance(spec.get("music"), str):
        spec["music"] = {"file": spec["music"]}
    if isinstance(spec.get("brand"), str):
        spec["brand"] = {"name": spec["brand"]}
    if isinstance(spec.get("column"), str):
        spec["column"] = spec["column"].replace("**", "")
    _texts(spec, "title")
    c = Checker()
    c.fields(spec, VIDEO, "整条片")
    for k, rules in (("music", MUSIC), ("voice", VOICE), ("cover", COVER), ("brand", BRAND)):
        if spec.get(k):
            if k == "cover" and isinstance(spec[k], dict):
                _texts(spec[k], "title", "en")
            c.fields(spec[k], rules, k)
    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        c.bad.append("scenes（每一场的内容）还没写")
        scenes = []
    for i, s in enumerate(scenes, 1):
        w = f"第 {i} 场"
        if not isinstance(s, dict):
            c.bad.append(f"{w}要用大括号包起来")
            continue
        _texts(s, "lines")
        if isinstance(s.get("shots"), list):
            s["shots"] = [{"media": x} if isinstance(x, str) else x for x in s["shots"]]
        c.fields(s, SCENE, w)
        if "shots" in s:
            c.items(s["shots"], SHOT, f"{w}的 shots ", ["media"])
        if "card" in s:
            _clock(s["card"])
            c.card(s["card"], w)
        if any(k not in SCENE for k in s):
            continue  # 名字写错的先改名字
        if not any(s.get(k) for k in ("media", "shots", "card", "text", "head", "lines", "say")):
            c.bad.append(f"{w}什么都没有：没有画面，也没有字和卡片")
        elif not any(s.get(k) for k in ("media", "shots", "card", "head")) and not s.get("end"):
            c.bad.append(f"{w}没有画面，出来会是一整页空白底。加上 media，或者改成卡片")
    if isinstance(spec.get("cover"), dict) and isinstance(spec["cover"].get("scene"), int) and not 1 <= spec["cover"]["scene"] <= len(scenes):
        c.bad.append(f"cover 的 scene 写的是 {spec['cover']['scene']}，一共只有 {len(scenes)} 场")
    if isinstance(spec.get("cover"), dict) and isinstance(spec["cover"].get("sizes"), list):
        c.bad += [f"cover 的 sizes 里「{r}」不认识，能写 {'、'.join(COVER_SIZES)}" for r in spec["cover"]["sizes"] if r not in COVER_SIZES]
    c.done("片子.json")
    return spec


def _tidy(d: dict) -> None:
    """把一看就懂的写法收拾整齐：空的贴纸当没写，全角数字换半角，不支持强调的地方去掉星号。"""
    for k in ("sticker", "gift", "route", "tags", "versions", "en", "time", "stops", "words", "covers"):
        if isinstance(d.get(k), list):
            d[k] = [x for x in d[k] if not isinstance(x, str) or x.strip()]
            if not d[k]:
                del d[k]
    half = lambda v: unicodedata.normalize("NFKC", v) if isinstance(v, str) else v
    if isinstance(d.get("price"), dict):
        d["price"] = {k: half(v) if k in ("amount", "was") else v for k, v in d["price"].items()}
    tables = [d.get("prices")] + [s.get("items") for s in d.get("sections") or [] if isinstance(s, dict) and s.get("type") == "prices"]
    for x in (x for t in tables if isinstance(t, list) for x in t):
        if isinstance(x, dict) and "amount" in x:
            x["amount"] = half(x["amount"])
    if isinstance(d.get("column"), str):
        d["column"] = d["column"].replace("**", "")
    if isinstance(d.get("dates"), dict) and isinstance(d["dates"].get("items"), list):
        d["dates"]["items"] = [half(x) if re.fullmatch(r"[\d０-９]+月[\d０-９]+[日号]?", str(x).strip()) else x for x in d["dates"]["items"]]


def _plain(d: dict) -> None:
    """旅行海报的标题、圆贴、小方框这些地方不能变强调色，星号去掉，免得原样印出来。"""
    strip = lambda v: v.replace("**", "") if isinstance(v, str) else [strip(x) for x in v] if isinstance(v, list) else v
    for k in ("title", "kicker", "tags", "code", "sticker", "gift", "promo", "end"):
        if k in d:
            d[k] = strip(d[k])
    if isinstance(d.get("price"), dict):
        d["price"] = {k: strip(v) if k in ("unit", "off", "sign") else v for k, v in d["price"].items()}
    for x in d.get("badges") or []:
        if isinstance(x, dict) and "t" in x:
            x["t"] = strip(x["t"])
    for s in d.get("sections") or []:
        if not isinstance(s, dict):
            continue
        for x in (s.get("photos") or s.get("cols") or (s.get("items") if s.get("type") == "cards" else None) or []):
            if isinstance(x, dict):
                for k in ("t", "head"):
                    if k in x:
                        x[k] = strip(x[k])
        if s.get("type") == "gift" and "head" in s:
            s["head"] = strip(s["head"])


def _tour(d: dict, c: Checker) -> None:
    if not [x for x in d.get("title") or [] if str(x).strip()]:
        c.bad.append("title 还没写。写成 [\"泰好玩\", \"普吉岛\"] 这样，就算用了标题图也要写")
    for v in d.get("versions") or []:
        if v not in ("长图", "朋友圈版"):
            c.bad.append(f"versions 里的「{v}」不认识，能写 长图、朋友圈版")
    if d.get("badges"):
        c.items(d["badges"], {"icon": one(*ICONS), "t": TEXT}, "badges ", ["t"])
    if not isinstance(d.get("sections"), list) or not d["sections"]:
        c.bad.append("sections（下半张的内容）还没写，至少要有一组景点")
        return
    for i, s in enumerate(d["sections"], 1):
        w = f"sections 第 {i} 块"
        if not isinstance(s, dict) or s.get("type") not in PARTS:
            c.bad.append(f"{w}的 type 写的是「{s.get('type') if isinstance(s, dict) else s}」，只能写 {'、'.join(PARTS)}")
            continue
        key, row, must, least, extra = PARTS[s["type"]]
        c.fields(s, {"type": ANY, key: ANY, "说明": ANY, **extra}, w)
        for x in s.get(key) or []:
            if isinstance(x, dict):
                _texts(x, "items")
        if row is None:
            c.value(s.get(key), TEXTS, f"{w}的 {key} ")
            if s.get(key) == []:
                c.bad.append(f"{w}的 {key} 是空的，写上送什么，或者整块删掉")
        else:
            c.items(s.get(key), row, f"{w}的 {key} ", must, least)
            if s["type"] == "cards" and isinstance(s.get(key), list) and len(s[key]) == 1:
                c.bad[-1] = f"{w}只剩一张卡，摆不开。整块删掉，照片放进 spots 或 strip，字写进 lists"
            if s["type"] == "lists" and isinstance(s.get(key), list) and len(s[key]) > 2:
                c.bad.append(f"{w}一排只放得下两栏，现在有 {len(s[key])} 栏，拆成两块")
            if s["type"] == "days":
                for n, day in enumerate(s.get(key) or [], 1):
                    if isinstance(day, dict) and day.get("items"):
                        c.items(day["items"], {"time": TEXT, "t": TEXT, "d": TEXT}, f"{w}第 {n} 天的 items ", ["t"])
        if s["type"] == "gift" and not s.get("head"):
            c.bad.append(f"{w}要写 head，比如「+300 元升级大礼包」")
        if s["type"] == "cards" and isinstance(s.get(key), list) and len(s[key]) > 3:
            c.bad.append(f"{w}一排最多放 3 张卡片，现在有 {len(s[key])} 张，拆成两块")


def _note(d: dict, c: Checker) -> None:
    for v in d.get("covers") or []:
        if v not in ("路线", "亮点", "价格", "卖点"):
            c.bad.append(f"covers 里的「{v}」不认识，小红书套图能写 路线、亮点")
    if d.get("prices"):
        c.items(d["prices"], {"name": TEXT, "amount": ANY, "unit": TEXT}, "prices ", ["amount"])
        if isinstance(d["prices"], list) and len(d["prices"]) > 2:
            c.bad.append(f"封面上最多放两个价格，现在有 {len(d['prices'])} 个，别的写进 note")
    if d.get("points"):
        for x in d["points"]:
            if isinstance(x, dict):
                _texts(x, "d")
        c.items(d["points"], {"t": TEXT, "d": TEXTS}, "points ", ["t"])
    if isinstance(d.get("stops"), list) and len(d["stops"]) > 7:
        c.bad.append(f"路线小图最多 7 站，现在有 {len(d['stops'])} 站，留要紧的")
    days = d["days"] if isinstance(d.get("days"), list) else []
    for x in days:
        if isinstance(x, dict):
            _texts(x, "lines")
    c.items(d.get("days") or [], NOTE_DAY, "days ", ["t"], 0)
    for i, x in enumerate(days, 1):
        if isinstance(x, dict):
            if x.get("spots"):
                c.items(x["spots"], NOTE_SPOT, f"第 {i} 天的 spots ", ["t"])


def poster(spec: dict, names: dict) -> dict:
    t = spec.get("template")
    if t not in names:
        raise KitError(f"海报.json 的 template 写的是「{t}」", "只能写 " + "、".join(f"{k}（{v}）" for k, v in names.items()))
    c = Checker()
    sizes = ("3:4", "9:16") if t == "festival" else None
    c.fields(spec, {"说明": ANY, "template": ANY, "size": one(*sizes) if sizes else ANY, "brand": ("any", ""), "data": ANY}, "海报.json ")
    if spec.get("brand"):
        c.fields(spec["brand"], BRAND, "brand")
    d = spec.get("data")
    if not isinstance(d, dict):
        c.bad.append("data（海报的内容）还没写")
        c.done("海报.json")
    _texts(d, "title", "lines", "points", "covers", "sticker", "gift", "route", "tags", "en", "time", "stops", "words", "versions")
    if isinstance(d.get("dates"), list):
        d["dates"] = {"label": "日期" if t == "tour" else "出发", "items": d["dates"]}
    _tidy(d)
    if t == "tour":
        _plain(d)
    c.fields(d, POSTER[t], "data")
    for k, rules in (("dates", {"label": TEXT, "items": TEXTS}), ("price", PRICE)):
        if d.get(k):
            c.fields(d[k], rules, k)
    if t != "tour" and "title" in d and not [x for x in d["title"] or [] if str(x).replace("*", "").strip()]:
        c.bad.append("title 是空的，写上标题")
    if t == "tour":
        _tour(d, c)
    if t == "note":
        _note(d, c)
    if t in ("guide", "social") and (t == "guide" or d.get("pages")):
        c.items(d.get("pages"), PAGE, "pages ", ["head"])
        for i, x in enumerate(d.get("pages") or [], 1):
            if not isinstance(x, dict):
                continue
            if x.get("card"):
                _clock(x["card"])
                c.card(x["card"], f"第 {i} 页")
            elif t == "guide":
                c.bad.append(f"第 {i} 页没有卡片（card）")
            elif not x.get("points"):
                c.bad.append(f"第 {i} 页没有要点（points），也没有卡片")
    for r in d.get("covers") or []:
        if t == "social" and r not in COVER_SIZES:
            c.bad.append(f"covers 里的「{r}」不认识，能写 {'、'.join(COVER_SIZES)}")
    c.done("海报.json")
    return spec
