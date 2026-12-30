"""主体框、取景和本机预览。浏览器部分使用出图所需的 Chrome。"""
import tempfile
import unittest
from pathlib import Path

from travelkit import poster, schema
from travelkit.browser import chrome


class SubjectTests(unittest.TestCase):
    def test_bounds(self):
        for box in ([0, 0, 0, 1], [0, 1, 1, 0], [False, 0, 1, 1], [0, 0, 1.1, 1], [0, 1]):
            c = schema.Checker()
            c.value(box, schema.SUBJECT, "subject")
            self.assertTrue(c.bad)
        c = schema.Checker()
        c.value([0, 0, 1, 1], schema.SUBJECT, "subject")
        self.assertFalse(c.bad)

    def test_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            html = poster.mobile_preview(root, [root / "成品" / "01_a#b&c.jpg"]).read_text(encoding="utf8")
            self.assertIn("a%23b%26c.jpg", html)
            self.assertIn("a#b&amp;c", html)
            self.assertNotIn(tmp, html)

    def test_layout(self):
        with chrome(1200, 1000, 1) as page:
            page.open("poster.html")
            pic = dict(photo=dict(w=2000, h=1000), subject=[0.55, 0.2, 0.65, 0.6], focus=[0.5, 0.5])
            self.assertEqual(page.call("x=>Subject.focus(x,1000,1000)", pic), pic["focus"])
            self.assertEqual(page.call("x=>Subject.focus(x,1000,1000,[[500,100,800,650]])", pic), [0.812, 0.5])
            self.assertIsNone(page.call("x=>Subject.focus(x,1000,1000,[[0,0,1000,1000]])", pic))
            self.assertIsNone(page.call("x=>Subject.focus({...x,subject:[0,0,1,1]},1000,1000)", pic))
            tall = dict(photo=dict(w=1000, h=1500), subject=[0.2, 0.1, 0.8, 0.9])
            self.assertIsNone(page.call("x=>Subject.heights([x,{},{}],832)", tall))
            self.assertEqual(page.call("x=>Subject.heights([x],870)", tall), [870])
