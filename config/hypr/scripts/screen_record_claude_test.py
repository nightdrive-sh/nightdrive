#!/usr/bin/env python3
"""Claude's screen recordings (screen-record-claude, #5763): start, stop and the latest one, the card's rows, never with a
window Claude never sees, never the user's own recording stopped, the signals, and the video's length from its header.
The recorder and the desktop are screen_record_case.py's stubs; which windows are never seen is claude-write's own."""
import json
import os
import signal
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../signals")]
sys.dont_write_bytecode = True
import screen_record_file as video  # noqa: E402
import testbus  # noqa: E402
from screen_record_sound_test import DESK  # noqa: E402
from screen_record_case import HYPR, SCRIPT, Case  # noqa: E402

VAULT = {**HYPR["clients"][0], "class": "1password", "title": "Vault"}
CARD = {"NIGHTDRIVE_MCP_CARD": json.dumps({"Records": "The display eDP-1", "Sound": "None"})}


class Claude(Case):
    def setUp(self):
        super().setUp()
        self.program(os.path.join(self.tmp, "bin", "gio"), 'echo "gio $*" >> "$STUB_LOG"; rm -f "${@: -1}"')
        self.addCleanup(self.run_it, "stop")

    def ask(self, *args, ok=True, **env):
        """The command's JSON, or with ok=False its message."""
        p = subprocess.run([SCRIPT, *args], env={**self.env, **env}, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode == 0, ok, p.stdout + p.stderr)
        return json.loads(p.stdout) if ok else p.stderr

    def ended(self):
        with open(self.state + ".job") as f:
            return "ended" in json.load(f)

    def test_start_records_and_stop_gives_the_file(self):
        began = self.ask("start", "screen", "--json", **CARD)
        self.assertTrue(self.recording())
        self.assertEqual((began["what"], began["sound"], began["limit"]), ("the display eDP-1", "none", 600))
        self.assertEqual(self.ask("last", "--json")["by"], "claude")
        done = self.ask("stop", "--json")
        self.assertFalse(self.recording())
        self.assertEqual((done["path"], done["ended"]), (began["path"], "now"))
        self.assertTrue(os.path.getsize(done["path"]))
        self.assertIn("-o eDP-1 ", self.lines("wf-recorder")[0])
        last = self.ask("last", "--json")
        self.assertEqual((last["recording"], last["last"]["path"]), (False, done["path"]))
        # Undo: the trash, and only of that very file
        self.assertIn("left as it is", self.ask("trash", done["path"], "--id", "1-1", ok=False))
        self.run_it("trash", done["path"], "--id", done["id"])
        self.assertEqual(self.lines("gio"), [f"gio trash -- {done['path']}"])

    def test_one_the_red_dot_stopped_is_given_all_the_same(self):
        began = self.ask("start", "eDP-1", "--json")
        self.run_it("stop")
        self.until(self.ended, "it didn't end")
        done = self.ask("stop", "--json")
        self.assertEqual((done["path"], done["ended"]), (began["path"], "already, before this call"))

    def test_the_limit_ends_it(self):
        self.ask("start", "screen", "--limit", "1", "--json")
        self.until(self.ended, "the limit didn't end it")
        self.assertTrue(self.ask("stop", "--json")["name"].endswith(".mp4"))

    def test_the_users_own_is_theirs(self):
        self.assertIn("no recording", self.ask("stop", "--json", ok=False))
        self.begin()
        self.assertIn("theirs to stop", self.ask("stop", "--json", ok=False))
        self.assertIn("theirs to stop", self.ask("start", "screen", "--json", ok=False))
        self.assertTrue(self.recording())
        self.assertEqual(self.ask("last", "--json")["by"], "user")

    def test_pick_is_the_users(self):
        self.assertIn("picked nothing", self.ask("start", "pick", "--json", ok=False, STUB_SLURP="exit 1"))
        self.assertEqual(self.ask("start", "pick", "--json", STUB_SLURP="echo 20 50 200 100")["what"], "a region")
        self.assertIn("-g 20,50 200x100 ", self.lines("wf-recorder")[0])

    def test_never_with_a_window_claude_never_sees(self):
        self.write("clients", json.dumps([VAULT]))
        for how in ("--json", "--check"):
            self.assertIn("never sees", self.ask("start", "screen", how, ok=False))
        self.assertFalse(self.lines("wf-recorder"))
        # Beside the region it is no matter
        self.ask("start", "pick", "--json", STUB_SLURP="echo 500 400 100 100")

    def test_one_that_comes_meanwhile_throws_it_away(self):
        path = self.ask("start", "screen", "--json")["path"]
        self.write("clients.new", json.dumps(HYPR["clients"] + [VAULT]))
        os.replace(os.path.join(self.tmp, "clients.new"), os.path.join(self.tmp, "clients"))
        self.until(self.ended, "it went on")
        self.assertFalse(os.path.exists(path))
        self.assertFalse(self.recording())
        self.assertIn("thrown away", self.ask("stop", "--json", ok=False))
        self.assertIsNone(self.ask("last", "--json")["last"])

    def test_the_card_and_what_changed_after_it(self):
        rows = self.ask("start", "screen", "--limit", "90", "--check")
        self.assertEqual((rows["Records"], rows["Sound"]), ("The display eDP-1", "None"))
        self.assertIn("90 s", rows["Ends"])
        self.assertIn("No display", self.ask("start", "HDMI-9", "--check", ok=False))
        self.write("cursorpos", json.dumps({"x": 3000, "y": 60}))
        self.assertIn("changed", self.ask("start", "screen", "--json", ok=False, **CARD))
        self.assertFalse(self.lines("wf-recorder"))

    def test_a_recorder_that_fails_says_why(self):
        self.assertIn("no such output", self.ask("start", "screen", "--json", ok=False, STUB_BROKEN="1"))
        self.assertEqual(len(self.lines("wf-recorder")), 1)     # not tried again as if it had never run

    def test_no_other_sound_than_the_card_said(self):
        """The user may pick for minutes, and the setting change meanwhile (a sync from another computer)"""
        settings = os.path.join(self.tmp, ".config/nightdrive/settings")
        os.makedirs(settings)
        self.write("graph", json.dumps(DESK))
        turn_on = f"""echo '{{"microphone": true}}' > {settings}/screen-recording.json; echo 10 10 100 100"""
        said = self.ask("start", "pick", "--json", ok=False, STUB_SLURP=turn_on)
        self.assertIn("sound changed after it was allowed", said)
        self.assertEqual(self.lines("wf-recorder"), [])
        # As it is now, it is on the card
        self.assertEqual(self.ask("start", "pick", "--json")["sound"], "the microphone")

    def test_each_session_has_its_own(self):
        a, b = {"CLAUDE_CODE_SESSION_ID": "a"}, {"CLAUDE_CODE_SESSION_ID": "b"}
        path = self.ask("start", "screen", "--json", **a)["path"]
        self.assertIn("another Claude", self.ask("start", "screen", "--json", ok=False, **b))
        self.assertIn("Another Claude", self.ask("stop", "--json", ok=False, **b))
        self.assertTrue(self.recording())
        self.run_it("stop")
        self.until(self.ended, "it didn't end")
        # The user's own since then doesn't hide it, nor is it stopped
        self.begin()
        self.assertEqual(self.ask("stop", "--json", **a)["path"], path)
        self.assertTrue(self.recording())

    def test_a_cancelled_start_leaves_nothing_recording(self):
        # A recorder slow to begin, and the server's SIGKILL before it has
        with open(os.path.join(self.tmp, "recorder.sh")) as f:
            slow = f.read().replace('echo "Output #0', 'sleep 1.5; echo "Output #0')
        self.write("recorder.sh", slow)
        p = subprocess.Popen([SCRIPT, "start", "screen", "--json"], env=self.env, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        self.until(lambda: self.lines("wf-recorder") or p.poll() is not None, "it didn't start")
        p.send_signal(signal.SIGTERM)
        p.wait(1)
        self.until(lambda: os.path.exists(self.state + ".job") and self.ended(), "it went on")
        self.assertFalse(self.recording())
        self.assertEqual(os.listdir(self.videos), [])

    def test_the_signals(self):
        bus = testbus.Bus().start()
        self.addCleanup(bus.stop)
        self.env["XDG_RUNTIME_DIR"] = bus.env["XDG_RUNTIME_DIR"]
        path = self.ask("start", "screen", "--json")["path"]
        self.ask("stop", "--json")
        got = {}

        def came():
            got.update({m["t"]: m["data"] for m in bus.ask({"op": "recent", "n": 50})["signals"]})
            return "screen-recording.stopped" in got and "screen-recording.started" in got
        self.until(came, "no signals")
        self.assertEqual(got["screen-recording.started"], {"path": path, "kind": "screen", "by": "claude", "sound": ""})
        stopped = got["screen-recording.stopped"]
        self.assertEqual((stopped["path"], stopped["saved"], stopped["by"]), (path, True, "claude"))


class Length(unittest.TestCase):
    def test_from_the_header(self):
        def box(kind, body):
            return (len(body) + 8).to_bytes(4) + kind + body
        short = box(b"mvhd", bytes(12) + (1000).to_bytes(4) + (2500).to_bytes(4) + bytes(80))
        long = box(b"mvhd", b"\1" + bytes(19) + (1000).to_bytes(4) + (7000).to_bytes(8) + bytes(80))
        self.assertEqual((video.header_length(short[:video.MVHD]), video.header_length(long[:video.MVHD])), (2.5, 7))
        self.assertEqual(video.header_length(b""), 0)


if __name__ == "__main__":
    unittest.main()
