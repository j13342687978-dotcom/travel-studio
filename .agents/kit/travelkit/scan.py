"""扫素材：每条视频、每张照片都看一眼，出带编号的总览图和素材表，帮着挑镜头。
只量客观的（清不清楚、抖不抖、亮不亮、是不是 HDR），好不好看由人定。"""
from __future__ import annotations

import csv
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import beats, media
from .util import KitError, NeedOutside, label_font, nfc, ok, save_json, say, warn

SOURCES = "素材来源.csv"
HEAD = ["文件名", "谁拍的", "从哪来（网址）", "许可", "拍的哪里", "哪天拍的", "哪天下载的", "有没有认得出的人", "有没有别家标志、车牌", "备注"]
QUIET = {".aae", ".csv", ".txt", ".md", ".xmp", ".thm", ".lrv", ".json", ".url", ".webloc"}  # 跟着素材一起来的小文件，不用提


def files_of(project: Path) -> tuple[list[Path], list[Path]]:
    """返回（能用的素材，认不出格式的文件）。"""
    folder = project / "素材"
    if not folder.exists():
        raise KitError(f"没有「素材」文件夹：{folder}", "新建一个，把视频、照片、音乐都放进去")
    every = sorted(p for p in folder.rglob("*") if p.is_file() and not p.name.startswith("."))
    return [p for p in every if media.kind_of(p)], [p for p in every if not media.kind_of(p) and p.suffix.lower() not in QUIET]


def label(project: Path, path: Path) -> str:
    """总览图、素材表里的叫法，照着写进 片子.json 就能找到：在子文件夹里就带上文件夹名。"""
    folder = project / "素材"
    return nfc(path.relative_to(folder).as_posix() if path.is_relative_to(folder) else path.name)


def _video(path: Path) -> dict:
    info = media.probe(path)
    if info["kind"] != "video":
        raise KitError("这个文件只有声音，没有画面")
    dur = info["dur"]
    n = int(np.clip(dur / 3, 1, 8))
    span = dur / n
    parts = []
    for k in range(n):
        mid = span * (k + 0.5)
        pic, small = media.look(path, mid)
        parts.append({"at": round(mid, 1), "sharp": round(media.sharpness(pic)), "shake": round(media.shake_of(small), 1), "light": round(float(pic.mean())), "pic": pic})
    score = [np.log1p(p["sharp"]) - 0.12 * p["shake"] - (0.8 if p["light"] < 45 or p["light"] > 215 else 0) for p in parts]
    best = int(np.argmax(score))
    half = min(1.8, span / 2, dur / 2)
    flags = ["竖" if info["h"] > info["w"] else "横"]
    flags += [info["hdr"] + " HDR"] if info.get("hdr") else []
    flags += [f"{info['fps']:.0f}帧，能放慢"] if info["fps"] >= 49 else []
    flags += ["抖"] if np.median([p["shake"] for p in parts]) > 9 else []
    flags += ["糊"] if max(p["sharp"] for p in parts) < 35 else []
    flags += ["暗"] if np.median([p["light"] for p in parts]) < 45 else []
    flags += ["有声音"] if info["audio"] else []
    if min(info["w"], info["h"]) < 1000:
        flags.append("分辨率低")
    return {"name": path.name, "kind": "video", "dur": round(dur, 1), "w": info["w"], "h": info["h"], "fps": info["fps"], "hdr": info.get("hdr"), "taken": info["taken"],
            "best": [round(max(0.0, parts[best]["at"] - half), 1), round(min(dur, parts[best]["at"] + half), 1)], "flags": flags,
            "parts": [{k: v for k, v in p.items() if k != "pic"} for p in parts], "_pics": [(p["at"], p["pic"]) for p in parts], "_best": best}


def _size(w: int, h: int, poster: bool) -> list[str]:
    """照片够不够大。做海报时说清楚能当主图还是只能当小图，免得白白去换。数字和「海报json怎么写.md」开头写的一样。"""
    if not poster:
        return ["分辨率低"] if min(w, h) < 1000 else []
    side = min(w, h)
    return ["可当主图"] if side >= 1500 else ["能当主图，偏小"] if side >= 1080 else ["只当小图"] if side >= 600 else ["分辨率低"]


def _photo(path: Path, cache: Path, poster: bool = False) -> dict:
    from PIL import Image

    im = Image.open(media.photo_ready(path, cache))
    w, h = im.size
    small = im.copy()
    small.thumbnail((540, 540))
    a = np.asarray(small)
    flags = ["竖" if h > w else "横"] + (["糊"] if media.sharpness(a) < 35 else []) + (["暗"] if a.mean() < 45 else []) + _size(w, h, poster)
    return {"name": path.name, "kind": "photo", "w": w, "h": h, "flags": flags, "sharp": round(media.sharpness(a)), "_pics": [(None, a)]}


W, GAP, THUMB = 1500, 14, 226  # 总览图多宽、间隔、小图多高


def _packed(videos: list[dict]) -> list[list[list[dict]]]:
    """短的几条并排放一行，长的自己占一行；一张图最多六行。返回 [一张[一行[一条]]]。"""
    from PIL import Image

    big, small = label_font(24), label_font(19)
    rows: list[list[dict]] = []
    room = 0
    for x in videos:
        x["thumbs"] = []
        n = len(x["_pics"])
        for _, a in x["_pics"]:
            im = Image.fromarray(a)
            im.thumbnail(((W - GAP) // max(3, n) - GAP, THUMB))
            x["thumbs"].append(im)
        x["head"] = (f"{x['no']}  {_name(x['name'], big, 460)}", f"{x['dur']} 秒　{'、'.join(x['flags'])}　推荐 {x['best'][0]}–{x['best'][1]} 秒")
        x["wide"] = int(max(sum(i.width + 8 for i in x["thumbs"]), big.getlength(x["head"][0]), small.getlength(x["head"][1]))) + 3 * GAP
        if not rows or x["wide"] > room:
            rows.append([])
            room = W - GAP
        rows[-1].append(x)
        room -= x["wide"]
    return [rows[i : i + 6] for i in range(0, len(rows), 6)]


def _video_sheet(rows: list[list[dict]]):
    from PIL import Image, ImageDraw

    big, small = label_font(24), label_font(19)
    tall = [66 + max(i.height for x in r for i in x["thumbs"]) + 34 + GAP for r in rows]
    sheet = Image.new("RGB", (W, sum(tall) + GAP), "white")
    d = ImageDraw.Draw(sheet)
    y = GAP
    for r, h in zip(rows, tall):
        cx = GAP
        for x in r:
            d.text((cx, y), x["head"][0], fill="#111111", font=big)
            d.text((cx, y + 33), x["head"][1], fill="#444444", font=small)
            px = cx
            for k, im in enumerate(x["thumbs"]):
                sheet.paste(im, (px, y + 66))
                if k == x["_best"]:
                    d.rectangle([px - 2, y + 64, px + im.width + 1, y + 66 + im.height + 1], outline="#1E9E57", width=6)
                d.text((px + 2, y + 68 + im.height), f"{x['_pics'][k][0]} 秒", fill="#444444", font=small)
                px += im.width + 8
            cx += x["wide"]
        y += h
    return sheet


def _name(text: str, font, room: float) -> str:
    """名字写不下就省掉中间，头和尾都留着，几张名字像的才分得开。"""
    if font.getlength(text) <= room:
        return text
    k = len(text) - 1
    while k > 8 and font.getlength(text[: k // 3] + "…" + text[-(k - k // 3) :]) > room:
        k -= 1
    return text[: k // 3] + "…" + text[-(k - k // 3) :]


def _photo_sheet(group: list[dict]):
    from PIL import Image, ImageDraw

    small, cols = label_font(18), 6
    cw = (W - 10) // cols
    sheet = Image.new("RGB", (W, -(-len(group) // cols) * (cw + 54) + 10), "white")
    d = ImageDraw.Draw(sheet)
    for k, x in enumerate(group):
        cx, y = 10 + (k % cols) * cw, 10 + (k // cols) * (cw + 54)
        im = Image.fromarray(x["_pics"][0][1])
        im.thumbnail((cw - 10, cw - 10))
        sheet.paste(im, (cx, y + 50))
        d.text((cx, y), f"{x['no']}　{'、'.join(x['flags'])}", fill="#111111", font=small)
        d.text((cx, y + 23), _name(x["name"], small, cw - 14), fill="#444444", font=small)
    return sheet


def run(project: Path) -> None:
    cache = project / "缓存"
    files, odd = files_of(project)
    if odd:
        warn("这几个文件的格式认不出来，跳过了：" + "、".join(label(project, f) for f in odd[:8]) + "。视频转成 mp4，照片转成 jpg 再放进来")
    if not files:
        raise KitError("「素材」文件夹里没有能用的", f"把手机拍的视频和照片放进 {project / '素材'}")
    media.need_heic(files, cache)
    vids = [f for f in files if media.kind_of(f) == "video"]
    pics = [f for f in files if media.kind_of(f) == "photo"]
    songs = [f for f in files if media.kind_of(f) == "audio"]
    say(f"有 {len(vids)} 条视频、{len(pics)} 张照片、{len(songs)} 个声音文件，正在看……")

    def safe(fn, f, *a):
        """一个文件坏了只跳过它，不拖累别的。"""
        try:
            return {**fn(f, *a), "name": label(project, f)}
        except NeedOutside:
            raise
        except KitError as e:
            return {"name": label(project, f), "bad": str(e).splitlines()[0]}
        except Exception as e:  # noqa: BLE001 坏文件什么错都可能有
            return {"name": label(project, f), "bad": f"读的时候出错了（{type(e).__name__}），多半没传完，重新传一次"}

    with ThreadPoolExecutor(3) as pool:
        items = list(pool.map(lambda f: safe(_video, f), vids)) + list(pool.map(lambda f: safe(_photo, f, cache, (project / "海报.json").exists()), pics))
    for x in [i for i in items if i.get("bad")]:
        warn(f"跳过 {x['name']}：{x['bad']}")
    items = [i for i in items if not i.get("bad")]
    for i, x in enumerate(items, 1):
        x["no"] = i
    out = project / "检查"
    out.mkdir(exist_ok=True)
    for old in out.glob("素材总览_*.jpg"):
        old.unlink()
    page = 0
    for group in _packed([x for x in items if x["kind"] == "video"]):
        page += 1
        _video_sheet(group).save(out / f"素材总览_{page:02d}.jpg", quality=84)
    photos = [x for x in items if x["kind"] == "photo"]
    for i in range(0, len(photos), 24):
        page += 1
        _photo_sheet(photos[i : i + 24]).save(out / f"素材总览_{page:02d}.jpg", quality=84)
    music = []
    for f in songs:
        m = safe(lambda p: beats.analyse(p, cache), f)
        if m.get("bad"):
            warn(f"跳过 {m['name']}：{m['bad']}")
        else:
            music.append({k: m[k] for k in ("name", "dur", "bpm", "starts")})
    save_json(project / "素材表.json", {"说明": "best 是推荐用的那几秒；sharp 清晰度，低于 35 看得出糊；shake 抖动，超过 9 要去抖或换", "items": [{k: v for k, v in x.items() if not k.startswith("_") and k not in ("thumbs", "head", "wide")} for x in items], "music": music})
    _sources(project, files)
    ok(f"看完了。总览图在 {out}（共 {page} 张），明细在 素材表.json")
    for m in music:
        if not m["bpm"]:
            say(f"  音效 {m['name']}：{m['dur']:.1f} 秒，太短，不能当配乐")
        else:
            say(f"  音乐 {m['name']}：{m['dur']:.0f} 秒，每分钟 {m['bpm']:.0f} 拍，可以从 " + ("、".join(f"{s['at']:.1f}" for s in m["starts"]) or "0") + " 秒起用")


def _table(p: Path) -> dict[str, dict]:
    """读一张来源表，按文件名查。"""
    if not p.exists():
        return {}
    with p.open(encoding="utf-8-sig", newline="") as fp:
        rows = [r for r in csv.reader(fp) if r and r[0].strip()]
    return {nfc(r[0].strip()): dict(zip(rows[0], r)) for r in rows[1:]} if rows else {}


def _sources(project: Path, files: list[Path]) -> None:
    """素材来源表：每个文件留一行，授权说不清的不能用。"""
    p = project / SOURCES
    old = _table(p)
    names = [label(project, f) for f in files]
    rows = [[old[n].get(h, "") for h in HEAD] for n in old] + [[n] + [""] * (len(HEAD) - 1) for n in names if n not in old]
    with p.open("w", encoding="utf-8-sig", newline="") as fp:
        csv.writer(fp).writerows([HEAD, *rows])


def _origin(path: Path) -> dict | None:
    """用的是别的项目里的照片：到那个项目的来源表里查。"""
    for d in list(path.parents)[:4]:
        table = _table(d / SOURCES)
        if row := table.get(label(d, path)) or table.get(nfc(path.name)):
            return row
    return None


AI_WORD = re.compile(r"(?<![A-Za-z])AI(?:GC)?(?![A-Za-z])|人工智能|生图", re.I)  # 前后不能连着字母，不然 Thailand 也算
_TOOLS = r"(?:即梦|(?<![粘黏])豆包|可灵(?!活)|文心一格|通义万相|Codex|ChatGPT)"  # 「粘豆包」是吃的，「可灵活裁切」是句话，所以要连着「生成、画」才算
AI_TOOL = re.compile(rf"{_TOOLS} ?(?:生成|画|做的图|出的?图|作图)|^\s*{_TOOLS}\s*$|Midjourney|Stable ?Diffusion|DALL[-·]?E|Seedream", re.I)
NOT_AI = re.compile(r"(不是|并非|没用|未用|没有用|非) ?AI[^，。；,;]*", re.I)


def _drawn(row: dict) -> bool:
    """来源表这一行说没说是 AI 画的。写在哪一格都算。"""
    return any(AI_WORD.search(x) or AI_TOOL.search(x) for x in (NOT_AI.sub("", str(row.get(k) or "")) for k in HEAD[1:]))


def rights(project: Path, used: list[str], shown: str, where: str = "片子", fine: str | None = None) -> tuple[list[str], list[str]]:
    """成品里用到的素材，来源写清没有、要署名的署了没有、AI 画的写明了没有。返回（必须改的，看一下的）。
    shown 是成品上所有的字，fine 是其中说明出处的小字（没给就看全部）；where 写空的，是图上没有地方写出处（只出封面），改成提醒。"""
    lack, owe, nameless, drawn = [], {}, [], []
    mine = _table(project / SOURCES)
    for f in dict.fromkeys(used):
        path = Path(f)
        name = label(project, path)
        own = path.is_relative_to(project)  # 借用别的项目的照片，先查那个项目的表：两边常有同名的 IMG_0001
        row = (mine.get(name) or mine.get(nfc(path.name))) if own else (_origin(path) or mine.get(nfc(path.name)))
        row = row or _origin(path)
        if row and _drawn(row) and not re.search("标题", path.stem):
            drawn.append(path.name)  # 标题美术字不算画面，不用写
        if not row or not any(row.get(k, "").strip() for k in HEAD[1:4]):
            lack.append(name)
            continue
        deal, who = row.get("许可", ""), row.get("谁拍的", "").strip()
        if not re.search(r"CC[ -]?BY|署名|Creative Commons Attribution", deal, re.I) or re.search(r"(不用|不要求|不需要|不必|无需|无须|免)\s*署名", deal):
            continue
        if not who:
            nameless.append(name)
        elif who not in shown:
            owe.setdefault((who, re.split(r"[，,（(]", deal)[0].strip()), []).append(path.name)
    bad = []
    if owe:
        files = [n for v in owe.values() for n in v]
        line = "、".join(dict.fromkeys(w for w, _ in owe)) + "，" + "、".join(dict.fromkeys(d for _, d in owe))
        bad = [f"有 {len(files)} 个素材的许可要求署名，成品里没写：" + "、".join(files[:5]) + ("……" if len(files) > 5 else "") + f"。加一句 \"source\": \"画面：{line}，有裁切\""]
    if nameless:
        bad.append(f"有 {len(nameless)} 个素材的许可要求署名，素材来源.csv 里却没写是谁拍的：" + "、".join(nameless[:5]) + "。先把「谁拍的」填上，再写进 source")
    if drawn and not AI_WORD.search(shown if fine is None else fine):
        files = "、".join(drawn[:4]) + ("……" if len(drawn) > 4 else "")
        if where:
            bad.append(f"用了 AI 画的画面（{files}），{where}上没写明。source 里加一句，比如「人物为 AI 示意图」")
    soft = [f"素材来源.csv 里没写清来源的有 {len(lack)} 个：" + "、".join(lack[:6]) + ("……" if len(lack) > 6 else "") + "。谁拍的、从哪来、许可范围，都要补上"] if lack else []
    if drawn and not where:
        soft.append("封面用了 AI 画的画面，图上没地方写，发布时要在平台里勾选「AI 生成」这类声明")
    return bad, soft
