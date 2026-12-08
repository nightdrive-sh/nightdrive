"""dev_audio.py: audio.output from the default sink and the sinks."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_audio as A  # noqa: E402

SPEAKERS = {"name": "audio_effect.j414-convolver", "description": "MacBook Pro J414 Speakers",
            "properties": {}}
JACK = {"name": "alsa_output.platform-sound.HiFi__Headphones__sink", "description": "Headphones",
        "active_port": "[Out] Headphones", "properties": {}}
BT = {"name": "bluez_output.CC_DD.1", "description": "AirPods", "properties": {"device.api": "bluez5"}}
SONOS = {"name": "raop_sink.Sonos-48A6.local.192.168.1.120.7000", "description": "Sonos Living Room",
         "properties": {}}


class AudioTest(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual([A.kind(s) for s in (SPEAKERS, JACK, BT, SONOS)],
                         ["speakers", "headphones", "bluetooth", "airplay"])

    def test_sends_changes_only(self):
        sent = []
        a = A.Audio(lambda t, d, k="event": sent.append((t, d, k)))
        sinks = [SPEAKERS, JACK, BT, SONOS]
        a.update(SPEAKERS["name"], sinks)
        a.update(SPEAKERS["name"], sinks)
        a.update("gone", sinks)
        a.update(BT["name"], sinks)
        self.assertEqual(sent, [("audio.output", {"device": "MacBook Pro J414 Speakers", "kind": "speakers"}, "state"),
                                ("audio.output", {"device": "AirPods", "kind": "bluetooth"}, "state")])

    def test_relevant(self):
        self.assertTrue(A.relevant("Event 'change' on server #0"))
        self.assertTrue(A.relevant("Event 'new' on sink #68"))
        self.assertFalse(A.relevant("Event 'change' on sink-input #12"))
        self.assertFalse(A.relevant("Event 'change' on source #3"))


class LinesTest(unittest.TestCase):
    """`pactl subscribe` writes a burst in one write: one wake-up must see all of it (#4682)."""

    def test_burst_in_one_write(self):
        r, w = os.pipe()
        lines = A.Lines(r)
        self.assertEqual(lines.read(), [])           # nothing yet: no blocking
        os.write(w, b"Event 'change' on client #5\nEvent 'new' on sink-input #9\nEvent 'change' on sink #68\n"
                    b"Event 'change' on ser")
        got = lines.read()
        self.assertEqual(len(got), 3)
        self.assertTrue(any(A.relevant(x) for x in got))
        os.write(w, b"ver #0\n")
        self.assertEqual(lines.read(), ["Event 'change' on server #0"])
        os.close(w)
        self.assertIsNone(lines.read())               # pactl ended
        os.close(r)


if __name__ == "__main__":
    unittest.main()
