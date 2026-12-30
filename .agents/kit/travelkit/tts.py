"""Mac 本机 AI 配音：Qwen3-TTS（Apache-2.0，可商用），用 mlx-audio 在苹果芯片上跑。

已知的坑，代码里都处理了：
- 语言要写 chinese，写 zh 不认；
- 模型自己不支持调语速，要快慢用 tempo（FFmpeg 变速不变调）；
- 偶尔会把句尾切掉、或者念得特别慢，所以每段配完都量一遍，不对就换个种子重来；
- 长段落要自己按句号切开。
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import time
import urllib.error
import urllib.request
from contextlib import contextmanager, redirect_stdout
from pathlib import Path

import numpy as np

from .align import STEP, envelope, syllables
from .util import CMD, IS_MAC, KIT, ROOT, KitError, load_json, need_outside, ok, say, warn

DEFAULTS = {"engine": "qwen3", "speaker": "Serena", "instruct": "用自然、亲切的语气说，像在给朋友介绍好玩的地方", "tempo": 1.0, "seed": 7}
SPEAKERS = {"Serena": "温柔年轻女声", "Vivian": "明亮年轻女声", "Uncle_Fu": "低沉成熟男声"}
MODEL_DIR = ROOT / "模型" / "Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit"
LIST = KIT / "voice_model.json"


# ---------- 模型文件 ----------
def missing_files() -> list[dict]:
    return [f for f in load_json(LIST)["files"] if not (MODEL_DIR / f["path"]).exists() or (MODEL_DIR / f["path"]).stat().st_size != f["size"]]


def fetch(source: str = "hf") -> None:
    """下载配音模型，约 3.1 GB。断了可以接着下，下完逐个核对校验码。"""
    need_outside("要联网")
    book = load_json(LIST)
    todo = missing_files()
    if not todo:
        ok("配音模型已经在了")
        return
    say(f"下载配音模型，还差 {sum(f['size'] for f in todo) / 1e9:.1f} GB，来自 {'魔搭' if source == 'cn' else 'Hugging Face'}……")
    for f in todo:
        out = MODEL_DIR / f["path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.name + ".part")
        url = book["sources"][source].format(repo=book["repo"], revision=book["revision"], path=f["path"])
        if part.exists() and part.stat().st_size > f["size"]:
            part.unlink()  # 比原文件还大：两个下载同时往里写过，接不上了
        for turn in range(6):
            have = part.stat().st_size if part.exists() else 0
            if have >= f["size"]:
                break
            req = urllib.request.Request(url, headers={"User-Agent": "travelkit", **({"Range": f"bytes={have}-"} if have else {})})
            try:
                with urllib.request.urlopen(req, timeout=60) as r, part.open("ab" if (more := have > 0 and (r.headers.get("Content-Range") or "").startswith(f"bytes {have}-")) else "wb") as w:
                    done, last = have if more else 0, time.time()
                    while chunk := r.read(1 << 20):
                        w.write(chunk)
                        done += len(chunk)
                        if time.time() - last > 15:
                            last = time.time()
                            say(f"  {f['path']} {done / f['size'] * 100:.0f}%")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise KitError(f"下载站上没有 {f['path']}", "再跑也没用，请核对语音模型配置") from None
                say(f"  下载站回了 {e.code}，等一下再试")
                time.sleep(2 + turn * 3)
            except OSError as e:
                say(f"  网络断了一下（{e}），接着下")
                time.sleep(2 + turn * 3)
        if not part.exists() or part.stat().st_size != f["size"]:
            raise KitError(f"{f['path']} 没下完整", f"网络不稳，再跑一次 {CMD} fetch-voice；在内地加 --cn")
        h = hashlib.sha256()
        with part.open("rb") as r:
            while chunk := r.read(1 << 22):
                h.update(chunk)
        if h.hexdigest() != f["sha256"]:
            part.unlink()
            raise KitError(f"{f['path']} 校验没通过，已删掉", "再跑一次重新下载")
        part.replace(out)
    ok(f"配音模型下好了：{MODEL_DIR}")


def status(boxed: bool) -> tuple[str, str, str]:
    """给自检用：（记号，说明，怎么办）。"""
    from importlib.util import find_spec

    if not find_spec("mlx_audio"):
        return "⚠", "本机 AI 配音还没装（不配旁白可以不管）", "运行 bash .agents/kit/setup"
    lack = missing_files()
    if lack:
        return "⚠", f"配音模型没下全，差 {sum(f['size'] for f in lack) / 1e9:.1f} GB", f"运行 {CMD} fetch-voice，在内地加 --cn"
    if boxed:
        return "⚠", "配音装好了，但现在在 Codex 沙盒里，没法试显卡", "申请「在沙盒外运行」，再跑一次 doctor"
    try:
        import mlx.core as mx

        if not mx.metal.is_available():
            return "✗", "用不了显卡，配音跑不了", "确认是在沙盒外运行，重启电脑再试"
    except Exception as e:  # noqa: BLE001 导入失败的原因很多，原样告诉用户
        return "✗", f"配音库加载不了：{str(e).splitlines()[0][:80]}", "重新运行 bash .agents/kit/setup"
    return "✓", "本机 AI 配音能用", ""


# ---------- 配音 ----------
def pieces(text: str, limit: int = 70) -> list[str]:
    """长段落按句号切，每段不超过七十来个字。"""
    out: list[str] = []
    for s in re.split(r"(?<=[。！？!?])", text):
        if not s.strip():
            continue
        if out and syllables(out[-1] + s) <= limit:
            out[-1] += s
        else:
            out.append(s)
    return out or [text]


def judge(y: np.ndarray, rate: int, text: str) -> tuple[float, str]:
    """配得对不对：太快、太慢、句尾被切、中间停太久，都扣分。返回（扣多少分，原因）。"""
    if len(y) < rate * 0.2 or float(np.abs(y).max()) < 1e-3:
        return 9.0, "没有声音"
    db, gate = envelope(y, rate)
    on = np.flatnonzero(db > gate)
    said = (on[-1] - on[0] + 1) * STEP
    pace = syllables(text) / max(0.2, said)
    bad, why = 0.0, []
    if pace > 6.6 or pace < 2.9:
        bad += abs(np.log(pace / 4.6)) * 4
        why.append(f"每秒 {pace:.1f} 个字")
    tail = float(db[-4:].mean() - np.percentile(db[on], 60))
    if tail > -14:  # 收尾处还很响，多半是最后一个字被切了
        bad += 2.0
        why.append("句尾像被切了")
    quiet = np.r_[False, db < gate, False]
    edge = np.flatnonzero(quiet[1:] != quiet[:-1])
    longest = max([(b - a) * STEP for a, b in zip(edge[::2], edge[1::2]) if a > on[0] and b < on[-1]] or [0])
    if longest > 1.3:
        bad += 1.0
        why.append(f"中间停了 {longest:.1f} 秒")
    return bad, "、".join(why)


class Qwen3:
    def __init__(self, v: dict):
        self.v = v
        os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")  # 不然会冒一行英文提醒，看着像出错
        import mlx.core as mx
        from mlx_audio.tts.utils import load_model

        self.mx = mx
        heard = io.StringIO()
        with redirect_stdout(heard):  # 它加载时自己打印的英文也收起来，但「没加载成」的那种不能吞
            self.model = load_model(str(Path(v.get("model") or MODEL_DIR).expanduser()))
        if bad := re.search(r"Could not load .*", heard.getvalue()):
            raise KitError(f"配音模型没加载好：{bad[0][:160]}", f"多半是没下全，运行 {CMD} fetch-voice，在内地加 --cn")

    def once(self, text: str, seed: int, speaker: str) -> tuple[np.ndarray, int]:
        self.mx.random.seed(seed)
        parts, rate = [], 24000
        # 每秒 12.5 格。按字数给个上限，模型偶尔停不下来时不会一直算
        limit = int(syllables(text) / 2.5 * 12.5 + 50)
        for r in self.model.generate_custom_voice(text=text, speaker=speaker, language="chinese", instruct=self.v.get("instruct") or None, max_tokens=limit):
            parts.append(np.array(r.audio.astype(self.mx.float32)).reshape(-1))
            rate = int(r.sample_rate)
        return np.concatenate(parts) if parts else np.zeros(0, np.float32), rate

    def best(self, text: str, seed: int = 7, speaker: str | None = None, tries: int = 4) -> tuple[np.ndarray, int]:
        who = speaker or self.v["speaker"]
        out, rate = [], 24000
        for p in pieces(text):
            keep = None
            for k in range(tries):
                y, rate = self.once(p, seed + k * 101, who)
                bad, why = judge(y, rate, p)
                if keep is None or bad < keep[0]:
                    keep = (bad, why, y)
                if bad == 0:
                    break
            if keep[0] > 0:
                warn(f"「{p[:14]}……」配了 {tries} 次还是{keep[1]}，听一下，不行就改几个字")
            out += [keep[2], np.zeros(int(0.28 * rate), np.float32)]
        return np.concatenate(out[:-1]), rate


@contextmanager
def open_engine(v: dict):
    if v.get("speaker") not in SPEAKERS:
        raise KitError(f"没有叫「{v.get('speaker')}」的声音", "可以选：" + "、".join(f"{k}（{d}）" for k, d in SPEAKERS.items()))
    if not IS_MAC:
        raise KitError("本机 AI 配音只能在苹果芯片的 Mac 上跑", "在别的电脑上先用 \"engine\": \"silent\" 看节奏，或者用自己的录音")
    need_outside("要用显卡")
    if missing_files() and not v.get("model"):
        raise KitError("配音模型还没下好", f"运行 {CMD} fetch-voice，在内地加 --cn")
    try:
        engine = Qwen3(v)
    except ImportError as e:
        raise KitError(f"配音库没装好：{e}", "重新运行 bash .agents/kit/setup") from None
    yield engine
