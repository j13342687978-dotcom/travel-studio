"""配乐：找拍子、找能用的起点。只用 numpy，不用另装音乐分析库。"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .media import audio_mono
from .util import KitError, digest, stamp

SHORT = 12.0  # 比这短的当音效，不找拍子

SR, WIN, HOP = 22050, 1024, 256
RATE = SR / HOP


def _spectrum(y: np.ndarray) -> np.ndarray:
    y = np.pad(y, WIN // 2)
    n = 1 + (len(y) - WIN) // HOP
    idx = np.arange(WIN)[None] + HOP * np.arange(n)[:, None]
    return np.abs(np.fft.rfft(y[idx] * np.hanning(WIN).astype(np.float32), axis=1)).astype(np.float32)


def _bands(lo: float, hi: float, count: int) -> np.ndarray:
    mel = lambda f: 2595 * np.log10(1 + f / 700)
    edge = 700 * (10 ** (np.linspace(mel(lo), mel(hi), count + 2) / 2595) - 1)
    f = np.fft.rfftfreq(WIN, 1 / SR)
    out = np.zeros((count, len(f)), np.float32)
    for i in range(count):
        a, b, c = edge[i : i + 3]
        out[i] = np.clip(np.minimum((f - a) / (b - a), (c - f) / (c - b)), 0, None)
    return out


def _onset(spec: np.ndarray, lo: float, hi: float, count: int) -> np.ndarray:
    m = np.log1p(200 * spec @ _bands(lo, hi, count).T / WIN)
    d = np.maximum(0, m[2:] - m[:-2]).mean(axis=1)
    d = np.r_[0, d, 0]
    k = int(RATE * 1.0) | 1
    base = np.convolve(np.pad(d, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
    d = np.maximum(0, d - base)
    return d / (d.std() + 1e-9)


def _tempo(env: np.ndarray) -> float:
    """每拍多少帧：起音曲线的自相关，偏向每分钟 110 拍上下。"""
    e = env - env.mean()
    n = len(e)
    f = np.fft.rfft(e, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n] / np.arange(n, 0, -1)
    lags = np.arange(int(RATE * 60 / 200), int(RATE * 60 / 55))
    bpm = 60 * RATE / lags
    score = np.array([ac[k] + 0.5 * ac[min(n - 1, 2 * k)] + 0.25 * ac[min(n - 1, 4 * k)] for k in lags]) * np.exp(-0.5 * (np.log2(bpm / 110) / 0.8) ** 2)
    k = int(lags[int(np.argmax(score))])
    # 用 8 拍的峰再除 8，把一拍的长度量准
    c = 8 * k
    if c + k < n:
        w = max(2, k // 3)
        j = c - w + int(np.argmax(ac[c - w : c + w]))
        return j / 8
    return float(k)


def _track(env: np.ndarray, period: float) -> np.ndarray:
    """动态规划找拍点：既要落在起音上，又要间隔均匀。"""
    n = len(env)
    score = env.copy()
    back = -np.ones(n, int)
    lo, hi = int(round(period * 0.5)), int(round(period * 2))
    steps = np.arange(lo, hi + 1)
    cost = -100 * np.log(steps / period) ** 2
    for t in range(lo, n):
        k = steps[steps <= t]
        v = score[t - k] + cost[: len(k)]
        j = int(np.argmax(v))
        if v[j] > 0:
            score[t] += v[j]
            back[t] = t - k[j]
    t = n - 1 - int(np.argmax(score[::-1][: int(period * 2)]))
    path = []
    while t >= 0:
        path.append(t)
        t = back[t]
    return np.array(path[::-1])


def analyse(path: Path, cache: Path | None = None) -> dict:
    """返回 {bpm, beats, downs, dur, level, starts}，时间都是曲子里的秒数。"""
    store = cache / f"beats_{digest(stamp(path), 4)}.json" if cache else None
    if store and store.exists():
        return json.loads(store.read_text(encoding="utf-8"))
    y = audio_mono(path, SR)
    dur = len(y) / SR
    if not len(y) or float(np.abs(y).max()) < 1e-3:
        raise KitError(f"「{Path(path).name}」里没有声音", "换一首，或者重新下载一次")
    if dur < SHORT:
        return {"bpm": 0.0, "beats": [], "downs": [], "dur": round(dur, 2), "level": [], "starts": []}
    spec = _spectrum(y)
    env = _onset(spec, 60, 8000, 40)
    low = _onset(spec, 30, 160, 4)
    period = _tempo(env)
    frames = _track(env, period)
    beats = [round(float(f) / RATE, 3) for f in frames]
    phase = 0
    if len(frames) >= 8:  # 一小节按四拍算，低音最重的那一拍当第一拍
        hit = np.array([low[max(0, f - 3) : f + 4].max() for f in frames])
        phase = int(np.argmax([hit[p::4].mean() for p in range(4)]))
    downs = beats[phase::4]
    rms = np.sqrt(np.convolve((spec**2).sum(axis=1), np.ones(int(RATE)) / RATE, mode="same")) + 1e-9
    db = 20 * np.log10(rms / np.median(rms))
    level = [round(float(db[min(len(db) - 1, int(s * RATE))]), 1) for s in np.arange(0, dur, 0.5)]
    info = {"bpm": round(60 * RATE / period, 1), "beats": beats, "downs": downs, "dur": round(dur, 2), "level": level, "starts": _starts(downs, level, dur)}
    if store:
        store.parent.mkdir(parents=True, exist_ok=True)
        store.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return info


def _starts(downs: list[float], level: list[float], dur: float, want: float = 30) -> list[dict]:
    """能用的起点：从小节第一拍开始，往后 30 秒不突然变弱，而且越往后越饱满的排前面。"""
    lv = np.array(level)
    out = []
    for t in downs:
        a, b = int(t * 2), int(min(dur, t + want) * 2)
        if t + min(want, dur * 0.5) > dur - 3 or b - a < 12:
            continue
        seg = lv[a:b]
        dip = float(seg[2:].min())
        if dip < -14:
            continue
        rise = float(np.mean(seg[len(seg) // 3 :]) - np.mean(seg[: len(seg) // 6 + 1]))
        out.append({"at": round(t, 2), "dip": round(dip, 1), "rise": round(rise, 1), "score": round(rise * 0.6 + float(seg.mean()) * 0.4 + dip * 0.2, 2)})
    out.sort(key=lambda x: -x["score"])
    keep: list[dict] = []
    for x in out:
        if all(abs(x["at"] - k["at"]) > 8 for k in keep):
            keep.append(x)
        if len(keep) == 4:
            break
    return keep


def snap(cuts: list[float], beats: list[float], music_in: float, reach: float = 0.45) -> list[float]:
    """把一串切点挪到最近的拍子上（差太远就不挪）。cuts 是片子里的时间，拍子换算成片子时间。"""
    b = np.array(beats) - music_in
    b = b[b > 0.3]
    out, last = [], 0.0
    for c in cuts:
        if len(b):
            near = float(b[int(np.argmin(np.abs(b - c)))])
            if abs(near - c) <= reach and near > last + 0.4:
                c = near
        out.append(c)
        last = c
    return out
