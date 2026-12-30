"""自检：这台电脑能不能干活，哪一项缺了、怎么补。能真做一次的就真做一次。结果存成 自检报告.txt，遇到问题把它发出来。"""
from __future__ import annotations

import io
import platform
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

from .util import EXAMPLES, FONTS, IS_MAC, ROOT, KitError, boxed, chrome_path, find_bin, say

NEED_FILTERS = ["scale", "overlay", "perspective", "deshake", "gblur", "eq", "tpad", "setparams", "tile", "blackdetect", "freezedetect", "ebur128", "afftdn", "deesser", "atempo"]
AGAIN = "重新运行 bash .agents/kit/setup（沙盒外）"


def _out(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=20).stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def run() -> bool:
    lines: list[str] = []
    good = True

    def row(state: str, what: str, how: str = "") -> None:
        nonlocal good
        good &= state != "✗"
        lines.append(f"{state} {what}" + (f"\n    → {how}" if how and state != "✓" else ""))
        say(lines[-1])

    def really(what: str, how: str, fn) -> None:
        """真做一次，做不成就把原因写出来。"""
        try:
            fn()
            row("✓", what)
        except KitError as e:
            row("✗", f"{what}：不行。{str(e).splitlines()[0]}", e.hint or how)
        except Exception as e:  # noqa: BLE001 什么错都要写进报告
            row("✗", f"{what}：不行。{type(e).__name__} {str(e).splitlines()[0][:100] if str(e) else ''}", how)

    inside = boxed()
    if IS_MAC:
        ver = platform.mac_ver()[0]
        chip = _out(["sysctl", "-n", "machdep.cpu.brand_string"])
        mem = int(_out(["sysctl", "-n", "hw.memsize"]) or 0) / 2**30
        row("✓" if int(ver.split(".")[0]) >= 15 else "⚠", f"macOS {ver}" + (f"，{chip}" if chip else "") + (f"，内存 {mem:.0f} GB" if mem else ""), "建议先把系统升级到 macOS 15 以上")
        row("✓" if platform.machine() == "arm64" else "✗", f"芯片类型 {platform.machine()}", "这套配音只支持苹果芯片（M1 以上）")
    else:
        row("⚠", f"这台不是 Mac（{platform.platform()}），本机 AI 配音用不了，其他功能可以试跑")
    free = shutil.disk_usage(ROOT).free / 2**30
    row("✓" if free > 60 else "⚠" if free > 25 else "✗", f"硬盘还剩 {free:.0f} GB", "手机拍的 4K 视频很占地方，先腾出 60 GB 以上")
    if IS_MAC and any(x in ("Documents", "Desktop") for x in ROOT.parts):
        row("⚠", "工具包放在「文稿」或「桌面」里", "开了 iCloud 同步的话，会把几 GB 的模型和原片都传上去。把整个文件夹挪到「影片」里，再用 Codex 重新打开")
    row("✓" if sys.version_info[:2] >= (3, 11) else "✗", f"Python {platform.python_version()}", AGAIN)
    for lib in ("numpy", "pillow", "playwright"):
        try:
            row("✓", f"{lib} {metadata.version(lib)}")
        except metadata.PackageNotFoundError:
            row("✗", f"缺 {lib}", AGAIN)
    ff = find_bin("ffmpeg")
    if ff and find_bin("ffprobe"):
        names = {x.split()[1] for x in _out([ff, "-hide_banner", "-filters"]).splitlines() if len(x.split()) > 2}
        lack = [f for f in NEED_FILTERS if f not in names]
        if "intent" not in _out([ff, "-hide_banner", "-h", "filter=scale"]):
            lack.append("scale 的 HDR 换算")
        if "libx264" not in _out([ff, "-hide_banner", "-encoders"]):
            lack.append("H.264 编码")
        ver = _out([ff, "-version"]).split()
        row("✗" if lack else "✓", f"FFmpeg {ver[2] if len(ver) > 2 else '?'}（{ff}）" + (f"，缺 {'、'.join(lack)}" if lack else ""), "版本太旧，或者编得不全。" + AGAIN + "；还是缺，就查看自检报告中的错误详情")
        really("读手机拍的 HDR 视频", "查看自检报告中的错误详情", _hdr)
    else:
        row("✗", "没有 FFmpeg", AGAIN)
    fonts = [FONTS / "NotoSansSC-VF.ttf", FONTS / "NotoSerifSC-VF.ttf"]
    row("✓" if all(f.exists() and f.stat().st_size > 1e7 for f in fonts) else "✗", "中文字体", "字体文件没下全，在 GitHub Desktop 里点 Fetch 和 Pull 再来一次")
    if not chrome_path():
        row("✗", "没有 Google Chrome", "去 https://www.google.com/chrome/ 下载，拖进「应用程序」")
    elif inside:
        row("⚠", "Chrome 装了，但现在在 Codex 的沙盒里，没法试", "申请「在沙盒外运行」，再跑一次 doctor")
    else:
        really("用 Chrome 排字、截图", "打开一次 Chrome，把弹出来的提示都点完，再跑一次 doctor", _shot)
    if IS_MAC and not inside:
        really("转苹果手机的 HEIC 照片", "查看自检报告中的错误详情", _heic)
    if IS_MAC:
        from . import tts

        state, text, how = tts.status(inside)
        row(state, text, how)
    try:
        with tempfile.NamedTemporaryFile(dir=ROOT / "项目", delete=True):
            row("✓", "「项目」文件夹能写")
    except OSError:
        row("✗", "「项目」文件夹写不进去", "把整个工具包挪到「影片」里，再用 Codex 打开那一层")
    say("")
    say("都准备好了，可以开工。" if good else "先处理打 ✗ 的，再跑一次自检。")
    try:
        (ROOT / "自检报告.txt").write_text("\n".join(lines).replace(str(Path.home()), "~") + "\n", encoding="utf-8")
    except OSError:
        pass
    return good


def _hdr() -> None:
    """拿示例里那条 HDR 视频真读一帧，颜色要对：发灰、发黑都算没换算成功。"""
    from . import media

    clip = next(iter(sorted((EXAMPLES / "素材").glob("*_HDR.mov"))), None)
    if not clip:
        raise KitError("示例素材不全", "在 GitHub Desktop 里点 Fetch 和 Pull 再来一次")
    pic, _ = media.look(clip, 1.0, 270)
    if not 50 < float(pic.mean()) < 190:
        raise KitError(f"读出来的画面亮度不对（{pic.mean():.0f}）")


def _shot() -> None:
    from PIL import Image

    from .browser import chrome

    with chrome(540, 960) as pg:
        pg.open("stage.html")
        if not pg.call("() => fontsReady()"):
            raise KitError("字体没加载出来")
        pg.clear_background()
        im = Image.open(io.BytesIO(pg.layer()))
        if im.size != (540, 960) or im.mode != "RGBA" or im.getextrema()[3][0] != 0:
            raise KitError(f"截出来的图不对（{im.size}，{im.mode}）")


def _heic() -> None:
    from PIL import Image

    from . import media

    with tempfile.TemporaryDirectory() as tmp:
        box = Path(tmp)
        Image.new("RGB", (640, 480), "#2E7D8C").save(box / "a.jpg")
        subprocess.run([find_bin("sips") or "sips", "-s", "format", "heic", str(box / "a.jpg"), "--out", str(box / "a.heic")], capture_output=True, timeout=60, check=True)
        if Image.open(media.photo_ready(box / "a.heic", box / "缓存")).size != (640, 480):
            raise KitError("转出来的照片大小不对")
