"""pw_users.py and pipewire.py's Batches: who uses the microphone and the camera, from pw-dump-shaped sample data.
The objects are cut down from a real pw-dump (a MacBook with its mic DSP filter chain, EasyEffects and a camera)."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.dont_write_bytecode = True
import pw_users as U  # noqa: E402
import pipewire as P  # noqa: E402


def node(i, cls, state="running", **props):
    return {"id": i, "type": "PipeWire:Interface:Node",
            "info": {"state": state, "props": {"media.class": cls, **props}, "params": {"EnumFormat": []}}}


def client(i, name, binary):
    return {"id": i, "type": "PipeWire:Interface:Client",
            "info": {"props": {"application.name": name, "application.process.binary": binary}}}


def link(i, out, into):
    return {"id": i, "type": "PipeWire:Interface:Link", "info": {"output-node-id": out, "input-node-id": into}}


MIC_SRC = node(69, "Audio/Source", node_name="effect_output.j414-mic")
SINK = node(64, "Audio/Sink")
DSP = node(68, "Stream/Input/Audio", **{"node.passive": True, "node.link-group": "filter-chain-1374-18",
                                        "node.name": "audio_effect.j414-mic"})
EE = client(116, "easyeffects", "easyeffects")
EE_IN = node(120, "Stream/Input/Audio", **{"client.id": 116, "node.name": "easyeffects_source_in"})
QS = client(175, "quickshell", "quickshell")
METER = node(140, "Stream/Input/Audio", **{"client.id": 175, "node.name": "quickshell"})
ZOOM_C = client(208, "Zoom", "zoom")
ZOOM = node(154, "Stream/Input/Audio", **{"client.id": 208})
OBS = node(155, "Stream/Input/Audio", **{"application.name": "OBS", "stream.capture.sink": "true"})
PEAK = node(156, "Stream/Input/Audio", **{"application.name": "pavucontrol", "stream.monitor": "true"})
MENU_METER = node(158, "Stream/Input/Audio", **{"application.name": "pw-record", "node.name": "nightdrive-mic-meter"})
LOOPBACK = node(157, "Stream/Input/Audio", **{"application.name": "Visualiser"})
CAM_OFF = node(176, "Video/Source", "suspended", **{"device.api": "v4l2", "media.role": "Camera"})
CAM = node(176, "Video/Source", **{"device.api": "v4l2", "media.role": "Camera"})
SCREEN = node(190, "Video/Source", **{"node.name": "xdph-streaming", "client.id": 115})
CHROME = node(200, "Stream/Input/Video", **{"application.name": "Chromium"})

BASE = [MIC_SRC, SINK, DSP, EE, EE_IN, QS, METER, ZOOM_C, CAM_OFF, SCREEN,
        link(106, 44, 68), link(107, 69, 120), link(108, 69, 140)]


def graph(*objs):
    g = U.Graph()
    g.apply(list(BASE) + list(objs))
    return g


class UsersTest(unittest.TestCase):
    def test_nothing_of_the_plumbing_counts(self):
        # The DSP chain, EasyEffects, Nightdrive's own meter and a screen share all run: nobody uses either
        self.assertEqual(U.users(graph()), {"mic": set(), "camera": set()})

    def test_an_app_recording_the_mic(self):
        self.assertEqual(U.users(graph(ZOOM, link(160, 69, 154)))["mic"], {"Zoom"})

    def test_a_stream_without_links_yet_counts(self):
        self.assertEqual(U.users(graph(ZOOM))["mic"], {"Zoom"})

    def test_idle_stream_doesnt(self):
        self.assertEqual(U.users(graph(node(154, "Stream/Input/Audio", "idle", **{"client.id": 208})))["mic"], set())

    def test_what_records_what_plays_doesnt(self):
        g = graph(OBS, PEAK, MENU_METER, LOOPBACK, link(161, 64, 157), link(162, 69, 156))
        self.assertEqual(U.users(g)["mic"], set())

    def test_camera_and_its_app(self):
        self.assertEqual(U.users(graph(CAM, CHROME, link(170, 176, 200)))["camera"], {"Chromium"})
        self.assertEqual(U.users(graph())["camera"], set())    # the screen share's Video/Source isn't one

    def test_camera_running_before_its_link(self):
        self.assertEqual(U.users(graph())["camera"], set())
        lone = node(176, "Video/Source", **{"device.api": "libcamera"})
        self.assertEqual(U.users(graph(lone))["camera"], {U.UNKNOWN})

    def test_removed_objects_go(self):
        g = graph(ZOOM)
        g.apply([{"id": 154, "info": None}])
        self.assertEqual(U.users(g)["mic"], set())

    def test_keeps_little(self):
        g = graph()
        self.assertNotIn("params", json.dumps(g.objects))


class InUseTest(unittest.TestCase):
    def test_on_and_off_once(self):
        sent = []
        u = U.InUse(lambda t, d, k="event": sent.append((t, d, k)))
        u.update(graph())
        u.update(graph(ZOOM, CAM, CHROME, link(170, 176, 200)))
        u.update(graph(ZOOM, CAM, CHROME, link(170, 176, 200)))
        u.update(graph(CAM, CHROME, link(170, 176, 200)))
        u.update(graph())
        self.assertEqual(sent, [
            ("mic.in_use", {"app": "Zoom", "on": True}, "state"),
            ("camera.in_use", {"app": "Chromium", "on": True}, "state"),
            ("mic.in_use", {"app": "Zoom", "on": False}, "state"),
            ("camera.in_use", {"app": "Chromium", "on": False}, "state")])


    def test_what_stopped_while_the_sensor_was_down_goes_off(self):
        """#4690: the bus still holds Zoom's mic and an old camera user as on from the sensor's last run."""
        sent, asked = [], []

        def on_bus(topic):
            asked.append(topic)
            return {"mic.in_use": {"Zoom", "Recorder"}, "camera.in_use": None}[topic]   # None: no answer
        u = U.InUse(lambda t, d, k="event": sent.append((t, d, k)), on_bus=on_bus)
        u.update(graph(ZOOM))
        u.update(graph())
        self.assertEqual(sent, [("mic.in_use", {"app": "Recorder", "on": False}, "state"),
                                ("mic.in_use", {"app": "Zoom", "on": False}, "state")])
        self.assertEqual(asked, ["mic.in_use", "camera.in_use"], "asked once, at the first update")

    def test_on_bus_reads_the_apps_on(self):
        class Send:
            def states(self, topic):
                return [{"t": topic, "key": "Zoom", "data": {"app": "Zoom", "on": True}},
                        {"t": topic, "key": "Firefox", "data": {"app": "Firefox", "on": False}}]
        self.assertEqual(P.on_bus(Send(), "mic.in_use"), {"Zoom"})

        class Long:                         # the key cut at wire.MAX_KEY: the name is data's
            def states(self, topic):
                return [{"t": topic, "key": "x" * 128, "data": {"app": "x" * 200, "on": True}}]
        self.assertEqual(P.on_bus(Long(), "mic.in_use"), {"x" * 200})


class BatchesTest(unittest.TestCase):
    def test_a_character_cut_between_reads(self):
        """#4690: an ä split over two 64 kB reads is one ä, not two U+FFFD."""
        raw = json.dumps([{"id": 1, "info": {"props": {"application.name": "Ääniraita"}}}], indent=2,
                         ensure_ascii=False).encode() + b"\n"
        cut = raw.index("Ä".encode()) + 1
        b = P.Batches()
        got = b.feed_bytes(raw[:cut]) + b.feed_bytes(raw[cut:])
        self.assertEqual(got[0][0]["info"]["props"]["application.name"], "Ääniraita")

    def test_arrays_cut_whole_from_pieces(self):
        text = json.dumps([ZOOM], indent=2) + "\n" + json.dumps([{"id": 154, "info": None}], indent=2) + "\n"
        b = P.Batches()
        got = []
        for i in range(0, len(text), 7):            # in small pieces, as a pipe gives them
            got += b.feed(text[i:i + 7])
        self.assertEqual(got, [[ZOOM], [{"id": 154, "info": None}]])

    def test_a_broken_batch_is_skipped(self):
        b = P.Batches()
        self.assertEqual(b.feed('[\n  {"id": \n]\n[\n  1\n]\n'), [[1]])


if __name__ == "__main__":
    unittest.main()
