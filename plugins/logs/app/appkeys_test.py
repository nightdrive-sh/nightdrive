#!/usr/bin/env python3
"""The shared keys in Logs' window (kit/appkeys_case.py, #5667), on two made-up log files and a stand-in journal."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

# Never this machine's journal, units or containers. A follow has to stay on, as journalctl -f does
LINES = "\n".join(json.dumps({"__REALTIME_TIMESTAMP": str((1767261600 + i) * 1000000), "PRIORITY": "6", "__CURSOR": "c%d" % i,
                              "_SYSTEMD_USER_UNIT": "made-up.service", "_PID": str(i), "MESSAGE": "Journal line %d\nand its trace" % i})
                  for i in range(8))
JOURNAL = """#!/bin/sh
case " $* " in *" --after-cursor "*) ;; *) cat <<'LINES'
%s
LINES
;; esac
case " $* " in *" -f "*) exec sleep 60;; esac
""" % LINES
UNITS = "#!/bin/sh\necho 'nightdrive-made-up.service loaded active running'\necho 'other.service loaded active running'\n"
NONE = "#!/bin/sh\nexit 1\n"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Logs(appkeys_case.Case):
    APP, FOLDER = "logs", "plugins/logs/app"
    PLACES = {"list": ["Home", "j"], "sidebar": ["Tab"], "narrow list": ["Home", "j"], "narrow sidebar": ["Tab"]}
    GOES = ((["j"], "two", "~/two.log"), (["/", "x"], "sys", "System"), (["Tab"], "made", "made-up"), (["j"], "oth", "other"))
    START = ["1", "4"]          # as go(); from another, as the one shown is read anew and followed again only so
    STUBS = {"journalctl": JOURNAL, "systemctl": UNITS, "docker": NONE, "podman": NONE, "wl-copy": "#!/bin/sh\ncat >/dev/null\n"}

    STAYS = ("cli.py show -f",)     # started anew for each log opened. The rows come through it: loading() tells when

    @classmethod
    def fill(cls, home, env):
        files = []
        for name in ("one", "two"):
            (home / (name + ".log")).write_text("".join(
                "2026-01-01 10:00:%02d ERROR Entry %d of %s\n    at made_up.py:%d\n" % (i, i, name, i) for i in range(6)))
            files.append("~/%s.log" % name)
        folder = home / ".config/nightdrive"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "logs.json").write_text(json.dumps({"files": files}))

    def ready(self, s):
        return len(s["rows"]) == 8 and len(s["nav"]) == 6

    def go(self, place):
        # In the first of the added files, which d takes out: 4 opens it, and its entries come a moment after
        app = self.fresh()
        if place.startswith("narrow"):
            app.resize(appkeys_case.NARROW)
        app.press("4")
        app.until(lambda s: len(s["rows"]) == 6)
        return app, app.press(*self.PLACES[place])

    @staticmethod
    def loading(s):
        return any("loading" in t for t in s["texts"])

    def settled(self, app, s):
        # A log opened or read anew shows its rows a moment later, and no command's end says so
        return app.until(lambda s: not self.loading(s), still=True) if s and self.loading(s) else s

    def undone(self, app, token, now, base):
        return self.settled(app, super().undone(app, token, self.settled(app, now), base))

    def pick(self, s):
        # Following (⇧G, End), no row is picked: the list keeps to the newest, its last
        following = any(t.endswith("following") for t in s["texts"])
        return super().pick(s) if not following else self.count(s) - 1

    def right(self, token, a, b):
        if appkeys_case.OWNER[token] == "reload":       # its entries come anew, from the newest
            return self.side(a) == self.side(b) and self.nav(a) == self.nav(b) and self.loading(b)
        if appkeys_case.OWNER[token] == "delete":       # a log is taken out of the sidebar, not an entry of the list
            return len(b["nav"]) < len(a["nav"]) or any("Took out" in t for t in b["texts"])
        return super().right(token, a, b)

    def test_from_the_filter_and_unpicked(self):
        app = self.fresh()
        self.assertTrue(self.side(app.press("/", "J", "Tab")))
        app.press("l", "Escape", "Escape")
        s = app.press("End", "shift+Up")
        self.assertEqual(self.marked(s), 0, "⇧↑ with none picked only picks")
        s = app.press("End", "f", "s")
        self.assertEqual([r["checked"] for r in s["rows"]].index(True), self.count(s) - 1, "s marks the newest")

    def test_copy(self):
        # ⌘C as Hyprland sends it, and as itself (#5718)
        for key in ("ctrl+Insert", "ctrl+c"):
            app = self.fresh()
            app.press("Home", key)
            app.until(lambda s: any("Copied the entry" in t for t in s["texts"]))
            self.assertTrue(any("Copied the entry" in t for t in app.state()["texts"]), key)


if __name__ == "__main__":
    appkeys_case.main()
