"""The mapping (mapping.py), the device files behind it (layouts.py), what a knob does to a level (levels.py) and the events'
bytes (alsaseq.py)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import alsaseq  # noqa: E402
import cli  # noqa: E402
import layouts  # noqa: E402
import levels  # noqa: E402
import mapping  # noqa: E402
import palette  # noqa: E402
import presses  # noqa: E402
import wl  # noqa: E402


class MappingTest(unittest.TestCase):
    def setUp(self):
        self.device = layouts.load()[0]

    def test_every_device_file_is_whole(self):
        for d in layouts.load():
            held = [c["held"] for c in d.controls.values() if "held" in c]
            self.assertLessEqual(set(held), set(d.controls))
            for cid, c in d.controls.items():
                self.assertIn(c["for"], ("turn", "press", "move"), cid)
                self.assertTrue(c["midi"] if d.midi else c.get("keys") or c.get("axes") or cid in held, cid)
                self.assertTrue(0 <= c["x"] and c["x"] + c["w"] <= d.data["w"] and c["y"] + c["h"] <= d.data["h"], cid)
            for cid, a in d.start.items():
                self.assertIsNone(mapping.problem(d.controls[cid], a), cid)
            self.assertFalse(bool(d.midi) == bool(d.pad), "one of the two")
            self.assertEqual(len(d.by_midi), sum(len(c.get("midi", ())) for c in d.controls.values()), "one control a message")

    def test_the_users_pick_over_the_devices_own(self):
        values = {"launchkey-mk3.knob1": "ha.dim:light.study", "launchkey-mk3.pad1": "", "launchkey-mk3.pad2": "robot.dance",
                  "launchkey-mk3.play": "volume.system", "other.knob2": "volume.call"}
        got = mapping.actions(self.device, values)
        self.assertEqual(got["knob1"], "ha.dim:light.study")
        self.assertEqual(got["knob2"], "volume.deck")
        for cid in ("pad1", "pad2", "play"):
            self.assertNotIn(cid, got, "none picked, one unknown here, one a button can't have")

    def test_what_a_control_cant_have(self):
        c = self.device.controls
        for cid, action in (("knob1", "claude.run"), ("pad1", "volume.system"), ("pad1", "ha.toggle:lock.door"), ("pad1", "ha.toggle"),
                            ("pad1", "ha.run:script.x; rm"), ("knob1", "volume.system:x"), ("pitch", "volume.system"), ("pad1", "")):
            self.assertTrue(mapping.problem(c[cid], action), (cid, action))
        self.assertIsNone(mapping.problem(c["mod"], "volume.system"))

    def test_every_action_can_be_done(self):
        for kind, a in mapping.ACTIONS.items():
            if a["for"] == "turn":
                levels.level(kind, "light.x", lambda e: None)
            elif kind.startswith("key."):
                self.assertTrue(a["for"] == "move" or presses.KEYS[kind[4:]] in wl.KEYS)
            elif kind != "claude.run":
                self.assertTrue(presses.command(kind, "light.x"))

    def test_set_and_reset(self):
        with mock.patch("builtins.print"):
            self.assertEqual(cli.main(["set", "knob6", "ha.dim:light.study"]), 0)
            self.assertEqual(cli.main(["set", "launchkey-mk3", "knob1", "none"]), 0)
            self.assertEqual(cli.main(["set", "knob6", "ha.dim:cover.door"]), 1)
            self.assertEqual(cli.main(["set", "knob99", "volume.system"]), 1)
            self.assertEqual(cli.main(["set", "up", "deck.play"]), 1, "both have one")
            self.assertEqual((cli.main(["set", "xbox", "up", "key.up"]), cli.main(["reset", "xbox", "up"])), (0, 0))
            self.assertEqual((cli.main(["set", "lb", "deck.play"]), cli.main(["reset", "lb"]), cli.main(["list"])), (0, 0, 0))
        with open(mapping.ndsettings.path(mapping.AREA)) as f:
            self.assertEqual(json.load(f), {"launchkey-mk3.knob6": "ha.dim:light.study", "launchkey-mk3.knob1": ""})
        self.assertNotIn("knob1", mapping.actions(self.device))
        with mock.patch("builtins.print"):
            cli.main(["reset", "knob1"])
        self.assertEqual(mapping.actions(self.device)["knob1"], "volume.system")


class LevelsTest(unittest.TestCase):
    def test_the_level_goes_the_knobs_way_and_never_jumps(self):
        self.assertAlmostEqual(levels.takeover(20, 100, 101), 20 + 80 / 27)
        self.assertLess(levels.takeover(20, 100, 99), 20)
        for start, last in ((20, 100), (90, 5), (0, 0), (100, 127)):
            up = down = start
            for p in range(last, 127):
                up = levels.takeover(up, p, p + 1)
            for p in range(last, 0, -1):
                down = levels.takeover(down, p, p - 1)
            self.assertAlmostEqual(up, 100)
            self.assertAlmostEqual(down, 0)

    def turner(self, value):
        level = mock.Mock()
        level.read.return_value = value
        return levels.Turner(level), level

    def test_the_first_touch_changes_nothing(self):
        t, level = self.turner(20)
        t.turn(127, 1)
        level.write.assert_not_called()
        t.turn(100, 1.1)
        level.write.assert_called_once_with(16)

    def test_slow_steps_add_up_and_an_outside_change_counts(self):
        t, level = self.turner(50)
        for i in range(20):
            level.read.return_value = round(t.value) if t.value else 50
            t.turn(60 + i, i * 5)
        self.assertAlmostEqual(t.value, 50 + 50 * 19 / 67, places=3)
        level.read.return_value = 10
        t.turn(80, 200)
        self.assertLess(t.value, 13)

    def test_nothing_to_turn(self):
        t, level = self.turner(None)
        t.turn(10, 1)
        t.turn(20, 1.1)
        level.write.assert_not_called()

    def test_a_call_is_who_records_the_microphone(self):
        def stream(i, name, **k):
            return {"index": i, "properties": {"application.name": name}, **k}
        out = [stream(1, "Firefox"), stream(2, "PipeWire ALSA [deck]"), stream(3, "zoom")]
        self.assertEqual([s["index"] for s in levels.call_streams(out, lambda: [stream(9, "ZOOM"), stream(8, "easyeffects"),
                                                                                stream(7, "Firefox", corked=True)])], [3])
        self.assertEqual([s["index"] for s in levels.deck_streams(out, list)], [2])

    def test_the_volume_is_the_keys_script(self):
        """config/hypr/scripts/volume with a wpctl of the test's: muted at 0 and not above, never past 100"""
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "log")
            for name, body in (("wpctl", f'echo "$*" >> {log}; [[ $1 == get-volume ]] && echo "Volume: $NOW"; true'), ("qs", "true")):
                with open(os.path.join(d, name), "w") as f:
                    f.write(f"#!/bin/bash\n{body}\n")
                os.chmod(os.path.join(d, name), 0o755)
            for argv, now, mute in ((["0"], "0.00", "1"), (["40"], "0.40", "0"), (["down"], "0.00 [MUTED]", "1"),
                                    (["down"], "0.35 [MUTED]", "0"), (["up"], "0.05", "0")):
                if os.path.exists(log):
                    os.remove(log)
                subprocess.run([levels.System.command, *argv], check=True, env={"PATH": f"{d}:/usr/bin:/bin", "NOW": now})
                with open(log) as f:
                    self.assertIn(f"set-mute @DEFAULT_AUDIO_SINK@ {mute}", f.read(), (argv, now))
            for bad in ("101", "-5", "x", ""):
                self.assertEqual(subprocess.run([levels.System.command, bad], capture_output=True).returncode, 2)

    def test_the_display_never_goes_dark(self):
        with mock.patch.object(levels, "run") as run:
            levels.Builtin().write(0)
        self.assertEqual(run.call_args[0][0][-1], "1")


class BytesTest(unittest.TestCase):
    def test_a_message_there_and_back(self):
        for m in ((0x9F, 12, 127), (0x92, 97, 9), (0xB0, 104, 0), (0x99, 36, 0)):
            raw = bytearray(alsaseq.encode(m, 0, (24, 1)))
            self.assertEqual(tuple(raw[14:16]), (24, 1))
            raw[12:14] = bytes((24, 1))      # as the device would send it
            self.assertEqual(alsaseq.decode(bytes(raw)), ("midi", (24, 1), bytes(m)))
        with self.assertRaises(ValueError):
            alsaseq.encode((0xF0, 1, 2), 0, (24, 1))

    def test_the_palette(self):
        self.assertEqual([palette.index(c) for c in ((255, 0, 0), (255, 255, 255), (0, 0, 0), (255, 180, 180))], [5, 3, 0, 4])
        self.assertEqual(palette.index((255, 0, 0), dim=True), 6)


if __name__ == "__main__":
    unittest.main()
