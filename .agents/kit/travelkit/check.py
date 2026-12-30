"""出片后的检查：能自动量的都量，量不出来的列成清单让人看。"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np

from . import media
from .util import need_bin, ok, say, warn


def _rows(texts: list[dict]) -> list[list[dict]]:
    """排版时一个词是一小段，把同一行的并回来，一行字只报一次。"""
    out: list[list[dict]] = []
    for t in texts:
        p = out[-1][-1] if out else None
        if p and abs(p["y"] - t["y"]) < 4 and p["px"] == t["px"] and p["rgb"] == t["rgb"] and -4 < t["x"] - p["x"] - p["w"] < t["px"] * 0.8:
            out[-1].append(t)
        else:
            out.append([t])
    return out


def contrast_issues(texts: list[dict], back: np.ndarray, way: str = "换个镜头或挪开位置") -> list[str]:
    """量每行字和它背后画面的明暗差（字的阴影也算在背后）。大字至少 3 比 1，小字至少 4.5 比 1，按背后最不利的那一成算。"""
    lin = np.array([(v / 255 / 12.92) if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in range(256)])
    H, W = back.shape[:2]
    out: dict[str, float] = {}
    air_page = any(t.get("air") for t in texts)
    kept: set[str] = set()  # 署名、证号这几行必须有，看不清也不能叫人删掉
    money: set[str] = set()  # 价格也一样，看不清就不许出
    for row in _rows(texts):
        x0, y0 = int(max(0, min(t["x"] for t in row))), int(max(0, min(t["y"] for t in row)))
        x1, y1 = int(min(W, max(t["x"] + t["w"] for t in row))), int(min(H, max(t["y"] + t["h"] for t in row)))
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        lum = lin[back[y0:y1:2, x0:x1:2]] @ np.array([0.2126, 0.7152, 0.0722])
        me = float(lin[np.array(row[0]["rgb"])] @ np.array([0.2126, 0.7152, 0.0722]))
        ratio = (np.maximum(lum, me) + 0.05) / (np.minimum(lum, me) + 0.05)
        worst = float(np.quantile(ratio, 0.12))
        big = row[0]["px"] >= 48 or row[0]["px"] >= 36 and row[0]["weight"] >= 700
        air = row[0].get("air")  # 小红书套图：大字、字少、带柔和投影，标准照示例图量过，放宽
        price = air and any(t.get("price") for t in row)
        if worst < ((1.6 if price else 1.4 if big or row[0]["px"] >= 40 else 1.65) if air else 3.0 if big else 4.5):
            words = "".join(t["text"] for t in row)[:18]
            if price:
                money.add(words)
            if any(t.get("keep") for t in row):
                words = "署名、授权标记、电话"
                kept.add(words)
            out[words] = min(worst, out.get(words, 99))
    how = lambda k: "别删这几行，换一套 look，或者换一张背景图" if k in kept else "换一张左下角干净的照片，或者挪一下 focus" if k in money else way
    return [("✗" if v < (1.5 if k in money else 1.25 if air_page else 1.4) else "") + f"「{k}」和背后的画面太接近（{v:.1f} 比 1），{'几乎看不见' if v < 1.4 else '看不清'}，{how(k)}" for k, v in out.items()]


def overlaps(texts: list[dict]) -> list[str]:
    """两行字叠在一起的，列出来。上下两行挨得近不算：字的方框本来就比字高。"""
    rows = [(min(t["x"] for t in r), min(t["y"] + t["px"] * 0.17 for t in r), max(t["x"] + t["w"] for t in r), max(t["y"] + t["h"] - t["px"] * 0.17 for t in r), "".join(t["text"] for t in r)[:14]) for r in _rows(texts)]
    out = []
    for i, a in enumerate(rows):
        for b in rows[i + 1 :]:
            w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            if w > 6 and h > 0.15 * min(a[3] - a[1], b[3] - b[1]):
                out.append(f"「{a[4]}」和「{b[4]}」叠在一起了")
    return list(dict.fromkeys(out))


def _filter_log(film: Path, vf: str) -> str:
    return subprocess.run([need_bin("ffmpeg"), "-hide_banner", "-nostats", "-nostdin", "-i", str(film), "-an", "-vf", vf, "-f", "null", "-"], capture_output=True).stderr.decode("utf-8", "replace")


def windows(tl: dict) -> list[str]:
    """用到的每一段素材里，有没有藏着切换、是不是太抖太糊、是不是一停一动。"""
    from concurrent.futures import ThreadPoolExecutor

    def one(sh: dict) -> list[str]:
        if sh["kind"] != "video":
            return []
        name, d = f"第 {sh['scene'] + 1} 场「{Path(sh['path']).name}」", (sh["ef"] - sh["sf"]) / tl["fps"] * sh["speed"]
        bad = [f"{name}在 {e['at']:.1f} 秒有{e['kind']}，成片里会闪一下，换一段" for e in media.cut_events(Path(sh["path"]), sh["in"], d)]
        fr = media.small_frames(Path(sh["path"]), sh["in"], min(d, 4), 15)
        shake = media.shake_of(fr)
        if shake > 9 and not sh.get("stabilize"):
            bad.append(f"{name}比较抖，加 \"stabilize\": true 或换一段")
        if d > 1.2 and media.held_frames(Path(sh["path"]), sh["in"], min(d, 5)) > 0.12:
            bad.append(f"{name}一停一动，像是低帧率或延时素材，换一段更顺")
        return bad

    with ThreadPoolExecutor(3) as pool:
        return [x for r in pool.map(one, tl["shots"]) for x in r]


def _dark_anyway(tl: dict, at: float, dur: float) -> bool:
    """夜空、篝火这类原片本来就暗，不算黑屏。"""
    f = (at + dur / 2) * tl["fps"]
    sh = next((s for s in tl["shots"] if s["sf"] <= f < s["ef"]), None)
    if not sh or sh["kind"] != "video":
        return False
    fr = media.small_frames(Path(sh["path"]), sh["in"] + (f - sh["sf"]) / tl["fps"] * sh["speed"], 0.2, 10)
    return bool(len(fr)) and float(fr.mean()) < 26


def film(project: Path, tl: dict, path: Path, note: dict | None) -> bool:
    say("检查成片……")
    bad: list[str] = []
    soft: list[str] = list(tl["warn"])
    info = media.probe(path)
    if (info["w"], info["h"]) != (tl["w"], tl["h"]):
        bad.append(f"画面大小不对：{info['w']}×{info['h']}")
    if abs(info["dur"] - tl["dur"]) > 0.12:
        bad.append(f"时长不对：应该 {tl['dur']:.2f} 秒，实际 {info['dur']:.2f} 秒")
    log = _filter_log(path, "blackdetect=d=0.12:pix_th=0.06,freezedetect=n=0.0006:d=2.5")
    for a, d in ((float(a), float(d)) for a, d in re.findall(r"black_start:([\d.]+).*?black_duration:([\d.]+)", log)):
        if _dark_anyway(tl, a, d):
            soft.append(f"{a:.1f} 秒有 {d:.1f} 秒很暗，原片这一段就是暗的，看看手机上看不看得清")
        else:
            bad.append(f"{a:.1f} 秒有 {d:.1f} 秒黑屏")
    if tl["template"] in ("mix", "voice"):
        for a in re.findall(r"freeze_start: ([\d.]+)", log):
            soft.append(f"{float(a):.1f} 秒起画面停住不动超过 2.5 秒")
    if note:
        if note["peak"] > -0.9:
            bad.append(f"声音峰值 {note['peak']:.1f}，会破音")
        say(f"  响度 {note['lufs']:.1f} LUFS，峰值 {note['peak']:.1f} dB" + (f"，说话时配乐比人声低 {note['under']:.0f} dB" if "under" in note else ""))
        if "under" in note and note["under"] < 9:
            bad.append("配乐太响，盖住人声了")
        if note["lufs"] < -27:
            soft.append(f"整条声音偏小（{note['lufs']:.0f} LUFS），手机外放听不清")
    else:
        soft.append("这条片没有声音")
    soft += windows(tl)
    sheet = overview(project, tl, path)
    lines = ["# 检查结果", "", f"成片：{path.name}，{tl['dur']:.1f} 秒", ""]
    lines += [f"- 必须改：{x}" for x in bad] + [f"- 看一下：{x}" for x in soft] + (["- 自动检查没发现问题"] if not bad and not soft else [])
    lines += ["", "## 要人看、人听的", "", "- 从头到尾放一遍，戴耳机听一遍", "- 每个画面是不是字幕说的那个地方", "- 时间、票价、班次今天在官网看过没有", "- 有没有认得出来的路人、孩子、车牌、别家的标志和水印", "- 用了 AI 配音或 AI 画面，发布时要在平台里声明"]
    (project / "检查").mkdir(exist_ok=True)
    (project / "检查" / "检查结果.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for x in bad:
        say("✗ " + x)
    for x in dict.fromkeys(soft):
        warn(x)
    ok(f"总览图：{sheet}")
    return not bad


def overview(project: Path, tl: dict, path: Path) -> Path:
    """成片每秒一格，拼成总览，给 AI 和人看有没有空画面、压字。"""
    out = project / "检查" / "成片总览.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    step = 1 if tl["dur"] <= 48 else 2 if tl["dur"] <= 100 else 3
    n = int(np.ceil(tl["dur"] / step))
    cols = 10 if n > 24 else 8 if n > 12 else 6
    from .util import ffmpeg

    ffmpeg("-i", path, "-vf", f"fps=1/{step}:round=down,scale=216:384:flags=area,tile={cols}x{-(-n // cols)}:padding=6:color=white,scale=in_color_matrix=bt709:out_color_matrix=bt601:out_range=pc", "-frames:v", "1", "-q:v", "3", out, what="拼总览图")
    return out
