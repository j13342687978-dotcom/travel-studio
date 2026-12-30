"""截图小工人：overlay 会同时开几个，各截一部分。用法 python -m travelkit.snap 任务.json 第几个 共几个"""
import json
import sys
from pathlib import Path

from .browser import chrome, open_stage


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    k, n = int(sys.argv[2]), int(sys.argv[3])
    tl, out = job["tl"], Path(job["out"])
    todo = job["frames"]
    mine = todo[len(todo) * k // n : len(todo) * (k + 1) // n]
    if not mine:
        return
    with chrome(tl["w"], tl["h"]) as pg:
        open_stage(pg, tl)
        for name, i in mine:
            pg.call("(t) => stage.seek(t)", i / tl["fps"])
            (out / f"{name}.png").write_bytes(pg.layer())


if __name__ == "__main__":
    main()
