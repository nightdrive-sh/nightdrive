#!/usr/bin/env python3
"""How soon the window starts an engine that ended again (#5317, restart.js): at once after one that ran a while, ever
longer after each that ended soon after starting, up to a minute. restart.js is QML's JavaScript (.pragma library); it
runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/studio/app/restart_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "restart.js"


def run(call):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(NODE, "needs node")
class Restart(unittest.TestCase):
    def test_an_engine_that_keeps_ending_is_started_ever_later(self):
        # Each ending 4.5 s after its start (a stalled output's watchdog): 1.5, 3, 6, 12, 24, 48 s, then a minute
        got = run("""(function () {
            var q = 0, out = []
            for (var i = 0; i < 8; i++) { var r = next(1500, 4500, q); q = r.quick; out.push(r.delay) }
            return out
        })()""")
        self.assertEqual(got, [1500, 3000, 6000, 12000, 24000, 48000, 60000, 60000])

    def test_one_that_ran_a_while_is_started_at_once_again(self):
        self.assertEqual(run("next(1500, 600000, 5)"), {"delay": 1500, "quick": 0})
        # The first quick ending after that waits only the base
        self.assertEqual(run("next(1500, 2000, 0)"), {"delay": 1500, "quick": 1})


if __name__ == "__main__":
    unittest.main()
