"""海报：读 海报.json，排版、出图、检查。视频的封面也走这里。"""
from __future__ import annotations

import io
from html import escape
from urllib.parse import quote
import json
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from . import brand as brand_mod
from . import media, schema
from .align import on_screen
from .browser import chrome
from .check import contrast_issues, overlaps
from .timeline import Report, check_words
from .scan import rights
from .util import KitError, blank, digest, load_json, need_outside, ok, resolve, say, shelve, stamp, warn

SPEC = "海报.json"
TEMPLATES = {"note": "小红书套图", "tour": "旅行长图", "guide": "攻略（一套几张）", "festival": "节日活动", "social": "封面和社媒配图"}
NEED = {"note": ["title", "photo"], "tour": ["title", "photo", "sections"], "guide": ["title", "photo", "pages"], "festival": ["title", "photo"], "social": ["title", "photo"]}
MINE = "这次出的图.json"  # 记着上次出了哪几张，下次只换这几张，别的一律不碰


def _tone(im) -> dict:
    """大图的小色表：16×16 格，每格的颜色和花不花。网页照它给字底下罩色，颜色从照片自己身上取。"""
    from PIL import Image

    g = np.asarray(im.convert("L").resize((64, 64), Image.BOX)).astype(np.float32)  # 缩到 64 格再量：沙纹、雪粒会抹平，楼、人、船、灯光还在
    edge = np.zeros_like(g)
    edge[:, 1:] += np.abs(np.diff(g, axis=1))
    edge[1:] += np.abs(np.diff(g, axis=0))
    return {"tone": np.asarray(im.convert("RGB").resize((16, 16), Image.BOX)).reshape(-1, 3).tolist(), "busy": [round(float(x), 1) for x in edge.reshape(16, 4, 16, 4).mean(axis=(1, 3)).ravel()]}


def _photos(project: Path, v, cache: Path, small: list[str], used: list[str], least: int = 1080):
    """把 photo 字段换成处理好的图片地址；视频文件也行，会取其中一帧（写成 {"file": "a.mp4", "at": 3}）。"""
    if isinstance(v, list):
        return [_photos(project, x, cache, small, used, least) for x in v]
    if not isinstance(v, dict):
        return v
    out = {}
    for k, x in v.items():
        if k == "titleArt":
            if x and "【" not in str(x):
                p = resolve(project, x)
                used.append(str(p))
                out[k] = _title_art(p, cache)
            continue
        if k not in ("photo", "back"):
            out[k] = _photos(project, x, cache, small, used, 380 if k == "sections" else 600 if k in ("days", "pages") else least)  # 小图用不着那么大
            continue
        if not x or blank(x):
            out[k] = None
            continue
        src, at = (x["file"], float(x.get("at", 0.5))) if isinstance(x, dict) else (x, 0.5)
        p = resolve(project, src)
        used.append(str(p))
        if media.kind_of(p) == "video":
            from PIL import Image

            info = media.probe(p)
            if info["kind"] != "video":
                raise KitError(f"「{p.name}」只有声音，没有画面", "换一条视频或照片")
            still = cache / f"still_{digest(stamp(p), at)}.jpg"
            if not still.exists():
                cache.mkdir(parents=True, exist_ok=True)
                Image.fromarray(media.grab(p, at, min(2160, info["w"]))).save(still, quality=94, subsampling=0)
            p = still
        ready = media.photo_ready(p, cache, 2600)
        from PIL import Image

        pic = Image.open(ready)
        w, h = pic.size
        if min(w, h) < least:
            small.append(f"{Path(src).name} 只有 {w}×{h}，放大会糊，换张大的（{'主图短边至少 1080，1500 以上最好' if least == 1080 else f'短边至少 {least}'}）")
        out[k] = {"uri": ready.as_uri(), "w": w, "h": h, **(_tone(pic) if least == 1080 else {})}
        if k == "back":
            out[k]["foot"] = round(float(np.asarray(pic.convert("L").crop((round(w * 0.3), round(h * 0.88), round(w * 0.7), h)).resize((8, 4))).mean()) / 255, 2)
    return out


def _title_art(p: Path, cache: Path) -> dict:
    """标题美术字：要透明底的 PNG 或 WebP。四周的空白裁掉，好让字占满。"""
    from PIL import Image

    try:
        im = Image.open(p)
        im.load()
    except OSError:
        raise KitError(f"「{p.name}」打不开，多半没存完整", "让生图工具重新存一次，存成 PNG") from None
    if im.mode == "P" and "transparency" in im.info:  # 压缩网站常把透明图存成调色板格式
        im = im.convert("RGBA")
    if im.mode not in ("RGBA", "LA") or im.getchannel("A").getextrema()[0] > 20:
        raise KitError(f"「{p.name}」不是透明底，贴上去会带一块底色", "让生图工具重新出一张「背景透明的 PNG，只有字」")
    im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    if not box:
        raise KitError(f"「{p.name}」里什么都没有", "重新生成标题图")
    im = im.crop(box)
    if im.width > 2000:
        im = im.resize((2000, round(im.height * 2000 / im.width)), Image.LANCZOS)
    out = cache / f"title_{digest(stamp(p))}.png"
    if not out.exists():
        cache.mkdir(parents=True, exist_ok=True)
        im.save(out)
    return {"uri": out.as_uri(), "w": im.width, "h": im.height, "free": _free_spot(im)}


def _free_spot(im) -> list[float]:
    """标题字旁边哪里空着、能贴一个圆贴纸。返回圆心在标题图里的位置，0 到 1，可以超出一点。"""
    w = 186
    h = max(20, round(im.height * w / im.width))
    a = np.asarray(im.getchannel("A").resize((w, h))).astype(np.float32) / 255
    r = 21  # 贴纸半径，按标题排出来 930 宽、贴纸 206 宽折算
    pad = np.pad(a, r * 3)
    yy, xx = np.mgrid[-r : r + 1, -r : r + 1]
    disk = (xx**2 + yy**2 <= r * r).astype(np.float32)
    best = (1e9, 0.97, 0.04)
    for cx in range(8, w + 8, 4):
        for cy in range(19, h + 25, 4):  # 再往上会撞到顶上那一条；往下可以挂在胶囊条两头
            if cy > h - 8 and 0.05 * w < cx < 0.95 * w:
                continue  # 标题正下方是胶囊条的位置
            y, x = cy + r * 3, cx + r * 3
            hit = float((pad[y - r : y + r + 1, x - r : x + r + 1] * disk).sum() / disk.sum())
            away = min(cx, abs(w - cx)) / w  # 靠两边更好
            cost = hit * 40 + away * 0.8 + (0.1 if cx < w / 2 else 0)
            if cost < best[0]:
                best = (cost, cx / w, cy / h)
    return [round(best[1], 3), round(best[2], 3)]


def _shoot(pg, p: dict, scale: int) -> np.ndarray:
    """截一张。太高的分段截再拼，单张超过约 16000 像素浏览器会出错。"""
    from PIL import Image

    step, parts = 6000 // scale * 1, []
    y = 0
    while y < p["h"]:
        h = min(step, p["h"] - y)
        parts.append(np.asarray(Image.open(io.BytesIO(pg.png({"x": p["x"], "y": p["y"] + y, "width": p["w"], "height": h}, scale))).convert("RGB")))
        y += h
    return np.concatenate(parts, axis=0)


def draw(template: str, data: dict, b: dict, size: str, out: Path, *, slots: bool = False, scale: int = 2, png: bool = True) -> tuple[list[Path], list[str], list[str]]:
    """返回（出的图，必须改的，看一下的）。"""
    from PIL import Image

    uri = lambda p: Path(p).as_uri() if p else ""
    slim = {k: b.get(k, "") for k in ("name", "credit", "slogan", "license", "licenseLabel", "phone", "qrNote")}
    slim.update({k: uri(b.get(k)) for k in ("logo", "logoOnDark", "qr")})
    out.mkdir(parents=True, exist_ok=True)
    with chrome(1500, 1000, 1) as pg:
        pg.open("poster.html", brand_mod.css(b))
        r = pg.call("(d) => kit.build(d)", json.loads(json.dumps({"template": template, "data": data, "brand": slim, "size": size, "slots": slots})))
        pics = [_shoot(pg, p, scale) for p in r["pages"]]
        texts = pg.call("() => kit.texts()")
        pg.call("() => kit.ghost(true)")
        found = list(r["issues"])
        for p in r["pages"]:
            back = _shoot(pg, p, 1)
            mine = [{**t, "x": t["x"] - p["x"], "y": t["y"] - p["y"]} for t in texts if p["x"] <= t["x"] < p["x"] + p["w"] and p["y"] <= t["y"] < p["y"] + p["h"]]
            found += [f"✗{p['name']}：{x}" for x in overlaps(mine)] + [f"✗{p['name']}：{x[1:]}" if x[0] == "✗" else f"{p['name']}：{x}" for x in contrast_issues(mine, back, "挪一下照片的 focus、换一张照片，或者去掉这一句")]
    files = []
    for p, a in zip(r["pages"], pics):
        name = re.sub(r'[\\/:*?"<>|\s]+', "", p["name"].replace("**", ""))
        im = Image.fromarray(a)
        if png:
            im.save(out / f"{name}.png")
        im.save(out / f"{name}.jpg", quality=92, subsampling=0)
        files.append(out / f"{name}.jpg")
    return files, [x[1:] for x in found if x.startswith("✗")], [x for x in found if not x.startswith("✗")]


def _facts(spec: dict, d: dict, b: dict, rep: Report) -> None:
    """要紧但机器看不懂对错的，提醒人补上。"""
    t = spec["template"]
    if t == "note" and d.get("prices") and not d.get("note"):
        rep.warn.append("写了花费，建议注明币种、人数和统计范围")
    if t == "tour" and d.get("price"):
        price = d["price"]
        if not str(price.get("amount", "")).strip():
            rep.bad.append("请填写金额，或移除 price")
        if not price.get("note"):
            rep.warn.append("请区分预算和实付，注明人数和统计范围")
    if t == "festival" and d.get("qr") and not b.get("qr"):
        rep.warn.append("写了 \"qr\": true，但 个性化设置/设置.json 的 qr 还空着，图上没有二维码")
    rep.warn += brand_mod.images(b)
    if t == "social" and d.get("source") and not d.get("pages"):
        rep.warn.append("封面上不画出处。用了要署名的照片，发布时把作者写进描述里")
    if t == "guide" and not d.get("source"):
        rep.warn.append("攻略没写 source：时间、票价是哪里查的、哪天查的")


def _fine(v) -> str:
    """图上说明出处的小字，全部连起来。"""
    if isinstance(v, list):
        return " ".join(_fine(x) for x in v)
    return " ".join(str(x) if k in ("source", "sourceShort") else _fine(x) for k, x in v.items()) if isinstance(v, dict) else ""


def _empty(v, where: str = "") -> list[str]:
    """哪几处照片还空着。"""
    if isinstance(v, list):
        return [x for i, y in enumerate(v, 1) for x in _empty(y, f"{where}第 {i} 项")]
    if not isinstance(v, dict):
        return []
    out = []
    for k, x in v.items():
        if k == "back" and x and blank(x["file"] if isinstance(x, dict) else x):
            out.append("底图（back）还是【】，放一张进来；没有就把 back 这一行删掉，会用一张浅色渐变垫着")
        elif k == "photo" and (not x or blank(x["file"] if isinstance(x, dict) else x)):
            out.append(f"{where}的照片还没放" if where else "主图还没放")
        elif k not in ("photo", "back"):
            out += _empty(x, {"days": "每日行程", "pages": "图文页", "sections": "下半张", "photos": where + "照片", "items": where + "条目"}.get(k, where))
    return out


def _swap(project: Path, fresh: Path, files: list[Path]) -> list[Path]:
    """新图都画好了才换：同名的旧图先挪进 成品/旧版，不直接删。用户自己放的、改了名的都不碰。"""
    out = project / "成品"
    out.mkdir(exist_ok=True)
    book = project / "缓存" / MINE
    last = json.loads(book.read_text(encoding="utf-8")) if book.exists() else []
    new = sorted(p.name for p in fresh.iterdir())
    shelve(out, [*last, *new])
    for n in new:
        shutil.move(fresh / n, out / n)
    book.parent.mkdir(parents=True, exist_ok=True)
    book.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
    return [out / p.name for p in files]


def mobile_preview(project: Path, files: list[Path]) -> Path:
    """用相对路径展示本次实际交付的 JPG，保留原图供放大核对。"""
    path = project / "检查" / "套图预览.html"
    path.parent.mkdir(exist_ok=True)
    cards = []
    for i, pic in enumerate(files, 1):
        src = "../" + quote(pic.relative_to(project).as_posix())
        caption = escape(pic.stem.replace("_", " · "))
        cards.append(f'<figure><a href="{src}"><img loading="lazy" width="1080" height="1440" '
                     f'src="{src}" alt="{caption}"></a><figcaption>{i:02} / {len(files):02}　{caption}</figcaption></figure>')
    path.write_text("""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>套图预览</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf2f4;color:#153749;text-align:center;font:15px system-ui}
header{padding:24px 0 8px}h1{font-size:22px;margin:0 0 8px}
input{position:absolute;opacity:0}label{display:inline-block;padding:9px 20px;background:#fff;cursor:pointer}
input:checked+label{background:#145570;color:white}input:focus-visible+label{outline:3px solid orange}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),390px));justify-content:center;
gap:24px 14px;margin:22px auto 48px;padding:0 8px;max-width:1250px}
#feed:checked~main{display:block;max-width:406px}figure{margin:0 auto 16px;width:100%}
img{width:100%;height:auto;display:block}figcaption{padding:8px 0;font-size:13px}
</style><header><h1>套图预览</h1>点开图片查看原图</header>
<input type="radio" name="mode" id="all" checked><label for="all">整套对照</label>
<input type="radio" name="mode" id="feed"><label for="feed">手机宽度</label>
<main>""" + "".join(cards) + "</main></html>", encoding="utf-8")
    return path


def make(project: Path, slots: bool = False) -> list[Path]:
    """slots 是看空白版式：没填的地方画成虚线框，图存到「检查」，不进「成品」。"""
    spec = on_screen(schema.poster(load_json(project / SPEC), TEMPLATES))
    t, d = spec["template"], spec["data"]
    for k in NEED[t]:
        if k not in d:
            raise KitError(f"海报.json 的 data 里缺 {k}")
    need_outside("要启动电脑上的 Chrome")
    b = brand_mod.load(spec)
    rep = Report()
    texts: list[tuple[str, str]] = []

    def walk(v, where=""):
        if isinstance(v, (str, int, float)) and not isinstance(v, bool):
            texts.append((where or "海报", str(v)))
        elif isinstance(v, list):
            [walk(x, where) for x in v]
        elif isinstance(v, dict):
            [walk(x, where) for k, x in v.items() if k not in ("photo", "back", "titleArt", "type", "look", "icon", "layout", "pos", "focus", "subject", "backFocus", "covers", "best", "hint") and not (k in ("from", "to") and not isinstance(x, str))]

    walk(d)
    check_words(texts + [("口号", b.get("slogan") or "")], b, rep, final=not slots)
    if not slots:
        rep.bad += _empty(d)
        if t == "social":
            rep.bad += [f"图文页第 {i} 项没写 photo，出来会是一块空框。放一张照片；不想放照片的用 guide 模板" for i, p in enumerate(d.get("pages") or [], 1) if "photo" not in p]
        _facts(spec, d, b, rep)
    small: list[str] = []
    used: list[str] = []
    ready = _photos(project, d, project / "缓存", small, used)
    if t == "tour":  # 同一张照片反复用，看的人会觉得没东西可看；视频里取的不同秒数算不同的照片
        seen: Counter = Counter()

        def count(v) -> None:
            if isinstance(v, list):
                [count(x) for x in v]
            elif isinstance(v, dict):
                if v.get("photo") and not blank(v["photo"]["file"] if isinstance(v["photo"], dict) else v["photo"]):
                    x = v["photo"]
                    seen[(str(resolve(project, x["file"] if isinstance(x, dict) else x)), x.get("at", 0.5) if isinstance(x, dict) else 0)] += 1
                [count(x) for k, x in v.items() if k != "photo"]

        count(d)
        top = d.get("photo")
        main = str(resolve(project, top["file"] if isinstance(top, dict) else top)) if top and not blank(top["file"] if isinstance(top, dict) else top) else ""
        for (f, _), n in seen.items():
            if n > 1:
                rep.warn.append(f"「{Path(f).name}」是主图，下面又用了一次，换一张没露过脸的" if f == main and n == 2 else f"「{Path(f).name}」用了 {n} 次，换几张不一样的；名字也要和照片对得上")
    must, soft = rights(project, used, " ".join(x for _, x in texts), "" if t == "social" and not d.get("pages") else "图", _fine(d))
    if d.get("sourceShort"):  # 小红书封面、朋友圈版用的是这句短的：那几张照片要署名、是 AI 画的，这句里也得有
        faces = [d.get("photo")] + ([x.get("photo") for s in d.get("sections") or [] for x in s.get("photos") or (s.get("items") if s.get("type") == "cards" else None) or [] if isinstance(x, dict)][:4] if t == "tour" else [])
        first = [str(resolve(project, x["file"] if isinstance(x, dict) else x)) for x in faces if x and not blank(x["file"] if isinstance(x, dict) else x)]
        soft += [("朋友圈版" if t == "tour" else "封面") + "上的小字（sourceShort）漏了：" + x.replace("成品里没写", "这句里没写").replace('"source"', '"sourceShort"').replace("source 里加", "sourceShort 里加") for x in rights(project, first, str(d["sourceShort"]), "那张图")[0]]
    rep.bad += must if not slots else []
    rep.warn += soft if not slots else []
    if rep.bad and not slots:
        for x in dict.fromkeys(rep.bad):
            say("✗ " + x)
        for x in dict.fromkeys(rep.warn):
            warn(x)
        raise KitError("上面打 ✗ 的要先改好，才能出图", "只想看版式的话加 --slots，图会存到「检查」里")
    with tempfile.TemporaryDirectory() as tmp:
        files, broken, found = draw(t, ready, b, spec.get("size", "3:4"), Path(tmp), slots=slots)
        if slots or broken:
            (project / "检查").mkdir(exist_ok=True)
            shown = []
            for f in files:
                shown.append(project / "检查" / f"{'空白版式' if slots else '没过'}_{f.name}")
                shutil.move(f, shown[-1])
            files = shown
        else:
            files = _swap(project, Path(tmp), files)
            for p in (project / "检查").glob("没过_*"):  # 改好了，上次没过的那几张就不留了，免得看错
                p.unlink()
    for x in broken if not slots else []:  # 看空白版式时，占位的字本来就放不下，不用报
        say("✗ " + x)
    soft = list(dict.fromkeys(rep.warn + small + found + brand_mod.color_warnings(b)))
    for x in soft if not slots else []:
        warn(x)
    for f in files:
        ok(str(f))
    if t == "note" and not slots and not broken:
        ok(f"套图预览 {mobile_preview(project, files)}")
    if slots:
        return files
    lines = ["# 检查结果", ""] + [f"- 必须改：{x}" for x in broken] + [f"- 看一下：{x}" for x in soft] + (["- 自动检查没发现问题"] if not broken and not soft else [])
    lines += ["", "## 要人看的", "", "- 缩到手机宽度看一遍，再按原大小放大看一遍", "- 每个数字、日期、价格和出处逐个对过", "- 确认未露出订单号、住址及私人联系方式", "- 照片有没有授权，有没有认得出来的人、别家的标志和车牌", "- 用了 AI 画的图，发布时要在平台里声明"]
    (project / "检查").mkdir(exist_ok=True)
    (project / "检查" / "检查结果.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if broken:
        raise KitError("上面打 ✗ 的要先改好。这一版放在「检查」里，没进「成品」")
    return files


def covers(project: Path, tl: dict, out: Path) -> list[Path]:
    """视频封面：从片子里取一帧没有字的画面，配上标题，出竖版和 3:4 两张。先画在 out 里，片子检查过了再换进「成品」。"""
    from PIL import Image

    from . import cut

    c = tl["spec"].get("cover") or {}
    shots = [s for s in tl["shots"] if s["kind"] != "paper"]
    if not shots or not (tl["title"] or c.get("title")):
        tl["warn"].append("没出封面：" + ("全片没有实拍画面" if not shots else "片子没写标题"))
        return []
    sh = next((s for s in shots if s["scene"] == int(c.get("scene", 0)) - 1), None) if c.get("scene") else None
    if c.get("scene") and not sh:
        tl["warn"].append(f"第 {c['scene']} 场没有实拍画面，封面改用别的场")
    grab = lambda s: cut.still(tl, {**s, "view": (0, 0, tl["w"], tl["h"])}, min(s["ef"] - 1, s["sf"] + round(float(c.get("at", 0.4)) * tl["fps"])))
    if not sh:  # 没指定就每场取一帧，挑放字的那半截最干净、又不太暗的
        first = list({s["scene"]: s for s in reversed(shots)}.values())[::-1]
        low = c.get("pos") == "bottom"
        tall = 0.068 * len(c.get("en") or []) + 0.115 * len(c.get("title") or (tl["title"] or {}).get("lines", [])) + 0.05  # 字一共占多高

        def mess(s: dict) -> float:
            a = np.asarray(Image.fromarray(grab(s)).convert("L").resize((54, 96), Image.BOX)).astype(np.float32)
            t = a[80 - round(96 * tall) : 80] if low else a[14 : 14 + round(96 * tall)]  # 标题在竖版封面里占的那一段
            rows = [float(np.abs(np.diff(x, axis=0)).mean() + np.abs(np.diff(x, axis=1)).mean()) for x in np.array_split(t, 4)]
            return sum(rows) / 4 + max(rows) * 0.5 + max(0.0, 110 - float(a.mean())) * 0.2 + first.index(s) * 0.1  # 哪一行字撞上楼和船都不行；太暗的排后面

        sh = min(first, key=mess)
        say(f"  封面用第 {sh['scene'] + 1} 场的画面，放字的地方最干净。想换就在 cover 里写 scene")
    base = project / "缓存" / "封面底图.jpg"
    pic = Image.fromarray(grab(sh))
    pic.save(base, quality=95, subsampling=0)
    data = {"photo": {"uri": base.as_uri(), "w": pic.width, "h": pic.height, **_tone(pic)}, "focus": c.get("focus", [0.5, 0.5]), "title": c.get("title") or tl["title"]["lines"], "kicker": c.get("kicker", (tl["title"] or {}).get("kicker", "")), "column": tl["column"], "en": c.get("en", []), "pos": c.get("pos", "top"), "covers": c.get("sizes", ["9:16", "3:4"])}
    shutil.rmtree(out, ignore_errors=True)
    files, broken, found = draw("social", data, tl["brand"], "", out, scale=1, png=False)
    tl["bad"] += broken
    tl["warn"] += found
    return files
