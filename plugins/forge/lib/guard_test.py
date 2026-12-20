#!/usr/bin/env python3
"""Claude's watch over a print (#4477), against the fake OctoPrint and a stand-in Claude that judges the camera's still by
its bytes: a series of stills where the print comes loose pauses it with an alarm, a doubt only tells, and the tokens go
into the print's history. `.github/ci/check.py --test plugins/forge/lib/guard_test.py`."""
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fake_octoprint as fake  # noqa: E402
import guard  # noqa: E402
import guard_claude  # noqa: E402
import library  # noqa: E402
import printer  # noqa: E402
import shapes  # noqa: E402
import watch  # noqa: E402
from watch_test import COMMAND, Base, Told  # noqa: E402

LAYERS = 40
# The camera's stills, as the fake Claude below tells them apart
FIRST = b"\xff\xd8 the first layer down, even \xff\xd9"
GOING = b"\xff\xd8 half the walls up \xff\xd9"
LOOSE = b"\xff\xd8 the part came loose and lies by the nozzle \xff\xd9"
DARK = b"\xff\xd8 too dark to see \xff\xd9"

# Claude Code's stand-in: reads the stream-json message, answers as `claude -p --output-format stream-json` does, and
# writes what it was given beside itself
CLAUDE = r'''#!/usr/bin/env python3
import base64, json, os, sys
msg = json.loads(sys.stdin.readline())
content = msg["message"]["content"]
shot = base64.b64decode(content[0]["source"]["data"])
with open(sys.argv[0] + ".log", "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "text": content[-1]["text"], "pictures": sum(c["type"] == "image" for c in content),
                        "cwd": os.listdir(".")}) + "\n")
if b"loose" in shot:
    v = {"verdict": "failed", "says": "The part came loose and moves with the nozzle"}
elif b"dark" in shot:
    v = {"verdict": "unsure", "says": "Too dark to see the print"}
else:
    v = {"verdict": "ok", "says": "The layers look even"}
print(json.dumps({"type": "system", "subtype": "init"}))
print(json.dumps({"type": "result", "is_error": False, "result": "```json\n" + json.dumps(v) + "\n```",
                  "usage": {"input_tokens": 900, "output_tokens": 40, "cache_creation_input_tokens": 600, "cache_read_input_tokens": 0},
                  "total_cost_usd": 0.004}))
'''


class Seen(Told):
    def __init__(self):
        super().__init__()
        self.alarms = []

    def alarm(self, title, text):
        self.alarms.append((title, text))


class Guard(Base):
    def setUp(self):
        super().setUp()
        env = {"XDG_CONFIG_HOME": os.path.join(self.tmp.name, "config"),
               "FORGE_CLAUDE": os.path.join(self.tmp.name, "claude")}
        with open(env["FORGE_CLAUDE"], "w", encoding="utf-8") as f:
            f.write(CLAUDE)
        os.chmod(env["FORGE_CLAUDE"], 0o755)
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        # A plate of LAYERS layers the same size each, so the fake's place in the file is the layer
        with open(self.p.path("plate.gcode"), "w", encoding="ascii") as f:
            f.write("".join(";LAYER_CHANGE\nG1 X10 Y10 E0.4 ; a line of the layer, long enough\n" for _ in range(LAYERS)))
        fake.JOB_SECONDS = 4000                         # 100 s a layer
        self.addCleanup(setattr, fake.Handler, "snapshot", fake.Handler.snapshot)
        self.slept = 0
        self.told = Seen()
        self.camera(FIRST)

    def camera(self, still):
        fake.Handler.snapshot = still

    def begin(self, on=True):
        self.op.start(self.p.path("plate.gcode"), self.p.id + ".gcode")
        self.p.started({"material": "pla", "copies": 2, **({"guard": {"on": True}} if on else {})})
        w = watch.Watch(self.p, self.p.history()[-1], lambda: octoprint_of(self), self.told,
                        lambda: time.time() + self.slept)
        w.guard.threaded = False
        return w

    def at_layer(self, n):
        """The fake printer that far into the plate; the watch's clock as far on."""
        want = fake.JOB_SECONDS * (n - 0.5) / LAYERS
        gone = want - self.machine.elapsed()
        self.machine.started -= gone
        self.slept += gone

    def looks(self):
        try:
            with open(os.environ["FORGE_CLAUDE"] + ".log", encoding="utf-8") as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []

    def line(self):
        return self.p.history()[-1].get("guard") or {}

    def watched(self):
        return [(n, d) for n, d in self.told.events if n.startswith("forge.watch.")]

    def test_a_print_that_comes_loose_is_paused_with_an_alarm(self):
        w = self.begin()
        self.at_layer(1)
        self.assertFalse(w.step())
        self.assertEqual(self.looks(), [])              # the first layer isn't done yet
        self.at_layer(3)
        w.step()
        look, = self.looks()
        self.assertEqual(look["pictures"], 1)           # the model's picture wasn't drawn here
        self.assertIn("layer 3 of 40", look["text"])
        self.assertEqual(look["cwd"], [])               # an empty folder: no CLAUDE.md of anyone's
        self.assertIn("--strict-mcp-config", look["argv"])
        self.assertEqual(look["argv"][look["argv"].index("--tools") + 1], "")
        g = self.line()
        self.assertEqual((g["looks"], g["tokens"], g["last"]["verdict"]), (1, 1540, "ok"))
        self.camera(GOING)
        self.at_layer(5)                                # 200 s on: not 10 minutes yet
        w.step()
        self.assertEqual(len(self.looks()), 1)
        self.camera(LOOSE)
        self.at_layer(30)
        w.step()
        self.assertEqual(len(self.looks()), 2)
        self.assertIn("Your last look said: The layers look even", self.looks()[-1]["text"])
        self.assertEqual(self.machine.state, "Paused")
        (name, data), = self.watched()
        self.assertEqual((name, data["paused"], data["printing"], data["name"], data["layer"]),
                         ("forge.watch.failed", True, False, "Pipe hook", 30))
        self.assertEqual(data["message"], "Paused: The part came loose and moves with the nozzle")
        with open(data["picture"], "rb") as f:
            self.assertEqual(f.read(), LOOSE)
        (title, text), = self.told.alarms
        self.assertEqual(title, "Pipe hook looks wrong")
        self.assertIn("Go on or stop it in Forge", text)
        g = self.line()
        self.assertEqual((g["looks"], g["tokens"], [f["verdict"] for f in g["found"]]), (2, 3080, ["failed"]))
        w.step()
        self.assertIn("paused", [n for n, _ in self.told.events])     # the watch's own forge.print.paused
        self.assertEqual(len(self.looks()), 2)          # no looks while it is paused, and Claude never stops it

    def test_a_doubt_only_tells(self):
        w = self.begin()
        self.camera(DARK)
        self.at_layer(3)
        w.step()
        self.assertEqual(self.machine.state, "Printing")
        self.assertEqual([n for n, _ in self.watched()], ["forge.watch.unsure"])
        self.assertEqual(self.watched()[0][1]["says"], "Too dark to see the print")
        self.assertEqual(self.told.alarms, [])
        self.slept += guard.SOON + 1                    # sooner than every 10 minutes after a doubt
        self.machine.started -= guard.SOON + 1
        w.step()
        self.assertEqual(len(self.looks()), 2)
        self.assertEqual(len(self.watched()), 1)        # told once until a look is fine again
        self.camera(FIRST)
        self.slept += guard.SOON + 1
        self.machine.started -= guard.SOON + 1
        w.step()
        self.camera(DARK)
        self.slept += guard.EVERY + 1
        self.machine.started -= guard.EVERY + 1
        w.step()
        self.assertEqual(len(self.watched()), 2)
        self.assertEqual(self.machine.state, "Printing")

    def test_told_only_when_the_user_chose_so(self):
        printer.save_settings(guard_sure="tell")
        w = self.begin()
        self.camera(LOOSE)
        self.at_layer(3)
        w.step()
        self.assertEqual(self.machine.state, "Printing")
        (name, data), = self.watched()
        self.assertEqual((name, data["paused"], data["message"]), ("forge.watch.failed", False, data["says"].rstrip(".")))
        self.assertEqual(self.told.alarms, [])

    def test_off_it_never_looks(self):
        w = self.begin(on=False)
        for n in (3, 20, 39):
            self.at_layer(n)
            w.step()
        self.assertEqual((self.looks(), self.watched(), self.line()), ([], [], {}))

    def test_turned_off_while_claude_looks(self):
        """The user's off between the picture and the answer: Claude's fault isn't acted on."""
        w = self.begin()
        self.camera(LOOSE)
        self.at_layer(3)
        real = guard_claude.ask

        def ask(*a):
            guard.set_on(self.p, self.p.history()[-1]["at"], False)
            return real(*a)
        w.guard.ask = ask
        w.step()
        self.assertEqual((self.machine.state, self.watched(), self.told.alarms), ("Printing", [], []))
        self.assertEqual(self.line()["looks"], 1)

    def test_claude_out_of_reach(self):
        """Signed out, over its limit, gone: the user, who thinks it watches, is told once until a look comes again."""
        os.environ["FORGE_CLAUDE"] = os.path.join(self.tmp.name, "no-such-claude")
        w = self.begin()
        self.at_layer(3)
        w.step()
        g = self.line()
        self.assertEqual((g.get("looks"), g["last"]["verdict"]), (0, "error"))
        self.assertIn("didn't answer", g["last"]["says"])
        (name, data), = self.watched()
        self.assertEqual(name, "forge.watch.unsure")
        self.assertTrue(data["says"].startswith("Claude couldn't look: "))
        self.at_layer(10)
        w.step()
        self.assertEqual(len(self.watched()), 1)
        self.assertEqual(self.machine.state, "Printing")

    def test_a_late_answer_after_the_end_tells_nothing(self):
        """A look still under way when the watch sees the print end (over() waits for it) acts on nothing."""
        w = self.begin()
        self.camera(LOOSE)
        self.at_layer(3)
        w.guard.ending = True
        w.step()
        self.assertEqual((self.watched(), self.told.alarms, self.machine.state), ([], [], "Printing"))

    def test_another_print_on_the_printer_isnt_paused(self):
        w = self.begin()
        self.camera(LOOSE)
        self.at_layer(3)
        g = w.guard
        driver = self.op
        real = driver.look
        driver.look = lambda: {**real(), "file": "someone-elses.gcode"}
        self.addCleanup(setattr, driver, "look", real)
        g.look({**g.about, "layer": 3, "layers": LAYERS, "progress": 5, "before": None}, {"on": True})
        self.assertEqual(self.machine.state, "Printing")
        (name, data), = self.watched()
        self.assertEqual((data["paused"], data["printing"]), (False, True))

    def test_an_alarm_whatever_claude_says(self):
        """Claude's words go after --: one beginning with "-" is the alarm's text, not an option."""
        import tell
        with mock.patch.object(tell, "run") as run:
            tell.alarm("-x looks wrong", "- part came loose")
        argv, = run.call_args.args
        self.assertEqual(argv[1:], ["alarm", "--title", "-x looks wrong", "--", "- part came loose"])


class Command(Base):
    """`nightforge guard`, as the window, the menu and Claude's forge_print_watch run it."""

    def setUp(self):
        super().setUp()
        claude = os.path.join(self.tmp.name, "claude")
        with open(claude, "w", encoding="utf-8") as f:
            f.write(CLAUDE)
        os.chmod(claude, 0o755)
        self.env = {**os.environ, "FORGE_OCTOPRINT_URL": self.url, "FORGE_OCTOPRINT_KEY": shapes.KEY,
                    "FORGE_CLAUDE": claude, "XDG_CONFIG_HOME": os.path.join(self.tmp.name, "config")}

    def forge(self, *args, ok=True):
        p = subprocess.run([COMMAND, *args], env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=60)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout) if "--json" in args else p.stdout
        return p

    def test_on_and_off_for_the_print_under_way(self):
        p = self.forge("guard", "on", ok=False)
        self.assertIn("nothing is printing", p.stderr)
        self.begin()
        d = self.forge("guard", "--json", "on")
        self.assertEqual((d["name"], d["now"], d["was"], d["waiting"]), ("Pipe hook", "on", "off", False))
        self.assertTrue(self.p.history()[-1]["guard"]["on"])
        s = self.forge("status", "--json")
        self.assertEqual((s["guard"]["on"], s["guard"]["looks"]), (True, 0))
        self.assertEqual(self.forge("guard", "--json")["sure"], "alarm")
        other = self.forge("guard", "--json", "--only", "another-print:1", d["was"], ok=False)
        self.assertIn("isn't under way any more", other.stderr)     # an undo after this print ended
        self.assertTrue(self.p.history()[-1]["guard"]["on"])
        undo = self.forge("guard", "--json", "--only", d["key"], d["was"])
        self.assertEqual((undo["now"], undo["was"]), ("off", "on"))
        self.assertFalse(self.p.history()[-1]["guard"]["on"])
        self.assertEqual(self.forge("guard", "--json", "sure", "pause")["sure"], "pause")
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=self.env["XDG_CONFIG_HOME"]):
            self.assertEqual(printer.settings()["guard_sure"], "pause")

    def test_tokens_in_the_history(self):
        self.begin()
        guard.Guard(self.p, self.p.history()[-1]["at"], {}, None, None).record(
            {"t": 1, "verdict": "unsure", "says": "Too dark", "layer": 3}, 1540, 0.004)
        row, = self.forge("history", "--json")
        self.assertEqual(row["guard"], {"looks": 1, "tokens": 1540, "cost": 0.004,
                                        "found": [{"verdict": "unsure", "says": "Too dark"}]})

    def test_without_claude_code(self):
        self.begin()
        self.env["FORGE_CLAUDE"] = ""
        self.env["PATH"] = "/usr/bin:/bin"
        self.env["HOME"] = self.tmp.name
        p = self.forge("guard", "on", ok=False)
        self.assertIn("Claude Code isn't installed", p.stderr)
        p = self.forge("print", "pipe-hook", "--yes", "--guard", ok=False)
        self.assertIn("Claude can't watch it", p.stderr)


def octoprint_of(test):
    return test.op


class Verdict(unittest.TestCase):
    def test_answers(self):
        self.assertEqual(guard_claude.verdict('Here: {"verdict": "failed", "says": "Loose"}'),
                         {"verdict": "failed", "says": "Loose"})
        self.assertEqual(guard_claude.verdict('{"verdict": "ok", "says": "Fine"}\n\nThe bed {as seen} is clean.')["verdict"], "ok")
        for bad in ("it looks fine", '{"verdict": "maybe"}', "{not json}"):
            with self.assertRaises(guard_claude.GuardError):
                guard_claude.verdict(bad)


if __name__ == "__main__":
    unittest.main()
