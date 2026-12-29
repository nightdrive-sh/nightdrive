#!/usr/bin/env python3
"""The shared keys in Files' window (kit/appkeys_case.py, #5667): its list, grid, columns and big preview, on made-up
folders. Its keys delete and move files, so every path is in the throwaway home: the disks and the trash are stand-ins."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

# cli.py's places have this machine's disks, and the trash each disk's
PYTHON = """#!/bin/sh
case "$*" in *"cli.py places") exec cat "$HOME/places.json";; *"cli.py trash-list") echo '{"items": []}'; exit;; esac
PATH=${PATH#*:} exec python3 "$@"
"""
FOLDERS = ("Alpha", "Beta", "Gamma", "Delta")
LOOK = "plugins/files/app/QuickLook.qml"


def look(text):
    """The big preview's own file with its layer over the screen as an item over the window: its keys are the real ones."""
    text = text.replace("import Quickshell.Wayland\n", "").replace("PanelWindow {", "Item {", 1).replace("screen = app.screen; ", "")
    text = re.sub(r"WlrLayershell\.keyboardFocus:[^\n]*\n[^\n]*\n", "\n", text)
    return re.sub(r"^    (screen|color|anchors|exclusionMode|WlrLayershell\.\w+)\b[^\n]*\n", "", text, flags=re.M)


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Files(appkeys_case.Case):
    APP, FOLDER = "files", "plugins/files/app"
    PLACES = {"list": ["j"], "grid": ["t", "l"], "columns": ["t", "t", "j"], "sidebar": ["Tab", "j"], "preview": ["j", "Space"]}
    START = ["1"]               # a row of the sidebar opens with a key of its own
    STUBS = {"python3": PYTHON, **{n: "#!/bin/sh\nexit 1\n" for n in ("wl-copy", "wl-paste", "xdg-open", "gio", "gdbus", "udisksctl")}}
    STAND_INS = {LOOK: look((appkeys_case.Case.ROOT / LOOK).read_text())}
    # The folder's watch, started anew for each, the drives' (Mounts.qml), and the look for changes under way as a window opens
    STAYS = ("listing.py", "findmnt --poll", "cli.py jobs")
    # The preview is a layer over the whole screen, with the window it would search or explain under it
    GOES = ((["j"], "res", "Rest"), (["Tab"], "pla", "Play"), (["2", "/", "a"], "wor", "Work"), (["j"], "tra", "Trash"))
    STILL = {("preview", t): "the window is under it" for t in ("/", "⌘F", "?", "Ctrl↑", "Ctrl↓")}

    @classmethod
    def fill(cls, home, env):
        places = [{"name": "Work", "path": str(home / "Work"), "glyph": "folder", "missing": False}]
        for name in FOLDERS:
            for top in ("Work", "Play", "Rest"):
                (home / top / name / "Inner").mkdir(parents=True)
                (home / top / name / "note.txt").write_text("Made up\n")
        places += [{**places[0], "name": n, "path": str(home / n)} for n in ("Play", "Rest")]
        (home / "places.json").write_text(json.dumps({"pinned": places, "bookmarks": [], "devices": [], "trash": 0,
                                                      "downloads": "", "standard": []}))

    def anew(self, place):
        return [k for k in self.PLACES[place] if k != "t"]      # the view stays from folder to folder

    def ready(self, s):
        return len(s["nav"]) == 4 and "Alpha" in s["texts"]

    def own(self, s):
        """The rows the keys act on: in the columns, the folder's own, whose rows alone are lit as the list with the keys"""
        return {**s, "rows": [r for r in s["rows"] if r["active"]] or s["rows"]}

    # The grid's tiles aren't the kit's rows: its view has the pick and how many there are
    def grid(self, s):
        return next((v for v in s["lists"] if v["type"].startswith("GridView")), None)

    def pick(self, s):
        g = self.grid(s)
        return g["current"] if g else super().pick(self.own(s))

    def count(self, s):
        g = self.grid(s)
        return g["count"] if g else len(self.own(s)["rows"])

    def letter(self, a):
        return "b" if self.pick(a) == 0 else "a"        # Alpha and Beta, in the grid's tiles and the columns too

    def marked(self, s):
        return next((int(t.split()[0]) for t in s["texts"] if t.endswith(" marked")), 0)

    def right(self, token, a, b):
        kind, side = appkeys_case.OWNER[token], self.side(a)
        if kind == "open" and not side:         # into the folder picked, its rows the keys' own then
            return any(r["text"].startswith("Inner") for r in self.own(b)["rows"])
        if kind == "move" and not side and self.grid(a):     # a line of tiles up or down
            was, now = self.pick(a), self.pick(b)
            return now > was if token in ("↓", "j") else now <= was
        return super().right(token, a, b)

    def test_no_go_to_over_a_menu(self):
        """Left open under ⌘K's, the file's menu would act on what is picked in the place gone to."""
        app = self.fresh()
        opened = app.press("j", "Menu", quiet=300)
        self.assertIn("Rename", " ".join(opened["texts"]))
        for key in ("ctrl+k", "meta+k"):
            self.assertFalse([t for t in app.press(key, quiet=300)["texts"] if t.startswith("Go to a place")], key)
        self.assertTrue([t for t in app.press("Escape", "ctrl+k", quiet=300)["texts"] if t.startswith("Go to a place")])

    def test_no_settings_over_a_panel(self):
        """Closed again, they left the keys nowhere: Esc did nothing to Info or the question still up (#6254)."""
        hint = "Compact shows more files at once"
        shows = lambda s, t: any(x.startswith(t) for x in s["texts"])  # noqa: E731
        for key, panel in (("meta+i", "Kind"), ("d", "Move ")):
            with self.subTest(key):
                app = self.fresh()
                at = self.pick(app.press("j"))
                app.press(key)
                self.assertTrue(shows(app.until(lambda s: shows(s, panel)), panel))
                s = app.press("meta+,", quiet=300)
                self.assertFalse(shows(s, hint))
                self.assertTrue(shows(s, panel))
                app.press("Escape")
                self.assertFalse(shows(app.until(lambda s: not shows(s, panel)), panel), "Esc closes it")
                app.press("j")
                self.assertEqual(self.pick(app.until(lambda s: self.pick(s) == at + 1)), at + 1, "j is the list's")
        app.press("meta+,")
        self.assertTrue(shows(app.until(lambda s: shows(s, hint)), hint), "over the list alone")
        app.press("meta+,")
        self.assertFalse(shows(app.until(lambda s: not shows(s, hint)), hint), "closed by the same key")


if __name__ == "__main__":
    appkeys_case.main()
