"""The service with a sequencer of its own (fakeseq.py) and no bus, commands or knobs' threads: who has the Launchkey as
it and Studio come and go (#5755), what each control does and says, and what the pads show."""
import json
import os
import queue
import select
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakeseq  # noqa: E402
import layouts  # noqa: E402
import levels  # noqa: E402
import mapping  # noqa: E402
import palette  # noqa: E402
import service  # noqa: E402

ON, SESSION, OFF = (0x9F, 0x0C, 0x7F), (0xBF, 3, 2), (0x9F, 0x0C, 0x00)
KNOB1, PAD1, PLAY = 21, 96, 115


class NoSessions:
    sock = None

    def wait(self, now):
        return 3.0

    def open(self, now):
        return False

    def close(self):
        pass


class SomeLights:
    proc = None

    def __init__(self):
        self.on, self.ids = {}, []

    def wait(self, now):
        return None

    def follow(self, ids):
        self.ids = sorted(ids)

    def colour(self, e):
        return self.on.get(e)

    def level(self, e):
        return None

    def close(self):
        pass


class NoDesk:
    sock, locked = None, False

    def wait(self, now):
        return None

    def open(self):
        return False

    def close(self):
        pass


class FakeKnob:
    made = []

    def __init__(self, level):
        self.level, self.places, self.stopped = level, [], False
        FakeKnob.made.append(self)

    def turn(self, pos):
        self.places.append(pos)

    def stop(self):
        self.stopped = True


def status(sid, state, task=0, window="", ts=1.0):
    return {"t": "session.status", "ts": ts, "key": sid, "data": {"id": sid, "status": state, "task": task, "window": window}}


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.seq, self.signals, self.started, self.now = fakeseq.FakeSeq(), [], [], 100.0
        FakeKnob.made = []
        self.lights = SomeLights()
        self.s = service.Service(self.seq, [d for d in layouts.load() if d.midi], NoSessions(), self.lights, desk=NoDesk(), send=lambda t, d: self.signals.append((t, d)),
                                 start=self.started.append, midi={"knob": FakeKnob})
        self.addCleanup(self.s.close)
        self.one = self.s.ones[0]
        for f in (mapping.ndsettings.path(mapping.AREA),):
            if os.path.exists(f):
                os.remove(f)

    def go(self, seconds=1.0):
        """The loop's rounds over a while, as its own waits would have them"""
        end = self.now + seconds
        while self.now < end:
            self.s.events(self.now)
            self.s.settle(self.now)
            self.now += 0.05

    def state(self):
        with open(service.state_path()) as f:
            return json.load(f)["devices"][0]["state"]

    def held(self):
        self.seq.plug()
        self.go()
        self.assertEqual(self.state(), "held")
        self.assertEqual(self.seq.took()[:2], [ON, SESSION], "the Session layout too: Studio leaves Drum when it crashes")

    def test_a_runs_pad_over_a_locked_screen(self):
        """It moves the windows under it, as the desktop's actions, which wait for the unlock"""
        self.one.set_actions({"pad1": "claude.run"})
        with mock.patch.object(self.one, "runs", mock.Mock(opens=lambda cid: ["tasks", "task", "7"])), \
                mock.patch.object(self.one, "desk", mock.Mock(open=lambda: True, locked=True)) as desk:
            self.one.press("pad1")
            self.assertEqual(self.started, [])
            desk.locked = False
            desk.open = lambda: False       # no answer: it may be locked
            self.one.press("pad1")
            self.assertEqual(self.started, [])
            desk.open = lambda: True
            self.one.press("pad1")
        self.assertEqual(self.started, [["tasks", "task", "7"]])

    def test_nothing_is_asked_by_the_clock(self):
        self.held()
        self.assertEqual(self.s.wait(self.now), 3.0, "only the bus's next try")
        self.s.ones[0].actions = {}
        self.assertIsNone(self.s.wait(self.now))

    def test_after_a_sleep_it_is_taken_anew(self):
        self.held()
        self.s.woke(self.now)
        self.go()
        self.assertEqual((self.state(), self.seq.took()[0]), ("held", ON))
        self.seq.studio(True)
        self.go()
        self.s.woke(self.now)
        self.go()
        self.assertEqual((self.state(), self.seq.took()), ("owner", []), "Studio's stays Studio's")

    def test_plugged_in_it_is_taken_and_given_back_at_the_end(self):
        self.go()
        self.assertEqual(self.state(), "absent")
        self.assertIsNone(self.s.wait(self.now), "with no controller the loop sleeps until something comes")
        self.seq.plug()
        self.go(0.3)
        self.assertEqual(self.seq.took(), [], "a port just plugged in is let settle")
        self.go()
        self.assertEqual(self.seq.took()[0], ON)
        self.s.close()
        sent = self.seq.took()
        self.assertEqual(sent[-1], OFF)
        self.assertEqual([m[2] for m in sent[:-1]], [0] * 16, "dark first")
        self.assertFalse(self.seq.connected)
        self.assertFalse(os.path.exists(service.state_path()))

    def test_studio_gets_it_as_it_opens_and_it_comes_back(self):
        self.held()
        self.seq.studio(True)
        self.go(0.1)
        self.assertEqual(self.state(), "owner")
        self.assertFalse(self.seq.connected, "not even listened to")
        self.assertEqual(self.seq.took(), [], "nothing sent: an off of ours could land after Studio's on")
        self.seq.play((0xBF, KNOB1, 10), (0xBF, KNOB1, 90), (0x90, PAD1, 90))
        self.go()
        self.assertEqual((self.signals, self.started, FakeKnob.made), ([], [], []))
        self.seq.studio(False)
        self.go()
        self.assertEqual(self.state(), "held")
        self.assertEqual(self.seq.took()[0], ON)

    def test_studios_look_every_two_seconds_keeps_it(self):
        self.held()
        self.seq.studio(True)
        self.go()
        for i in range(3):
            self.seq.studio(False, 130 + i)     # its probe closed, and the next one opened a moment later
            self.go(0.1)
            self.seq.studio(True, 131 + i)
            self.go(2)
        self.assertEqual((self.state(), self.seq.took()), ("owner", []))

    def test_studio_open_before_it_is_plugged_in_or_the_service_starts(self):
        self.seq.studio(True)
        self.seq.plug()
        self.go(3)
        self.assertEqual((self.state(), self.seq.took(), self.seq.connected), ("owner", [], set()))
        self.s.close()
        self.assertEqual(self.seq.took(), [], "the service stopping leaves Studio's DAW mode alone")

    def test_studio_opening_while_it_settles(self):
        self.seq.plug()
        self.go(0.3)
        self.seq.studio(True)
        self.go()
        self.assertEqual((self.state(), self.seq.took()), ("owner", []))

    def test_unplugged_and_back_at_the_same_address(self):
        self.held()
        self.seq.unplug()
        self.seq.plug()         # both before the next look
        self.go()
        self.assertEqual(self.seq.took()[0], ON, "DAW mode anew")
        self.assertEqual(self.state(), "held")

    def test_one_that_cant_be_taken_is_tried_again(self):
        self.seq.refuse = True
        self.seq.plug()
        self.go(2)
        self.assertEqual(self.state(), "waiting")
        self.assertGreater(self.s.wait(self.now), 0, "not over and over at once")
        self.seq.refuse = False
        self.go()
        self.assertEqual(self.state(), "held")

    def test_a_knob_turns_its_level_and_signals_once_at_rest(self):
        self.held()
        self.seq.play(*[(0xBF, KNOB1, v) for v in range(10, 65)])
        self.go(0.1)
        self.assertEqual(type(FakeKnob.made[0].level).__name__, "System")
        self.assertEqual(FakeKnob.made[0].places, list(range(10, 65)))
        self.assertEqual(self.signals, [])
        self.go()
        self.assertEqual(self.signals, [("launchkey.knob.1", {"device": "launchkey-mk3", "control": "knob1", "name": "Knob 1",
                                                              "value": 50})])

    def test_buttons_and_wheels_signal_and_keys_dont(self):
        self.held()
        self.seq.play((0xBF, PLAY, 127), (0xBF, PLAY, 0), (0xB0, 104, 127), (0xBF, 104, 127), (0x99, 40, 100), (0x89, 40, 0))
        self.seq.play((0x90, 60, 100), (0x80, 60, 0), (0x90, PAD1, 100), (0xB3, 1, 127), (0xE0, 0, 64), port=0)
        self.go()
        self.assertEqual([t for t, _ in self.signals], ["launchkey.play", "launchkey.scene", "launchkey.pad.1", "launchkey.mod",
                                                        "launchkey.pitch"],
                         "a button once, ▲'s twin message (channel 16's 104) as nothing, a Drum layout pad as its pad")
        self.assertIn("ctl toggle", self.started[0][-1])

    def test_every_control_has_its_signal(self):
        self.held()
        device = self.one.device
        for c in device.controls.values():
            for m in c["midi"]:
                status = {"note": 0x90, "cc": 0xB0, "bend": 0xE0}[m["type"]] | m.get("channel", 1) - 1
                self.signals.clear()
                self.seq.play((status, m.get("number", 0), 100), port=1 if m["port"] == "daw" else 0)
                self.go(0.5)
                self.assertEqual([t for t, _ in self.signals], [layouts.topic(device, c["id"])], c["id"])

    def test_pads_show_the_runs_and_open_them(self):
        self.held()
        self.s.runs.update([status("a", "working", 101), status("b", "asking", 102, ts=2), status("pm", "waiting", ts=3),
                            status("c", "waiting", 42, "0xabc", ts=4)])
        self.go(0.2)
        purple, orange, green = 49, 9, 21
        self.assertEqual(self.seq.took(), [(0x90, 96, purple), (0x92, 97, orange), (0x90, 98, orange)], "asking pulses")
        # The first ends: the others stay where they are, and the next one takes its pad
        self.s.runs.update([status("a", "ended", 101, ts=5), status("b", "done", 102, ts=6)])
        self.go(0.2)
        self.assertEqual(self.seq.took(), [(0x90, 96, 0), (0x90, 97, green)])
        self.s.runs.update([status("d", "working", 104, ts=7)])
        self.go(0.2)
        self.assertEqual(self.seq.took(), [(0x90, 96, purple)])
        self.seq.play((0x90, 97, 90), (0x90, 98, 90), (0x90, 99, 90))
        with mock.patch.object(self.one, "desk", mock.Mock(open=lambda: True, locked=False)):
            self.go(0.2)
        self.assertEqual(self.started, [["tasks", "task", "102"],
                                        ["hyprctl", "dispatch", 'hl.dsp.focus({ window = "address:0xabc" })']])

    def test_the_pads_are_painted_anew_in_a_layout_picked_on_the_device(self):
        self.held()
        self.s.runs.update([status("a", "working", 101)])
        self.go(0.2)
        self.seq.took()
        self.seq.play((0xBF, 3, 1))
        self.go(0.2)
        self.assertIn((0x99, 40, 49), self.seq.took(), "the Drum layout's note and channel")
        self.seq.play((0xBF, 3, 4))
        self.go(0.2)
        self.s.runs.update([status("a", "done", 101, ts=9)])
        self.go(0.2)
        self.assertEqual(self.seq.took(), [], "a layout of the device's own is left to it")

    def told(self):
        with open(service.state_path()) as f:
            return json.load(f)["devices"][0]

    def test_the_window_is_told_what_the_device_shows(self):
        mapping.put(self.one.device, "pad9", "ha.toggle:light.study")
        self.lights.on = {"light.study": (255, 200, 90)}
        self.held()
        self.s.runs.update([{"t": "session.status", "ts": 1.0, "data": {"id": "a", "status": "asking", "task": 101, "name": "#101 Mail"}}])
        self.seq.play((0xBF, KNOB1, 64))
        self.go()
        got = self.told()
        self.assertEqual(got["pads"], {"pad1": {"rgb": [255, 140, 30], "pulse": True, "name": "#101 Mail", "state": "asking"},
                                       "pad9": {"rgb": [255, 200, 90]}})
        self.assertEqual((got["places"], got["touched"]), ({"knob1": 50}, [1, "knob1"]))
        self.seq.studio(True)
        self.go()
        self.assertNotIn("pads", self.told(), "Studio's now")

    def test_a_turning_knob_is_told_ten_times_a_second_and_its_last_place(self):
        self.held()
        FakeKnob.value = property(lambda k: round(k.places[-1] / 1.27))
        self.addCleanup(lambda: delattr(FakeKnob, "value"))
        writes, was = 0, self.s.told
        for v in range(1, 101):
            self.seq.play((0xBF, KNOB1, v))
            self.s.events(self.now)
            self.s.settle(self.now)
            self.now += 0.01
            if self.s.told != was:
                writes, was = writes + 1, self.s.told
        self.assertLess(writes, 13)
        self.assertLessEqual(self.s.wait(self.now), service.TELL, "the last one doesn't wait for the next turn")
        self.go(0.2)
        self.assertEqual(self.told()["levels"], {"knob1": 79})

    def test_a_level_set_late_wakes_the_loop(self):
        self.held()
        self.seq.play((0xBF, KNOB1, 10))
        self.go()
        self.assertFalse(select.select([self.s.turned], [], [], 0)[0])
        FakeKnob.made[0].done()
        self.assertTrue(select.select([self.s.turned], [], [], 1)[0])

    def test_a_knob_says_when_its_level_is_set(self):
        class Slow:
            pause, at = 0, 40

            def read(self):
                return self.at

            def write(self, pct):
                time.sleep(0.05)
                self.at = pct
        level, said = Slow(), queue.Queue()
        knob = levels.Knob(level)
        self.addCleanup(knob.stop)
        knob.done = lambda: said.put((knob.value, level.at))
        knob.turn(20)
        knob.turn(90)
        value, at = said.get(timeout=5)
        self.assertEqual(value, at)
        self.assertGreater(value, 40)

    def test_a_picked_action_counts_at_once(self):
        self.held()
        self.seq.play((0xBF, KNOB1, 10))
        self.go(0.2)
        mapping.put(self.one.device, "knob1", "ha.dim:light.study")
        mapping.put(self.one.device, "pad9", "ha.toggle:light.study")
        self.lights.on = {"light.study": (255, 0, 0)}
        self.assertTrue(select.select([self.s.settings], [], [], 5)[0], "told, not asked")
        self.s.settings.read()
        self.s.dirty = True
        self.go(0.2)
        self.assertTrue(FakeKnob.made[0].stopped)
        self.assertEqual(self.lights.ids, ["light.study"] * 2)
        self.assertIn((0x90, 112, palette.index((255, 0, 0))), self.seq.took())
        self.seq.play((0xBF, KNOB1, 20), (0x90, 112, 90))
        self.go(0.2)
        self.assertEqual(FakeKnob.made[1].level.entity, "light.study")
        self.assertEqual(self.started[-1][1:], ["toggle", "light.study"])


if __name__ == "__main__":
    unittest.main()
