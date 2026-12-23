#!/usr/bin/env python3
"""The shared keys in Disk Usage's window (kit/appkeys_case.py, #5667), on made-up folders: never this machine's disks."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

# scan.py's places are this machine's disks: the home's own folders in their place, and the scans are real ones of those.
# The window opens on the home, which grows as the app writes its caches: ⌘R's scan had other rows, and the pick moved with
# its own (#5817). So a scan of the home is one of "Made up", which stays as it is.
PYTHON = """#!/bin/sh
case "$*" in *"scan.py places") exec cat "$HOME/places.json";; *"clean.py "*) echo '[]'; exit;; esac
for a; do shift; [ "$a" = "$HOME" ] && a="$HOME/Made up"; set -- "$@" "$a"; done
PATH=${PATH#*:} exec python3 "$@"
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class DiskUsage(appkeys_case.Case):
    APP, FOLDER = "disk-usage", "plugins/disk-usage/app"
    PLACES = {"list": ["j"], "folder": ["l", "j"], "sidebar": ["Tab", "j"]}
    STUBS = {"python3": PYTHON, **{n: "#!/bin/sh\nexit 1\n" for n in ("zenity", "gio", "gdbus", "xdg-open", "wl-copy")}}

    @classmethod
    def fill(cls, home, env):
        places = [{"name": "Home", "path": str(home), "glyph": "house", "total": 1}]
        for n, name in enumerate(("One", "Two", "Three")):
            for i in range(4):
                folder = home / "Made up" / name / ("in%d" % i)
                folder.mkdir(parents=True)
                (folder / "file").write_bytes(b"x" * 1000000 * (i + 1) * (3 - n))
            places.append({"name": name, "path": str(home / "Made up" / name), "glyph": "folder", "total": 1})
        (home / "places.json").write_text(json.dumps(places))

    def ready(self, s):
        return len(s["rows"]) > 1 and len(s["nav"]) == 6 and any(t.startswith("Scanned ") for t in s["texts"])

    def right(self, token, a, b):
        kind, side = appkeys_case.OWNER[token], self.side(a)
        if kind == "reload":                # the progress in the list's place, or it is done already
            return any("Scanning" in t for t in b["texts"]) or super().right(token, a, b)
        names = [[r["text"] for r in s["rows"]] for s in (a, b)]
        if kind == "open" and not side:     # into the folder picked: its entries, the first one picked
            return names[0] != names[1] and self.pick(b) == 0
        if kind == "back" and not side and names[0] != names[1]:        # up: the folder come from is picked
            return names[1][self.pick(b)].startswith("One")
        return super().right(token, a, b)

    def test_copy(self):
        # ⌘C as Hyprland sends it, and as itself, from the sidebar too (#5718)
        for keys in (["j", "ctrl+Insert"], ["j", "ctrl+c"], ["j", "Tab", "ctrl+Insert"]):
            app = self.fresh()
            self.assertTrue(any(t.startswith("Copied: ") for t in app.press(*keys)["texts"]), keys)


if __name__ == "__main__":
    appkeys_case.main()
