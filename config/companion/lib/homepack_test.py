"""Where the home's tiles go by their sizes (web/homepack.js, #5960), run in node: a small tile fills the hole a wide one
left, the one being resized keeps its place with the others around it, and the order read back from places.

    .github/ci/check.py --test config/companion/lib/homepack_test.py
"""
import json
import os
import shutil
import subprocess
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
PROG = r"""
const { SIZES, pack, reading } = await import("file://" + process.argv[1] + "/homepack.js");
const tiles = o => Object.entries(o).map(([id, name]) => ({ id, ...SIZES.find(s => s.name === name) }));
const xy = got => Object.fromEntries(Object.entries(got.at).map(([id, p]) => [id, [p.x, p.y]]));
const list = tiles({ a: "2x1", b: "4x2", c: "1x1", d: "1x1", e: "2x1" });
const phone = pack(list, 4), pinned = pack(list, 4, { id: "e", x: 2, y: 0 });
console.log(JSON.stringify({ phone: xy(phone), rows: phone.rows, order: reading(phone.at), pad: xy(pack(list, 8)),
  pinned: xy(pinned), gone: xy(pack(list, 4, { id: "z", x: 0, y: 0 })), none: pack([], 4) }));
"""


@unittest.skipUnless(NODE, "needs node for the page's JavaScript")
class PackTest(unittest.TestCase):
    def test_places(self):
        p = subprocess.run([NODE, "--input-type=module", "-e", PROG, WEB], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        s = json.loads(p.stdout)
        self.assertEqual(s["phone"], {"a": [0, 0], "c": [2, 0], "d": [3, 0], "b": [0, 1], "e": [0, 3]})
        self.assertEqual((s["rows"], s["order"]), (4, ["a", "c", "d", "b", "e"]))
        self.assertEqual(s["pad"], {"a": [0, 0], "b": [2, 0], "c": [6, 0], "d": [7, 0], "e": [0, 1]})
        self.assertEqual(s["pinned"], {"a": [0, 0], "e": [2, 0], "b": [0, 1], "c": [0, 3], "d": [1, 3]})
        self.assertEqual(s["gone"], s["phone"])
        self.assertEqual(s["none"], {"at": {}, "rows": 0})


if __name__ == "__main__":
    unittest.main()
