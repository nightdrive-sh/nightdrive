#!/usr/bin/env python3
"""The rows of the Actions menu (#5013, app/ActionRows.js, under Node): `.github/ci/check.py --test
plugins/tasks/lib/action_rows_test.py`. How an action stands in its words, the groups as sections, the output of one that
runs or printed something on its own row, New action… always there; and what the form saves is what changed."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

JS = (Path(__file__).resolve().parent.parent / "app/ActionRows.js").read_text().replace(".pragma library", "")
AT = {"at": "T1", "ended": "T2"}


def js(expr, **values):
    lets = "".join(f"const {k} = {json.dumps(v)};\n" for k, v in values.items())
    p = subprocess.run(["node", "-e", f"{JS}\n{lets}process.stdout.write(JSON.stringify({expr}));"], capture_output=True,
                       text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def action(name, kind="command", **more):
    return {"id": name.lower(), "name": name, "kind": kind, "group": "", "icon": "", "log": "/l/" + name, "running": None,
            "last": None, **more}


def stand(a, live=None, starting=False):
    return js("stand(a, live, starting, x => x)", a=a, live=live, starting=starting)


@unittest.skipUnless(shutil.which("node"), "needs node, to run the window's JavaScript")
class ActionRows(unittest.TestCase):
    def test_how_one_stands(self):
        for a, text in ((action("A"), ""),
                        (action("A", last={**AT, "ok": True, "code": 0}), "ok, T2"),
                        (action("A", last={**AT, "ok": False, "code": 2}), "failed (exit 2), T2"),
                        (action("A", last={"at": "T1", "ended": "", "ok": False, "code": None, "lost": True}), "cut off, T1"),
                        (action("A", running={"at": "T3"}, last={**AT, "ok": False, "code": 2}), "running since T3"),
                        (action("B", "build", new=[{"number": 4}, {"number": 5}], last={**AT, "ok": True}), "2 new: #4, #5"),
                        (action("B", "build", new=[{"number": n} for n in range(4)]), "4 new"),
                        (action("B", "build", new=[{"number": 4}], last={**AT, "ok": False, "code": 1}), "failed (exit 1), T2"),
                        (action("C", "claude", number=0), ""),
                        (action("C", "claude", number=7, last={"at": "T1", "ok": None}), "#7, T1")):
            self.assertEqual(stand(a)["text"], text, a)

    def test_a_claude_action_is_as_its_task(self):
        a = action("C", "claude", number=7, running={"at": "T1"})
        self.assertEqual(stand(a, {"running": True, "asks": False})["text"], "#7, running")
        s = stand(a, {"running": True, "asks": True})
        self.assertEqual((s["text"], s["asks"], s["running"]), ("asks you, #7", True, False))
        # The file's running may be from before its turn ended: the window's own state says
        self.assertFalse(stand(a, {"running": False, "asks": False})["running"])

    def test_one_just_picked_runs(self):
        self.assertTrue(stand(action("A", last={**AT, "ok": False, "code": 2}), starting=True)["running"])

    def rows(self, actions):
        return js("rows(actions, a => stand(a, null, false, x => x), n => n === 'globe', { danger: 'red', primary: 'blue' })",
                  actions=actions)

    def test_the_menu(self):
        got = self.rows([action("Staging", group="Website", icon="globe", running={"at": "T"}),
                         action("Loose", icon="nosuch"),
                         action("Dev", group="Push", last={**AT, "ok": False, "code": 1}, printed=True),
                         action("Production", group="Website")])
        self.assertEqual([(r["text"], r["section"], r["act"]) for r in got],
                         [("Loose", "", "run"), ("Staging", "Website", "run"), ("Production", "Website", "run"), ("Dev", "Push", "run"),
                          ("New action…", "", "new"), ("Edit or remove…", "", "edit")])
        self.assertEqual([(r["glyph"], r["tint"], r["busy"], r["detailTint"]) for r in (got[0], got[3])],
                         [("play", "", False, ""), ("triangle-alert", "red", False, "red")])
        self.assertEqual([(r.get("aside") or {}).get("tip") for r in got], [None, "Output so far", None, "Last output", None, None])
        self.assertEqual((got[1]["glyph"], got[1]["busy"]), ("globe", True))

    def test_the_output_is_on_its_own_row(self):
        good, bad = {**AT, "ok": True, "code": 0}, {**AT, "ok": False, "code": 1}
        got = self.rows([action("Good", last=good, printed=True), action("Silent", last=good), action("Bad", last=bad, printed=True),
                         action("BadSilent", last=bad), action("Never"), action("Terminal", log="", running={"at": "T"}),
                         action("Claude", "claude", log="", number=7, last={"at": "T1", "ok": None})])
        self.assertEqual([r["text"] for r in got if r.get("aside")], ["Good", "Bad"])
        self.assertEqual([r["act"] for r in got], ["run"] * 7 + ["new", "edit"])

    def test_how_one_went(self):
        at, end = "2026-12-13T16:00:00+00:00", "2026-12-13T16:00:{}+00:00"
        for a, text in (({}, "Not run yet"), ({"running": {"at": "T3"}}, "Running since T3"),
                        ({"last": {"at": at, "ended": end.format("12"), "ok": True}}, "Done · E, took 12 s"),
                        ({"last": {"at": at, "ended": end.format("00"), "ok": True}}, "Done · E"),
                        ({"last": {"at": at, "ended": "2026-12-13T16:02:05+00:00", "ok": False, "code": 2}},
                         "Failed (exit 2) · E, took 2 min 5 s"),
                        ({"last": {"at": at, "ended": "2026-12-13T17:04:05+00:00", "ok": True}}, "Done · E, took 1 h 4 min"),
                        ({"last": {"at": "T1", "ended": "", "ok": False, "code": None, "lost": True}}, "Cut off · T1")):
            self.assertEqual(js("went(a, x => x.startsWith('2026') ? 'E' : x)", a=a), text)

    def test_what_the_window_does_at_its_end(self):
        def at_end(show=True, printed=True, **w):
            w = {"visible": True, "front": True, "here": True, "busy": False, "follows": False, **w}
            return js("atEnd(e, w)", e={"show": show, "printed": printed}, w=w)
        self.assertEqual([at_end(), at_end(front=False), at_end(follows=True)], ["panel", "panel", "follows"])
        for other in ({"show": False}, {"printed": False}, {"here": False}, {"busy": True}):
            self.assertEqual((at_end(**other), at_end(front=False, **other)), ("toast", ""), other)
        self.assertEqual(at_end(visible=False, front=False), "")

    def test_a_line_before_new_action(self):
        for group in ("", "Website"):
            self.assertEqual([(r["section"], r["act"], bool(r.get("line"))) for r in self.rows([action("A", group=group)])],
                             [(group, "run", False), ("", "new", True), ("", "edit", False)])

    def test_no_actions(self):
        self.assertEqual([(r["act"], r["line"]) for r in self.rows([])], [("new", False)])

    def test_the_form_saves_what_changed(self):
        a = {"name": "A", "command": "x", "group": "G", "own_dir": "", "confirm": True, "terminal": False,
             "show_result": False}
        same = dict(a)
        self.assertEqual(js("edits(a, f)", a=a, f=same), [])
        self.assertEqual(js("edits(a, f)", a=a, f={**same, "command": "-x", "group": "", "confirm": False, "terminal": True,
                                                         "show_result": True}),
                         ["--cmd=-x", "--group=", "--no-confirm", "--terminal", "--show-result"])

    def test_what_is_shown_of_a_run(self):
        self.assertEqual(js("JSON.parse(shown(a))", a=action("A", command="x", dir="/d")), {"Runs": "x", "In": "/d"})
        self.assertEqual(js("JSON.parse(shown(a))", a=action("A", "claude", instruction="y", dir="")), {"Tells Claude": "y"})


if __name__ == "__main__":
    unittest.main()
