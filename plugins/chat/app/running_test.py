#!/usr/bin/env python3
"""Running a channel behind clicks (#5205, Running.js): a name's menu has an operator's rows only for an operator, and
each row sends the line commands.py reads, so the click does what the typed command does. Running.js is QML's
JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/running_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
HERE = Path(__file__).resolve().parent
JS = HERE / "Running.js"
sys.path.insert(0, str(HERE.parent / "backend"))
import commands  # noqa: E402


def run(call):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True,
                                         env={"PATH": os.environ.get("PATH", "")}).stdout)


def line(act, channel="#kahvila", nick="vallu", value=""):
    return run(f"command({json.dumps(act)}, {json.dumps(channel)}, {json.dumps(nick)}, {json.dumps(value)})")


def irc(text, target="#kahvila"):
    """What chatd sends for a line typed in target (chatd.send: /word rest through commands.lines)."""
    word, _, rest = text[1:].partition(" ")
    return commands.lines(word, rest, target)


@unittest.skipUnless(NODE, "no node")
class Rows(unittest.TestCase):
    def test_only_for_an_operator(self):
        self.assertEqual([], run('personRows(false, {nick: "vallu", op: false, voice: false})'))
        self.assertEqual([], run("personRows(true, null)"))
        # One's own row, under the name the network gave (aurora_): nothing to remove oneself with
        self.assertEqual([], run('personRows(true, {nick: "aurora_", op: true, voice: false, self: true})'))

    def test_each_pair_turns_with_its_mark(self):
        acts = [r["act"] for r in run('personRows(true, {nick: "vallu", op: false, voice: false})')]
        self.assertEqual(["op", "voice", "kick"], acts)
        rows = run('personRows(true, {nick: "vallu", op: true, voice: true})')
        self.assertEqual(["deop", "devoice", "kick"], [r["act"] for r in rows])
        self.assertEqual(["Remove operator", "Take voice", "Remove from the channel…"], [r["text"] for r in rows])


@unittest.skipUnless(NODE, "no node")
class Lines(unittest.TestCase):
    """The line each row sends, and the IRC chatd makes of it."""

    def test_a_names_rows(self):
        self.assertEqual(["MODE #kahvila +o vallu"], irc(line("op")))
        self.assertEqual(["MODE #kahvila -o vallu"], irc(line("deop")))
        self.assertEqual(["MODE #kahvila +v vallu"], irc(line("voice")))
        self.assertEqual(["MODE #kahvila -v vallu"], irc(line("devoice")))
        self.assertEqual(["KICK #kahvila vallu"], irc(line("kick")))
        self.assertEqual(["KICK #kahvila vallu :spam, again"], irc(line("kick", value="spam, again")))
        # A reason pasted over lines stays one IRC line
        self.assertEqual(["KICK #kahvila vallu :spam again"], irc(line("kick", value="spam\nagain")))

    def test_the_channels_details(self):
        self.assertEqual(["TOPIC #kahvila :kahvia ja kissoja"], irc(line("topic", value="kahvia ja kissoja")))
        # A topic that begins with a channel's name is the topic, not a channel
        self.assertEqual(["TOPIC #kahvila :#nightdrive's sister"], irc(line("topic", value="#nightdrive's sister")))
        # Emptied: cleared, where /topic without words would only ask it
        self.assertEqual(["TOPIC #kahvila :"], irc(line("topic", value="  ")))
        self.assertEqual(["MODE #kahvila -s"], irc(line("visible")))
        self.assertEqual(["MODE #kahvila +s"], irc(line("hidden")))
        self.assertEqual(["INVITE otso #kahvila"], irc(line("invite", value=" otso ")))
        self.assertEqual("", line("invite", value=""))
        # Two words: not "bob to #carol" (the review's finding)
        self.assertEqual("", line("invite", value="bob carol"))

    def test_sent_from_a_conversation_with_one_person(self):
        # The topic and modes name the channel, so they don't depend on where they were sent from
        self.assertEqual(["TOPIC #kahvila :hi"], irc(line("topic", value="hi"), target="vallu"))
        self.assertEqual(["MODE #kahvila +s"], irc(line("hidden"), target="vallu"))


@unittest.skipUnless(NODE, "no node")
class Rules(unittest.TestCase):
    def test_who_may_set_the_topic(self):
        self.assertTrue(run('canTopic(true, "nt")'))
        self.assertFalse(run('canTopic(false, "nt")'))
        self.assertTrue(run('canTopic(false, "n")'))
        self.assertFalse(run('canTopic(false, "")'), "not known yet: as +t")

    def test_help(self):
        for t in ("/help", "/HELP ", "/?"):
            self.assertTrue(run(f"isHelp({json.dumps(t)})"), t)
        for t in ("?", "/helpme", "/help me", "help"):
            self.assertFalse(run(f"isHelp({json.dumps(t)})"), t)

    def test_the_demo_does_what_a_server_would(self):
        ch = {"ops": ["aurora"], "voices": [], "names": ["aurora", "vallu", "kettle"], "modes": "nt", "topic": "x"}

        def demo(text):
            return run(f"demo({json.dumps(ch)}, {json.dumps(text)}, 'aurora')")
        self.assertEqual(["aurora", "vallu"], demo(line("op"))["ops"])
        self.assertEqual(["vallu"], demo(line("voice"))["voices"])
        self.assertEqual(["aurora", "kettle"], demo(line("kick", value="bye"))["names"])
        self.assertEqual("aurora removed vallu: bye", demo(line("kick", value="bye"))["note"])
        self.assertEqual("new", demo(line("topic", value="new"))["topic"])
        self.assertEqual("", demo(line("topic", value=""))["topic"])
        self.assertEqual("nst", demo(line("hidden"))["modes"])
        ch["modes"] = "nst"
        self.assertEqual("nt", demo(line("visible"))["modes"])


if __name__ == "__main__":
    unittest.main()
