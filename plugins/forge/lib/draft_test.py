#!/usr/bin/env python3
"""The window's choices (app/Draft.qml) against a slow stand-in for nightforge: what is on show is what is sliced and printed, whatever order the answers come in (#4469): `.github/ci/check.py --test plugins/forge/lib/draft_test.py`."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
# Keeps the choices as nightforge does, and writes down each slice
STAND_IN = r"""#!/usr/bin/env python3
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
# --model=NAME as argparse reads it: the window sends it so, as a name may start with "-" (#4790)
a = [w for x in sys.argv[1:] for w in (x.split("=", 1) if x.startswith("--") and "=" in x else [x])]
path = os.path.join(here, a[1] + ".json")
d = json.load(open(path))
opts = dict(zip(a[2::2], a[3::2]))
copies = int(opts.get("--copies", d["copies"]))
if a[0] == "show":
    time.sleep(0.1)
else:
    with open(os.path.join(here, "sliced"), "a") as f:
        f.write(" ".join(a[1:-1]) + "\n")
    time.sleep(0.4)
    if opts["--material"] == "bad":
        sys.exit("nightforge: no such material")
    if "--model" in opts:
        d.update(model=opts["--model"], max_copies=3)
        copies = min(copies, 3)
    d.update(material=opts["--material"], copies=copies, estimate={"seconds": 100 * copies},
             infill=None if opts.get("--infill", "auto") == "auto" else int(opts["--infill"]),
             supports=opts.get("--supports", "auto"), down=opts.get("--down", "auto"),
             scale=None if opts.get("--scale", "auto") == "auto" else float(opts["--scale"]),
             mirror=None if opts.get("--mirror", "off") == "off" else opts["--mirror"])
    json.dump(d, open(path, "w"))
print(json.dumps(dict(d, layout={"copies": copies, "places": [[i, 0] for i in range(copies)]})))
"""
SHELL = """
import QtQuick
import Quickshell
ShellRoot {
    QtObject {
        id: store
        property var command: ["%(dir)s/stand-in"]
        property string failure: "no answer"
        property var materials: [{ id: "petg" }, { id: "pla" }]
        function find(id) { return %(rows)s[id] || null }
        function clean(e) { return e }
        function refresh() {}
    }
    Draft { id: d; store: store }
    Timer {
        property var steps: %(steps)s
        property int i: 0
        running: true; repeat: true; interval: 1
        onTriggered: {
            if (i < steps.length) { interval = Math.max(1, steps[i](d) || 1); i++; return }
            if (d.slicing) { interval = 50; return }
            console.warn("RESULT " + JSON.stringify({ id: d.printId, material: d.material, copies: d.copies, model: d.model,
                fresh: d.fresh, error: d.error, places: d.layout ? d.layout.places.length : -1, args: d.args }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Draft(unittest.TestCase):
    def run_steps(self, *steps):
        """(the draft in the end, the slices made): each step is JavaScript on the draft d, and the ms to wait after it."""
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("Draft.qml", "Theme.qml", "Icons.qml", "kit"):
                os.symlink(os.path.realpath(os.path.join(APP, name)), os.path.join(tmp, name))
            rows = {i: {"id": i, "material": "pla", "copies": n, "model": "a.stl", "max_copies": 9, "estimate": e}
                    for i, n, e in (("hook", 1, {"seconds": 100}), ("new", 2, None))}
            for i, row in rows.items():
                with open(os.path.join(tmp, i + ".json"), "w", encoding="ascii") as f:
                    json.dump(row, f)
            with open(os.path.join(tmp, "stand-in"), "w", encoding="ascii") as f:
                f.write(STAND_IN)
            os.chmod(os.path.join(tmp, "stand-in"), 0o755)
            code = "[%s]" % ", ".join("d => { %s; return %d }" % s for s in steps)
            with open(os.path.join(tmp, "shell.qml"), "w", encoding="ascii") as f:
                f.write(SHELL % {"dir": tmp, "rows": "(%s)" % json.dumps(rows), "steps": code})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            r = subprocess.run(["qs", "-p", tmp], env=env, capture_output=True, text=True, timeout=40)
            found = re.search(r"RESULT (\{.*\})", r.stdout + r.stderr)
            self.assertTrue(found, r.stdout + r.stderr)
            sliced = []
            if os.path.exists(os.path.join(tmp, "sliced")):
                with open(os.path.join(tmp, "sliced"), encoding="ascii") as f:
                    sliced = f.read().splitlines()
            return json.loads(found.group(1)), sliced

    def test_a_known_print_isnt_sliced_again(self):
        d, sliced = self.run_steps(("d.open('hook')", 500))
        self.assertEqual((d["fresh"], d["places"], sliced), (True, 1, []))

    def test_a_new_one_is(self):
        d, sliced = self.run_steps(("d.open('new')", 500))
        self.assertEqual((d["fresh"], d["copies"], sliced), (True, 2, ["new --material pla --copies 2 --infill auto --supports auto --down auto --scale auto --mirror off"]))

    def test_quick_steps_are_one_slice(self):
        step = ("d.setCopies(d.copies + 1)", 60)
        d, sliced = self.run_steps(("d.open('hook')", 500), step, step, step, ("d.stepMaterial(-1)", 700))
        self.assertEqual((d["copies"], d["places"], d["material"], d["fresh"]), (4, 4, "petg", True))
        self.assertEqual(sliced, ["hook --material petg --copies 4 --infill auto --supports auto --down auto --scale auto --mirror off"])
        self.assertEqual(d["args"], ["--material", "petg", "--copies", "4", "--model=a.stl", "--infill", "auto", "--supports", "auto", "--down", "auto", "--scale", "auto", "--mirror", "off"])

    def test_a_key_before_the_first_answer_stays(self):
        d, _ = self.run_steps(("d.open('hook')", 1), ("d.setCopies(3)", 1200))
        self.assertEqual((d["copies"], d["places"], d["fresh"]), (3, 3, True))

    def test_a_choice_while_slicing_is_sliced_after_it(self):
        d, sliced = self.run_steps(("d.open('new')", 250), ("d.setCopies(5)", 1500))
        self.assertEqual((d["copies"], d["places"], d["fresh"]), (5, 5, True))
        self.assertEqual(sliced[-1], "new --material pla --copies 5 --infill auto --supports auto --down auto --scale auto --mirror off")

    def test_another_print_opened_meanwhile(self):
        d, _ = self.run_steps(("d.open('new')", 250), ("d.open('hook')", 1200))
        self.assertEqual((d["id"], d["copies"], d["places"], d["fresh"]), ("hook", 1, 1, True))

    def test_another_model_has_its_own_most(self):
        d, sliced = self.run_steps(("d.open('hook')", 400), ("d.setCopies(8)", 1300), ("d.setModel('b.stl')", 900))
        self.assertEqual((d["model"], d["copies"], d["places"], d["fresh"]), ("b.stl", 3, 3, True))
        self.assertEqual(sliced[-1], "hook --material pla --model b.stl --infill auto --supports auto --down auto --scale auto --mirror off")

    def test_infill_supports_and_the_side_down(self):
        """#5403: sliced with what is on show, a quick infill and supports as one slice; a side down at once"""
        d, sliced = self.run_steps(("d.open('hook')", 400), ("d.setInfill(30)", 60), ("d.setSupports('on')", 900))
        self.assertTrue(d["fresh"])
        self.assertEqual(sliced, ["hook --material pla --copies 1 --infill 30 --supports on --down auto --scale auto --mirror off"])
        self.assertEqual(d["args"][-10:], ["--infill", "30", "--supports", "on", "--down", "auto", "--scale", "auto", "--mirror", "off"])
        d, sliced = self.run_steps(("d.open('hook')", 400), ("d.setDown('left')", 100))
        self.assertEqual(sliced, ["hook --material pla --copies 1 --infill auto --supports auto --down left --scale auto --mirror off"])

    def test_a_size(self):
        """#5493: another size is another shape, sliced at once as a side down is; another model gives the file's own"""
        d, sliced = self.run_steps(("d.open('hook')", 400), ("d.setScale(150)", 900))
        self.assertTrue(d["fresh"])
        self.assertEqual(sliced, ["hook --material pla --copies 1 --infill auto --supports auto --down auto --scale 150 --mirror off"])
        d, sliced = self.run_steps(("d.open('hook')", 400), ("d.setScale(150)", 900), ("d.setModel('b.stl')", 900))
        self.assertEqual(sliced[-1], "hook --material pla --model b.stl --infill auto --supports auto --down auto --scale auto --mirror off")

    def test_a_mirror(self):
        """#5494: mirrored is another shape, sliced at once as a side down is, and kept for another model of the file"""
        d, sliced = self.run_steps(("d.open('hook')", 400), ("d.setMirror('x')", 900))
        self.assertTrue(d["fresh"])
        self.assertEqual(sliced, ["hook --material pla --copies 1 --infill auto --supports auto --down auto --scale auto --mirror x"])
        d, sliced = self.run_steps(("d.open('hook')", 400), ("d.setMirror('x')", 900), ("d.setMirror('off')", 900))
        self.assertEqual(sliced[-1], "hook --material pla --copies 1 --infill auto --supports auto --down auto --scale auto --mirror off")

    def test_a_failure_is_told_and_the_next_choice_tries_again(self):
        d, _ = self.run_steps(("d.open('hook')", 400), ("d.setMaterial('bad')", 1100))
        self.assertEqual((d["fresh"], "no such material" in d["error"]), (False, True))
        d, _ = self.run_steps(("d.open('hook')", 400), ("d.setMaterial('bad')", 1100), ("d.setMaterial('petg')", 1200))
        self.assertEqual((d["fresh"], d["error"]), (True, ""))


if __name__ == "__main__":
    unittest.main()
