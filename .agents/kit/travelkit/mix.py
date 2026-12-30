"""混音：旁白定响度，配乐垫在下面，没人说话的地方抬起来一点；可以留一点现场声。"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .media import audio_stereo, loudness, write_wav
from .util import KitError

SR = 48000
UNDER = 0.20  # 说话时配乐约是人声的两成（低 14 分贝左右）


def _db(x: float) -> float:
    return 20 * float(np.log10(max(x, 1e-9)))


def _rms(y: np.ndarray) -> float:
    return float(np.sqrt(np.mean(y.astype(np.float64) ** 2))) if len(y) else 0.0


def _ramp(points: list[tuple[float, float]], n: int) -> np.ndarray:
    t = np.arange(n) / SR
    x, y = zip(*points)
    return np.interp(t, x, y).astype(np.float32)


def _edges(y: np.ndarray, a: float, b: float) -> np.ndarray:
    y = y.copy()
    i, j = min(len(y), int(a * SR)), min(len(y), int(b * SR))
    if i:
        y[:i] *= (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, i)))[:, None]
    if j:
        y[-j:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, j)))[:, None]
    return y


def build(tl: dict, out: Path) -> dict:
    n = round(tl["dur"] * SR)
    want = tl["brand"].get("loudness") or {}
    voice, music, live = (np.zeros((n, 2), np.float32) for _ in range(3))
    note: dict = {}
    spoken: list[tuple[float, float]] = []

    for v in tl["voice"]:
        if not v["wav"]:
            continue
        y = audio_stereo(Path(v["wav"]))
        i = round(v["at"] * SR)
        m = min(len(y), n - i)
        voice[i : i + m] += y[:m]
        spoken.append((v["at"], v["at"] + m / SR))
    if spoken and _rms(voice) < 1e-5:  # 空白占位的旁白：按没有旁白混，配乐才听得见
        spoken = []
    if spoken:
        tmp = out.with_name("旁白_整条.wav")
        write_wav(tmp, voice)
        voice *= 10 ** ((float(want.get("voice", -17)) - loudness(tmp)[0]) / 20)

    for sh in tl["shots"]:
        if sh["kind"] != "video" or not sh.get("sound") or not sh["info"].get("audio"):
            continue
        a, d = sh["sf"] / tl["fps"], (sh["ef"] - sh["sf"]) / tl["fps"]
        tempo = f",atempo={sh['speed']}" if 0.5 <= sh["speed"] <= 2 and sh["speed"] != 1 else ""
        if not tempo and sh["speed"] != 1:
            continue
        y = audio_stereo(Path(sh["path"]), start=sh["in"], dur=d * sh["speed"], af="highpass=f=90" + tempo)
        if _rms(y) < 1e-5:
            continue
        y = _edges(y * (10 ** (-22 / 20) / _rms(y)) * sh["sound"], 0.12, 0.18)
        i = round(a * SR)
        m = min(len(y), n - i)
        live[i : i + m] += y[:m]

    if tl["music"]:
        m = tl["music"]
        y = audio_stereo(Path(m["path"]), start=m["in"], dur=tl["dur"])
        if len(y) < n - SR // 2:
            raise KitError("配乐不够长，换一首或者把起点往前挪")
        music[: min(n, len(y))] = y[:n]
        if spoken:
            mask = np.zeros(n, bool)
            for a, b in spoken:
                mask[int(a * SR) : int(b * SR)] = True
            active = mask & (np.abs(voice).max(axis=1) > 10 ** (-40 / 20))
            music *= UNDER * _rms(voice[active]) / max(_rms(music[mask]), 1e-6)
            pts, last = [(0.0, 1.0)], 0.0
            lift = 10 ** (6 / 20)
            for a, b in [*spoken, (tl["dur"], tl["dur"])]:
                if a - last > 1.1:  # 没人说话超过一秒才抬，免得一上一下
                    r = 0.35
                    pts += [(last + 0.05, 1.0), (last + 0.05 + r, lift), (max(last + 0.06 + r, a - r), lift), (a, 1.0)] if last else [(0.0, lift), (max(0.01, a - r), lift), (a, 1.0)]
                last = b
            pts = sorted(pts, key=lambda p: p[0])
            music *= _ramp(pts, n)[:, None]
        else:
            tmp = out.with_name("配乐_截取.wav")
            write_wav(tmp, music / max(1.0, float(np.abs(music).max())))
            music *= 10 ** ((float(m["level"] if m["level"] is not None else want.get("music", -20)) - loudness(tmp)[0]) / 20) / max(1.0, float(np.abs(music).max()))
        music = _edges(music, 0.03 if tl["template"] in ("mix", "photo") else 0.6, min(1.8, tl["dur"] / 4))

    if not spoken and not tl["music"] and _rms(live) > 1e-5:  # 只有现场声的片子，也拉到正常响度
        tmp = out.with_name("现场声.wav")
        write_wav(tmp, live)
        live *= min(8.0, 10 ** ((float(want.get("music", -20)) - loudness(tmp)[0]) / 20))
    y = voice + music + live
    peak = float(np.abs(y).max())
    top = 10 ** (-2.0 / 20)
    if peak > top:
        y *= top / peak
    write_wav(out, y)
    lufs, tp = loudness(out)
    note.update(lufs=lufs, peak=tp, voice=bool(spoken), music=bool(tl["music"]), live=float(np.abs(live).max()) > 0)
    if spoken and tl["music"]:
        note["under"] = round(_db(_rms(voice[active])) - _db(_rms(music[active])), 1)
    return note
