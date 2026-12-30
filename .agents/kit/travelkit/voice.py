"""旁白：Mac 本机 AI 配音、自己的录音、空白占位三种来源，最后都变成「每场一个声音文件＋每句起止时间」。

稿子写在 片子.json 每一场的 say 里。改了哪一场就只重配哪一场。
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np

from . import align, brand, media, timeline
from .align import shown, spoken
from .util import CMD, IS_MAC, KitError, digest, ffmpeg, load_json, ok, resolve, save_json, say, stamp, warn

RATE = 48000
TARGET = -19.0  # 每场先拉到一样响，最后整条再统一定
TEST_TEXT = "清晨的海边，风还有点凉。沿着栈道慢慢走，二十分钟就能到灯塔。别忘了带上外套，还有你的相机。"


def settings(spec: dict, b: dict) -> dict:
    from .tts import DEFAULTS

    v = dict(DEFAULTS)
    if b.get("speaker"):
        v["speaker"] = b["speaker"]
    v.update(spec.get("voice") or {})
    return v


def key_of(lines: list[str], spec: dict, b: dict) -> str:
    v = settings(spec, b)
    return digest(lines, {k: v.get(k) for k in ("engine", "speaker", "instruct", "tempo", "model", "file", "seed")})


def recording(project: Path, v: dict) -> list | None:
    """自己的录音换没换：看大小、修改时间、降不降噪。不是自己录的，或者文件已经不在了，返回 None。"""
    if v["engine"] != "file" or not v.get("file"):
        return None
    try:
        return [*stamp(resolve(project, v["file"]))[1:], bool(v.get("clean", True))]
    except KitError:
        return None


def odd_pauses(marks: list, jobs: list[dict], y: np.ndarray, rate: int) -> list[str]:
    """漏念、重念以后，停顿的位置会不对：换场的地方几乎没停，旁边那一场中间反而停得久；或者一场中间停了很久。
    只比长短、不看绝对秒数，念得慢、停得久的人不会误报。"""
    db, gate = align.envelope(y, rate)
    gaps = [(a * align.STEP, b * align.STEP) for a, b in align.silences(db, gate, 0.3)]
    rows, k = [], 0
    for j in jobs:
        a, z = marks[k][0], marks[k + len(j["lines"]) - 1][1]
        k += len(j["lines"])
        rows.append((j["i"] + 1, a, z, max([q - p for p, q in gaps if p > a + 0.05 and q < z - 0.05] or [0])))
    out = [f"第 {n} 场（录音 {a:.1f} 到 {z:.1f} 秒）中间停了 {w:.1f} 秒" for n, a, z, w in rows if w >= 1.5]
    for (n, _, z, w), (m, a, _, v) in zip(rows, rows[1:]):
        if a - z < 0.35 and max(w, v) > a - z + 0.4:
            out.append(f"第 {n} 场和第 {m} 场之间（录音 {a:.1f} 秒处）几乎没停，旁边一场中间反而停了 {max(w, v):.1f} 秒")
    return out


def tidy(y: np.ndarray, rate: int) -> np.ndarray:
    """掐掉首尾空白，留一点点余量；切口做淡入淡出，不留「咔」声。"""
    db, gate = align.envelope(y, rate)
    on = np.flatnonzero(db > gate)
    if len(on):
        a, b = max(0, on[0] - 3), min(len(db), on[-1] + 12)
        y = y[int(a * align.STEP * rate) : int(b * align.STEP * rate)]
    n = min(len(y) // 4, int(0.012 * rate))
    y = y.copy()
    if n:
        y[:n] *= np.linspace(0, 1, n)
        y[-n:] *= np.linspace(1, 0, n)
    return y


def _save(y: np.ndarray, rate: int, out: Path, tempo: float = 1.0, clean: bool = False) -> None:
    """统一成 48k 单声道，去掉低频轰声，拉到一样响。"""
    raw = out.with_suffix(".raw.wav")
    media.write_wav(raw, y / max(1.0, float(np.abs(y).max())), rate)
    chain = ["highpass=f=70"] + (["afftdn=nr=10:nf=-45:tn=1", "deesser=i=0.25"] if clean else []) + ([f"atempo={tempo}"] if abs(tempo - 1) > 0.01 else [])
    ffmpeg("-i", raw, "-af", ",".join(chain), "-ar", str(RATE), "-ac", "1", out, what="整理旁白")
    lufs = media.loudness(out)[0]
    z = media.audio_mono(out, RATE) * 10 ** ((TARGET - lufs) / 20)
    media.write_wav(out, np.clip(z, -0.9, 0.9), RATE)
    raw.unlink(missing_ok=True)


def _own_recording(project: Path, v: dict, jobs: list[dict]) -> None:
    """自己录的一整条旁白：按稿子和停顿切到每一场。"""
    src = resolve(project, v["file"])
    y = media.audio_mono(src, 24000)
    if len(y) < 24000 or np.percentile(np.abs(y), 99) < 0.01:
        raise KitError(f"「{src.name}」" + (f"只有 {len(y) / 24000:.1f} 秒" if len(y) < 24000 else "里几乎没有声音"), "确认录音是好的、录全了，重新传一次")
    lines = [spoken(x) for j in jobs for x in j["lines"]]
    say(f"把「{src.name}」（{len(y) / 24000:.1f} 秒）按稿子对到 {len(lines)} 句……")
    marks = align.align(y, 24000, lines)
    for x in align.doubtful(marks, lines):
        warn("可能没对准或者念漏了：" + x)
    for x in odd_pauses(marks, jobs, y, 24000):
        warn(x + "，附近可能漏念或者多念了，请对方听一下这几秒")
    k = 0
    for j in jobs:
        m = marks[k : k + len(j["lines"])]
        k += len(j["lines"])
        a = max(0.0, m[0][0] - 0.06)
        j["audio"] = (y[int(a * 24000) : int((m[-1][1] + 0.12) * 24000)], 24000)


def make(project: Path, redo: list[int] | None = None) -> None:
    spec = timeline.load_spec(project)
    b = brand.load(spec)
    v = settings(spec, b)
    folder = project / "声音"
    folder.mkdir(exist_ok=True)
    book_path = folder / "旁白.json"
    book = load_json(book_path) if book_path.exists() else {"scenes": {}}
    jobs = [{"i": i, "lines": timeline.say_lines(sc)} for i, sc in enumerate(spec["scenes"]) if sc.get("say")]
    if not jobs:
        raise KitError("片子.json 里没有写旁白", "给每一场加上 \"say\": \"要念的话\"")
    have = [j["i"] + 1 for j in jobs]
    if miss := [x for x in redo or [] if x not in have]:
        raise KitError(f"第 {'、'.join(map(str, miss))} 场没有旁白", f"有旁白的是第 {'、'.join(map(str, have))} 场，按这个场号再跑")
    rec, seeds = recording(project, v), book.setdefault("seeds", {})
    fresh = rec is None or book.get("rec") == rec
    old = {x["key"]: x for x in book["scenes"].values()}
    for j in jobs:
        j["key"] = key_of(j["lines"], spec, b)
        got = book["scenes"].get(str(j["i"]))
        got = got if got and got["key"] == j["key"] else old.get(j["key"])  # 按内容找：前面加一场、删一场，后面的不用重配
        j["skip"] = bool(got and fresh and (folder / got["wav"]).exists() and (j["i"] + 1) not in (redo or []))
        j["got"] = got
    move = [(j, (folder / j["got"]["wav"]).read_bytes()) for j in jobs if j["skip"]]
    for j, data in move:  # 场号变了的，声音文件跟着改到新场号
        j["got"] = {**j["got"], "wav": f"{j['i'] + 1:02d}.wav"}
        if not (folder / j["got"]["wav"]).exists() or (folder / j["got"]["wav"]).read_bytes() != data:
            (folder / j["got"]["wav"]).write_bytes(data)
    book["scenes"] = {str(j["i"]): j["got"] for j in jobs if j["skip"]}
    todo = [j for j in jobs if not j["skip"]]
    if not todo:
        save_json(book_path, book)
        _tidy_up(project, folder, jobs)
        ok("旁白都是最新的，不用重配")
        return
    t0, words = time.time(), sum(align.syllables(spoken(x)) for j in todo for x in j["lines"])
    if v["engine"] == "file":
        if not v.get("file"):
            raise KitError("没写录音文件", "在 片子.json 里写 \"voice\": {\"engine\": \"file\", \"file\": \"录音.m4a\"}")
        todo = jobs
        _own_recording(project, v, jobs)
    elif v["engine"] == "silent":
        for j in todo:
            n = sum(align.syllables(spoken(x)) / 4.6 + 0.2 for x in j["lines"])
            j["audio"] = (np.zeros(int(n * 24000), np.float32), 24000)
    else:
        from . import tts

        say(f"配 {len(todo)} 场，约 {words:.0f} 个字，声音 {v['speaker']}……")
        with tts.open_engine(v) as engine:
            for j in todo:
                text = "".join(spoken(x) if re.search(r"[。！？!?，,；;：:、]$", x.strip()) else spoken(x) + "，" for x in j["lines"])
                text = re.sub(r"，$", "。", text)
                who = f"{v['speaker']}：{text}"  # 换过一版的，记住用的随机数，以后改语速、加场再配还是那一版
                seed = int(v.get("seed", 7)) + int(time.time()) % 1000 if (j["i"] + 1) in (redo or []) else seeds.get(who, int(v.get("seed", 7)))
                j["audio"], seeds[who] = engine.best(text, seed=seed), seed
                say(f"  第 {j['i'] + 1} 场好了，{len(j['audio'][0]) / j['audio'][1]:.1f} 秒")
    for j in todo:
        y, rate = j["audio"]
        out = folder / f"{j['i'] + 1:02d}.wav"
        if v["engine"] == "silent":
            media.write_wav(out, y, rate)
            marks, u = [], 0.0
            for x in j["lines"]:
                d = align.syllables(spoken(x)) / 4.6
                marks.append([round(u, 3), round(u + d, 3)])
                u += d + 0.2
        else:
            _save(tidy(y, rate), rate, out, float(v.get("tempo", 1.0)), clean=v["engine"] == "file" and v.get("clean", True))
            z = media.audio_mono(out, RATE)
            marks = [[round(a, 3), round(e, 3)] for a, e in align.align(z, RATE, [spoken(x) for x in j["lines"]])]
            _doubt(j, marks, z)
        dur = media.probe(out)["dur"]
        book["scenes"][str(j["i"])] = {"key": j["key"], "wav": out.name, "dur": round(dur, 3), "marks": marks}
    keep = {str(j["i"]) for j in jobs}
    book["scenes"] = {k: x for k, x in book["scenes"].items() if k in keep}
    book["engine"], book["speaker"], book["rec"] = v["engine"], v.get("speaker", ""), rec
    save_json(book_path, book)
    _tidy_up(project, folder, jobs)
    ok(f"旁白好了，用了 {time.time() - t0:.0f} 秒。听一遍 {folder}，" + ("不满意的重录，换掉原来的文件，再跑一次 voice" if v["engine"] == "file" else f"不满意的跑 {CMD} voice {project.name} --redo 场号"))


def _tidy_up(project: Path, folder: Path, jobs: list[dict]) -> None:
    """口播稿跟着更新；已经删掉的场，声音文件也拿走，免得听到早就不要的那句。"""
    script = ["# 口播稿", ""] + [f"{j['i'] + 1}. {''.join(shown(x) for x in j['lines'])}" for j in jobs]
    (project / "口播稿.md").write_text("\n".join(script) + "\n", encoding="utf-8")
    keep = {f"{j['i'] + 1:02d}.wav" for j in jobs}
    for p in folder.glob("[0-9][0-9].wav"):
        if p.name not in keep:
            p.unlink()


def _doubt(j: dict, marks: list, y: np.ndarray) -> None:
    n = sum(align.syllables(spoken(x)) for x in j["lines"])
    pace = n / max(0.2, marks[-1][1] - marks[0][0])
    if pace > 6.8 or pace < 2.6:
        warn(f"第 {j['i'] + 1} 场每秒 {pace:.1f} 个字，正常是 3.5 到 5.5，可能念漏或者多念了，听一下")
    for x in align.doubtful([tuple(m) for m in marks], [spoken(x) for x in j["lines"]]):
        warn(f"第 {j['i'] + 1} 场听一下：{x}")


def audition() -> Path:
    """每个现成的声音各念一遍同一段话，挑一个写进 设置.json 的 speaker。"""
    from . import tts
    from .util import ROOT

    out = ROOT / "试听"
    out.mkdir(exist_ok=True)
    with tts.open_engine(dict(tts.DEFAULTS)) as engine:
        for who, desc in tts.SPEAKERS.items():
            y, rate = engine.best(TEST_TEXT, seed=7, speaker=who)
            _save(tidy(y, rate), rate, out / f"{who}.wav")
            say(f"  {who}（{desc}）{len(y) / rate:.1f} 秒")
    ok(f"试听在 {out}。挑好以后，把名字写进 个性化设置/设置.json 的 speaker")
    return out
