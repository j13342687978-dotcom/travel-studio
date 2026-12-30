"""命令入口。平时由 Codex 来跑，人不用记。"""
from __future__ import annotations

import argparse
import re
import sys
import traceback
from pathlib import Path

from .util import CMD, ROOT, KitError, NeedOutside, find_project, say

HELP = f"""我的旅行工作室

  {CMD} doctor                      自检，看这台电脑缺什么（沙盒外）
  {CMD} fetch-voice [--cn]          下载配音模型，约 3.1 GB（沙盒外；在内地加 --cn）
  {CMD} new video <模板> <名字>      新建视频项目，模板：mix 混剪、voice 旁白、photo 照片、guide 攻略
  {CMD} new poster <模板> <名字>     新建海报项目，模板：note 小红书套图、tour 旅行长图、guide 攻略、festival 节日、social 封面配图
  {CMD} copy <示例> [--theme 手记]   把示例复制成自己的项目，套用个人风格，看看是什么样

  new 和 prefs 可加 --account 账号、--column 栏目，省略时使用独立的未命名范围
  {CMD} prefs show [--project 项目]      查看默认和待确认的偏好
  {CMD} prefs record <键> <值> --project 项目 [--always]   记录反馈，--always 立即设为默认
  {CMD} prefs forget <键>               忘记一项偏好
  {CMD} prefs clear                     清空当前范围

  视频
  {CMD} scan <项目>                 看素材，出总览图和素材表（素材里有 HEIC 照片时要沙盒外）
  {CMD} voices                      试听现成的旁白声音（沙盒外）
  {CMD} voice <项目> [--redo 3,5]   配旁白，改过的场才重配（沙盒外）
  {CMD} plan <项目>                 算时间表，列出问题（素材里有 HEIC 照片时要沙盒外）
  {CMD} preview <项目>              每场一格的分镜预览（沙盒外）
  {CMD} render <项目> [--draft]     出成片、封面、字幕，并检查（沙盒外）
  {CMD} frame <项目> <秒> [<秒>…]    从成片里取几帧放大看

  海报
  {CMD} poster <项目> [--slots]     出海报；--slots 只看空白版式，没填的地方画成虚线框（沙盒外）

  「沙盒外」的命令要启动 Chrome 或用显卡，在 Codex 里跑要先申请批准。
"""


class _Args(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # 不甩英文用法
        raise KitError("这条命令的写法不对：" + message, f"运行 {CMD} 看每条命令怎么写")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help", "help"):
        say(HELP)
        return
    ap = _Args(prog="kit", add_help=False)
    ap.add_argument("cmd")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--slots", action="store_true")
    ap.add_argument("--cn", action="store_true")
    ap.add_argument("--redo", default="")
    ap.add_argument("--theme", default="")
    ap.add_argument("--account")
    ap.add_argument("--column")
    ap.add_argument("--project")
    ap.add_argument("--always", action="store_true")
    a = None
    try:
        a = ap.parse_args(argv)
        code = _go(a)
    except NeedOutside as e:
        say(f"✗ {e}\n→ {e.hint}")
        sys.exit(4)
    except KitError as e:
        say(f"✗ {e}" + (f"\n→ {e.hint}" if e.hint else ""))
        sys.exit(2)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:  # noqa: BLE001 没想到的错误：屏幕上一句话，详细的存成文件
        where = _keep(a, argv)
        say(f"✗ 工具自己出错了：{type(e).__name__}，{str(e).splitlines()[0][:120] if str(e) else '没有说明'}")
        say(f"→ 先看看刚改的那几行有没有写错；详情见：{where}")
        sys.exit(1)
    sys.exit(code)


def _keep(a, argv: list[str]) -> Path:
    folder = ROOT
    try:
        folder = find_project(a.rest[0]) / "检查"
        folder.mkdir(exist_ok=True)
    except Exception:  # noqa: BLE001 找不到项目就存在最外层
        folder = ROOT
    out = folder / "出错详情.txt"
    out.write_text("命令：" + " ".join(argv) + "\n\n" + traceback.format_exc(), encoding="utf-8")
    return out


def _go(a) -> int:
    from . import brand

    brand.ensure()  # 第一次用：放好自己填的 设置.json 和 个人偏好.md
    one = a.rest[0] if a.rest else ""
    if a.cmd == "prefs":
        from . import preferences

        preferences.run(a)
        return 0
    if a.always or a.project is not None or (a.cmd != "new" and (a.account is not None or a.column is not None)):
        raise KitError("账号和栏目只用于 new 和 prefs，--always 和 --project 只用于 prefs")
    if a.cmd == "doctor":
        from . import doctor

        return 0 if doctor.run() else 1
    if a.cmd == "new":
        from . import create

        if len(a.rest) < 3:
            raise KitError("还差名字", f"例如：{CMD} new video mix 香港一日")
        create.new(a.rest[0], a.rest[1], " ".join(a.rest[2:]), a.account, a.column)
        return 0
    if a.cmd == "copy":
        from . import create

        create.copy(one, " ".join(a.rest[1:]), a.theme)
        return 0
    if a.cmd == "fetch-voice":
        from . import tts

        tts.fetch("cn" if a.cn else "hf")
        return 0
    if a.cmd == "voices":
        from . import voice

        voice.audition()
        return 0
    if a.cmd not in ("scan", "voice", "plan", "preview", "render", "frame", "poster"):
        raise KitError(f"没有「{a.cmd}」这个命令", f"运行 {CMD} 看全部命令")
    project = find_project(one)
    if a.cmd == "scan":
        from . import scan

        scan.run(project)
    elif a.cmd == "voice":
        from . import voice

        voice.make(project, [int(x) for x in re.findall(r"\d+", a.redo)])
    elif a.cmd == "plan":
        from . import timeline, video

        return 0 if video.show(timeline.build(project)) else 2
    elif a.cmd == "preview":
        from . import timeline, video

        tl = timeline.build(project)
        pic = video.preview(project, tl)
        good = video.show(tl)
        say(f"分镜预览：{pic}")
        return 0 if good else 2
    elif a.cmd == "render":
        from . import video

        video.render(project, draft=a.draft)
    elif a.cmd == "frame":
        from . import video

        at = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", " ".join(a.rest[1:]))]
        if not at:
            raise KitError("还差秒数", f"例如：{CMD} frame {project.name} 3.5 12")
        video.frames(project, at)
    elif a.cmd == "poster":
        from . import poster

        poster.make(project, slots=a.slots)
    return 0
