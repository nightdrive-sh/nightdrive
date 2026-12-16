#!/usr/bin/env python3
"""A conversation's messages as Chat draws them (#5147, Lines.js): a day's divider where the day changes, the New line
where the user left off, one person's run under one name, joins and leaves folded into one quiet line, and the time
over a bubble only after a pause. Lines.js is QML's JavaScript (.pragma library); it runs here in node, its pragma
line left out.

    .github/ci/check.py --test plugins/chat/app/lines_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "Lines.js"
NICK = Path(__file__).resolve().parent / "Nick.js"


def run(js, call):
    src = js.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True,
                                         env={"TZ": "UTC"}).stdout)


def names(text, me):
    return run(NICK, "names(" + json.dumps(text) + ", " + json.dumps(me) + ")")


def build(messages, read=0, me="aurora", named=None, keys=False):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(build(" + json.dumps(messages) + ", "
                        + json.dumps(read) + ", " + json.dumps(me) + ", 5, "
                        + ("t => t.includes(" + json.dumps(named) + ")" if named else "null") + ")))\n", encoding="utf-8")
        out = json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True,
                                        env={"TZ": "UTC"}).stdout)
    # Each row's key (#5279) is left out unless asked, so the rows compare by what they show
    return out if keys else [{k: v for k, v in o.items() if k != "key"} for o in out]


def msg(time, who, text="hi", kind="msg"):
    return {"time": "2026-12-14T" + time + ":00Z", "from": who, "text": text, "kind": kind}


@unittest.skipUnless(NODE, "needs node")
class Lines(unittest.TestCase):
    def test_a_run_under_one_name(self):
        out = build([msg("10:00", "otso"), msg("10:01", "otso"), msg("10:02", "lumi")])
        self.assertEqual([o["type"] for o in out], ["day", "msg", "msg", "msg"])
        self.assertEqual([o["head"] for o in out[1:]], [True, False, True])
        self.assertEqual([o["last"] for o in out[1:]], [False, True, True])

    def test_a_long_gap_starts_a_new_run(self):
        out = build([msg("10:00", "otso"), msg("10:20", "otso")])
        self.assertEqual([o["head"] for o in out[1:]], [True, True])

    def test_joins_and_leaves_fold_into_one_line(self):
        out = build([msg("10:00", "otso"), msg("10:01", "a", "", "join"), msg("10:01", "b", "", "join"),
                     msg("10:02", "c", "", "join"), msg("10:02", "d", "", "part"), msg("10:03", "otso")])
        self.assertEqual([o["type"] for o in out], ["day", "msg", "events", "msg"])
        self.assertEqual(out[2]["text"], "a, b and 1 others joined · d left")
        self.assertTrue(out[3]["head"])        # after the folded line, the name again

    def test_a_services_note_is_a_quiet_line(self):
        out = build([msg("10:00", "otso"), msg("10:01", "ChanServ", "Welcome to #x", "note"), msg("10:02", "otso")])
        self.assertEqual(out[2], {"type": "events", "text": "ChanServ: Welcome to #x"})
        self.assertTrue(out[3]["head"])

    def test_chats_own_note_has_no_name(self):
        # A new channel (#5197): Chat's own line, from no one
        out = build([msg("10:01", "", "A new channel: you're its operator.", "note")])
        self.assertEqual(out[-1], {"type": "events", "text": "A new channel: you're its operator.", "own": "info"})

    def test_an_answer_to_a_line_typed_has_its_icon(self):
        # What is wrong with a line one typed (#5202): Chat's own, with ! for an icon
        m = dict(msg("10:01", "", "Chat doesn't know /help", "note"), answer=True)
        self.assertEqual(build([m])[-1], {"type": "events", "text": "Chat doesn't know /help", "own": "circle-alert"})

    def test_a_services_reply_is_one_bubble(self):
        # ChanServ's answer to REGISTER (#5192): a line each in the same second, blank lines between; one bubble
        t = lambda s: {"time": "2026-12-14T10:00:0" + s + "Z", "from": "ChanServ", "text": "", "kind": "msg"}
        lines = ["Channel #x registered.", "", "To make it public:", "  /MODE #x -s", ""]
        burst = [dict(t(str(i // 2)), text=x) for i, x in enumerate(lines)]
        out = build([msg("09:59", "aurora")] + burst + [dict(t("9"), text=""), msg("10:01", "ChanServ", "later")])
        bubbles = [o for o in out if o["type"] == "msg"]
        self.assertEqual([b["text"] for b in bubbles], ["hi", "\n".join(lines[:4]), "later"])
        self.assertEqual([b["head"] for b in bubbles], [True, True, False])

    def test_a_burst_breaks_where_naming_the_user_starts_or_stops(self):
        # #5228: a line naming the user is tinted across its row, and only it: a burst of one sender's lines (seconds
        # apart) breaks there, its rows under one name still
        t = lambda s, text, who="lumi": {"time": "2026-12-14T10:00:0" + s + "Z", "from": who, "text": text, "kind": "msg"}
        out = build([t("0", "aurora: it fails"), t("1", "aurora, see the log"), t("2", "never mind"), t("3", "but aurora"),
                     t("4", "aurora, mine", "aurora")], named="aurora")
        rows = [o for o in out if o["type"] == "msg"]
        self.assertEqual([r["text"] for r in rows], ["aurora: it fails\naurora, see the log", "never mind", "but aurora",
                                                     "aurora, mine"])
        self.assertEqual([r["named"] for r in rows], [True, False, True, False])     # one's own line isn't tinted
        self.assertEqual([r["head"] for r in rows], [True, False, False, True])
        # None given (a conversation with one person): nothing is named, the burst is one row
        rows = [o for o in build([t("0", "aurora"), t("1", "x")]) if o["type"] == "msg"]
        self.assertEqual([(r["text"], r["named"]) for r in rows], [("aurora\nx", False)])

    def test_a_burst_breaks_at_a_pause_a_join_or_an_action(self):
        out = build([msg("10:00", "otso", "a"), msg("10:01", "otso", "b")])
        self.assertEqual([o["text"] for o in out if o["type"] == "msg"], ["a", "b"])
        same = "2026-12-14T10:00:00Z"
        out = build([{"time": same, "from": "otso", "text": "a", "kind": "msg"},
                     {"time": same, "from": "lumi", "text": "", "kind": "join"},
                     {"time": same, "from": "otso", "text": "b", "kind": "msg"},
                     {"time": same, "from": "otso", "text": "waves", "kind": "action"}])
        self.assertEqual([o.get("text") for o in out[1:]], ["a", "lumi joined", "b", "waves"])

    def test_a_blank_line_alone_is_no_bubble(self):
        out = build([msg("10:00", "otso", "  "), msg("10:05", "lumi", "")])
        self.assertEqual([o["type"] for o in out], ["day"])

    def test_someone_who_came_and_went_is_told_once(self):
        out = build([msg("10:01", "a", "", "join"), msg("10:05", "a", "", "part")])
        self.assertEqual(out[-1], {"type": "events", "text": "a left"})

    def test_new_line_where_the_user_left_off(self):
        out = build([msg("10:00", "otso"), msg("10:01", "otso"), msg("10:02", "otso")], read=2)
        self.assertEqual([o["type"] for o in out], ["day", "msg", "msg", "new", "msg"])
        self.assertTrue(out[4]["head"])
        # Everything read, or nothing yet: no line
        self.assertNotIn("new", [o["type"] for o in build([msg("10:00", "otso")], read=1)])
        self.assertNotIn("new", [o["type"] for o in build([msg("10:00", "otso")], read=0)])

    def test_a_day_divider_each_day(self):
        out = build([{"time": "2026-12-13T22:00:00Z", "from": "otso", "text": "x", "kind": "msg"}, msg("09:00", "otso")])
        self.assertEqual([o["type"] for o in out], ["day", "msg", "day", "msg"])

    def test_mine_and_the_pause(self):
        out = build([msg("10:00", "aurora"), msg("10:10", "otso"), msg("11:00", "otso")])
        self.assertEqual([o["mine"] for o in out[1:]], [True, False, False])
        self.assertEqual([o["pause"] for o in out[1:]], [True, False, True])


@unittest.skipUnless(NODE, "needs node")
class Keys(unittest.TestCase):
    """#5279: the view keeps the rows it has by their keys (ScriptModel's objectProp). A row's key changing as lines
    come, or a page before, made the list build its rows anew and the conversation hop."""

    def keys(self, messages, read=0):
        out = build(messages, read, keys=True)
        ks = [o["key"] for o in out]
        self.assertEqual(len(ks), len(set(ks)), ks)
        return ks

    def test_lines_coming_keep_every_row_before(self):
        talk = [msg("10:00", "otso", "a"), dict(msg("10:00", "otso", "b"), time="2026-12-14T10:00:01Z"),
                msg("10:01", "lumi", "", "join"), msg("10:02", "lumi", "c")]
        was = self.keys(talk, read=2)
        # A line joining the last burst, a join folding into the line before, another's run: the rows there keep theirs
        more = [dict(msg("10:02", "lumi", "d"), time="2026-12-14T10:02:01Z"), msg("10:03", "x", "", "join"),
                msg("10:03", "kalle", "e")]
        now = self.keys(talk + more, read=2)
        self.assertEqual(was, now[:len(was)])
        self.assertEqual(len(now), len(was) + 2)          # x's join, kalle's run

    def test_a_page_before_keeps_the_rows_shown(self):
        page = [{"time": "2026-12-13T22:00:00Z", "from": "otso", "text": "x", "kind": "msg"}, msg("08:00", "kalle")]
        talk = [msg("10:00", "otso"), msg("10:01", "lumi"), msg("10:02", "otso")]
        was = self.keys(talk)
        now = self.keys(page + talk)
        # Every row shown keeps its key and order, today's divider too (now above kalle's earlier line)
        self.assertEqual(was, [k for k in now if k in was])
        self.assertEqual(len(now), len(was) + 3)

    def test_the_same_line_twice_has_two_keys(self):
        same = msg("10:00", "otso", "hi", "note")
        self.assertEqual(len(self.keys([same, same])), 3)


@unittest.skipUnless(NODE, "needs node")
class Mentions(unittest.TestCase):
    def test_a_line_naming_the_user(self):
        self.assertTrue(names("aurora: you asked", "aurora"))
        self.assertTrue(names("thanks AURORA!", "aurora"))
        self.assertFalse(names("auroras are pretty", "aurora"))
        self.assertFalse(names("anything", ""))

    def test_a_nickname_ending_in_a_dash_or_with_brackets(self):
        # \b needs a word character beside the last "-": "jari-: hi" wasn't a mention (the review)
        self.assertTrue(names("jari-: you asked about the dock", "jari-"))
        self.assertFalse(names("jari--: not you", "jari-"))
        self.assertTrue(names("hey [otso] look", "[otso]"))


if __name__ == "__main__":
    unittest.main()
