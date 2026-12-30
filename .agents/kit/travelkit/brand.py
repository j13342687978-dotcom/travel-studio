"""个性化设置：署名、标志、颜色、口号、授权标记都从 个性化设置/设置.json 读。没填的不画，出图时列出还缺什么。"""
from __future__ import annotations

import difflib
import re
import shutil
from pathlib import Path

from .util import BRAND_DIR, KIT, WEB, KitError, load_json

SLOTS = {"name": "昵称", "credit": "署名", "license": "授权标记", "phone": "电话", "slogan": "口号", "logo": "标志图片", "qr": "二维码图片"}
_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
KNOWN = ["说明", "name", "credit", "slogan", "logo", "logoOnDark", "licenseLabel", "license", "phone", "qr", "qrNote", "theme", "colors", "titleFont", "speaker", "loudness", "banned"]


OWN = {"设置.json": "设置_空白.json", "个人偏好.md": "个人偏好_空白.md"}  # 自己填的那份不进仓库，工具更新时才不会打架


def ensure() -> None:
    """第一次用的时候，从空白的复制一份给自己填。"""
    for mine, blank in OWN.items():
        if not (BRAND_DIR / mine).exists() and (KIT / "templates" / blank).exists():
            BRAND_DIR.mkdir(exist_ok=True)
            shutil.copyfile(KIT / "templates" / blank, BRAND_DIR / mine)


def load(project: dict | None = None) -> dict:
    ensure()
    b = load_json(BRAND_DIR / "设置.json")
    for k in b:
        if k not in KNOWN:
            near = difflib.get_close_matches(k, KNOWN, 1, 0.6)
            raise KitError(f"设置.json 里的「{k}」不认识" + (f"，是不是想写 {near[0]}？" if near else ""), "能写的有：" + "、".join(x for x in KNOWN if x != "说明"))
    b.update({k: v for k, v in ((project or {}).get("brand") or {}).items()})
    themes = load_json(WEB / "themes.json")
    name = b.get("theme") or "晴空"
    if name not in themes or name == "说明":
        raise KitError(f"没有叫「{name}」的配色", "可以选：" + "、".join(k for k in themes if k != "说明"))
    colors = dict(themes[name])
    for k, v in (b.get("colors") or {}).items():
        if k not in colors:
            raise KitError(f"设置.json 的 colors 里没有「{k}」这一项", "能写的有：" + "、".join(colors))
        if not _COLOR.match(str(v)):
            raise KitError(f"设置.json 里 {k} 的颜色写错了：{v}", "要写成 #0E5A6B 这样，井号加六位")
        colors[k] = v
    b["colors"] = colors
    for k in ("logo", "logoOnDark", "qr"):
        if b.get(k):
            p = Path(b[k])
            p = p if p.is_absolute() else BRAND_DIR.parent / p if (BRAND_DIR.parent / p).exists() else BRAND_DIR / p.name
            if not p.exists():
                raise KitError(f"设置.json 写的{SLOTS.get(k, '标志图片')}找不到：{b[k]}", "把图片放进「个性化设置」文件夹，这里写文件名")
            b[k] = str(p)
    b["dark"] = luminance(colors["bg"]) < 0.2
    return b


def images(b: dict) -> list[str]:
    """标志和二维码图合不合用。"""
    from PIL import Image

    out = []
    if b.get("qr"):
        w, h = Image.open(b["qr"]).size
        if abs(w / h - 1) > 0.04:
            out.append(f"二维码图是 {w}×{h}，不是正方形，放上去会很小。只截二维码那一块，四周留一点白")
        elif min(w, h) < 300:
            out.append(f"二维码图只有 {w}×{h}，印出来可能扫不了，换张大的")
    if b.get("logo") and not b.get("logoOnDark"):
        out.append("只有一个标志，放在照片上可能看不清。再准备一张白色的，写到 logoOnDark")
    return out


def missing(b: dict, keys: list[str]) -> list[str]:
    return [SLOTS[k] for k in keys if not b.get(k)]


def readable(color: str, backs: list[str], need: float = 4.6) -> str:
    """强调色写成小字时看得清的版本：一点点压深（深色底就提亮），直到对比够。"""
    rgb = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    goal = 255 if luminance(backs[0]) < 0.2 else 0
    for k in range(0, 21):
        mixed = "#" + "".join(f"{round(v + (goal - v) * k / 20):02X}" for v in rgb)
        if all(contrast(mixed, x) >= need for x in backs):
            return mixed
    return "#FFFFFF" if goal else "#000000"


def css(b: dict) -> str:
    c = dict(b["colors"])
    c["accentText"] = readable(c["accent"], [c["card"], c["bg"], c["tint"]])  # 小字用
    c["accentBig"] = readable(c["accent"], [c["card"], c["bg"]], 3.1)  # 大数字用，更鲜一点
    kebab = lambda s: re.sub(r"([A-Z0-9])", r"-\1", s).lower()  # onPrimary → on-primary
    v = "".join(f"--{kebab(k)}:{x};" for k, x in c.items())
    title = "'Kit Serif','Kit Sans',serif" if b.get("titleFont", "serif") == "serif" else "'Kit Sans',sans-serif"
    return f":root{{{v}--shade:#0B1115;--title:{title};--body:'Kit Sans',sans-serif;}}"


def luminance(hexcolor: str) -> float:
    ch = [int(hexcolor[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a: str, b: str) -> float:
    x, y = sorted((luminance(a), luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def color_warnings(b: dict) -> list[str]:
    c = b["colors"]
    pairs = [("ink", "bg", 4.5, "正文字和底色"), ("ink2", "card", 4.5, "次要字和卡片"), ("onPrimary", "primary", 4.5, "主色块上的字"), ("primary", "bg", 3.0, "主色大字和底色"), ("onAccent", "accent", 3.0, "强调色块上的字")]
    return [f"{what}对比只有 {contrast(c[x], c[y]):.1f}，看着会费劲（至少要 {need}）" for x, y, need, what in pairs if contrast(c[x], c[y]) < need]
