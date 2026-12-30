"""一条片从头到尾：排时间、剪画面、出文字、混音、合成、出封面和字幕，最后检查。"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

import numpy as np

from . import cut, mix, overlay, timeline
from .browser import chrome, open_stage
from .util import CMD, KitError, need_outside, ok, say, shelve, srt_time, warn


def show(tl: dict) -> bool:
    say(timeline.table(tl))
    if tl["music"]:
        m = tl["music"]
        say(f"配乐：{Path(m['path']).name}，从 {m['in']:.1f} 秒起，每分钟 {m['info']['bpm']:.0f} 拍")
    for x in tl["bad"]:
        say("✗ " + x)
    for x in tl["warn"]:
        warn(x)
    if not tl["bad"] and not tl["warn"]:
        ok("没发现问题")
    return not tl["bad"]


def _blend(bg: np.ndarray, png: bytes) -> np.ndarray:
    import io

    from PIL import Image

    im = Image.fromarray(bg).convert("RGBA")
    im.alpha_composite(Image.open(io.BytesIO(png)).convert("RGBA"))
    return np.asarray(im.convert("RGB"))


def _settled(tl: dict, i: int) -> float:
    """这一场的字都出齐了的时刻。"""
    s = tl["scenes"][i]
    return max(s["s"] + 0.05, s["e"] - 0.3 if (s["e"] - s["s"]) > 0.9 else (s["s"] + s["e"]) / 2)


def preview(project: Path, tl: dict) -> Path:
    """每一场出一格，拼成分镜预览。渲染前先看这张，便宜又快。顺便查字是不是压在亮处看不清。"""
    from PIL import Image, ImageDraw

    from .check import contrast_issues, overlaps
    from .util import label_font

    need_outside("要启动电脑上的 Chrome")
    out = project / "检查" / "分镜预览.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor

    cells = []
    when = [min(tl["frames"] - 1, round(_settled(tl, i) * tl["fps"])) for i in range(len(tl["scenes"]))]
    with ThreadPoolExecutor(4) as pool:
        backs = list(pool.map(lambda f: cut.still(tl, next(x for x in tl["shots"] if x["sf"] <= f < x["ef"]), f), when))
    with chrome(tl["w"], tl["h"]) as pg:
        overlay.take_issues(tl, open_stage(pg, tl))
        for i, s in enumerate(tl["scenes"]):
            f, bg = when[i], backs[i]
            pg.call("(t) => stage.seek(t)", f / tl["fps"])
            pic = pg.png()
            pg.call("() => stage.ghost(true)")
            back = _blend(bg, pg.png())
            pg.call("() => stage.ghost(false)")
            words = pg.call("() => stage.texts()")
            tl["bad"] += [f"第 {i + 1} 场：{w}" for w in overlaps(words)]
            for w in contrast_issues(words, back):
                (tl["bad"] if w[0] == "✗" else tl["warn"]).append(f"第 {i + 1} 场：{w.lstrip('✗')}")
            cells.append((i, s, Image.fromarray(_blend(bg, pic))))
    cols = min(5, max(3, round(len(cells) ** 0.5 + 0.4)))
    cw, ch = 360, 640
    rows = -(-len(cells) // cols)
    font = label_font(22)
    sheet = Image.new("RGB", (cols * (cw + 12) + 12, rows * (ch + 44) + 12), "#ffffff")
    d = ImageDraw.Draw(sheet)
    for k, (i, s, im) in enumerate(cells):
        x, y = 12 + (k % cols) * (cw + 12), 12 + (k // cols) * (ch + 44)
        d.text((x, y), f"{i + 1}　{s['s']:.1f}–{s['e']:.1f} 秒", fill="#222222", font=font)
        sheet.paste(im.resize((cw, ch), Image.LANCZOS), (x, y + 32))
    sheet.save(out, quality=88)
    return out


def srt(tl: dict, out: Path) -> None:
    out.write_text("".join(f"{i}\n{srt_time(x['s'])} --> {srt_time(x['e'])}\n{x['text']}\n\n" for i, x in enumerate(tl["subs"], 1)), encoding="utf-8")


def render(project: Path, draft: bool = False) -> Path:
    need_outside("要启动电脑上的 Chrome")
    t0 = time.time()
    tl = timeline.build(project, final=not draft)
    if not show(tl):
        raise KitError("上面打 ✗ 的要先改好，才能出片")
    if tl["estimated"] and not draft:
        raise KitError("旁白还没配，或者稿子改过了", f"先跑 {CMD} voice {project.name}")
    cache, out = project / "缓存", project / "成品"
    out.mkdir(exist_ok=True)
    say("剪画面……")
    bg = cut.background(tl, cache)
    say("出文字……")
    known = set(tl["warn"])
    order, pics = overlay.capture(tl, cache)
    faces = []
    if not draft:
        from . import check, poster

        faces = poster.covers(project, tl, cache / "封面")
    new = [x for x in tl["warn"] if x not in known]
    for x in tl["bad"]:
        say("✗ " + x)
    for x in new if draft else []:
        warn(x)
    if tl["bad"] and not draft:
        raise KitError("上面打 ✗ 的要先改好，才能出片")
    say("混音……")
    note = mix.build(tl, cache / "混音.wav") if (tl["music"] or any(v["wav"] for v in tl["voice"]) or any(s.get("sound") for s in tl["shots"])) else None
    name = "草稿.mp4" if draft else "成片.mp4"
    fresh = cache / name  # 先放缓存里，检查过了再换掉旧的
    say("合成……")
    overlay.compose(tl, bg, order, pics, cache / "混音.wav" if note else None, fresh, draft)
    if not draft:
        if not check.film(project, tl, fresh, note):
            bad = project / "检查" / "没过_成片.mp4"
            fresh.replace(bad)
            raise KitError("成片检查没过，这一版放在「检查」里，没进「成品」", "照上面打 ✗ 的改，改完重出")
        (project / "检查" / "没过_成片.mp4").unlink(missing_ok=True)  # 这次过了，上次没过的那条就不留了
        shelve(out, [name, "字幕.srt"])
        if faces:
            ok("封面：" + "、".join(f.name for f in poster._swap(project, cache / "封面", faces)))
    film = out / name
    shutil.move(fresh, film)
    if tl["subs"] and not draft:
        srt(tl, out / "字幕.srt")
    ok(f"{film}（{tl['dur']:.1f} 秒，做了 {time.time() - t0:.0f} 秒）")
    return film


def frames(project: Path, at: list[float]) -> list[Path]:
    """从成片里取几帧存成图，用来放大看。"""
    from .util import ffmpeg

    films = [project / "成品" / n for n in ("成片.mp4", "草稿.mp4") if (project / "成品" / n).exists()]
    if not films:
        raise KitError("还没有成片", f"先跑 {CMD} render {project.name}")
    film = max(films, key=lambda p: p.stat().st_mtime)
    out = []
    (project / "检查").mkdir(exist_ok=True)
    for t in at:
        pic = project / "检查" / f"帧_{t:05.1f}秒.jpg"
        ffmpeg("-ss", f"{max(0.0, t):.3f}", "-i", film, "-frames:v", "1", "-q:v", "2", pic, what="取一帧")
        if not pic.exists():
            raise KitError(f"{film.name} 没有第 {t} 秒")
        out.append(pic)
        ok(str(pic))
    return out
