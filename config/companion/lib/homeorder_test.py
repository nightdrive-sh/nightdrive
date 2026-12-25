"""The home's tiles' order as the computer keeps it (homeorder.py, #5945): in the shared settings, one for each kind of
device, a bad one refused and a broken file taken as none.

    .github/ci/check.py --test config/companion/lib/homeorder_test.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import homeorder  # noqa: E402


class OrderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.file = os.path.join(tmp.name, ".config/nightdrive/settings/companion.json")

    def test_each_kind_its_own(self):
        order = homeorder.Order()
        self.assertEqual(order.state(), {})
        order.set("phone", ["reader", "deck"])
        order.set("pad", ["notes"])
        self.assertEqual(homeorder.Order().state(), {"phone": ["reader", "deck"], "pad": ["notes"]})
        with open(self.file) as f:
            self.assertEqual(json.load(f), {"home-phone": ["reader", "deck"], "home-pad": ["notes"]})

    def test_refused(self):
        for o in (homeorder.Order(), homeorder.Demo()):
            for kind, ids in (("watch", ["deck"]), ("phone", None), ("phone", ["deck", "deck"]), ("phone", ["../x"]),
                              ("phone", [1]), ("phone", [f"t{i}" for i in range(65)])):
                with self.assertRaises(ValueError):
                    o.set(kind, ids)
            self.assertEqual(o.state(), {})

    def test_sizes(self):
        order = homeorder.Order()
        order.set("phone", ["reader", "deck"])              # from before there were sizes
        self.assertNotIn("sizes", order.state())
        order.set("phone", ["reader", "deck"], {"reader": "4x2"})
        order.set("pad", ["notes"], {})
        want = {"phone": ["reader", "deck"], "pad": ["notes"], "sizes": {"phone": {"reader": "4x2"}}}
        self.assertEqual(homeorder.Order().state(), want)
        with open(self.file) as f:
            self.assertEqual(json.load(f), {"home-phone": ["reader", "deck"], "home-phone-sizes": {"reader": "4x2"},
                                            "home-pad": ["notes"]})
        order.set("phone", ["deck", "reader"])              # a page that doesn't know of them leaves them
        self.assertEqual(order.state()["sizes"], {"phone": {"reader": "4x2"}})
        for o in (order, homeorder.Demo()):
            for bad in ([], {"reader": "9x9"}, {"../x": "1x1"}, {"reader": 2}, {"reader": ["4x2"]}, "4x2"):
                with self.assertRaises(ValueError):
                    o.set("phone", ["reader"], bad)
        order.set("phone", ["reader"], {})
        self.assertNotIn("sizes", homeorder.Order().state())

    def test_broken_file(self):
        os.makedirs(os.path.dirname(self.file))
        for text in ("{", '{"home-phone": "deck", "home-pad": ["notes"], "home-pad-sizes": {"notes": "big"}}'):
            with open(self.file, "w") as f:
                f.write(text)
            self.assertNotIn("phone", homeorder.Order().state())
        self.assertEqual(homeorder.Order().state(), {"pad": ["notes"]})


if __name__ == "__main__":
    unittest.main()
