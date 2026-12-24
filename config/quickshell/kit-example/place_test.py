#!/usr/bin/env python3
"""The example's place over a crash, a restart and the user's close (kit/AppPlace.qml, #5904), as a new app's test of its
own: copy this with the folder."""
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402


class Example(placeapp.Case):
    name = "example"
    fields = """
            function read(): string {
                return JSON.stringify({ ready: place.live, box: win.box, thing: (win.shown[win.index] || {}).name || "" })
            }
            function go(): void { win.box = 2; win.index = 3 }
            function shut(): void { win.closed() }"""

    def make(self):
        # The folder linked in the copy of the desktop's config, made a copy of its own for the probe
        self.app = self.root / "config/quickshell/kit-example"
        self.app.unlink()
        shutil.copytree(ROOT / "config/quickshell/kit-example", self.app, symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*_test.py"))
        self.probe()

    def there(self, now):
        return (now["box"], now["thing"]) == (2, "Thing 12")

    def rest(self, now):
        return (now["box"], now["thing"]) == (2, "Thing 3")


if __name__ == "__main__":
    unittest.main()
