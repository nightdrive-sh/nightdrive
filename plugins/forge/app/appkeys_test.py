#!/usr/bin/env python3
"""The shared keys in Forge's window (kit/appkeys_case.py, #5667), on five made-up prints. No printer is set up in the
test's home, so no key reaches one."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

CUBE = "solid a\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 10 0 0\nvertex 0 10 10\nendloop\nendfacet\nendsolid a\n"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Forge(appkeys_case.Case):
    APP, FOLDER = "forge", "plugins/forge/app"
    PLACES = {"library": ["j"], "sidebar": ["h", "j"], "templates": ["2", "j"], "history": ["3", "j"], "narrow library": ["j"]}

    def ready(self, s):
        return len(s["rows"]) >= 5

    def right(self, token, a, b):
        # A print of History opens on its page, which is the library's: the sidebar goes there with it
        if appkeys_case.OWNER[token] == "open" and "History" in [n["label"] for n in a["nav"] if n["selected"]] and not self.side(a):
            return any(t.startswith("a.stl") for t in b["texts"])
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        for k in [k for k in env if k.startswith("FORGE_")]:
            del env[k]
        env["FORGE_LIBRARY"] = str(home / "Prints")
        for i in range(5):
            folder = home / "Prints" / ("print-%d" % i)
            folder.mkdir(parents=True)
            (folder / "a.stl").write_text(CUBE)
            (folder / "project.json").write_text(json.dumps({
                "name": "Print %d" % i, "added": 1760000000 + i, "model": "a.stl", "models": ["a.stl"], "material": "pla",
                "copies": 1, "max_copies": 4, "size": [10, 10, 10], "settings": {}, "changes": [],
                "slice": {"seconds": 600, "grams": 5, "layers": 50, "warnings": []}}))
            (folder / "history.jsonl").write_text(json.dumps({
                "at": 1760000000 + i * 1000, "material": "pla", "copies": 1, "seconds": 600, "result": "done", "rating": "yes"}) + "\n")


if __name__ == "__main__":
    appkeys_case.main()
