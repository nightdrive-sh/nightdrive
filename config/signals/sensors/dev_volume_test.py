"""dev_volume.py: audio.volume and audio.muted per sink, first values and changes only."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_volume as V  # noqa: E402


def sink(name, desc, pct, mute=False):
    ch = {"value_percent": f"{pct}%"}
    return {"name": name, "description": desc, "mute": mute, "volume": {"front-left": ch, "front-right": ch}}


class VolumeTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.v = V.Volume(lambda t, d, k="event": self.sent.append((t, d, k)))

    def test_first_values_then_changes(self):
        self.v.update("spk", [sink("spk", "Speakers", 77)])
        self.v.update("spk", [sink("spk", "Speakers", 77)])
        self.v.update("spk", [sink("spk", "Speakers", 50)])
        self.v.update("spk", [sink("spk", "Speakers", 50, mute=True)])
        self.assertEqual(self.sent, [
            ("audio.volume", {"sink": "Speakers", "default": True, "percent": 77}, "state"),
            ("audio.muted", {"sink": "Speakers", "default": True, "on": False}, "state"),
            ("audio.volume", {"sink": "Speakers", "default": True, "percent": 50}, "state"),
            ("audio.muted", {"sink": "Speakers", "default": True, "on": True}, "state")])

    def test_null_description_and_gone_sink(self):
        self.v.update("a", [sink("raop_sink.Sonos", "(null)", 30)])
        self.assertEqual(self.sent[0][1]["sink"], "raop_sink.Sonos")
        self.assertFalse(self.sent[0][1]["default"])
        self.v.update("a", [sink("other", "Other", 10)])
        self.sent.clear()
        self.v.update("a", [sink("raop_sink.Sonos", "(null)", 30)])
        self.assertEqual(len(self.sent), 2)      # back again: new, both states

    def test_failed_read_forgets_nothing(self):
        """dev_audio.read() gives (None, []) when pactl times out: the next read isn't all new (#4682)."""
        sinks = [sink("spk", "Speakers", 77), sink("bt", "AirPods", 40)]
        self.v.update("spk", sinks)
        self.sent.clear()
        self.v.update(None, [])
        self.v.update("spk", sinks)
        self.assertEqual(self.sent, [])

    def test_mean_of_channels(self):
        s = {"name": "x", "volume": {"l": {"value_percent": "40%"}, "r": {"value_percent": "61%"}}}
        self.assertEqual(V.percent(s), 50)
        self.assertIsNone(V.percent({"name": "y"}))


if __name__ == "__main__":
    unittest.main()
