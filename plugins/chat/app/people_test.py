#!/usr/bin/env python3
"""The people panel's groups and times (#5202, People.js): Ops, Talking now, Earlier today, Here and Away, each with
its count and only when it has someone, and the short time since one last spoke. People.js is QML's JavaScript
(.pragma library); it runs here in node, in UTC, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/people_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "People.js"
NOW = "2026-12-15T14:00:00Z"


def run(call):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nconst NOW = Date.parse(" + json.dumps(NOW) + ")\n"
                        + "process.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True,
                                         env={"TZ": "UTC"}).stdout)


def label(when):
    return run("label(Date.parse(" + json.dumps(when) + "), NOW)")


def rows(people, lines):
    return run("rows(" + json.dumps(people) + ", " + json.dumps(lines) + ", NOW)")


def said(nick, when, kind="msg"):
    return {"from": nick, "time": when, "kind": kind, "text": "hi"}


@unittest.skipUnless(NODE, "needs node")
class Labels(unittest.TestCase):
    def test_short_times(self):
        self.assertEqual("now", label("2026-12-15T13:59:30Z"))
        self.assertEqual("5 min", label("2026-12-15T13:55:00Z"))
        self.assertEqual("59 min", label("2026-12-15T13:00:30Z"))
        self.assertEqual("2h", label("2026-12-15T12:00:00Z"))
        self.assertEqual("13h", label("2026-12-15T00:30:00Z"), "today: hours")
        self.assertEqual("yesterday", label("2026-12-14T01:00:00Z"))
        self.assertEqual("3d", label("2026-12-12T20:00:00Z"))
        self.assertEqual("", label("2026-10-01T20:00:00Z"), "too long ago to tell anything")
        self.assertEqual("now", label("2026-12-15T14:00:20Z"), "a clock a little ahead")
        self.assertEqual("", run("label(0, NOW)"))

    def test_hours_across_midnight(self):
        # Just after midnight, 22:00 was two and a half hours ago, not "yesterday"
        self.assertEqual("2h", run("label(Date.parse('2026-12-14T22:00:00Z'), Date.parse('2026-12-15T00:30:00Z'))"))


@unittest.skipUnless(NODE, "needs node")
class Groups(unittest.TestCase):
    def test_groups_in_order_with_counts(self):
        people = [{"nick": n, "here": n != "moss", "op": n in ("ChanServ", "otso")}
                  for n in ("quill", "otso", "ChanServ", "Nova", "birch", "moss", "tundra", "ash")]
        lines = [said("tundra", "2026-12-14T10:00:00Z"), said("quill", "2026-12-15T13:58:00Z"),
                 said("nova", "2026-12-15T13:30:00Z", "action"), said("birch", "2026-12-15T09:00:00Z"),
                 said("otso", "2026-12-15T11:00:00Z"), said("moss", "2026-12-15T13:59:00Z"),
                 {"from": "ash", "time": "2026-12-15T13:59:00Z", "kind": "join", "text": ""}]
        out = rows(people, lines)
        self.assertEqual([("Ops", 2), "otso", "ChanServ", ("Talking now", 2), "quill", "Nova", ("Earlier today", 1),
                          "birch", ("Here", 2), "ash", "tundra", ("Away", 1), "moss"],
                         [(r["head"], r["count"]) if "head" in r else r["nick"] for r in out])
        by = {r["nick"]: r for r in out if "nick" in r}
        self.assertEqual("2 min", by["quill"]["ago"])
        self.assertEqual("30 min", by["Nova"]["ago"], "a /me counts, the name matched in any case")
        self.assertEqual("3h", by["otso"]["ago"])
        self.assertEqual("", by["ash"]["ago"], "a join isn't speaking")
        self.assertEqual("yesterday", by["tundra"]["ago"])
        self.assertEqual("1 min", by["moss"]["ago"], "away, with the time all the same")
        self.assertFalse(by["moss"]["here"])

    def test_empty_groups_have_no_heading(self):
        out = rows([{"nick": "a", "here": True}, {"nick": "b", "here": True}], [])
        self.assertEqual([{"head": "Here", "count": 2}], [r for r in out if "head" in r])
        self.assertEqual([], rows([], []))

    def test_latest_line_counts(self):
        lines = [said("a", "2026-12-15T13:50:00Z"), said("a", "2026-12-15T10:00:00Z")]
        self.assertEqual("10 min", rows([{"nick": "a", "here": True}], lines)[1]["ago"])

    def test_ones_own_lines_under_another_name(self):
        # The network calls one aurora_, but one's lines come as aurora (#5158)
        out = run("rows(" + json.dumps([{"nick": "aurora_", "here": True, "self": True}, {"nick": "aurora", "here": True}])
                  + ", " + json.dumps([said("aurora", "2026-12-15T13:58:00Z")]) + ", NOW, 'aurora')")
        self.assertEqual("2 min", [r for r in out if r.get("nick") == "aurora_"][0]["ago"])

    def test_time_kept_across_a_nick_change(self):
        # vallu spoke, then became vallu_afk: the lines keep "vallu" (#5203)
        out = rows([{"nick": "vallu_afk", "here": True, "was": ["vallu"]}], [said("vallu", "2026-12-15T13:55:00Z")])
        self.assertEqual({"head": "Talking now", "count": 1}, out[0])
        self.assertEqual("5 min", out[1]["ago"])
        out = rows([{"nick": "Vallu", "here": True, "was": ["vallu_afk", "vallu"]}],
                   [said("vallu", "2026-12-15T12:00:00Z"), said("vallu_afk", "2026-12-15T13:58:00Z")])
        self.assertEqual("2 min", out[1]["ago"], "the latest under any of the names")


if __name__ == "__main__":
    unittest.main()
