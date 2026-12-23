#!/usr/bin/env python3
"""screen_record_sound (#5762): which links the microphone needs beside the computer's sound, and that the top bar's
microphone (topbar/scripts/privacy) tells such a recording from one of only the computer's sound. pw-dump is made up:
nothing touches the sound. (Real recordings with tones were made in the sandbox.)
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import screen_record_sound as sound  # noqa: E402

PRIVACY = os.path.join(HERE, "../../topbar/scripts/privacy")


def node(id, name, kind, **props):
    return {"id": id, "type": "PipeWire:Interface:Node",
            "info": {"state": "running", "props": {"node.name": name, "media.class": kind, **props}}}


def port(id, of, direction, n):
    return {"id": id, "type": "PipeWire:Interface:Port",
            "info": {"direction": direction, "props": {"node.id": of, "port.id": n}}}


def joined(id, a, a_port, b, b_port):
    return {"id": id, "type": "PipeWire:Interface:Link",
            "info": {"output-node-id": a, "output-port-id": a_port, "input-node-id": b, "input-port-id": b_port}}


def defaults(source):
    return {"id": 1, "type": "PipeWire:Interface:Metadata", "metadata": [
        {"subject": 0, "key": "default.audio.sink", "value": {"name": "speakers"}},
        {"subject": 0, "key": "default.audio.source", "value": {"name": source}}]}


# An output, a microphone of one channel (the default) and a headset's of two
DESK = [defaults("mic"), node(10, "speakers", "Audio/Sink"), port(11, 10, "output", 0), port(12, 10, "output", 1),
        node(20, "mic", "Audio/Source"), port(21, 20, "output", 0), port(29, 20, "input", 0),
        node(40, "headset", "Audio/Source/Virtual"), port(42, 40, "output", 1), port(41, 40, "output", 0)]


def recording_stream(pid):
    """wf-recorder's stream, with the links to the computer's sound it has by itself."""
    return [node(30, "wf-recorder3", "Stream/Input/Audio", **{"application.process.id": pid, "application.name": "wf-recorder3"}),
            port(31, 30, "input", 0), port(32, 30, "input", 1), joined(50, 10, 11, 30, 31), joined(51, 10, 12, 30, 32)]


MIC_LINKS = [joined(52, 20, 21, 30, 31), joined(53, 20, 21, 30, 32)]


class Sound(unittest.TestCase):
    def test_a_microphone_of_one_channel_goes_to_both_sides_once(self):
        graph = DESK + recording_stream(7)
        self.assertEqual(sound.changes(graph, 7), ([(21, 31), (21, 32)], []))
        self.assertEqual(sound.changes(graph + MIC_LINKS, 7), ([], []))

    def test_another_default_microphone_takes_the_firsts_place(self):
        graph = [defaults("headset")] + DESK[1:] + recording_stream(7) + MIC_LINKS
        self.assertEqual(sound.changes(graph, 7), ([(41, 31), (42, 32)], [(21, 31), (21, 32)]))

    def test_another_programs_recording_is_left_alone(self):
        self.assertIsNone(sound.changes(DESK + recording_stream(8), 7))
        self.assertIsNone(sound.changes([], 7))

    def test_an_output_is_no_microphone(self):
        self.assertIsNone(sound.default([defaults("speakers")] + DESK[1:], "source"))
        self.assertIsNone(sound.default([defaults("gone")] + DESK[1:], "source"))
        self.assertEqual(sound.default(DESK, "source"), 20)

    def test_a_recording_left_without_its_microphone_gets_a_sound_to_end_with(self):
        made = []
        with mock.patch.object(sound, "pw_link", lambda links, *args: made.append(links)):
            alone = [o for o in recording_stream(7) if not o["type"].endswith(":Link")]
            with mock.patch.object(sound, "graph", lambda: DESK + alone):
                sound.release(7)
            self.assertEqual(made, [[(11, 31), (12, 32)]])
            with mock.patch.object(sound, "graph", lambda: DESK + alone + MIC_LINKS):   # ends by itself
                sound.release(7)
            self.assertEqual(len(made), 1)

    def test_the_bars_microphone_shows_when_it_is_recorded_too(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "pw-dump"), "w") as f:
                f.write('#!/bin/bash\ncat "$GRAPH"\n')
            os.chmod(f.name, 0o755)
            for links, mic in (([], []), (MIC_LINKS, ["wf-recorder3"])):
                with open(os.path.join(d, "graph"), "w") as f:
                    json.dump(DESK + recording_stream(7) + links, f)
                out = subprocess.run(["bash", PRIVACY], capture_output=True, text=True, timeout=20,
                                     env={**os.environ, "HOME": d, "GRAPH": f.name, "PATH": d + ":" + os.environ["PATH"]}).stdout
                self.assertEqual(json.loads(out)["mic"], mic)


if __name__ == "__main__":
    unittest.main()
