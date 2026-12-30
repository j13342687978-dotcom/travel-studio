"""素材：读规格、转正、HDR 转普通画面、照片转成能用的 JPG、量清不清楚和抖不抖。"""
from __future__ import annotations

import io
import json
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from .util import AUDIO_EXT, IS_MAC, PHOTO_EXT, VIDEO_EXT, KitError, boxed, digest, ffmpeg, find_bin, need_bin, need_outside, run, stamp

HDR = {"arib-std-b67": "HLG", "smpte2084": "PQ"}
HEIC = {".heic", ".heif"}
DEAF = {"apple_apac", "unknown", "none", ""}  # 新款苹果手机的空间音频，FFmpeg 解不了


def kind_of(path: Path) -> str | None:
    ext = Path(path).suffix.lower()
    return "video" if ext in VIDEO_EXT else "photo" if ext in PHOTO_EXT else "audio" if ext in AUDIO_EXT else None


def _ratio(text: str) -> float:
    a, _, b = (text or "0").partition("/")
    try:
        return float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


@lru_cache(maxsize=512)
def _probe(path: str, _size: int, _mtime: int) -> dict:
    name = Path(path).name
    try:
        d = json.loads(run([need_bin("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", path], capture=True, what="读规格").stdout)
    except (KitError, ValueError):
        raise KitError(f"「{name}」打不开，多半没传完", "从手机上重新传一次；还不行就换一个") from None
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    # 苹果手机一条视频里可能有两条音轨，挑第一条能解的，并记住是第几条
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio" and s.get("codec_name", "") not in DEAF), None)
    info = {"file": path, "kind": kind_of(Path(path)) if v else "audio", "dur": float(d.get("format", {}).get("duration") or 0), "audio": bool(a), "track": a["index"] if a else None,
            "taken": (d.get("format", {}).get("tags") or {}).get("creation_time", "")}
    if v:
        w, h = int(v["width"]), int(v["height"])
        rot = next((int(x["rotation"]) for x in v.get("side_data_list", []) if "rotation" in x), int((v.get("tags") or {}).get("rotate", 0) or 0))
        if abs(rot) % 180 == 90:
            w, h = h, w
        avg, base = _ratio(v.get("avg_frame_rate", "")), _ratio(v.get("r_frame_rate", ""))
        info.update(w=w, h=h, fps=round(avg or base, 3), vfr=bool(avg and base and abs(avg - base) > 0.5 and base < 241), hdr=HDR.get(v.get("color_transfer", "")),
                    matrix=v.get("color_space", "unknown"), codec=v.get("codec_name", ""), pix=v.get("pix_fmt", ""))
    if info["kind"] == "video" and info["dur"] < 0.1:
        raise KitError(f"「{name}」里没有画面，多半没传完", "从手机上重新传一次")
    return info


def probe(path: Path) -> dict:
    p = Path(path)
    if not p.exists():
        raise KitError(f"找不到文件：{p}")
    if kind_of(p) == "photo":  # 照片不走 ffprobe，规格由 photo_ready 量
        return {"file": str(p), "kind": "photo", "dur": 0.0, "audio": False, "track": None, "taken": ""}
    s = p.stat()
    return dict(_probe(str(p), s.st_size, int(s.st_mtime)))


def color_filter(info: dict, w: int, h: int, flags: str = "lanczos") -> str:
    """缩放顺便把颜色统一成普通画面（SDR、bt709）。
    手机的 HDR 画面只改标签不换算会发灰；FFmpeg 自带的 scale 就能换算，不用另装别的版本。"""
    base = f"scale={w}:{h}:flags={flags}:out_color_matrix=bt709:out_range=tv"
    if info.get("hdr"):
        return base + ":out_primaries=bt709:out_transfer=bt709:intent=perceptual"
    return base


def crop_box(sw: int, sh: int, aspect: float, focus: tuple[float, float]) -> tuple[int, int, int, int]:
    """按主体位置裁出目标比例。focus 是主体在原画面里的位置（0–1）。返回 (x, y, w, h)，都是偶数。"""
    if sw / sh > aspect:
        h, w = sh, sh * aspect
    else:
        w, h = sw, sw / aspect
    x = min(max(focus[0] * sw - w / 2, 0), sw - w)
    y = min(max(focus[1] * sh - h / 2, 0), sh - h)
    even = lambda v: int(v // 2 * 2)
    return even(x), even(y), max(2, even(w)), max(2, even(h))


# ---------- 照片 ----------
def _heic_out(path: Path, cache: Path) -> Path:
    return cache / f"heic_{digest(stamp(path))}.jpg"


def need_heic(paths: list[Path], cache: Path) -> None:
    """有没转过的 HEIC，就要到沙盒外面转：在沙盒里转会写出残缺的文件。"""
    if any(Path(p).suffix.lower() in HEIC and not _heic_out(p, cache).exists() for p in paths):
        need_outside("要转苹果手机的 HEIC 照片")


def _heic(path: Path, cache: Path) -> Path:
    out = _heic_out(path, cache)
    if out.exists():
        return out
    need_outside("要转苹果手机的 HEIC 照片")
    if not (IS_MAC and find_bin("sips")):
        raise KitError(f"{path.name} 是 HEIC 照片，这台电脑转不了", "先把它另存成 JPG")
    from PIL import Image

    tmp = out.with_suffix(".part.jpg")  # 先转到临时名字，确认完整再改名，免得坏文件留在缓存里
    try:
        run([find_bin("sips"), "-s", "format", "jpeg", "-s", "formatOptions", "95", path, "--out", tmp], what="转 HEIC 照片")
        with Image.open(tmp) as im:
            im.load()
        tmp.replace(out)
    except (KitError, OSError, SyntaxError):
        tmp.unlink(missing_ok=True)
        raise KitError(f"「{path.name}」没转成功", "用「预览」打开它，另存成 JPG 再放进来") from None
    return out


def photo_ready(path: Path, cache: Path, longest: int = 3240) -> Path:
    """照片统一成转正过、sRGB 颜色的 JPG。苹果手机的 HEIC 用系统自带的 sips 转。"""
    from PIL import Image, ImageCms, ImageOps

    out = cache / f"photo_{digest(stamp(path), longest, 2)}.jpg"
    if out.exists():
        return out
    cache.mkdir(parents=True, exist_ok=True)
    name, src = Path(path).name, Path(path)
    if src.suffix.lower() in HEIC:
        src = _heic(src, cache)
    try:
        im = Image.open(src)
        im.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise KitError(f"照片「{name}」打不开，多半没传完", "从手机上重新传一次；还不行就用「预览」打开，另存成 JPG") from None
    icc = im.info.get("icc_profile")
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        base = Image.new("RGB", im.size, "white")
        base.paste(im, mask=im.getchannel("A"))
        im = base
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if icc:  # 苹果手机照片多是 P3 广色域，不换算颜色会偏淡
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass
    w, h = im.size
    k = longest / max(w, h)
    if max(w, h) > 2 * min(w, h):  # 全景照又宽又扁，按短边留，裁成竖版才不糊；总像素封顶
        k = min(max(k, longest * 0.68 / min(w, h)), (24e6 / (w * h)) ** 0.5)
    if k < 1:
        im = im.resize((round(w * k), round(h * k)), Image.LANCZOS)
    tmp = out.with_suffix(f".{digest(str(out))[:6]}.part.jpg")
    im.save(tmp, quality=94, subsampling=0)
    tmp.replace(out)
    return out


# ---------- 抽帧和量画质 ----------
def grab(path: Path, at: float, w: int, h: int = -2, extra: str = "") -> np.ndarray:
    """取一帧，返回 高×宽×3。"""
    info = probe(path)
    if info["kind"] != "video":
        raise KitError(f"「{Path(path).name}」里没有画面")
    if h == -2:
        h = int(round(w * info["h"] / info["w"] / 2) * 2)
    vf = color_filter(info, w, h, "area") + (("," + extra) if extra else "") + ",format=yuv444p,scale=in_color_matrix=bt709:out_range=pc,format=rgb24"
    at = min(max(0.0, at), max(0.0, info["dur"] - 0.12))
    raw = run([need_bin("ffmpeg"), "-v", "error", "-ss", f"{at:.3f}", "-i", path, "-frames:v", "1", "-vf", vf, "-f", "rawvideo", "-"], capture=True, text=False, what="抽一帧").stdout
    if len(raw) < w * h * 3:
        raise KitError(f"「{Path(path).name}」从 {at:.1f} 秒起读不出画面，多半没传完", "从手机上重新传一次")
    return np.frombuffer(raw[: w * h * 3], np.uint8).reshape(h, w, 3)


def sharpness(rgb: np.ndarray) -> float:
    """清晰度：拉普拉斯方差。同类镜头一般 100 以上，低于 35 在手机上看得出糊；夜景和虚化背景天生低。"""
    g = rgb.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())


def small_frames(path: Path, start: float, dur: float, fps: float, w: int = 96, h: int = 160) -> np.ndarray:
    """按固定帧率取一段小图，用来找切点、量抖动。固定帧率这一步不能省，不然 60 帧素材的时间会翻倍。"""
    raw = run([need_bin("ffmpeg"), "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", path,
               "-vf", f"fps={fps},scale={w}:{h}:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture=True, text=False, what="分析画面").stdout
    n = len(raw) // (w * h * 3)
    return np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h, w, 3)


def look(path: Path, mid: float, w: int = 540) -> tuple[np.ndarray, np.ndarray]:
    """一次解码拿两样：中间那一帧（看清不清楚），前后一秒的小图（量抖不抖）。扫素材用，省一半时间。"""
    info = probe(path)
    h = int(round(w * info["h"] / info["w"] / 2) * 2)
    start = max(0.0, min(mid - 0.5, info["dur"] - 1.1))
    vf = (f"fps=15,split[a][b];[a]select=eq(n\\,7),{color_filter(info, w, h, 'area')},format=yuv444p,scale=in_color_matrix=bt709:out_range=pc,format=rgb24[p];"
          f"[b]scale=96:160:flags=area,format=rgb24[q]")
    big = tiny = b""
    for hw in ([["-hwaccel", "videotoolbox"]] if IS_MAC and not boxed() and info["codec"] in ("h264", "hevc") else []) + [[]]:
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.rgb", Path(tmp) / "b.rgb"
            try:
                run([need_bin("ffmpeg"), "-v", "error", "-y", *hw, "-ss", f"{start:.3f}", "-t", "1.1", "-i", path, "-filter_complex", vf,
                     "-map", "[p]", "-frames:v", "1", "-f", "rawvideo", a, "-map", "[q]", "-f", "rawvideo", b], what=f"看 {Path(path).name}")
                big, tiny = a.read_bytes(), b.read_bytes()
                break
            except (KitError, OSError):
                if not hw:
                    raise KitError(f"「{Path(path).name}」读不出画面，多半没传完", "从手机上重新传一次") from None
    if len(big) < w * h * 3:
        return grab(path, mid, w), small_frames(path, start, 1.0, 15)
    n = len(tiny) // (96 * 160 * 3)
    return np.frombuffer(big[: w * h * 3], np.uint8).reshape(h, w, 3), np.frombuffer(tiny[: n * 96 * 160 * 3], np.uint8).reshape(n, 160, 96, 3)


def shifts(gray: np.ndarray) -> np.ndarray:
    """相邻两帧整体挪了多少（像素，小图尺度），用相位相关算。"""
    win = np.outer(np.hanning(gray.shape[1]), np.hanning(gray.shape[2])).astype(np.float32)
    f = np.fft.rfft2((gray - gray.mean(axis=(1, 2), keepdims=True)) * win)
    r = f[1:] * np.conj(f[:-1])
    c = np.fft.irfft2(r / (np.abs(r) + 1e-6), s=gray.shape[1:])
    H, W = gray.shape[1:]
    out = np.zeros((len(c), 2), np.float32)
    for i, m in enumerate(c):
        y, x = np.unravel_index(int(np.argmax(m)), m.shape)

        def sub(a, b, z):  # 峰值两边插值，精到零点几个像素
            d = a - 2 * b + z
            return 0.0 if abs(d) < 1e-9 else float(np.clip(0.5 * (a - z) / d, -0.5, 0.5))

        dy = y + sub(m[(y - 1) % H, x], m[y, x], m[(y + 1) % H, x])
        dx = x + sub(m[y, (x - 1) % W], m[y, x], m[y, (x + 1) % W])
        out[i] = (dx - W if dx > W / 2 else dx, dy - H if dy > H / 2 else dy)
    return out


def shake_of(frames: np.ndarray) -> float:
    """抖动：画面位移里来回跳的那部分（平稳横移不算抖），换算成 1080 宽的像素。"""
    if len(frames) < 6:
        return 0.0
    s = shifts(frames.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32))
    jerk = np.diff(s, axis=0)
    return float(np.median(np.hypot(jerk[:, 0], jerk[:, 1])) * 1080 / frames.shape[2])


# ---------- 找连续镜头 ----------
FPS = 30
_LUMA = np.array([0.299, 0.587, 0.114], np.float32)


def cut_events(path: Path, start: float, dur: float) -> list[dict]:
    """找一段素材里藏着的硬切、闪烁和叠化。网上下的素材常是剪好的合集，跨过去成片就会「闪一下」。"""
    fr = small_frames(path, start, dur, FPS)
    n = len(fr)
    if n < 4:
        return []
    gray = fr.astype(np.float32) @ _LUMA
    diff = np.r_[0.0, np.abs(np.diff(gray, axis=0)).mean(axis=(1, 2))]
    live = diff > 0.5  # 差得太小的是重复帧，不算进正常水平
    live[0] = False
    med = float(np.median(diff[live])) if live.any() else 0.0
    local = np.array([np.median(v) if len(v := diff[max(1, i - 30):i + 31][live[max(1, i - 30):i + 31]]) else med for i in range(n)])
    hot = np.flatnonzero(diff > np.maximum(9.0, 5.0 * np.minimum(med, local)))
    events: list[list] = []
    for i in hot:
        if i == 0:
            continue
        if events and i - events[-1][1] < 4:
            events[-1][1] = int(i)
        else:
            events.append([int(i), int(i)])
    out = [{"at": round(start + (a - 1) / FPS, 2), "to": round(start + b / FPS, 2), "kind": "硬切" if a == b else "闪烁或转场"} for a, b in events]
    lag = 15
    if n > lag + 5:  # 慢慢溶过去的叠化，看相隔半秒的颜色分布
        q = (fr // 64).astype(np.int32)
        idx = q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]
        hist = np.stack([np.bincount(i.ravel(), minlength=64) for i in idx]).astype(np.float32) / idx[0].size
        d = 0.5 * np.abs(hist[lag:] - hist[:-lag]).sum(axis=1)
        for i in np.flatnonzero(d > max(0.5, 6 * float(np.median(d)))):
            t0, t1 = start + i / FPS, start + (i + lag) / FPS
            if not any(e["at"] <= t1 and e["to"] >= t0 for e in out):
                out.append({"at": round(t0, 2), "to": round(t1, 2), "kind": "叠化"})
    return sorted(out, key=lambda e: e["at"])


def held_frames(path: Path, start: float, dur: float) -> float:
    """停帧占多少：低帧率延时、补过帧的素材会一停一动。"""
    fr = small_frames(path, start, dur, min(FPS, max(10, probe(path)["fps"])))  # 按原片帧率看，不然 25 帧的都会误报
    if len(fr) < 20:
        return 0.0
    d = np.abs(np.diff(fr.astype(np.float32) @ _LUMA, axis=0)).mean(axis=(1, 2))
    held = 0
    for i, x in enumerate(d):
        q = float(np.quantile(d[max(0, i - 8):i + 9], 0.75))
        held += q > 0.3 and x < 0.25 * q
    return held / len(d)


def _sound(path: Path, rate: int, start: float, dur: float | None, af: str, ch: int) -> np.ndarray:
    track = probe(path)["track"]
    if track is None:
        return np.zeros(0, np.float32)
    cmd = [need_bin("ffmpeg"), "-v", "error", "-ss", f"{start:.3f}"] + (["-t", f"{dur:.3f}"] if dur else []) + ["-i", path, "-map", f"0:{track}", "-vn"] + (["-af", af] if af else [])
    try:
        raw = run([*cmd, "-ac", str(ch), "-ar", str(rate), "-f", "f32le", "-"], capture=True, text=False, what="读声音").stdout
    except KitError:
        raise KitError(f"「{Path(path).name}」的声音读不出来", "文件可能坏了，重新导出一次") from None
    return np.frombuffer(raw[: len(raw) // (4 * ch) * 4 * ch], np.float32).copy()


def audio_mono(path: Path, rate: int = 22050, start: float = 0.0, dur: float | None = None) -> np.ndarray:
    return _sound(path, rate, start, dur, "", 1)


def audio_stereo(path: Path, rate: int = 48000, start: float = 0.0, dur: float | None = None, af: str = "") -> np.ndarray:
    return _sound(path, rate, start, dur, af, 2).reshape(-1, 2)


def write_wav(path: Path, y: np.ndarray, rate: int = 48000) -> None:
    import wave

    y = np.clip(np.atleast_2d(y.T).T, -1, 1)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(y.shape[1])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((y * 32767).astype("<i2").tobytes())


def loudness(path: Path) -> tuple[float, float]:
    """返回（整体响度 LUFS，真峰值 dBTP）。"""
    import re

    p = subprocess.run([need_bin("ffmpeg"), "-hide_banner", "-nostats", "-nostdin", "-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True)
    s = p.stderr.decode("utf-8", "replace")
    i = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", s)
    tp = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", s)
    f = lambda v: float(v[-1]) if v and v[-1] != "-inf" else -99.0
    return f(i), f(tp)
