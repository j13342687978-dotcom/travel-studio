"""用电脑上的 Chrome 排字出图。Codex 的沙盒不让 Chrome 启动，所以这一步都要在沙盒外跑。"""
from __future__ import annotations

import base64
import json
import time
from contextlib import contextmanager
from pathlib import Path

from . import brand as brand_mod
from .util import WEB, KitError, chrome_path, need_outside

COMMON = ["--allow-file-access-from-files", "--force-color-profile=srgb", "--disable-lcd-text", "--hide-scrollbars", "--mute-audio"]
SANDBOX_HINT = "这条命令要启动电脑上的 Chrome，请批准它「在沙盒外运行」后再跑一次"


class Page:
    def __init__(self, page, cdp):
        self.page, self.cdp = page, cdp
        self.errors: list[str] = []
        page.on("pageerror", lambda e: self.errors.append(str(e).splitlines()[0]))

    def open(self, file: str, css: str = "") -> None:
        self.page.goto((WEB / file).as_uri(), wait_until="load", timeout=60000)
        if css:
            self.page.add_style_tag(content=css)

    def call(self, js: str, arg=None):
        out = self.page.evaluate(js, arg)
        if self.errors:
            raise KitError("排版页面出错了：" + self.errors[0])
        return out

    def clear_background(self) -> None:
        self.cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})

    def png(self, clip: dict | None = None, scale: float = 1) -> bytes:
        arg = {"format": "png", "optimizeForSpeed": True, "captureBeyondViewport": bool(clip)}
        if clip:
            arg["clip"] = {**clip, "scale": scale}
        for left in (2, 1, 0):  # 电脑忙的时候偶尔截不出来，等一下再截就好
            try:
                return base64.b64decode(self.cdp.send("Page.captureScreenshot", arg)["data"])
            except Exception as e:  # noqa: BLE001
                if not left or "capture screenshot" not in str(e):
                    raise
                time.sleep(0.6)

    def layer(self) -> bytes:
        """截一张带透明通道的。整屏都不透明时 Chrome 会存成没有透明通道的格式，
        一半有一半没有，合成到中途 FFmpeg 会重置，后面的帧就全没了，所以统一补上。"""
        data = self.png()
        if data[25] == 6:  # PNG 头里的颜色类型：6 是带透明通道的彩色
            return data
        import io

        from PIL import Image

        out = io.BytesIO()
        Image.open(io.BytesIO(data)).convert("RGBA").save(out, "PNG", compress_level=1)
        return out.getvalue()


@contextmanager
def chrome(w: int, h: int, scale: float = 1):
    from playwright.sync_api import Error, sync_playwright

    need_outside("要启动电脑上的 Chrome")
    exe = chrome_path()
    if not exe:
        raise KitError("没找到 Google Chrome", "先装 Google Chrome，拖进「应用程序」里")
    with sync_playwright() as p:
        browser, why = None, ""
        for _ in range(2):  # 刚装好的 Chrome 头一回启动，系统要检查一遍，可能很慢，所以时限放宽、多试一次
            try:
                browser = p.chromium.launch(executable_path=exe, headless=True, args=COMMON, timeout=90000)
                page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)
                break
            except Error as e:
                why, browser = str(e).splitlines()[0], None
        if not browser:
            raise KitError(f"Chrome 启动不了：{why}", SANDBOX_HINT)
        try:
            yield Page(page, page.context.new_cdp_session(page))
        except Error as e:
            raise KitError("排版页面出错了：" + str(e).splitlines()[0], "多半是哪个字段写得不对，照《片子.json 怎么写》《海报.json 怎么写》核对一遍") from None
        finally:
            browser.close()


def stage_data(tl: dict) -> dict:
    b = tl["brand"]
    uri = lambda p: Path(p).as_uri() if p else ""
    return {"dur": tl["dur"], "fps": tl["fps"], "title": tl["title"], "column": tl["column"], "source": tl["source"], "subs": tl["subs"],
            "scenes": [{**s, "fade": tl["shots"] and any(x["scene"] == i + 1 and x["trans"] == "fade" for x in tl["shots"])} for i, s in enumerate(tl["scenes"])],
            "brand": {**{k: b.get(k, "") for k in ("name", "credit", "slogan", "licenseLabel", "license")}, "logo": uri(b.get("logo")), "logoOnDark": uri(b.get("logoOnDark"))}}


def open_stage(pg: Page, tl: dict) -> list[str]:
    pg.open("stage.html", brand_mod.css(tl["brand"]))
    pg.clear_background()
    return pg.call("(d) => stage.setup(d)", json.loads(json.dumps(stage_data(tl))))
