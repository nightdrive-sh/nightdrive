#!/usr/bin/env python3
"""The notes' own effects (#5367, notefx.js): a group made of notes takes them from the group they were in, which goes
when none of its notes is left; a song's notes and groups settled after an edit (a note naming a missing group loses
it unless a paste carried it, a group no note uses goes, nothing changed when nothing needs to); a group taken off its
notes; a paste onto another track gives the groups new ids there; the tiles' letters; and with linked copies (#5323,
regions.js), a copy's note given an effect has it in every copy. Both files are QML's JavaScript (.pragma library); they
run here in node, their pragma lines left out.

    .github/ci/check.py --test plugins/studio/app/notefx_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
HERE = Path(__file__).resolve().parent


def run(call, regions=False):
    src = (HERE / "notefx.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
    if regions:
        src += "\nvar Regions = (function () {\n" + (HERE / "regions.js").read_text(encoding="utf-8").replace(
            ".pragma library", "", 1) + "\nreturn { fold: fold, tag: tag }\n})()\n"
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        out = subprocess.run([NODE, str(prog)], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout)


def n(t, key=60, fx=0):
    note = {"t": t, "len": 1, "key": key, "vel": 100}
    if fx:
        note["fx"] = fx
    return note


DRIVE = {"type": "drive", "on": True, "params": {"drive": 0.5}}
REVERB = {"type": "reverb", "on": True, "params": {"mix": 0.5}}


def track(notes, groups=None):
    t = {"id": 3, "notes": notes}
    if groups is not None:
        t["noteFx"] = groups
    return t


@unittest.skipUnless(NODE, "needs node")
class NoteFx(unittest.TestCase):
    def test_letters(self):
        self.assertEqual(run("[1, 2, 26, 27, 53].map(letter)"), ["A", "B", "Z", "A2", "A3"])

    def test_a_new_group_takes_its_notes_from_the_one_they_were_in(self):
        t = track([n(0, fx=1), n(1, fx=1), n(2)], [{"id": 1, "effects": [DRIVE]}])
        r = run("make(%s, [1, 2], [%s])" % (json.dumps(t), json.dumps(REVERB)))
        self.assertEqual(r["id"], 2)
        self.assertEqual([x.get("fx", 0) for x in r["track"]["notes"]], [1, 2, 2])
        self.assertEqual([g["id"] for g in r["track"]["noteFx"]], [1, 2])
        # Every note of group 1 moved: it goes
        r = run("make(%s, [0, 1], [])" % json.dumps(t))
        self.assertEqual(r["track"]["noteFx"], [{"id": 2, "effects": []}])
        # The track given isn't changed
        self.assertEqual(t["notes"][2], n(2))

    def test_settle(self):
        groups = [{"id": 1, "effects": [DRIVE]}, {"id": 2, "effects": [REVERB]}]
        # Group 2's last note deleted: it goes; a note naming group 7, which nothing carries, loses it
        out = run("settle(%s)" % json.dumps(track([n(0, fx=1), n(1, fx=7)], groups)))
        self.assertEqual(out["noteFx"], groups[:1])
        self.assertEqual(out["notes"], [n(0, fx=1), n(1)])
        # Notes cut and pasted back: the paste's carry gives the group again
        carry = {"2": groups[1]}
        out = run("settle(%s, %s)" % (json.dumps(track([n(0, fx=2)])), json.dumps(carry)))
        self.assertEqual(out["noteFx"], [groups[1]])
        # Nothing to do: the same track, not a copy; none left: the key goes
        self.assertTrue(run("(function () { var t = %s; return settle(t) === t })()" % json.dumps(track([n(0, fx=1)], groups[:1]))))
        self.assertNotIn("noteFx", run("settle(%s)" % json.dumps(track([n(0)], groups))))

    def test_remove_and_common(self):
        t = track([n(0, fx=1), n(1, fx=1), n(2, fx=2)], [{"id": 1, "effects": [DRIVE]}, {"id": 2, "effects": []}])
        out = run("remove(%s, 1)" % json.dumps(t))
        self.assertEqual([x.get("fx", 0) for x in out["notes"]], [0, 0, 2])
        self.assertEqual([g["id"] for g in out["noteFx"]], [2])
        notes = json.dumps(t["notes"])
        self.assertEqual(run("[common(%s, [0, 1]), common(%s, [1, 2]), common(%s, [])]" % (notes, notes, notes)), [1, 0, 0])

    def test_paste_onto_another_track_gets_new_ids(self):
        src = track([n(0, fx=1), n(1, fx=2)], [{"id": 1, "effects": [DRIVE]}, {"id": 2, "effects": [REVERB]}])
        carry = run("used(%s, %s, [0, 1])" % (json.dumps(src), json.dumps(src["notes"])))
        self.assertEqual(sorted(carry), ["1", "2"])
        clip = [n(0, fx=1), n(1, fx=2), n(2)]
        # The same track: as they are, so the copies share the effects
        same = run("forPaste(%s, %s, 3, %s)" % (json.dumps(clip), json.dumps(carry), json.dumps(src)))
        self.assertEqual(same["clip"], clip)
        # Another track, which has a group 1 of its own: theirs become 2 and 3 there
        other = {"id": 4, "notes": [n(5, fx=1)], "noteFx": [{"id": 1, "effects": []}]}
        out = run("forPaste(%s, %s, 3, %s)" % (json.dumps(clip), json.dumps(carry), json.dumps(other)))
        self.assertEqual([x.get("fx", 0) for x in out["clip"]], [2, 3, 0])
        self.assertEqual({k: v["effects"][0]["type"] for k, v in out["carry"].items()}, {"2": "drive", "3": "reverb"})
        # Settled with that carry, the target has both and keeps its own
        pasted = dict(other, notes=other["notes"] + out["clip"])
        self.assertEqual([g["id"] for g in run("settle(%s, %s)" % (json.dumps(pasted), json.dumps(out["carry"])))["noteFx"]],
                         [1, 2, 3])

    def test_label(self):
        self.assertEqual(run("label({ effects: [%s, %s] }, t => t.toUpperCase())" % (json.dumps(DRIVE), json.dumps(REVERB))),
                         "DRIVE · REVERB")
        self.assertEqual(run("label({ effects: [] }, t => t)"), "No effects yet")

    def test_a_linked_copys_note_has_its_effect_in_every_copy(self):
        # A phrase of two notes, its source at 0 and a copy at 4; the copy's first note given group 1 (Song.refold)
        pattern = {"id": 1, "len": 2, "notes": [n(0), n(1, 62)]}
        notes = [dict(n(0), r=1), dict(n(1, 62), r=1), dict(n(4), r=2), dict(n(5, 62), r=2)]
        t = {"id": 3, "notes": notes, "patterns": [pattern],
             "regions": [{"id": 1, "pattern": 1, "start": 0}, {"id": 2, "pattern": 1, "start": 4}]}
        call = ("(function () { var t = %s; var m = make(t, [2], [%s]);"
                " return settle(Regions.fold(Object.assign({}, m.track, { notes: t.notes }), m.track.notes, false)) })()"
                % (json.dumps(t), json.dumps(DRIVE)))
        out = run(call, regions=True)
        self.assertEqual([x.get("fx", 0) for x in out["notes"]], [1, 0, 1, 0])
        self.assertEqual(out["patterns"][0]["notes"][0].get("fx"), 1)
        self.assertEqual([g["id"] for g in out["noteFx"]], [1])
        # Opened again (the engine leaves `r` out): the copies are found as they were, the effect in both
        bare = [{k: v for k, v in x.items() if k != "r"} for x in out["notes"]]
        again = run("Regions.tag(%s)" % json.dumps(dict(out, notes=bare)), regions=True)
        self.assertEqual([x.get("r") for x in again["notes"]], [1, 1, 2, 2])


if __name__ == "__main__":
    unittest.main()
