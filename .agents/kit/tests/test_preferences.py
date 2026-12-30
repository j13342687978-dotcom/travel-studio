"""从 .agents/kit 执行 python -m unittest discover -s tests。"""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from travelkit import brand, cli, create, preferences as prefs, util


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.projects = self.root / "项目"
        for module in (create, prefs, util):
            self.enterContext(patch.object(module, "PROJECTS", self.projects))
        self.enterContext(patch.object(prefs, "HOME", self.root / "本地"))
        self.enterContext(patch.object(brand, "ensure"))
        self.group = ["--account", "相册", "--column", "周末"]

    def cmd(self, *args, code=0):
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as e:
            cli.main(list(args))
        self.assertEqual(e.exception.code, code)

    def new(self, name, template="note", kind="poster"):
        self.cmd("new", kind, template, name, *self.group)
        return next(self.projects.glob("*_" + name)) / ("海报.json" if kind == "poster" else "片子.json")

    def test_repeat_and_isolation(self):
        original = self.new("甲")
        for project in ("甲", "甲"):
            self.cmd("prefs", "record", "色调", "暖沙", "--project", project)
        self.assertEqual(util.load_json(self.new("乙"))["data"]["look"], "晴空")
        self.cmd("prefs", "record", "色调", "暖沙", "--project", "乙")
        self.assertEqual(util.load_json(self.new("丙"))["data"]["look"], "暖沙")
        self.assertEqual(util.load_json(original)["data"]["look"], "晴空")
        for group in (("别的", "周末"), ("相册", "假期"), ("相册", None), (None, "周末"), (None, None)):
            self.assertEqual(prefs.load(prefs.scope(*group))["默认"], {})
        self.cmd("prefs", "record", "色调", "青山", "--project", "乙", "--account", "其他", code=2)

    def test_direct_and_forget(self):
        self.new("甲")
        for key, value in (("版式", "经典"), ("标题字体", "黑体"), ("节奏", "slow"), ("文案", "短句"), ("封面位置", "bottom")):
            self.cmd("prefs", "record", key, value, "--project", "甲", "--always")
        social = util.load_json(self.new("乙", "social"))
        self.assertEqual(social["brand"]["titleFont"], "sans")
        self.assertEqual(social["data"]["pos"], "bottom")
        self.assertEqual(social["data"]["edition"], "经典")
        self.assertNotIn("短句", str(social))
        self.assertNotIn("edition", util.load_json(self.new("丙", "guide"))["data"])
        self.assertEqual(util.load_json(self.new("丁", "mix", "video"))["pace"], "slow")
        self.cmd("prefs", "forget", "版式", "--project", "甲")
        self.assertEqual(util.load_json(self.new("戊", "social"))["data"]["edition"], "画报")
        self.cmd("prefs", "clear", *self.group)
        self.assertEqual(prefs.load(prefs.scope("相册", "周末"))["默认"], {})

    def test_cover_preference(self):
        self.new("甲")
        self.cmd("prefs", "record", "套图封面", "双封面", "--project", "甲", "--always")
        d = util.load_json(self.new("乙"))["data"]
        self.assertEqual(d["covers"], ["路线", "亮点"])
        self.assertEqual(len(d["points"]), 4)
        self.cmd("prefs", "record", "版式", "画报", "--project", "甲", "--always")
        self.assertNotIn("covers", util.load_json(self.new("丙"))["data"])

    def test_invalid(self):
        self.new("甲")
        self.cmd("prefs", "record", "色调", "未知", "--project", "甲", code=2)
        self.cmd("prefs", "record", "文案", "短句", code=2)
        self.cmd("prefs", "clear", "--account", " ", code=2)
        self.assertEqual(prefs.file_for(prefs.scope("../x")).parent, prefs.HOME)
        self.assertFalse(prefs.HOME.exists())
