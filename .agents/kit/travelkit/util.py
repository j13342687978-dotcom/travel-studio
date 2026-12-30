"""公用小工具：找程序、读写 JSON、跑命令。报错一律说人话，并告诉下一步怎么办。"""
from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent  # 工具本身，在 .agents/kit 里
ROOT = KIT.parent.parent  # 打开的那个文件夹：个性化设置、示例、项目、手册都在这一层
WEB = KIT / "web"
FONTS = WEB / "fonts"
BRAND_DIR = ROOT / "个性化设置"
PROJECTS = ROOT / "项目"
EXAMPLES = ROOT / "示例"
IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts", ".m2ts"}
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff"}
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".aiff", ".aif"}


CMD = r".\kit.cmd" if IS_WIN else "bash .agents/kit/kit"  # 提示里写的命令前缀


class KitError(Exception):
    """能说清楚原因的错误。hint 写下一步怎么办。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


class NeedOutside(KitError):
    """要在 Codex 的沙盒外面跑。"""


def boxed() -> bool:
    """是不是在 Codex 的沙盒里。Mac 上现在的值是 seatbelt，以后可能会变，所以有值就算。"""
    return bool(os.environ.get("CODEX_SANDBOX"))


def need_outside(why: str) -> None:
    """沙盒里 Chrome、显卡、系统自带的转图工具都用不了，硬试会反复弹「意外退出」或者写出坏文件，
    所以先认出来，直接说清楚。"""
    if boxed():
        raise NeedOutside(f"这一步{why}，在 Codex 的沙盒里跑不了", "请申请「在沙盒外运行」同一条命令，得到批准后再跑。不要在沙盒里反复重试")


def say(text: str = "") -> None:
    print(text, flush=True)


def ok(text: str) -> None:
    say("✓ " + text)


def warn(text: str) -> None:
    say("⚠ " + text)


# ---------- 找程序 ----------
# 桌面应用启动的命令常常读不到终端里的 PATH，所以常见安装位置都找一遍。
_BIN_DIRS = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]
_FULL = "/opt/homebrew/opt/ffmpeg-full/bin"  # 装了全功能版就优先用它
_found: dict[str, str] = {}


def find_bin(name: str) -> str | None:
    if name in _found:
        return _found[name]
    custom = os.environ.get("KIT_" + name.upper())
    hit = custom if custom and Path(custom).exists() else None
    if not hit and name in ("ffmpeg", "ffprobe") and (Path(_FULL) / name).exists():
        hit = str(Path(_FULL) / name)
    hit = hit or shutil.which(name)
    if not hit:
        for folder in _BIN_DIRS:
            if (Path(folder) / name).exists():
                hit = str(Path(folder) / name)
                break
    if hit:
        _found[name] = hit
    return hit


def need_bin(name: str) -> str:
    hit = find_bin(name)
    if not hit:
        raise KitError(f"这台电脑上没找到 {name}", "重新运行 bash .agents/kit/setup（沙盒外），会把它装上")
    return hit


def chrome_path() -> str | None:
    custom = os.environ.get("KIT_CHROME")
    places = [custom] if custom else []
    if IS_MAC:
        app = "Google Chrome.app/Contents/MacOS/Google Chrome"
        places += [f"/Applications/{app}", str(Path.home() / "Applications" / app)]
    elif IS_WIN:
        places += [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                   r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    else:
        places += [shutil.which("google-chrome") or "", shutil.which("chromium") or ""]
    return next((p for p in places if p and Path(p).exists()), None)


def run(cmd: list, *, capture: bool = False, data: bytes | None = None, text: bool = True, what: str = "") -> subprocess.CompletedProcess:
    """跑一条命令。失败时把最后几行原因带出来。"""
    cmd = [str(c) for c in cmd]
    kw: dict = {"stdout": subprocess.PIPE if capture else subprocess.DEVNULL, "stderr": subprocess.PIPE}
    kw.update({"stdin": subprocess.DEVNULL} if data is None else {"input": data})
    p = subprocess.run(cmd, **kw)
    err = p.stderr.decode("utf-8", "replace")
    if p.returncode:
        tail = "\n".join(err.strip().splitlines()[-6:])
        raise KitError(f"{what or Path(cmd[0]).stem} 没跑成功\n{tail}")
    if capture and text:
        p.stdout = p.stdout.decode("utf-8", "replace")
    p.stderr = err
    return p


def ffmpeg(*args, capture: bool = False, text: bool = True, what: str = "处理画面或声音") -> subprocess.CompletedProcess:
    return run([need_bin("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-y", *args], capture=capture, text=text, what=what)


# ---------- 文件 ----------
def _json_hint(raw: str, e: json.JSONDecodeError) -> str:
    """JSON 写错了，猜最可能的原因。"""
    lines = raw.splitlines()
    here = lines[e.lineno - 1] if 0 < e.lineno <= len(lines) else ""
    before = next((x for x in reversed(lines[: max(0, e.lineno - 1)]) if x.strip()), "")
    if re.search(r"(^|[\s,{\[])//|/\*", here) or re.search(r"[\s,]//", before):
        return "JSON 里不能写注释，把 // 和后面的字删掉"
    if e.pos >= len(raw.rstrip()) - 1 and raw.count("{") + raw.count("[") > raw.count("}") + raw.count("]"):
        return "多半是末尾少了右括号 } 或 ]"
    if here[e.colno - 1 : e.colno] in tuple("，：；、"):
        return f"「{here[e.colno - 1]}」打成了中文标点，换成英文的"
    if re.search(r"[“”]", here) and here.count('"') % 2 == 0 and re.match(r"\s*[“”]|.*:\s*[“”]", here):
        return "字的两边要用英文引号，这一行用成了中文引号“”"
    if before.rstrip().endswith(",") and here.strip()[:1] in "}]":
        return f"上一行末尾多了一个逗号，删掉。上一行是：{before.strip()[:60]}"
    if re.search(r",\s*[}\]]", here):
        return "右括号前面多了一个逗号，删掉"
    if "delimiter" in e.msg and here[e.colno - 1 : e.colno] not in ('"', "{", "[") or here.count('"') % 2:
        return "字里面夹了英文引号，换成「」；或者这一行少了一个引号"
    if "delimiter" in e.msg:
        return f"多半是上一行末尾少了英文逗号。上一行是：{before.strip()[:60]}"
    if "，" in here or "：" in here:
        return "字段之间要用英文的逗号和冒号，看看这一行有没有打成中文的"
    return f"看看这一行和上一行的逗号、引号、括号。上一行是：{before.strip()[:60]}"


def load_json(path: Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise KitError(f"没有这个文件：{path}")
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise KitError(f"{path.name} 的编码不对", "用 UTF-8 重新存一次") from None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        lines = raw.splitlines()
        near = lines[e.lineno - 1].strip()[:80] if 0 < e.lineno <= len(lines) else ""
        raise KitError(f"{path.name} 第 {e.lineno} 行写错了：{near}", _json_hint(raw, e)) from None


def save_json(path: Path, data) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


BOX = f"{dt.datetime.now():%Y%m%d_%H%M%S}"  # 一次命令换下来的旧成品都放进同一个文件夹


def shelve(folder: Path, names: list[str], keep: int = 10) -> None:
    """要被换掉的旧成品先挪进「旧版」，不直接删。旧版只留最近 keep 次，别的文件一律不碰。"""
    old = [n for n in dict.fromkeys(names) if (folder / n).is_file()]
    if not old:
        return
    box = folder / "旧版" / BOX
    box.mkdir(parents=True, exist_ok=True)
    for n in old:
        shutil.move(folder / n, box / n)
    for p in sorted(x for x in (folder / "旧版").iterdir() if x.is_dir() and re.fullmatch(r"(\d{4}|\d{8})_\d{6}", x.name))[:-keep]:
        shutil.rmtree(p, ignore_errors=True)


def digest(*parts) -> str:
    h = hashlib.sha1()
    for p in parts:
        h.update(json.dumps(p, ensure_ascii=False, sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def stamp(path: Path) -> list:
    s = Path(path).stat()
    return [str(path), s.st_size, int(s.st_mtime)]


def find_project(name: str) -> Path:
    """项目可以写完整路径，也可以只写文件夹名里的几个字。"""
    if not name:
        raise KitError("没说是哪个项目", f"例如：{CMD} plan 香港一日")
    p = Path(name).expanduser()
    if p.is_file():
        p = p.parent
    if p.is_dir():
        return p.resolve()
    every = [d for base in (PROJECTS, EXAMPLES) if base.exists() for d in sorted(base.iterdir()) if d.is_dir() and (base == PROJECTS or (d / "海报.json").exists() or (d / "片子.json").exists())]
    bare = lambda d: re.sub(r"^\d{8}_", "", nfc(d.name))  # 去掉日期再比
    want, hits = nfc(name), []
    for same in (lambda d: want in (nfc(d.name), bare(d)), lambda d: bare(d).startswith(want), lambda d: want in nfc(d.name)):  # 越像的越优先
        hits = hits or [d for d in every if same(d)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise KitError(f"没找到叫「{name}」的项目", f"先看看「项目」文件夹里有什么，或者用 {CMD} new 新建一个")
    raise KitError(f"「{name}」对上了 {len(hits)} 个项目：" + "、".join(d.name for d in hits), "把名字写完整一些")


def nfc(text: str) -> str:
    """苹果电脑有时把「が」「é」存成两个字符，比名字之前先统一。"""
    return unicodedata.normalize("NFC", str(text))


def clean_name(text: str) -> str:
    """能当文件夹名的写法。单引号也去掉，不然拼片子的时候会出错。"""
    return re.sub(r"""[\\/:*?"'<>|\s]+""", "_", nfc(text)).strip("_.")


def resolve(project: Path, src: str) -> Path:
    """素材路径：先从项目文件夹找，再从工具包根目录找，再到「素材」的子文件夹里按名字找。"""
    p = Path(src).expanduser()
    for cand in ([p] if p.is_absolute() else [project / p, project / "素材" / p, ROOT / p]):
        if cand.is_file():
            return cand
    folder = project / "素材"
    files = [x for x in folder.rglob("*") if x.is_file() and not x.name.startswith(".")] if folder.exists() else []
    hits = [x for x in files if nfc(x.as_posix()).endswith("/" + nfc(p.as_posix()))]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise KitError(f"叫「{src}」的素材有 {len(hits)} 个：" + "、".join(x.relative_to(folder).as_posix() for x in hits[:4]), "把子文件夹的名字一起写上，比如 第一天/IMG_0001.mp4")
    digits = lambda s: re.findall(r"\d+", Path(nfc(s)).stem)
    near = [n for n in difflib.get_close_matches(nfc(p.name), [nfc(x.name) for x in files], 5, 0.6) if digits(n) == digits(p.name)]  # 编号不一样就是另一条，不猜
    names = "、".join(sorted(nfc(x.relative_to(folder).as_posix()) for x in files if x.suffix.lower() == p.suffix.lower())[:12])
    raise KitError(f"找不到素材：{src}", f"是不是「{near[0]}」？文件名要一字不差，连后缀一起写" if near else f"可能删了，或者改了名。素材里同类的有：{names or '没有'}。打开素材总览图认准是哪一条再换" if names else f"素材要放在 {folder} 里，文件名要一字不差，连后缀一起写")


def blank(x) -> bool:
    """模板里的占位，比如【实拍】：整个名字就是一对括号。真的文件名带【】的不算。"""
    return bool(re.fullmatch(r"\s*【[^【】]*】\s*", str(x)))


def label_font(size: int):
    """检查图上写说明用的字体。"""
    from PIL import ImageFont

    f = ImageFont.truetype(str(FONTS / "NotoSansSC-VF.ttf"), size)
    try:
        f.set_variation_by_axes([500])
    except OSError:
        pass
    return f


def hms(sec: float) -> str:
    return f"{int(sec // 60)}:{sec % 60:04.1f}"


def srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def text_len(s: str) -> float:
    """按阅读量算字数：汉字算 1，数字和字母算半个，标点空格不算。"""
    n = 0.0
    for c in s:
        if "\u4e00" <= c <= "\u9fff":
            n += 1
        elif c.isalnum():
            n += 0.5
    return n
