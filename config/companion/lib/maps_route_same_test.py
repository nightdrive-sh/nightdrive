"""A route the phone finds itself is the computer's (#6114): web/mapsvalhalla.js in Node and plugins/maps/lib/valhalla.py make the same ways of the
same answers of Valhalla, and say its refusals in the same words, and name the app the same to it. With them the computer's rounding to the page's five decimals."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "plugins/maps/lib")]
import route_service  # noqa: E402
import valhalla  # noqa: E402

NODE = shutil.which("node")
JS = """
import { readFileSync } from "node:fs";
const V = await import(process.argv[1] + "/mapsvalhalla.js"), { answers, refusals } = JSON.parse(readFileSync(0));
console.log(JSON.stringify({ ways: answers.map(V.waysOf), words: refusals.map(([a, mode]) => V.refused(a, mode)) }));
"""
REFUSALS = [[{"error_code": c, "error": e}, mode] for c, e, mode in (
    (154, "Path distance exceeds the max distance limit: 100000 meters", "foot"), (154, "", "car"), (150, "", "car"), (171, "", "bike"), (442, "", "car"), (170, "", "foot"), (99, "Odd", "car"))]
FIELDS = ("metres", "seconds", "toll", "ferry", "via", "line", "parts", "box")


@unittest.skipUnless(NODE, "needs Node to run the page's scripts")
class Same(unittest.TestCase):
    maxDiff = None

    def test_the_ways_and_the_words(self):
        answers = [route_service.answer(2), route_service.answer(4)]
        done = subprocess.run([NODE, "--input-type=module", "-e", JS, (HERE.parent / "web").as_uri()], input=json.dumps({"answers": answers, "refusals": REFUSALS}),
                              capture_output=True, text=True, timeout=60, env=dict(os.environ))
        self.assertEqual(done.returncode, 0, done.stderr)
        page = json.loads(done.stdout)
        spots = [(60.1 + n / 100, 24.9) for n in range(4)]
        for answer, places, got in zip(answers, (spots[:2], spots), page["ways"], strict=True):
            with mock.patch.object(valhalla.fetch, "get", return_value=answer):
                own = valhalla.route(places)
            self.assertEqual([{k: w[k] for k in FIELDS} for w in own], got)
        self.assertEqual([valhalla._refused(mode)(answer) or "" for answer, mode in REFUSALS], page["words"])

    def test_the_apps_name(self):
        self.assertIn(f'CLIENT = "{valhalla.CLIENT}";', (HERE.parent / "web/mapsvalhalla.js").read_text())


if __name__ == "__main__":
    unittest.main()
