"""剪画面：每个镜头裁好、统一颜色和帧率，拼成一条没有字的底片。剪过的镜头会存着，改字不用重剪。"""
from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .media import color_filter, crop_box
from .timeline import FADE
from .util import IS_MAC, KitError, digest, need_bin, run, say, stamp

TAGS = ["-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
ENC = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", *TAGS]


def _look(sh: dict) -> str:
    k = sh.get("look") or {}
    if not k:
        return ""
    return f",eq=brightness={k.get('brightness', 0)}:contrast={k.get('contrast', 1)}:saturation={k.get('saturation', 1)}:gamma={k.get('gamma', 1)}"


def _place(sh: dict) -> tuple[tuple, tuple]:
    """清楚的那一份：从原画面裁哪一块，缩成多大、放在哪。fit 写 blur 就整张放进去，不裁。"""
    x, y, vw, vh = sh["view"]
    if sh["fit"] == "blur":
        k = min(vw / sh["w"], vh / sh["h"])
        fw, fh = int(sh["w"] * k) // 2 * 2, int(sh["h"] * k) // 2 * 2
        return (0, 0, sh["w"] // 2 * 2, sh["h"] // 2 * 2), (x + (vw - fw) // 2, y + (vh - fh) // 2, fw, fh)
    return crop_box(sh["w"], sh["h"], vw / vh, sh["focus"]), (x, y, vw, vh)


def _photo_move(sh: dict, n: int, fps: int, box: tuple, size: tuple) -> str:
    """照片慢慢推或慢慢移。用 perspective 按小数像素取景，zoompan 是整像素，慢推会一顿一顿。"""
    x, y, w, h = box
    sec, move = n / fps, sh.get("move", "none")
    a, z = [x, y, w, h], [x, y, w, h]
    if move in ("in", "out"):
        k = 1 - min(0.09, 0.013 * sec)
        near = [x + w * (1 - k) * sh["focus"][0], y + h * (1 - k) * sh["focus"][1], w * k, h * k]
        a, z = (a, near) if move == "in" else (near, z)
    elif move in ("left", "right", "up", "down"):
        i = 1 if move in ("up", "down") else 0
        spare, size1 = (sh["w"] - w, sh["h"] - h)[i], (w, h)[i]
        go = min(spare, size1 * 0.075 * sec)
        if go < size1 * 0.02:  # 没地方可移，先放大一点再移
            a = [x + w * 0.04, y + h * 0.04, w * 0.92, h * 0.92]
            z, go = list(a), size1 * 0.06
            a[i], z[i] = a[i] - go / 2, z[i] + go / 2
        else:
            mid = min(max(a[i], go / 2), (sh["w"], sh["h"])[i] - size1 - go / 2)
            a[i], z[i] = mid - go / 2, mid + go / 2
        if move in ("left", "up"):
            a, z = z, a
    if a == z:
        return f"crop={w}:{h}:{x}:{y},scale={size[0]}:{size[1]}:flags=lanczos:out_color_matrix=bt709:out_range=tv"
    u = f"(on/{max(1, n - 1)})"
    L, T, R, B = [f"({a0:.3f}+({z0 - a0:.5f})*{u})" for a0, z0 in ((a[0], z[0]), (a[1], z[1]), (a[0] + a[2], z[0] + z[2]), (a[1] + a[3], z[1] + z[3]))]
    return (f"format=yuv444p,perspective=x0='{L}':y0='{T}':x1='{R}':y1='{T}':x2='{L}':y2='{B}':x3='{R}':y3='{B}':interpolation=cubic:eval=frame,"
            f"scale={size[0]}:{size[1]}:flags=lanczos:out_color_matrix=bt709:out_range=tv")


def _graph(sh: dict, W: int, H: int, n: int, fps: int, before: str = "") -> str:
    """一个镜头的画面怎么拼。清楚的放在它的格子里；格子没占满整屏时，用同一个画面虚化、压暗，垫在下面。"""
    box, (px, py, fw, fh) = _place(sh)
    info = sh["info"]
    if sh["kind"] == "photo":
        front = _photo_move(sh, n, fps, box, (fw, fh))
    else:
        x, y, w, h = box
        if sh.get("stabilize"):  # 去抖会露边，往里再裁一点
            x, y, w, h = (int(v) // 2 * 2 for v in (x + w * 0.03, y + h * 0.03, w * 0.94, h * 0.94))
        front = f"crop={w}:{h}:{x}:{y},{color_filter(info, fw, fh)}"
    if (fw, fh) == (W, H):
        return before + front + _look(sh)
    bx, by, bw, bh = crop_box(sh["w"], sh["h"], W / H, sh["focus"])
    back = f"crop={bw}:{bh}:{bx}:{by},{color_filter(info, W // 4 // 2 * 2, H // 4 // 2 * 2, 'bilinear')}{_look(sh)},gblur=sigma=14,eq=brightness=-0.12:saturation=0.9,scale={W}:{H}:flags=bicubic,format=yuv420p"
    return f"{before}split[a][b];[a]{back}[p];[b]{front}{_look(sh)},format=yuv420p[q];[p][q]overlay={px}:{py}"


def make_clip(sh: dict, n: int, head: int, tail: int, fps: int, W: int, H: int, paper: str, cache: Path) -> Path:
    """剪一个镜头，前后多留 head、tail 帧给叠化用。"""
    total = n + head + tail
    keep = {k: sh.get(k) for k in ("kind", "in", "speed", "focus", "fit", "view", "stabilize", "look", "move", "step")}
    out = cache / f"clip_{digest(keep, total, head, fps, W, H, paper if sh['kind'] == 'paper' else stamp(sh['path']), 7)}.mp4"
    if out.exists():
        return out
    cache.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.mp4")
    ff = [need_bin("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-y"]
    # 每段的画面参数要一模一样，不然拼起来以后，合成那一步会中途重置，后面的帧全丢
    same = "setsar=1,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
    end = f",{same},tpad=stop_mode=clone:stop_duration={0.25 + tail / fps:.3f}[v]"  # 只补零头；缺得多说明文件有问题，下面会查出来
    if sh["kind"] == "paper":
        cmd = [*ff, "-f", "lavfi", "-i", f"color=c=0x{paper[1:]}:s={W}x{H}:r={fps}", "-filter_complex", f"scale=in_range=pc:out_range=tv:out_color_matrix=bt709,{same}[v]"]
    elif sh["kind"] == "photo":
        cmd = [*ff, "-loop", "1", "-framerate", str(fps), "-i", sh["path"], "-filter_complex", _graph(sh, W, H, total, fps) + end]
    else:
        info, sp = sh["info"], sh["speed"]
        start = sh["in"] - head / fps * sp
        lack = max(0.0, -start)
        if sh.get("step"):  # 每隔 step 帧取一帧，不重复也不跳
            level = f"fps={round(info['fps'], 3)}," if info["vfr"] else ""
            time = f"{level}select='not(mod(n\\,{sh['step']}))',settb=1/{fps},setpts=N,fps={fps},"
        else:
            time = f"setpts=(PTS-STARTPTS)/{sp},fps={fps},"
        time += f"tpad=start_mode=clone:start_duration={lack / sp:.3f}," if lack else ""
        time += "deshake=rx=32:ry=32:edge=mirror," if sh.get("stabilize") else ""
        # 苹果电脑用显卡解码快很多；解不了的格式会自己退回去
        hw = ["-hwaccel", "videotoolbox"] if IS_MAC and info["codec"] in ("h264", "hevc", "prores") and not sh.get("nohw") else []
        cmd = [*ff, *hw, "-ss", f"{max(0.0, start):.3f}", "-t", f"{(total / fps) * sp + 0.3:.3f}", "-i", sh["path"], "-filter_complex", _graph(sh, W, H, total, fps, time) + end]
    try:
        run([*cmd, "-map", "[v]", "-frames:v", str(total), "-r", str(fps), *ENC, tmp], what=f"剪「{Path(sh.get('path', '纸面')).name}」")
        got = frames_of(tmp)
        if got != total:
            tmp.unlink(missing_ok=True)
            raise KitError(f"第 {sh['scene'] + 1} 场的「{Path(sh.get('path', '纸面')).name}」从 {sh.get('in', 0) + got / fps * sh.get('speed', 1):.1f} 秒起读不出画面，多半没传完", "从手机上重新传一次这个文件，或者换一条")
    except KitError:
        tmp.unlink(missing_ok=True)
        if sh["kind"] == "video" and IS_MAC and not sh.get("nohw"):
            return make_clip({**sh, "nohw": True}, n, head, tail, fps, W, H, paper, cache)
        raise
    tmp.replace(out)
    return out


def frames_of(path: Path) -> int:
    out = run([need_bin("ffprobe"), "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", path], capture=True, what="数帧").stdout
    return int(out.strip().strip(",") or 0)


def _read(path: Path, size: int, skip: int, count: int):
    p = subprocess.Popen([need_bin("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], stdout=subprocess.PIPE)
    try:
        last = None
        for i in range(skip + count):
            buf = p.stdout.read(size)
            if len(buf) == size:
                last = buf
            if last is None:
                raise KitError(f"{Path(path).name} 读不出画面")
            if i >= skip:
                yield last
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def background(tl: dict, cache: Path) -> Path:
    out = _background(tl, cache)
    got = frames_of(out)
    if got != tl["frames"]:
        out.unlink()
        raise KitError(f"底片应该有 {tl['frames']} 帧，拼出来是 {got} 帧", "再跑一次；还是不对，请对照 检查/出错详情.txt 和 片子.json 排查")
    return out


def _background(tl: dict, cache: Path) -> Path:
    fps, W, H, shots = tl["fps"], tl["w"], tl["h"], tl["shots"]
    paper = tl["brand"]["colors"]["bg"]
    half = round(FADE * fps / 2)
    join = [0] + [half if s["trans"] == "fade" and min(s["ef"] - s["sf"], p["ef"] - p["sf"]) > 2 * half + 2 else 0 for p, s in zip(shots, shots[1:])] + [0]
    jobs = [(s, s["ef"] - s["sf"], join[i], join[i + 1]) for i, s in enumerate(shots)]
    with ThreadPoolExecutor(3) as pool:
        clips = list(pool.map(lambda j: make_clip(*j, fps, W, H, paper, cache), jobs))
    out = cache / f"bg_{digest([c.name for c in clips], join)}.mp4"
    if out.exists():
        return out
    tmp = out.with_suffix(".tmp.mp4")
    if not any(join):
        lst = cache / "concat.txt"
        lst.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")  # 只写文件名：都在同一个文件夹，路径里有什么符号都不怕
        run([need_bin("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", tmp], what="拼底片")
        tmp.replace(out)
        return out
    size = W * H * 3 // 2
    enc = subprocess.Popen([need_bin("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", *ENC, str(tmp)], stdin=subprocess.PIPE)
    held: list[bytes] = []
    for i, (c, (s, n, h, t)) in enumerate(zip(clips, jobs)):
        frames = _read(c, size, 0, n + h + t)
        if h:  # 和上一个镜头叠化：上一个镜头留下的 2h 帧，和这个镜头开头的 2h 帧混在一起
            for k in range(2 * h):
                a = np.frombuffer(held[k], np.uint8).astype(np.uint16)
                b = np.frombuffer(next(frames), np.uint8).astype(np.uint16)
                w = round(256 * (k + 1) / (2 * h + 1))
                enc.stdin.write(((a * (256 - w) + b * w + 128) >> 8).astype(np.uint8).tobytes())
        held = []
        body = n + h + t - 2 * h - 2 * t
        for k, f in enumerate(frames):
            if k < body:
                enc.stdin.write(f)
            else:
                held.append(f)
    enc.stdin.close()
    if enc.wait():
        raise KitError("拼底片没成功")
    tmp.replace(out)
    return out


def still(tl: dict, sh: dict, frame: int) -> np.ndarray:
    """只取一帧，出分镜预览用，不用整段剪。"""
    W, H, fps = tl["w"], tl["h"], tl["fps"]
    if sh["kind"] == "paper":
        paper = tl["brand"]["colors"]["bg"]
        return np.full((H, W, 3), tuple(int(paper[i : i + 2], 16) for i in (1, 3, 5)), np.uint8)
    end = ",setsar=1,format=yuv420p,scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24[v]"
    ff = [need_bin("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error"]
    if sh["kind"] == "photo":
        cmd = [*ff, "-i", sh["path"], "-filter_complex", _graph({**sh, "move": "none"}, W, H, 1, fps) + end]
    else:
        at = sh["in"] + (frame - sh["sf"]) / fps * sh["speed"]
        cmd = [*ff, "-ss", f"{max(0.0, min(at, sh['info']['dur'] - 0.1)):.3f}", "-i", sh["path"], "-filter_complex", _graph(sh, W, H, 1, fps) + end]
    raw = run([*cmd, "-map", "[v]", "-frames:v", "1", "-f", "rawvideo", "-"], capture=True, text=False, what=f"取「{Path(sh['path']).name}」的一帧").stdout
    if len(raw) < W * H * 3:
        raise KitError(f"第 {sh['scene'] + 1} 场的「{Path(sh['path']).name}」在 {sh['in']:.1f} 秒附近读不出画面，多半没传完", "从手机上重新传一次这个文件，或者换一段")
    return np.frombuffer(raw[: W * H * 3], np.uint8).reshape(H, W, 3)
