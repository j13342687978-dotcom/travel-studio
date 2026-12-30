"""新建项目：建好文件夹，放一份能直接改的空白模板。"""
from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path

from . import poster, preferences, scan, timeline
from .util import CMD, EXAMPLES, KIT, PROJECTS, KitError, clean_name, load_json, ok, save_json, say

COPY = """# 分享草稿（按需填写）

## 标题

## 旅行片段

## 分享前
- 核对地点、时间、费用口径与素材署名。
- 遮挡证件、车牌和私人信息，按需说明 AI 内容。
"""

FACTS = """# 旅行记录

个人体验和实际花费以本人的记录为准。当前信息注明查证日期，预算与实付分开。

| 项目 | 内容或金额 | 来源 | 日期 | 币种、人数或备注 |
|---|---|---|---|---|
"""


def _folder(name: str) -> Path:
    if re.search(r"[/\\]", name):
        raise KitError(f"名字里不能有斜杠：{name}", "只写项目名，不写路径，比如 香港一日。项目都会建在「项目」文件夹里")
    clean = clean_name(re.sub(r"^\d{8}_", "", name))
    if not clean:
        raise KitError("名字里没有能用的字")
    folder = PROJECTS / f"{dt.date.today():%Y%m%d}_{clean}"
    if folder.exists():
        raise KitError(f"已经有这个项目了：{folder.name}", "换个名字，或者接着做原来那个")
    (folder / "素材").mkdir(parents=True)
    (folder / "发布文案.md").write_text(COPY, encoding="utf-8")
    (folder / "核对表.md").write_text(FACTS, encoding="utf-8")
    with (folder / scan.SOURCES).open("w", encoding="utf-8-sig", newline="") as fp:
        csv.writer(fp).writerow(scan.HEAD)
    return folder


def copy(which: str, name: str = "", theme: str = "") -> None:
    """把示例复制成自己的项目，去掉示例署名，换上 设置.json 里的。用来看自己的风格是什么样。"""
    which = Path(which).name
    hits = [d for d in sorted(EXAMPLES.iterdir()) if d.is_dir() and which and which in d.name and any((d / n).exists() for n in ("片子.json", "海报.json"))]
    if len(hits) != 1:
        raise KitError(f"没有叫「{which}」的示例" if not hits else f"「{which}」对上了 {len(hits)} 个示例", "可以写 " + "、".join(d.name for d in sorted(EXAMPLES.iterdir()) if any((d / n).exists() for n in ("片子.json", "海报.json"))))
    src = next(hits[0] / n for n in ("片子.json", "海报.json") if (hits[0] / n).exists())
    spec = load_json(src)
    spec.pop("brand", None)
    (spec.get("voice") or {}).pop("speaker", None)  # 声音也跟着自己的偏好走
    if theme:
        spec["brand"] = {"theme": theme}
    folder = _folder(name or "试_" + hits[0].name + ("_" + theme if theme else ""))
    save_json(folder / src.name, spec)
    ok(f"建好了：{folder}")
    say(f"  运行 {CMD} {'render' if src.name == '片子.json' else 'poster'} {folder.name}")


def new(kind: str, template: str, name: str, account=None, column=None) -> None:
    kinds = {"video": timeline.TEMPLATES, "poster": poster.TEMPLATES, "视频": timeline.TEMPLATES, "海报": poster.TEMPLATES}
    if kind not in kinds:
        raise KitError(f"不认识「{kind}」", "写 video 或 poster")
    kind = {"视频": "video", "海报": "poster"}.get(kind, kind)
    if template not in kinds[kind]:
        names = "、".join(f"{k}（{v['name'] if isinstance(v, dict) else v}）" for k, v in kinds[kind].items())
        raise KitError(f"没有「{template}」这个模板", "可以写 " + names)
    prefs = preferences.load(preferences.scope(account, column))
    spec = load_json(KIT / "templates" / f"{kind}_{template}.json")
    folder = _folder(name)
    preferences.start(folder, spec, kind, prefs)
    save_json(folder / ("片子.json" if kind == "video" else "海报.json"), spec)
    ok(f"建好了：{folder}")
    say(f"  1. 把素材放进 {folder / '素材'}")
    say(f"  2. 运行 {CMD} scan {folder.name} 看素材" + ("" if kind == "video" else "，对着总览图认清每张是哪里；再改 海报.json，把【】都换掉"))
    say(f"  3. 改 片子.json，再运行 {CMD} plan {folder.name}" if kind == "video" else f"  3. 运行 {CMD} poster {folder.name}")
