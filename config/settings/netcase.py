"""For the tests of Settings' Network and Bluetooth: finding a row by its name, typing, and changing what is in the air. Every network
and device is made up (testnet.py)"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ASKED = "cat ~/net.asked 2>/dev/null"


class Net(unittest.TestCase):
    def names(self, s):
        return [r["text"].split(" | ")[0] for r in s["rows"]]

    def change(self, w, file, act):
        path = w.app.home / file
        data = json.loads(path.read_text())
        act(data)
        new = path.with_suffix(".new2")
        new.write_text(json.dumps(data))
        new.replace(path)

    def to(self, w, name):
        """The pick on the row by that name, with j."""
        w.app.until(lambda s: any(name in n for n in self.names(s)), 10)
        w.app.press("g", "g")
        for _ in range(20):
            s = w.app.state()
            if name in w.picked(s).split(" | ")[0]:
                return s
            w.app.press("j")
        self.fail("no row %s: %s" % (name, self.names(w.app.state())))

    def type(self, w, text):
        w.app.press(*("Space" if c == " " else c for c in text))

    def wifi(self, w):
        w.go("network", "wifi")
        w.shows("Home")
        w.app.press("Return", quiet=300)
        return w.app.until(lambda s: "Neighbour" in self.names(s), 10)
