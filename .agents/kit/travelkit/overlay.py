"""文字层：先算出哪些帧长得不一样，只截这些帧，再叠到底片上。"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .browser import SANDBOX_HINT, chrome, open_stage
from .cut import TAGS
from .util import KIT, KitError, need_bin, say


def take_issues(tl: dict, found: list[str]) -> None:
    """排版页面报上来的问题：开头带 ✗ 的（字被切掉、放不下）必须改，别的看一下。"""
    for x in found:
        box, x = (tl["bad"], x[1:]) if x.startswith("✗") else (tl["warn"], x)
        if x not in box:
            box.append(x)


def capture(tl: dict, cache: Path, workers: int = 3) -> tuple[list[str], Path]:
    """返回（每一帧用哪张图，图放在哪）。"""
    out = cache / "文字帧"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with chrome(tl["w"], tl["h"]) as pg:
        take_issues(tl, open_stage(pg, tl))
        sigs = pg.call("([n, f]) => { const r = []; for (let i = 0; i < n; i++) r.push(stage.seek(i / f)); return r; }", [tl["frames"], tl["fps"]])
    name, todo, order = {}, [], []
    for i, s in enumerate(sigs):
        if s not in name:
            name[s] = f"u{len(name):05d}"
            todo.append([name[s], i])
        order.append(name[s])
    slim = {k: tl[k] for k in ("w", "h", "fps", "dur", "title", "column", "source", "subs", "scenes", "brand")}
    slim["shots"] = [{"scene": s["scene"], "trans": s["trans"]} for s in tl["shots"]]
    job = cache / "截图任务.json"
    job.write_text(json.dumps({"tl": slim, "frames": todo, "out": str(out)}, ensure_ascii=False), encoding="utf-8")
    n = min(workers, max(1, len(todo) // 25))
    t = time.time()
    procs = [subprocess.Popen([sys.executable, "-X", "utf8", "-m", "travelkit.snap", str(job), str(k), str(n)], cwd=KIT, stderr=subprocess.PIPE) for k in range(n)]
    errs = [p.communicate()[1].decode("utf-8", "replace") for p in procs]
    if any(p.returncode for p in procs):
        raise KitError("截文字图没成功：" + next((e.strip().splitlines()[-1] for e in errs if e.strip()), "原因不明"), SANDBOX_HINT)
    say(f"  文字层：{len(sigs)} 帧里有 {len(todo)} 帧不一样，截图用了 {time.time() - t:.0f} 秒")
    return order, out


def compose(tl: dict, bg: Path, order: list[str], pics: Path, audio: Path | None, out: Path, draft: bool = False) -> None:
    # 两路都按帧号重排时间，不然底片和文字会差一两帧，换镜头时上一场的字会留个残影
    same = f"setpts=N/({tl['fps']}*TB)"
    vf = (f"[0:v]{same}[b];[1:v]{same},scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuva444p[o];[b][o]overlay=format=yuv420:eof_action=repeat" + (",scale=540:-2" if draft else "") + ",format=yuv420p[v]")
    enc = ["-preset", "veryfast", "-crf", "26"] if draft else ["-preset", "medium", "-crf", "18", "-maxrate", "9.5M", "-bufsize", "19M"]
    cmd = [need_bin("ffmpeg"), "-hide_banner", "-v", "error", "-y", "-i", str(bg), "-f", "image2pipe", "-framerate", str(tl["fps"]), "-c:v", "png", "-i", "-"]
    cmd += ["-i", str(audio)] if audio else []
    cmd += ["-filter_complex", vf, "-map", "[v]"] + (["-map", "2:a", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"] if audio else [])
    cmd += ["-frames:v", str(tl["frames"]), "-r", str(tl["fps"]), "-c:v", "libx264", *enc, *TAGS, "-movflags", "+faststart", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    last, data = None, b""
    try:
        for n in order:
            if n != last:
                last, data = n, (pics / f"{n}.png").read_bytes()
            p.stdin.write(data)
        p.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    err = p.stderr.read().decode("utf-8", "replace")
    if p.wait():
        raise KitError("合成没成功：" + "\n".join(err.strip().splitlines()[-4:]))
