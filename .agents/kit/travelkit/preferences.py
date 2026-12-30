"""本机创作偏好。按账号与栏目精确匹配，单次反馈只作候选。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from uuid import uuid4

from .util import BRAND_DIR, PROJECTS, KitError, find_project, load_json, nfc, save_json, say

HOME = BRAND_DIR / "创作偏好"
BINDING = "偏好范围.json"
OPTIONS = {
    "版式": ("画报", "经典"), "色调": ("晴空", "青山", "暖沙"),
    "标题字体": ("宋体", "黑体"), "封面位置": ("top", "bottom"),
    "节奏": ("slow", "normal", "fast"),
    "套图封面": ("路线", "亮点", "双封面"), "选片": (), "构图": (), "文案": (), "剪辑": (),
}


def clean(value: str) -> str:
    value = nfc(value.strip())
    if not value or len(value) > 100 or not value.isprintable():
        raise KitError("偏好和范围请用 1 到 100 个可显示的字符")
    return value


def scope(account=None, column=None) -> dict:
    return {key: clean(value) for key, value in (("账号", account), ("栏目", column)) if value is not None}


def file_for(group: dict) -> Path:
    raw = json.dumps(group, sort_keys=True, ensure_ascii=False).encode()
    return HOME / (hashlib.sha256(raw).hexdigest() + ".json")


def load(group: dict) -> dict:
    path = file_for(group)
    data = load_json(path) if path.exists() else {"范围": group, "默认": {}, "候选": {}}
    if data.get("范围") != group or any(not isinstance(data.get(k), dict) for k in ("默认", "候选")):
        raise KitError("本机偏好文件与所选范围不符，请检查 " + str(path))
    return data


def write(data: dict) -> None:
    path = file_for(data["范围"])
    temp = path.with_suffix("." + uuid4().hex + ".tmp")
    try:
        save_json(temp, data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def show(data: dict) -> None:
    pending = {k: v["值"] for k, v in data["候选"].items()}
    say(json.dumps({"范围": data["范围"], "默认": data["默认"], "候选（暂不套用）": pending}, ensure_ascii=False))


def start(folder: Path, spec: dict, kind: str, data: dict) -> None:
    save_json(folder / BINDING, {"范围": data["范围"], "编号": uuid4().hex})
    style = data["默认"]
    if kind == "video":
        if "节奏" in style:
            spec["pace"] = style["节奏"]
    else:
        if "标题字体" in style:
            spec.setdefault("brand", {})["titleFont"] = "serif" if style["标题字体"] == "宋体" else "sans"
        if spec["template"] in ("note", "social"):
            d = spec["data"]
            if "版式" in style:
                d["edition"] = style["版式"]
            if spec["template"] == "note" and d.get("edition") == "经典" and "套图封面" in style:
                cover = style["套图封面"]
                d["covers"] = ["路线", "亮点"] if cover == "双封面" else [cover]
                if "亮点" in d["covers"]:
                    d["words"] = ["【地点】", "【季节】", "【主题】"]
                    d["big"] = "【目的地英文】"
                    d["points"] = [{"t": f"【亮点{i}】", "d": ["【具体场景】", "【玩法】"]} for i in range(1, 5)]
            if "色调" in style and (spec["template"] == "note" or d.get("edition") == "画报"):
                d["look"] = style["色调"]
            if spec["template"] == "social" and "封面位置" in style:
                d["pos"] = style["封面位置"]
    show(data)


def record(data: dict, project_id: str, key: str, value: str, always: bool) -> None:
    value = clean(value)
    if key not in OPTIONS:
        raise KitError("偏好可选 " + "、".join(OPTIONS))
    if OPTIONS[key] and value not in OPTIONS[key]:
        raise KitError(key + "可选 " + "、".join(OPTIONS[key]))
    defaults, pending = data["默认"], data["候选"]
    previous = pending.get(key, {})
    repeated = previous.get("值") == value and previous.get("编号") != project_id
    if always or repeated or defaults.get(key) == value:
        defaults[key] = value
        pending.pop(key, None)
    else:
        pending[key] = {"值": value, "编号": project_id}
    write(data)


def run(a) -> None:
    group = scope(a.account, a.column)
    binding = None
    if a.project is not None:
        folder = find_project(a.project).resolve()
        if folder.parent != PROJECTS.resolve() or not any((folder / n).is_file() for n in ("片子.json", "海报.json")):
            raise KitError("只能使用项目目录里的个人作品")
        path = folder / BINDING
        if path.exists():
            binding = load_json(path)
            if group and binding["范围"] != group:
                raise KitError("项目已有其他账号或栏目，未修改偏好")
            group = binding["范围"]
        else:
            binding = {"范围": group, "编号": uuid4().hex}
    data = load(group)
    if a.rest == ["show"] and not a.always:
        pass
    elif len(a.rest) == 3 and a.rest[0] == "record" and binding:
        record(data, binding["编号"], a.rest[1], a.rest[2], a.always)
        if not path.exists():
            save_json(path, binding)
    elif len(a.rest) == 2 and a.rest[0] == "forget" and not a.always:
        key = a.rest[1]
        if key not in OPTIONS:
            raise KitError("偏好可选 " + "、".join(OPTIONS))
        for field in ("默认", "候选"):
            data[field].pop(key, None)
        write(data)
    elif a.rest == ["clear"] and not a.always:
        file_for(group).unlink(missing_ok=True)
        data = load(group)
    else:
        raise KitError("请用 prefs show、record <键> <值> --project <项目>、forget <键> 或 clear")
    show(data)
