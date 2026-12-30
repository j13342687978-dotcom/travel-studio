"""把 片子.json 算成一条时间线：每场几秒、每个镜头取哪一段、每行字什么时候出现。同时把看得出来的问题列出来。"""
from __future__ import annotations

import re
from pathlib import Path

from . import align, beats, brand, media, schema, words
from .align import shown, spoken
from .scan import label, rights
from .util import KitError, blank, load_json, resolve, text_len

SPEC = "片子.json"
SIZES = {"9:16": (1080, 1920)}  # 只做竖屏；横屏要另排一套版面，别只改数字
TEMPLATES = {
    "mix": {"name": "实拍混剪", "dur": 2.2, "trans": "cut", "snap": True},
    "voice": {"name": "实拍加旁白", "dur": 3.0, "trans": "cut", "snap": False},
    "photo": {"name": "照片短片", "dur": 3.0, "trans": "fade", "snap": True},
    "guide": {"name": "攻略讲解", "dur": 4.0, "trans": "cut", "snap": False},
}
PACE = {"fast": 0.7, "normal": 1.0, "slow": 1.4}
READ, READ_SMALL = 7.0, 9.0  # 每秒读几个字：大字 7，小字 9
FADE = 0.4
CARDS = {"route", "ways", "price", "hours", "list", "facts", "day"}


class Report:
    def __init__(self):
        self.bad: list[str] = []
        self.warn: list[str] = []


def load_spec(project: Path) -> dict:
    return align.on_screen(schema.video(load_json(project / SPEC)))


def say_lines(scene: dict) -> list[str]:
    """旁白拆成字幕行。say 写成一段就自动拆，写成列表就照列表。"""
    s = scene.get("say")
    if not s:
        return []
    return [x for x in s if x.strip()] if isinstance(s, list) else align.split_lines(s)


def shots_of(scene: dict) -> list[dict]:
    if scene.get("shots"):
        return [dict(x) for x in scene["shots"]]
    if scene.get("media"):
        keep = ("media", "in", "speed", "exact", "focus", "fit", "move", "sound", "stabilize", "look")
        return [{k: scene[k] for k in keep if k in scene}]
    return []


def pick_fps(spec: dict, project: Path) -> int:
    want = spec.get("fps", "auto")
    if want != "auto":
        return int(want)
    votes = {30: 0.0, 25: 0.0, 24: 0.0}
    for sc in spec["scenes"]:
        for sh in shots_of(sc):
            info = media.probe(resolve(project, sh["media"]))
            f = info.get("fps", 0) if info["kind"] == "video" else 0
            if f:
                near = 25 if abs(f - 25) < 0.5 or abs(f - 50) < 0.5 else 24 if abs(f - 24) < 0.5 or abs(f - 48) < 0.5 else 30
                votes[near] += 1
    return max(votes, key=lambda k: (votes[k], k)) if any(votes.values()) else 30


def _texts(spec: dict) -> list[tuple[str, str]]:
    """片子里所有会给人看到、听到的字，配上它在哪。"""
    out = [("标题", str(x)) for x in spec.get("title", [])] + [({"kicker": "小标题", "column": "栏目名", "source": "出处"}[k], spec[k]) for k in ("kicker", "column", "source") if spec.get(k)]
    out += [("封面标题", str(x)) for x in (spec.get("cover") or {}).get("title", [])] + ([("封面小标题", spec["cover"]["kicker"])] if (spec.get("cover") or {}).get("kicker") else [])

    def walk(v, where):
        if isinstance(v, str):
            out.append((where, v))
        elif isinstance(v, list):
            for x in v:
                walk(x, where)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in ("type", "from", "to", "line", "best", "hint"):
                    walk(x, where)

    for i, sc in enumerate(spec["scenes"], 1):
        for k in ("place", "note", "text", "say", "head", "source", "lines", "cta"):
            if sc.get(k):
                walk(sc[k], f"第 {i} 场")
        if sc.get("card"):
            walk(sc["card"], f"第 {i} 场的卡片")
    return out


def check_words(texts: list[tuple[str, str]], b: dict, rep: Report, final: bool = False) -> None:
    for where, t in texts:
        if "【" in t:
            (rep.bad if final else rep.warn).append(f"{where}还有没换掉的空：{t[:24]}")
        if re.search(r"[{}|]", shown(t)):
            rep.bad.append(f"{where}的念法标注写得不对，要写成 {{显示|念法}}：{t[:30]}")
    bad, soft = words.check([(w, shown(t)) for w, t in texts], b.get("banned") or [])
    rep.bad += bad
    rep.warn += soft


def _view(layout: str, W: int, H: int) -> tuple[int, int, int, int]:
    """实拍放在画面的哪一块。split 是上面实拍、下面信息卡。"""
    if layout == "split":
        return 0, 0, W, int(H * 0.40) // 2 * 2
    return 0, 0, W, H


def _rows(card: dict) -> int:
    return len(card.get("rows") or card.get("stops") or []) + (1 if card.get("type") == "price" and card.get("total") is not False else 0)


def _row_times(card: dict, start: float, end: float, line_at: list[float]) -> list[float]:
    rows = card.get("rows") or card.get("stops") or []
    n = len(rows)
    if not n:
        return []
    lead = 0.45
    room = max(0.6, (end - start) - lead - 2.0)
    step = min(1.1, room / max(1, n))
    out = []
    for i, r in enumerate(rows):
        k = r.get("line") if isinstance(r, dict) else None
        out.append(line_at[k] if isinstance(k, int) and k < len(line_at) else start + lead + i * step)
    return out


def build(project: Path, spec: dict | None = None, final: bool = False) -> dict:
    """final 是正式出片：占位没换、旁白没配，都算没做完。"""
    from .voice import key_of, recording, settings

    spec = spec or load_spec(project)
    tpl = TEMPLATES[spec["template"]]
    b = brand.load(spec)
    rep = Report()
    W, H = SIZES[spec.get("ratio", "9:16")]
    cache = project / "缓存"
    pace = PACE.get(spec.get("pace", "normal"), 1.0)
    media.need_heic([resolve(project, m["media"]) for sc in spec["scenes"] for m in shots_of(sc) if not blank(m["media"])], cache)
    check_words(_texts(spec) + [("口号", b.get("slogan") or "")], b, rep, final)
    for i, sc in enumerate(spec["scenes"], 1):
        for m in shots_of(sc):
            if blank(m["media"]):
                rep.bad.append(f"第 {i} 场的素材还没换：{m['media']}")
    if blank((spec.get("music") or {}).get("file", "")):
        (rep.bad if final else rep.warn).append("配乐还没换：" + spec["music"]["file"])
        spec["music"] = None
    if any("还没换" in x and "素材" in x for x in rep.bad):
        raise KitError("片子.json 里还有占位没换：\n" + "\n".join("  - " + x for x in rep.bad), "先把【】里的素材文件名写上")
    fps = pick_fps(spec, project)  # 占位查完才读素材，不然只会说「找不到素材：【…】」

    # ---- 配乐 ----
    music = None
    if (spec.get("music") or {}).get("file"):
        m = spec["music"]
        path = resolve(project, m["file"])
        info = beats.analyse(path, cache)
        start_at = m.get("in")
        if start_at is None:
            start_at = info["starts"][0]["at"] if info["starts"] else 0.0
        music = {"path": str(path), "in": float(start_at), "info": info, "level": m.get("level")}


    # ---- 旁白 ----
    voice_file = project / "声音" / "旁白.json"
    voice = load_json(voice_file) if voice_file.exists() else {"scenes": {}}
    estimated = False
    rec = recording(project, settings(spec, b))
    same_rec = rec is None or voice.get("rec") == rec  # 自己的录音换过，旧的切片就不算数
    if any(sc.get("say") for sc in spec["scenes"]) and (spec.get("voice") or {}).get("engine") == "silent":
        (rep.bad if final else rep.warn).append("旁白还是空白占位，只能看节奏。换成 qwen3 或自己的录音，再出正式的")

    # ---- 每场多长 ----
    scenes, t = [], 0.0
    for i, sc in enumerate(spec["scenes"]):
        lines = say_lines(sc)
        if isinstance(sc.get("say"), str):
            for x in align.rough(lines):
                rep.warn.append(f"第 {i + 1} 场有一句太长又没标点，工具自己断开了：{x}。断得不对就加个逗号，或者把 say 写成列表")
        item = {"i": i, "raw": sc, "lines": lines, "end_card": bool(sc.get("end"))}
        if lines:
            got = voice["scenes"].get(str(i))
            lead = 0.5 if i == 0 else 0.12
            if got and same_rec and got.get("key") == key_of(lines, spec, b):
                item.update(wav=str(project / "声音" / got["wav"]), vdur=got["dur"], marks=got["marks"])
            else:
                estimated = True
                marks, u = [], 0.0
                for ln in lines:
                    d = align.syllables(spoken(ln)) / 4.6
                    marks.append([u, u + d])
                    u += d + (0.3 if re.search(r"[。！？!?]$", ln.strip()) else 0.14)
                item.update(wav=None, vdur=marks[-1][1], marks=marks)
            item["lead"] = lead
            dur = lead + item["vdur"] + 0.28 + float(sc.get("pause", 0))
            dur = max(dur, float(sc.get("dur", 0)))
        elif sc.get("dur"):
            dur = float(sc["dur"])
        elif sc.get("beats") and music and len(music["info"]["beats"]) > 1:
            dur = float(sc["beats"]) * 60 / music["info"]["bpm"]
        else:
            words = text_len(" ".join(str(sc.get(k, "")) for k in ("place", "note", "text", "head")) + " ".join(sc.get("lines", [])))
            card_words = text_len(" ".join(v for _, v in _texts({"scenes": [{"card": sc.get("card")}]}))) if sc.get("card") else 0
            dur = max(tpl["dur"] * pace, words / READ + 0.9, max(card_words / READ_SMALL + 2.6, _rows(sc["card"]) * 1.0 + 2.6) * max(1.0, pace) if sc.get("card") else 0, 3.0 if sc.get("end") else 0)
        item["dur"] = dur
        scenes.append(item)

    # ---- 标题要停够：开头几场没有自己的字，标题就跨过去；都有字，就把第一场拉长 ----
    head_n = 0
    if [x for x in spec.get("title", []) if x]:
        hold = float(spec.get("titleHold", max(2.2, text_len("".join(spec["title"])) / 6 + 0.9)))
        own = lambda s: any(s["raw"].get(k) for k in ("place", "text", "head", "card", "end"))
        head_n = next((i for i, s in enumerate(scenes) if own(s)), len(scenes)) or 1
        if spec["template"] == "guide":
            head_n = 1
        used = 0.0
        for k in range(head_n):
            used += scenes[k]["dur"]
            if used >= hold - 0.05:
                head_n = k + 1
                break
        if used < hold:
            scenes[head_n - 1]["dur"] += hold - used

    # ---- 配乐从哪起：片长出来以后才好挑 ----
    if music and (spec["music"].get("in") is None):
        need = sum(s["dur"] for s in scenes) + 0.5
        music["in"] = float(next((x["at"] for x in music["info"]["starts"] if x["at"] + need <= music["info"]["dur"]), 0.0))

    # ---- 切点对拍子 ----
    if music and spec.get("snap", tpl["snap"]) and not any(s["lines"] for s in scenes):
        cuts, u = [], 0.0
        for s in scenes:
            u += s["dur"]
            cuts.append(u)
        cuts = beats.snap(cuts, music["info"]["beats"], music["in"])
        u = 0.0
        for s, c in zip(scenes, cuts):
            s["dur"], u = c - u, c
    for s in scenes:
        s["sf"] = round(t * fps)
        t += s["dur"]
        s["ef"] = round(t * fps)
    total = scenes[-1]["ef"]
    if music and music["in"] + total / fps > music["info"]["dur"] + 0.05:
        spare = music["info"]["dur"] - total / fps
        rep.bad.append(f"配乐「{Path(music['path']).name}」只有 {music['info']['dur']:.0f} 秒，片子要 {total / fps:.1f} 秒，换一首长一点的" if spare < 0 else f"配乐从 {music['in']:.1f} 秒起不够用到片尾，把 music 的 in 改到 {spare:.1f} 以前")

    # ---- 镜头 ----
    shots, subs, layers = [], [], []
    steps = [s for s in scenes if s["raw"].get("head") or s["raw"].get("card")] if spec["template"] == "guide" else []
    for s in scenes:
        sc, a, z = s["raw"], s["sf"] / fps, s["ef"] / fps
        line_at = [a + s["lead"] + m[0] for m in s["marks"]] if s["lines"] else []
        mine = shots_of(sc)
        layout = sc.get("layout") or ("split" if sc.get("card") and mine else "paper" if not mine else "full")
        view = _view(layout, W, H)
        if mine and len(mine) * 0.6 > (z - a) + 0.05:
            rep.bad.append(f"第 {s['i'] + 1} 场只有 {z - a:.1f} 秒，放不下 {len(mine)} 个镜头，每个至少 0.6 秒")
            mine = mine[: max(1, int((z - a) / 0.6))]
        if mine:
            edge = [s["sf"]]
            for k in range(1, len(mine)):
                ln = mine[k].get("line")
                at = line_at[ln] - 0.05 if isinstance(ln, int) and ln < len(line_at) else line_at[round(k * len(line_at) / len(mine))] - 0.05 if len(line_at) >= len(mine) else a + (z - a) * k / len(mine)
                edge.append(max(edge[-1] + round(0.6 * fps), round(at * fps)))
            edge.append(s["ef"])
            for k, sh in enumerate(mine):
                shots.append(_shot(project, sh, s["i"], edge[k], edge[k + 1], fps, view, W, H, sc.get("trans", tpl["trans"]) if k == 0 else "cut", rep, cache, spec))
        else:
            shots.append({"scene": s["i"], "kind": "paper", "sf": s["sf"], "ef": s["ef"], "trans": sc.get("trans", tpl["trans"]), "view": view})
        # 结尾的大字和旁白说的一样，就不再出一遍字幕（字幕文件里照样有）
        plain = lambda x: re.sub(r"[\W_]", "", shown(x))
        same = bool(sc.get("end") and s["lines"]) and plain("".join(s["lines"])) == plain("".join(sc.get("lines") or []))
        for k, ln in enumerate(s["lines"]):
            u = line_at[k] - 0.03
            nxt = line_at[k + 1] - 0.03 if k + 1 < len(s["lines"]) else z
            v = a + s["lead"] + s["marks"][k][1]
            text = align.clean(shown(ln))
            subs.append({"s": max(a, u), "e": nxt if nxt - v < 0.7 else v + 0.3, "text": text, **({"quiet": True} if same else {})})
            if align.width(text) > 17 and not same:
                rep.warn.append(f"第 {s['i'] + 1} 场有一条字幕太长，超过 17 个字宽会缩得很小：{text}")
        layers.append(_layer(sc, s, a, z, layout, view, line_at, steps, rep, spec, W, H))

    _repeat(shots, fps, rep)
    for sh in shots:
        n = (sh["ef"] - sh["sf"]) / fps
        if sh["kind"] == "video" and n > 7.5 and sh["view"][3] == H:
            rep.warn.append(f"第 {sh['scene'] + 1} 场一个画面放了 {n:.1f} 秒，超过 7 秒容易闷，中间换一个镜头")
    run_ = 0.0
    for lay in layers:
        run_ = run_ + lay["e"] - lay["s"] if lay["layout"] == "paper" else 0.0
        if run_ > 20:
            rep.warn.append(f"到 {lay['e']:.0f} 秒为止连着 {run_:.0f} 秒都是纸面卡片，中间插一段实拍")
            break
    rep.warn += [x for x in brand.images(b) if "标志" in x]
    title = _title(spec, layers, rep, head_n)
    used = [s.get("src") or s["path"] for s in shots if s["kind"] != "paper"] + ([music["path"]] if music else [])
    must, soft = rights(project, used, " ".join(v for _, v in _texts(spec)))
    (rep.bad if final else rep.warn).extend(must)
    rep.warn += soft
    return {"w": W, "h": H, "fps": fps, "frames": total, "dur": total / fps, "template": spec["template"], "title": title, "column": spec.get("column", ""),
            "source": spec.get("source", ""), "scenes": layers, "subs": subs, "shots": shots, "music": music, "brand": b,
            "voice": [{"wav": s["wav"], "at": s["sf"] / fps + s["lead"], "dur": s["vdur"]} for s in scenes if s["lines"]], "estimated": estimated,
            "bad": rep.bad, "warn": rep.warn, "spec": spec}


def _shot(project, sh, scene, sf, ef, fps, view, W, H, trans, rep, cache, spec) -> dict:
    path = resolve(project, sh["media"])
    info = media.probe(path)
    where = f"第 {scene + 1} 场「{path.name}」"
    dur = (ef - sf) / fps
    focus = tuple(float(x) for x in sh.get("focus", (0.5, 0.5)))
    out = {"scene": scene, "kind": info["kind"], "path": str(path), "sf": sf, "ef": ef, "trans": trans, "view": view, "focus": focus, "fit": sh.get("fit", "cover"),
           "speed": float(sh.get("speed", 1)), "sound": float(sh.get("sound", 0)), "stabilize": bool(sh.get("stabilize")), "look": sh.get("look") or {}, "info": info}
    if info["kind"] == "photo":
        ready = media.photo_ready(path, cache)
        from PIL import Image

        w, h = Image.open(ready).size
        out.update(path=str(ready), src=str(path), move=sh.get("move", "in" if spec["template"] == "photo" else "none"), w=w, h=h)
        out["in"] = 0.0
    elif info["kind"] == "video":
        w, h = info["w"], info["h"]
        out["step"] = 0
        if not out["sound"] and not sh.get("exact"):
            even, step = even_speed(info["fps"], out["speed"], fps)
            if dur * even <= info["dur"] - 0.05 or dur * out["speed"] > info["dur"] - 0.05:  # 调速以后反而不够长，就用原速
                out["speed"], out["step"] = even, step
        need = dur * out["speed"]
        start = sh.get("in")
        if start is None:
            start = _best_in(project, path, need, info)
        start = float(start)
        if start < 0:
            rep.warn.append(f"{where}的 in 写成了负数，从头开始用")
            start = 0.0
        if start + need > info["dur"] - 0.03:
            moved = info["dur"] - need - 0.05
            if moved >= 0:
                rep.warn.append(f"{where}从 {start:.1f} 秒起不够长，自动提前到 {moved:.1f} 秒")
                start = moved
            else:
                rep.bad.append(f"{where}只有 {info['dur']:.1f} 秒，这里要用 {need:.1f} 秒。换长一点的，或者用 shots 接两条")
                start = 0.0
        if out["speed"] < 0.95 and info["fps"] * out["speed"] < fps - 1:
            rep.warn.append(f"{where}原片 {info['fps']:.0f} 帧，放慢到 {out['speed']} 倍会一顿一顿，要放慢就用 60 帧拍的")
        out.update({"in": round(start, 3)}, w=w, h=h)
    else:
        raise KitError(f"{where}只有声音，没有画面", "换一条视频或照片；要当配乐，写到 music 里")
    if out["fit"] == "cover":
        _, _, cw, ch = media.crop_box(w, h, view[2] / view[3], focus)
        grow = max(view[2] / cw, view[3] / ch)
        if grow > 1.6:
            rep.warn.append(f"{where}裁完要放大 {grow:.1f} 倍，会糊。换竖着拍的，或者写 \"fit\": \"blur\"，整张放中间、上下虚化")
    return out


def even_speed(src: float, want: float, fps: int) -> tuple[float, int]:
    """原片帧率和成片不一样时，稍微改一点速度，让每隔固定几帧取一帧，横移的画面就不会一顿一顿。
    例：25 帧的原片放进 30 帧的成片，按 1.2 倍速逐帧取。改动超过两成半就不改。返回（速度，隔几帧取一帧）。"""
    k = max(1, round(src * want / fps))
    speed = k * fps / src
    return (speed, k) if abs(speed / want - 1) <= 0.26 else (want, 0)


def _best_in(project: Path, path: Path, need: float, info: dict) -> float:
    table = project / "素材表.json"
    if table.exists():
        for x in load_json(table).get("items", []):
            if x.get("name") == label(project, path) and x.get("best"):
                a, b = x["best"]
                if a + need <= info["dur"] - 0.1:
                    return a
    return max(0.0, (info["dur"] - need) / 2)


def _layer(sc, s, a, z, layout, view, line_at, steps, rep, spec, W, H) -> dict:
    lay = {"s": a, "e": z, "layout": layout, "view": view, "paper": layout == "paper"}
    for k in ("place", "placePos", "note", "text", "head", "source", "cta"):
        if sc.get(k):
            lay[k] = sc[k]
    span = z - a
    words = text_len(str(sc.get("place", "")) + str(sc.get("text", "")) + str(sc.get("head", "")))
    if words and span < words / READ + 0.4:
        rep.warn.append(f"第 {s['i'] + 1} 场的字要 {words / READ + 0.4:.1f} 秒才读得完，现在只停 {span:.1f} 秒")
    if s["end_card"]:
        lay["end"] = {"lines": sc.get("lines") or [], "cta": sc.get("cta", "")}
    if sc.get("card"):
        card = dict(sc["card"])
        if card.get("type") not in CARDS:
            raise KitError(f"第 {s['i'] + 1} 场的卡片类型「{card.get('type')}」不认识", "能写 " + "、".join(sorted(CARDS)))
        card["times"] = [round(x, 3) for x in _row_times(card, a, z, line_at)]
        lay["card"] = card
        off = [str(i) for i, r in enumerate(card.get("rows") or card.get("stops") or [], 1) if line_at and isinstance(r, dict) and isinstance(r.get("line"), int) and not 0 <= r["line"] < len(line_at)]
        if off:
            rep.warn.append(f"第 {s['i'] + 1} 场卡片第 {'、'.join(off)} 行的 line 对不上：这一场只有 {len(line_at)} 条字幕，从 0 数，第一条写 0")
        n = text_len(" ".join(v for _, v in _texts({"scenes": [{"card": sc["card"]}]})))
        if span < n / READ_SMALL + 1.5:
            rep.warn.append(f"第 {s['i'] + 1} 场的卡片有 {n:.0f} 个字，至少停 {n / READ_SMALL + 1.5:.1f} 秒，现在 {span:.1f} 秒")
        for r in card["rows"] if card["type"] == "price" else []:
            if str(r.get("amount")) in ("0", "0.0"):
                rep.warn.append(f"第 {s['i'] + 1} 场的「{r['name']}」写的是 0，真的不花钱就写「免费」")
    if s in steps:
        lay["step"], lay["steps"] = steps.index(s) + 1, len(steps)
    return lay


def _title(spec: dict, layers: list[dict], rep: Report, count: int) -> dict | None:
    lines = [str(x).replace("**", "") for x in spec.get("title", []) if str(x).strip()]
    if not lines:
        rep.warn.append("还没写标题，片子没有标题，也不会出封面")
        return None
    if len(lines) > 2:
        raise KitError("标题最多两行", "把 title 写成 [\"第一行\", \"第二行\"]")
    for x in lines:
        if text_len(x) > 11:
            rep.warn.append(f"标题这一行太长，超过 11 个字会变小甚至被切掉：{x}")
    if any(layers[0].get(k) for k in ("card", "head", "end")):
        rep.bad.append("第 1 场放了标题，又放了卡片或小标题，会叠在一起。第 1 场只留画面，卡片从第 2 场开始")
    elif any(layers[0].get(k) for k in ("place", "text")):
        rep.warn.append("第 1 场放了标题，这一场的地名条和大字会等标题收了才出来，挪到第 2 场更好")
    return {"kicker": spec.get("kicker", ""), "lines": lines, "s": 0.0, "e": layers[max(1, count) - 1]["e"], "pos": spec.get("titlePos", "bottom")}


def _repeat(shots: list[dict], fps: int, rep: Report) -> None:
    seen: list[tuple] = []
    for sh in shots:
        if sh["kind"] == "paper":
            continue
        key = sh.get("src") or sh["path"]
        a = sh["in"]
        b = a + (sh["ef"] - sh["sf"]) * sh["speed"] / fps
        for k, x, y, scene in seen:
            if k == key and (sh["kind"] == "photo" or (a < y + 0.5 and x < b + 0.5)):
                rep.warn.append(f"第 {scene + 1} 场和第 {sh['scene'] + 1} 场用了同一个画面（{Path(key).name}），换一个")
                break
        seen.append((key, a, b, sh["scene"]))


def table(tl: dict) -> str:
    """给人看的时间表。"""
    fps = tl["fps"]
    rows = [f"共 {tl['dur']:.1f} 秒，{tl['w']}×{tl['h']}，每秒 {fps} 帧" + ("（旁白还没配，时长是估的）" if tl["estimated"] else "")]
    for i, lay in enumerate(tl["scenes"], 1):
        mine = [s for s in tl["shots"] if s["scene"] == i - 1]
        clip = "、".join("纸面" if s["kind"] == "paper" else f"{Path(s.get('src') or s['path']).name}@{s['in']:.1f}" for s in mine)
        words = lay.get("head") or lay.get("place") or lay.get("text") or (lay.get("end") or {}).get("lines", [""])[0:1]
        words = words if isinstance(words, str) else "".join(words)
        subs = " ／ ".join(x["text"] for x in tl["subs"] if lay["s"] - 0.05 <= x["s"] < lay["e"] - 0.01)
        rows.append(f"{i:>2}  {lay['s']:5.1f}–{lay['e']:5.1f}  {lay['e'] - lay['s']:4.1f} 秒  {clip}  {words}" + (f"\n        旁白：{subs}" if subs else ""))
    return "\n".join(rows)
