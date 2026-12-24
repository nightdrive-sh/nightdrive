#!/usr/bin/env python3
"""Settings' pages (pages.py, #5721): each row is whole and named once, and what it opens in the launcher is there."""
# verify-scans: config/settings/pages/*.json config/quickshell/*Levels.qml config/quickshell/LauncherSettings.qml
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SHELL = ROOT / "config/quickshell"
sys.path.insert(0, str(HERE))
import pages  # noqa: E402

RAW = {f.stem: json.loads(f.read_text()) for f in pages.PAGES.glob("*.json")}
ROWS = [(page, row) for page, p in RAW.items() for s in p["sections"] for row in s["rows"]]

# The launcher's pages whose settings are the window's own now (../moved_test.py)
MOVED = ("theme", "topbar", "screensaver", "sounds", "launcherprefs", "mousescroll", "region",
         "display", "bottombar", "battery", "gamemode", "channel", "claudeaccess", "claudeaccounts", "askclaudeprefs", "crashreports", "compname", "remotelogin", "claudewrite",
         "wifi", "places", "tailscale", "bluetooth",
         "defaults", "appkeys", "startup", "bgapps", "ndapps", "browser", "homeprefs",
         "backup", "hub", "companion")


def launcher():
    """The launcher's levels as its files name them: {level: its parent}."""
    out = {}
    for f in [*SHELL.glob("*Levels.qml"), SHELL / "LauncherSettings.qml"]:
        for body in re.findall(r"property var parents: \(\{(.*?)\}\)", f.read_text(), re.S):
            out.update(re.findall(r'(\w+): (?:[^,"]*\? )?"(\w+)"', body))
    return out


class Pages(unittest.TestCase):
    def test_every_page_has_its_place(self):
        self.assertEqual(sorted(pages.ORDER), sorted(RAW))

    def test_rows_are_whole(self):
        icons = set(re.findall(r'^\s+"([\w-]+)": \d+', (SHELL / "Icons.qml").read_text(), re.M))
        for page, row in ROWS:
            with self.subTest(page=page, row=row.get("id")):
                self.assertTrue(row["name"] and row["words"])
                self.assertRegex(row["id"], r"^[a-z][a-z-]*$")
                self.assertIn(row["glyph"], icons)
                self.assertLessEqual(("level" in row) + ("run" in row), 1, "opens one thing")
                for n in row.get("needs", []):
                    self.assertIn(n.partition(":")[0], pages.NEEDS)
        self.assertLessEqual({p["glyph"] for p in RAW.values()}, icons)

    def test_ids_are_one_things(self):
        ids = [*RAW, *(row["id"] for _, row in ROWS)]
        self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [])
        # the command's own words
        self.assertFalse({"open", "restart", "quit", "log", "list", "install", "help"} & set(ids))

    def test_levels_are_the_launchers(self):
        levels = {*launcher(), *launcher().values()}
        self.assertEqual([row["level"] for _, row in ROWS if "level" in row and row["level"] not in levels], [])

    def test_every_launcher_page_is_here(self):
        # a page of the launcher's Settings by itself or by one of the levels under it
        parents, have = launcher(), {row.get("level") for _, row in ROWS}
        def covered(level):
            return level in have or any(covered(c) for c, p in parents.items() if p == level)
        tops = [c for c, p in parents.items() if p in ("settings", "appsettings") and c != "appsettings"]
        self.assertGreater(len(tops), 20)
        self.assertEqual([t for t in tops if t not in MOVED and not covered(t)], [])
        self.assertEqual([t for t in MOVED if t not in tops], [])

    def test_needs(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.object(pages, "HOME", Path(home)), \
                mock.patch.object(pages, "POWER", Path(home) / "power"), mock.patch.object(pages, "answer", lambda _: None), \
                mock.patch.object(pages, "says", lambda *_: "none"):
            ids = {r["id"] for p in pages.load() for r in p["rows"]}
            self.assertFalse(ids & {"battery", "mail", "tailscale", "game-mode", "claude-accounts", "brightness", "low-power-mode", "other-displays", "font", "firefox", "remote-login"})
            self.assertIn("wifi", ids)
            (Path(home) / ".cache/nightdrive").mkdir(parents=True)
            (Path(home) / ".cache/nightdrive/plugins").write_text("mail\nmirroring\n")
            (Path(home) / "power/BAT0").mkdir(parents=True)
            (Path(home) / "power/BAT0/type").write_text("Battery\n")
            (Path(home) / ".config/quickshell/local").mkdir(parents=True)
            (Path(home) / ".config/quickshell/local/trials").write_text("font  # tried\n")
            rows = {r["id"]: r for p in pages.load() for r in p["rows"]}
            self.assertLessEqual({"battery", "mail", "other-displays", "font"}, set(rows))
            self.assertEqual(rows["mail"]["run"], [home + "/.local/bin/nightmail", "settings"])
            (Path(home) / "power/BAT0/scope").write_text("Device\n")        # a mouse's
            self.assertFalse(pages.battery(""))

    def test_find(self):
        got = pages.load()
        self.assertEqual(pages.find(got, "Sound"), ("sound", ""))
        self.assertEqual(pages.find(got, "night-light"), ("displays", "night-light"))
        self.assertIsNone(pages.find(got, "nothing"))


if __name__ == "__main__":
    unittest.main()
