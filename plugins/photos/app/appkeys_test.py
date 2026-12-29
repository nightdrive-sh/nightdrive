#!/usr/bin/env python3
"""The shared keys in Photos' window (kit/appkeys_case.py, #5667), on a made-up library: the timeline, a photo open over
it, the sidebar. Its tiles aren't the kit's rows, so Photos' own IPC says which photo is picked and which is open."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/photos/lib")]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import case  # noqa: E402
import sample  # noqa: E402

COUNT = 24


@unittest.skipUnless(appkeys.available() and case.READY, "needs Quickshell (qs), gdk-pixbuf2 and libgexiv2")
class Photos(appkeys_case.Case):
    APP, FOLDER = "photos", "plugins/photos/app"
    PLACES = {"grid": ["j", "l"], "photo": ["l", "l", "Return"], "sidebar": ["Tab", "j"],
              "narrow grid": ["j", "l"], "narrow photo": ["l", "l", "Return"], "narrow sidebar": ["Tab", "j"]}
    STAYS = ("photos.py watch",)
    # An open photo covers the window, the sidebar too
    STILL = {(p, t): "the photo is over it" for p in ("photo", "narrow photo") for t in ("⌘B", "Ctrl↑", "Ctrl↓")}

    @classmethod
    def fill(cls, home, env):
        for i in range(COUNT):
            p = home / "Pictures" / ("" if i % 3 else "Garden") / ("%02d.jpg" % i)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(sample.with_exif(sample.picture(80, 60), taken="2026:%02d:11 12:%02d:00" % (12 - i // 8, 59 - i)) + bytes([i]))

    def ready(self, s):
        return len(s["nav"]) == 5 and str(COUNT) in s["texts"]

    def fresh(self):
        app = super().fresh()
        press = app.press

        def and_photos(*chords, **how):
            s = press(*chords, **how)
            if s:
                try:
                    said = json.loads(app.inside("photos", "state") or "{}")
                except ValueError:
                    return {}               # it quit after answering
                s["photos"] = {k: said.get(k) for k in ("view", "count", "index", "open", "zoom", "info", "step", "marks", "trash")}
            return s
        app.press = and_photos
        app.first = app.until(lambda s: s["photos"]["count"] == COUNT)
        return app

    def pick(self, s):
        return s["photos"]["index"]

    def count(self, s):
        return s["photos"]["count"]

    def marked(self, s):
        return s["photos"]["marks"]

    def right(self, token, a, b):
        kind, side = appkeys_case.OWNER[token], self.side(a)
        if a["photos"]["open"]:
            if kind == "close":
                return not b["photos"]["open"]
            if kind == "back":
                return False
        elif kind == "move" and not side:       # a row of photos up or down
            was, now = self.pick(a), self.pick(b)
            return now > was if token in ("↓", "j") else now < was or was == now == 0
        elif kind == "open" and not side:
            return b["photos"]["open"] != ""
        return super().right(token, a, b)

    def test_own_keys(self):
        app = self.fresh()
        self.assertEqual(self.pick(app.press("l", "l", "h")), 1)
        self.assertTrue(self.side(app.press("h", "h")), "from the first photo to the sidebar")
        app.press("Tab")
        step = app.state()["photos"]["step"]
        # Pressed faster than a step is drawn, each counts
        for keys, to in ((["ctrl+-", "-", "-"], step - 3), (["+", "ctrl+="], step - 1), (["+", "+", "-"], step)):
            app.press(*keys)
            s = app.until(lambda s: s["photos"]["step"] == to, 3)
            self.assertEqual(s["photos"]["step"], to, keys)
        s = app.press("Space")
        self.assertEqual(s["photos"]["open"], "Garden/00.jpg")
        self.assertEqual(app.press("l", "j", "Next")["photos"]["index"], self.pick(s) + 3)
        self.assertGreater(app.press("z")["photos"]["zoom"], 1)
        self.assertEqual(app.press("ctrl+0")["photos"]["zoom"], 1)
        self.assertTrue(app.press("i")["photos"]["info"])
        s = app.press("i", "Escape")
        self.assertEqual((s["photos"]["open"], s["photos"]["info"]), ("", False))


if __name__ == "__main__":
    appkeys_case.main()
