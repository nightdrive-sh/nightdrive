#!/usr/bin/env python3
"""Find a channel's order (#5223, FindOrder.js): a channel of exactly the name typed, found on another network, comes
first and takes Enter, starting it on one's own networks a line each under it; otherwise the name to start stays on
top and Enter goes to the biggest channel whose name has the word. FindOrder.js is QML's JavaScript (.pragma library);
it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/findorder_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "FindOrder.js"


def arrange(text, name, starts, found):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    call = "arrange(" + ", ".join(json.dumps(a) for a in (text, name, starts, found)) + ")"
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True,
                                         env={"PATH": os.environ.get("PATH", "")}).stdout)


def start(net, name, kind="start"):
    return {"kind": kind, "network": net, "name": name}


def chan(net, name, people):
    return {"network": net, "name": name, "people": people}


def where(rows):
    return [(r.get("kind", "channel"), r["network"], r["name"]) for r in rows]


@unittest.skipUnless(NODE, "no node")
class Order(unittest.TestCase):
    def test_exact_on_another_network_first(self):
        # "pulina": #pulina only on QuakeNet; Libera's start under it, and Enter to QuakeNet's
        out = arrange("pulina", "#pulina", [start("libera", "#pulina")],
                      [chan("quakenet", "#pulina", 102), chan("libera", "#pulinat", 3)])
        self.assertEqual(where(out["rows"]), [("channel", "quakenet", "#pulina"), ("also", "libera", "#pulina"),
                                              ("channel", "libera", "#pulinat")])
        self.assertEqual(out["first"], 0)

    def test_exact_case_and_several_networks(self):
        out = arrange("#Linux", "#Linux", [start("oftc", "#Linux"), start("rizon", "#Linux", "also")],
                      [chan("libera", "#linux-fi", 900), chan("libera", "#linux", 2104), chan("efnet", "#LINUX", 40)])
        self.assertEqual(where(out["rows"])[:4], [("channel", "libera", "#linux"), ("channel", "efnet", "#LINUX"),
                                                  ("also", "oftc", "#Linux"), ("also", "rizon", "#Linux")])
        self.assertEqual(out["first"], 0)

    def test_half_typed_goes_to_the_biggest_with_the_word(self):
        # "hypr" mustn't start #hypr: Enter goes to #hyprland, the start stays on top
        out = arrange("hypr", "#hypr", [start("libera", "#hypr")],
                      [chan("libera", "#wayland", 500), chan("libera", "#hyprland", 300)])
        self.assertEqual(where(out["rows"])[0], ("start", "libera", "#hypr"))
        self.assertEqual(out["first"], 2)

    def test_nothing_found_starts(self):
        out = arrange("brandnew", "#brandnew", [start("libera", "#brandnew")], [])
        self.assertEqual(where(out["rows"]), [("start", "libera", "#brandnew")])
        self.assertEqual(out["first"], 0)

    def test_nothing_typed(self):
        out = arrange("", "", [], [chan("libera", "#linux", 2104)])
        self.assertEqual(out, {"rows": [chan("libera", "#linux", 2104)], "first": 0})


if __name__ == "__main__":
    unittest.main()
