#!/usr/bin/env python3
"""A template being filled in (app/Form.qml) against a slow stand-in for nightforge: the model on show is of the fields as they are, whatever was typed meanwhile (#4586): `.github/ci/check.py --test plugins/forge/lib/form_test.py`."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
STAND_IN = r"""#!/usr/bin/env python3
import json, os, sys, time
a = sys.argv[1:]
if a[0] == "templates":
    size = {"id": "size", "kind": "number", "default": 12, "min": 6, "max": 14, "step": 1}
    print(json.dumps({"ready": True, "templates": [{"id": i, "fields": [{"id": "text", "kind": "text", "default": "Name", "most": 24}, size]}
                                                   for i in ("tag", "sign")]}))
    sys.exit()
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "calls"), "a") as f:
    f.write(" ".join(a) + "\n")
time.sleep(0.4)
if "text=" in a:
    sys.exit("nightforge: Text is empty")
print(json.dumps({"mesh": " ".join(x for x in a if "=" in x or x in ("tag", "sign"))}))
"""
SHELL = """
import QtQuick
import Quickshell
ShellRoot {
    QtObject {
        id: store
        property var command: ["%(dir)s/stand-in"]
        property string failure: "no answer"
        function clean(e) { return e }
    }
    Form { id: form; store: store }
    Timer {
        property var steps: %(steps)s
        property int i: 0
        running: true; repeat: true; interval: 1
        onTriggered: {
            if (!form.templates.length) { interval = 50; return }
            if (i < steps.length) { interval = Math.max(1, steps[i](form) || 1); i++; return }
            if (form.working) { interval = 50; return }
            console.warn("RESULT " + JSON.stringify({ mesh: form.made ? form.made.mesh : "", error: form.error, values: form.values }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Form(unittest.TestCase):
    def test_claude_changes_the_open_one(self):
        """What was typed stays, and a field whose own value is another one now is that."""
        field = "{ id: '%s', kind: 'number', default: %d }"
        one, two = ("[{ id: 'mine', own: true, sha256: '%d', fields: [%s] }]" % (n, ", ".join(field % f for f in fs))
                    for n, fs in ((1, (("a", 1), ("b", 2), ("gone", 3))), (2, (("a", 1), ("b", 5), ("new", 6)))))
        d, calls = self.run_steps(("f.templates = " + one, 1), ("f.open('mine', null)", 1), ("f.set('a', '7')", 1), ("f.set('b', '8')", 700),
                                  ("f.templates = " + two, 1), ("f.follow()", 1))
        self.assertEqual((d["values"], d["mesh"]), ({"a": "7", "b": "5", "new": "6"}, "a=7 b=5 new=6"))

    def test_one_not_designed_yet(self):
        d, calls = self.run_steps(("f.open('tag', null)", 600), ("f.templates = [{ id: 'mine', own: true, empty: true, error: 'it has no model yet', fields: [] }]", 1), ("f.open('mine', null)", 300))
        self.assertEqual((d["mesh"], d["error"], [c for c in calls if "mine" in c]), ("", "", []))

    def run_steps(self, *steps):
        """(the form in the end, the models made): each step is JavaScript on the form f, and the ms to wait after it."""
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("Form.qml", "Theme.qml", "Icons.qml", "kit"):
                os.symlink(os.path.realpath(os.path.join(APP, name)), os.path.join(tmp, name))
            with open(os.path.join(tmp, "stand-in"), "w", encoding="ascii") as f:
                f.write(STAND_IN)
            os.chmod(os.path.join(tmp, "stand-in"), 0o755)
            code = "[%s]" % ", ".join("f => { %s; return %d }" % s for s in steps)
            with open(os.path.join(tmp, "shell.qml"), "w", encoding="ascii") as f:
                f.write(SHELL % {"dir": tmp, "steps": code})
            r = subprocess.run(["qs", "-p", tmp], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                               capture_output=True, text=True, timeout=40)
            found = re.search(r"RESULT (\{.*\})", r.stdout + r.stderr)
            self.assertTrue(found, r.stdout + r.stderr)
            with open(os.path.join(tmp, "calls"), encoding="ascii") as f:
                return json.loads(found.group(1)), f.read().splitlines()

    def test_quick_letters_are_one_model(self):
        d, calls = self.run_steps(("f.open('tag', null)", 700), ("f.set('text', 'J')", 40), ("f.set('text', 'Ja')", 40), ("f.set('text', 'Jari')", 1))
        self.assertEqual((d["mesh"], len(calls)), ("tag text=Jari size=12", 2))

    def test_typed_while_one_is_made(self):
        d, calls = self.run_steps(("f.open('tag', null)", 700), ("f.set('text', 'J')", 300), ("f.set('text', 'Jari')", 1))
        self.assertEqual((d["mesh"], len(calls)), ("tag text=Jari size=12", 3))

    def test_another_template_meanwhile(self):
        d, _ = self.run_steps(("f.open('tag', null)", 100), ("f.open('sign', null)", 1))
        self.assertEqual(d["mesh"], "sign text=Name size=12")

    def test_an_error_goes_with_the_next_letter(self):
        d, _ = self.run_steps(("f.open('tag', null)", 700), ("f.set('text', '')", 900))
        self.assertIn("Text is empty", d["error"])
        d, _ = self.run_steps(("f.open('tag', null)", 700), ("f.set('text', '')", 900), ("f.set('text', 'J')", 1))
        self.assertEqual((d["error"], d["mesh"]), ("", "tag text=J size=12"))

    def test_steps_stop_at_the_limit(self):
        up = ("f.step(f.template.fields[1], 1)", 1)
        self.assertEqual(self.run_steps(("f.open('tag', null)", 1), up, up, up, up)[0]["values"]["size"], "14")

    def test_a_prints_own_fields(self):
        d, calls = self.run_steps(("f.open('tag', { id: 'x', template: { values: { text: 'Eva', size: 9 } } })", 1))
        self.assertEqual(d["mesh"], "text=Eva size=9")
        self.assertIn("change x text=Eva size=9 --preview", "\n".join(calls))

    def test_a_prints_own_template(self):
        """One made from a template since trashed: its own copy is what is filled in."""
        d, _ = self.run_steps(("f.open('gone', { id: 'x', template: { values: { width: 9 }, form: { id: 'gone', fields: [{ id: 'width', kind: 'number', default: 5 }] } } })", 1))
        self.assertEqual((d["mesh"], d["values"]), ("width=9", {"width": "9"}))


if __name__ == "__main__":
    unittest.main()
