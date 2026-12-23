#!/usr/bin/env python3
"""screen-record (#5761): what the pick becomes for wf-recorder, the codecs, stop and cancel, the notification, and the
top bar's dot and time. slurp, wf-recorder, hyprctl, notify-send and qs are stubs: nothing touches the screen. (Real
recordings were made in the sandbox: a region, a window, a display.)
"""
import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from screen_record_case import SCRIPT, Case  # noqa: E402
from screen_record_sound_test import DESK, recording_stream  # noqa: E402


class ScreenRecord(Case):
    def test_a_region_a_window_and_a_display(self):
        for slurp, where in (("echo 20 50 200 100", "-g 20,50 200x100 "), ("echo 10 40 400 300", "-g 10,40 400x300 "),
                             ("kill -USR1 $$", "-o eDP-1 ")):
            with self.subTest(where=where):
                self.assertIn(where, self.recorded(STUB_SLURP=slurp))

    def test_a_region_over_two_displays_is_cut_to_the_larger_part(self):
        self.assertIn("-g 1000,100 300x200 ", self.recorded(STUB_SLURP="echo 900 100 400 200"))

    def test_a_large_picture_has_fewer_frames_and_a_5k_one_is_scaled(self):
        small = self.recorded(STUB_SLURP="echo 20 50 200 100")
        self.assertIn("1/60", small)
        self.assertIn("crop=", small)
        large = self.recorded(STUB_SLURP="echo 1000 0 5120 2880")
        self.assertIn("1/30", large)
        self.assertIn("scale=trunc(iw*0.8", large)

    def test_the_file_the_notification_and_its_buttons(self):
        for click, ran in (("default", "xdg-open "), ("open", "xdg-open "), ("show", "nautilus --select ")):
            with self.subTest(click=click):
                self.recorded(STUB_CLICK=click)
                self.until(lambda: self.lines(ran), "the button did nothing")
                path = self.lines(ran)[0].removeprefix(ran)
                self.assertEqual(os.path.dirname(path), self.videos)
                self.assertTrue(path.endswith(".mp4") and os.path.getsize(path))
        note = self.lines("notify")[0]
        self.assertIn("[Screen recording saved]", note)
        self.assertIn("[open=Open]", note)
        self.assertIn("[show=Show in Files]", note)

    def test_without_x264_openh264_takes_it(self):
        self.assertIn("-c libopenh264", self.recorded(STUB_NO_X264="1"))
        self.assertEqual(len(self.lines("wf-recorder")), 2)

    def test_a_failure_says_so_and_leaves_no_file(self):
        self.assertEqual(self.run_it("toggle", STUB_BROKEN="1").returncode, 1)
        self.until(lambda: self.lines("notify"), "no notification")
        self.assertIn("[Screen recording failed] [no such output]", self.lines("notify")[0])
        self.assertEqual(os.listdir(self.videos), [])
        self.assertFalse(os.path.exists(self.state))

    def test_a_file_without_its_end_is_not_called_saved(self):
        p = self.begin(STUB_FULL="1")
        self.run_it("stop")
        self.assertEqual(p.wait(20), 1)
        self.until(lambda: self.lines("notify"), "no notification")
        self.assertIn("[Screen recording failed] [No space left on device", self.lines("notify")[0])

    def test_no_videos_folder_says_so(self):
        os.symlink(os.path.join(self.tmp, "unmounted"), self.videos)
        self.assertEqual(self.run_it("toggle").returncode, 1)
        self.until(lambda: self.lines("notify"), "no notification")
        self.assertIn("[Screen recording failed]", self.lines("notify")[0])
        self.assertFalse(self.lines("wf-recorder"))

    def test_nothing_picked_records_nothing(self):
        self.assertEqual(self.run_it("toggle", STUB_SLURP="exit 1").returncode, 0)
        self.assertFalse(self.lines("wf-recorder") or self.lines("notify") or os.path.exists(self.videos))

    def test_the_key_again_cancels_the_pick(self):
        self.run_it("toggle", STUB_PKILL="0")
        self.assertFalse(self.lines("slurp"))

    def sound(self, graph=(), **values):
        os.makedirs(os.path.join(self.tmp, ".config/nightdrive/settings"), exist_ok=True)
        self.write(".config/nightdrive/settings/screen-recording.json", json.dumps(values))
        self.write("graph", json.dumps(list(graph)))

    def test_silent_until_a_sound_is_chosen(self):
        self.sound(DESK)
        self.assertNotIn(" -a", self.recorded())
        for value in ({"microphone": True}, "@DEFAULT_SOURCE@"), ({"computer_sound": True}, "@DEFAULT_MONITOR@"):
            self.sound(DESK, **value[0])
            self.assertIn(f" -a{value[1]} -C aac ", self.recorded())
        self.assertFalse(self.lines("pw-link"))

    def test_both_sounds_link_the_microphone_to_the_recording(self):
        self.sound(DESK, microphone=True, computer_sound=True)
        p = self.begin()
        with open(self.state) as f:
            pid = int(f.read().split()[0])
        self.write("graph", json.dumps(DESK + recording_stream(pid)))
        self.until(lambda: len(self.lines("pw-link")) >= 2, "the microphone wasn't linked")
        self.run_it("stop")
        self.assertEqual(p.wait(20), 0)
        self.assertEqual(self.lines("pw-link")[:2], ["pw-link 21 31", "pw-link 21 32"])
        self.assertIn(" -a@DEFAULT_MONITOR@ ", self.lines("wf-recorder")[0])

    def test_a_link_that_fails_leaves_the_recording_stoppable(self):
        self.sound(DESK, microphone=True, computer_sound=True)
        p = self.begin()
        with open(self.state) as f:
            pid = int(f.read().split()[0])
        self.write("graph", json.dumps(DESK + [{"id": 60, "type": "PipeWire:Interface:Link", "info": None}]
                                       + recording_stream(pid)))
        time.sleep(0.5)
        self.assertTrue(self.recording())
        self.run_it("stop")
        self.assertEqual(p.wait(20), 0)

    def test_a_sound_that_is_not_there_is_left_out_and_told(self):
        self.sound([o for o in DESK if o["id"] != 20], microphone=True)
        self.assertNotIn(" -a", self.recorded())
        self.until(lambda: self.lines("notify"), "no notification")
        with open(self.log) as f:
            self.assertIn("No microphone was found to record: it has no sound", f.read())

    def test_the_launchers_screen_takes_the_pointers_display_without_a_pick(self):
        p = subprocess.Popen([SCRIPT, "toggle", "screen"], env=self.env)
        self.until(self.recording, "no recording began")
        status = subprocess.run([SCRIPT, "status"], env=self.env, capture_output=True, text=True).stdout
        self.run_it("stop")
        self.assertEqual((p.wait(20), status), (0, "recording\n"))
        self.assertIn("-o eDP-1 ", self.lines("wf-recorder")[0])
        self.assertFalse(self.lines("slurp"))
        self.assertEqual(self.run_it("toggle", "nothing").returncode, 2)

    def test_the_bar_shows_the_dot_and_the_time_while_it_records(self):
        self.assertEqual((self.bar()["icon"], self.bar()["text"]), ("", ""))
        p = self.begin()
        with open(self.state) as f:
            pid = f.read().split()[0]
        for ago, text in ((75, "1:15"), (3725, "1:02:05")):
            self.write("nightdrive/screen-record", f"{pid} {int(time.time()) - ago}\n")
            bar = self.bar()
            self.assertIs(bar["dot"], True)
            self.assertIn(bar["text"], (text, text[:-1] + str(int(text[-1]) + 1)))   # a second may pass meanwhile
        self.run_it("stop")
        p.wait(20)
        self.assertEqual(self.bar()["text"], "")
        self.assertEqual(len(self.lines("qs ipc call bar refresh")), 2)

    def test_a_state_left_by_a_crash_is_no_recording(self):
        os.makedirs(os.path.dirname(self.state))
        self.write("nightdrive/screen-record", f"{os.getpid()} 1\n")   # a pid that is another program's
        self.assertEqual(self.bar()["text"], "")
        self.run_it("stop")   # and this test goes on
        self.assertIn("-c libx264", self.recorded())


if __name__ == "__main__":
    unittest.main()
