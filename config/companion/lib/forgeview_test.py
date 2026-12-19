#!/usr/bin/env python3
"""Forge's card and print page (forgeview.py, #5499), with a fake `nightforge` in a throwaway folder: the card shows only
while there is a print (printing, paused, done on the bed or waiting for its time) and never otherwise, the state's
cut, nothing asked without the plugin or a printer, the camera and the commands through `nightforge` (never OctoPrint),
an unknown command refused, and the demo's Pause, Go on and Stop.

    .github/ci/check.py --test config/companion/lib/forgeview_test.py
"""
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forgeview  # noqa: E402

PRINTING = {"state": "printing", "busy": True, "done": False, "name": "Pipe hook", "progress": 22.4, "left": 4800,
            "elapsed": 1300, "layer": 13, "layers": 90, "nozzle": {"actual": 205, "target": 205},
            "bed": {"actual": 60, "target": 60}, "material": "pla", "copies": 1, "models": None,
            "picture": "/lib/pipe-hook/thumb.jpg", "waiting": None, "quiet": None, "printer": "Ender-3 V3 SE",
            "project": "pipe-hook", "message": None}
WAITING = {"name": "Bracket", "copies": 2, "start": 1800000000, "ready": 1800007200, "by": "here", "id": "x",
           "said": 1, "material": "petg"}


def status(**more):
    return {**PRINTING, **more}


class Shown(unittest.TestCase):
    """When the home has the card: the user's decision on #5499"""

    def test_a_print_under_way_or_waiting_shows(self):
        self.assertTrue(forgeview.shown(PRINTING))
        self.assertTrue(forgeview.shown(status(state="paused")))
        self.assertTrue(forgeview.shown(status(state="idle", busy=False, done=True, left=0)))
        self.assertTrue(forgeview.shown({"state": "idle", "busy": False, "done": False, "waiting": WAITING}))
        self.assertTrue(forgeview.shown({"state": "offline", "busy": False, "done": False, "waiting": WAITING}))

    def test_nothing_to_show_is_no_card(self):
        for s in ({"state": "idle", "busy": False, "done": False, "waiting": None},
                  {"state": "off", "busy": False, "done": False, "waiting": None},
                  {"state": "offline", "busy": False, "done": False},
                  {"state": "unset", "busy": False, "done": False},
                  {"state": "error", "busy": False, "done": False, "message": "Thermal runaway"},
                  {}, None, [], "printing"):
            self.assertFalse(forgeview.shown(s), s)
            self.assertIsNone(forgeview.cut(s), s)

    def test_cut(self):
        got = forgeview.cut(PRINTING)
        self.assertEqual(got, {"state": "printing", "name": "Pipe hook", "progress": 22.4, "left": 4800, "layer": 13,
                               "layers": 90, "nozzle": {"actual": 205, "target": 205},
                               "bed": {"actual": 60, "target": 60}, "material": "pla", "copies": 1, "models": None,
                               "picture": True, "waiting": None})
        self.assertNotIn("/lib", json.dumps(got))                     # the picture's path stays on the computer
        self.assertEqual(forgeview.cut(status(state="paused"))["state"], "paused")
        self.assertEqual(forgeview.cut(status(state="idle", busy=False, done=True))["state"], "done")
        w = forgeview.cut({"state": "idle", "busy": False, "done": False, "waiting": WAITING})
        self.assertEqual(w["state"], "waiting")
        self.assertEqual(w["waiting"], {"name": "Bracket", "copies": 2, "start": 1800000000, "ready": 1800007200,
                                        "by": "here"})
        # a print under way wins over one waiting, as on the desktop (WaitingBar only while nothing prints)
        self.assertEqual(forgeview.cut(status(waiting=WAITING))["state"], "printing")
        odd = forgeview.cut(status(progress="22", left=True, nozzle="hot"))
        self.assertEqual((odd["progress"], odd["left"], odd["nozzle"]), (None, None, None))


class Computer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.plugins, self.settings, self.log = d / "plugins", d / "forge.json", d / "log"
        self.answer = d / "answer.json"
        self.plugins.write_text("deck\nforge\n")
        self.settings.write_text('{"octoprint": "http://printer.invalid"}')
        self.answer.write_text(json.dumps(PRINTING))
        # The fake nightforge: logs its words, answers status from answer.json, the camera with a JPEG's first bytes
        self.cmd = d / "nightforge"
        self.cmd.write_text(f"""#!/bin/sh
echo "$*" >> {self.log}
case $1 in
  status) cat {self.answer} ;;
  camera) printf '\\377\\330fake' > "$2" ;;
  pause|resume|stop|cancel) echo '{{"did": "'$1'", "name": "Pipe hook"}}' ;;
esac
""")
        self.cmd.chmod(self.cmd.stat().st_mode | stat.S_IXUSR)
        # FORGE_OCTOPRINT_KEY: no keyring asked; no OctoPrint reached, the fake answers for it
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin"), "FORGE_OCTOPRINT_KEY": "fake"}
        self.view = forgeview.Computer(self.plugins, self.cmd, self.settings, env=self.env)

    def tearDown(self):
        self.tmp.cleanup()

    def words(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def settle(self):
        """The first state starts a look in its thread: wait for it, then the state has it"""
        first = self.view.state()
        for _ in range(100):
            if not self.view.looking:
                break
            time.sleep(0.05)
        return first, self.view.state()

    def test_a_print_shows_after_the_first_look(self):
        first, then = self.settle()
        self.assertIsNone(first)                       # the loop never waits for the printer
        self.assertEqual(then["name"], "Pipe hook")
        self.assertEqual(self.words(), ["status --json"])

    def test_no_print_no_forge(self):
        self.answer.write_text(json.dumps({"state": "idle", "busy": False, "done": False, "waiting": None}))
        self.assertEqual(self.settle(), (None, None))

    def test_without_the_plugin_or_a_printer_nothing_is_asked(self):
        self.plugins.write_text("deck\n")
        self.assertEqual(self.settle(), (None, None))
        self.plugins.write_text("forge\n")
        self.settings.write_text("{}")
        self.assertEqual(self.settle(), (None, None))
        self.assertEqual(self.words(), [])

    def test_a_look_wakes_the_state_once_when_it_changed(self):
        woke = []
        self.view.changed = lambda: woke.append(1)
        self.settle()
        self.view.again()
        self.settle()
        self.assertEqual(len(woke), 1)

    def test_commands_go_through_nightforge(self):
        self.assertEqual(forgeview.post(self.view, ["pause"]), (200, {"ok": True, "name": "Pipe hook"}))
        self.assertEqual(forgeview.post(self.view, ["stop"])[0], 200)
        self.assertEqual(forgeview.post(self.view, ["rm"])[0], 404)
        self.assertEqual(forgeview.post(self.view, ["pause", "x"])[0], 404)
        self.assertEqual(self.words(), ["pause --json", "stop --json"])
        with self.assertRaises(ValueError):
            self.view.act("print")

    def test_stop_and_cancel_only_the_print_asked_about(self):
        self.settle()
        self.assertEqual(forgeview.post(self.view, ["stop"], {"name": "Other"})[0], 409)   # another began meanwhile
        self.assertEqual(self.words(), ["status --json"])                                   # nothing sent
        self.assertEqual(forgeview.post(self.view, ["stop"], {"name": "Pipe hook"})[0], 200)
        self.answer.write_text(json.dumps({"state": "idle", "busy": False, "done": False, "waiting": WAITING}))
        self.view.again()
        self.settle()
        self.assertEqual(forgeview.post(self.view, ["cancel"], {"name": "Pipe hook"})[0], 409)
        self.assertEqual(forgeview.post(self.view, ["cancel"], {"name": "Bracket"})[0], 200)
        self.assertEqual([w for w in self.words() if w != "status --json"], ["stop --json", "cancel --json"])

    def test_an_old_answer_isnt_shown(self):
        self.settle()
        self.view.ok_at -= forgeview.BUSY_STALE + 1       # a page opening long after, or a printer gone silent
        self.cmd.write_text("#!/bin/sh\nexit 1\n")      # … whose looks now get nothing
        self.view.again()
        self.assertEqual(self.settle(), (None, None))

    def test_a_failed_command_says_why(self):
        self.cmd.write_text("#!/bin/sh\necho 'nightforge: nothing is printing' >&2\nexit 1\n")
        self.assertEqual(forgeview.post(self.view, ["pause"]), (400, {"error": "nothing is printing"}))

    def test_camera(self):
        code, body, ctype = forgeview.get(self.view, ["camera"])
        self.assertEqual((code, body, ctype), (200, b"\xff\xd8fake", "image/jpeg"))
        forgeview.get(self.view, ["camera"])          # a moment later: the same still, not another
        self.assertEqual(len([w for w in self.words() if w.startswith("camera")]), 1)
        self.assertEqual(forgeview.get(self.view, ["../etc"])[0], 404)

    def test_no_camera_404(self):
        self.cmd.write_text("#!/bin/sh\necho 'nightforge: the printer has no camera' >&2\nexit 1\n")
        self.assertEqual(forgeview.get(self.view, ["camera"])[0], 404)

    def test_picture_only_the_status_one(self):
        pic = Path(self.tmp.name) / "thumb.jpg"
        pic.write_bytes(b"\xff\xd8thumb")
        self.answer.write_text(json.dumps(status(picture=str(pic))))
        self.settle()
        self.assertEqual(forgeview.get(self.view, ["picture"])[:2], (200, b"\xff\xd8thumb"))
        self.answer.write_text(json.dumps(status(picture=str(self.settings))))   # not a picture: refused
        self.view.again()
        self.settle()
        self.assertEqual(forgeview.get(self.view, ["picture"])[0], 404)


class Demo(unittest.TestCase):
    def test_pause_go_on_stop(self):
        now = [1000.0]
        d = forgeview.Demo(lambda: now[0], on=True)
        self.assertEqual(d.state()["state"], "printing")
        d.act("pause")
        now[0] += 600
        self.assertEqual(d.state()["state"], "paused")
        left = d.state()["left"]
        d.act("resume")
        self.assertEqual(d.state()["left"], left)       # the pause took no time off it
        d.act("stop")
        self.assertIsNone(d.state())                    # and the card goes

    def test_off_unless_asked(self):
        self.assertIsNone(forgeview.Demo(on=False).state())


if __name__ == "__main__":
    unittest.main()
