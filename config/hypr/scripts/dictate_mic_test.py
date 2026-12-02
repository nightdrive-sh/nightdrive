"""Tests for hypr/scripts/dictate-mic: which microphone dictation takes with the lid closed (#4168).

The script reads a made-up pw-dump (DICTATE_MIC_DUMP) and keeps its choice in a throwaway home, so nothing touches
PipeWire or the user's settings. route isn't tested here: it moves a live stream.
"""
import json
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictate-mic")


def device(id, name, desc, api="alsa", bus=None, bus_path="", form=None, media="Audio/Device", profiles=None,
           active=None):
    p = {"device.name": name, "device.description": desc, "device.api": api, "media.class": media}
    if bus:
        p["device.bus"] = bus
    if bus_path:
        p["device.bus-path"] = bus_path
    if form:
        p["device.form-factor"] = form
    params = {}
    if profiles is not None:
        params["EnumProfile"] = [{"index": i, "name": n, "available": "yes"} for i, n in enumerate(profiles)]
        params["Profile"] = [{"name": active}] if active else []
    return {"id": id, "type": "PipeWire:Interface:Device", "info": {"props": p, "params": params}}


def source(id, dev, name, desc, media="Audio/Source"):
    return {"id": id, "type": "PipeWire:Interface:Node",
            "info": {"props": {"device.id": dev, "node.name": name, "node.description": desc, "media.class": media}}}


def default(name):
    return {"id": 0, "type": "PipeWire:Interface:Metadata", "info": {"props": {"metadata.name": "default"}},
            "metadata": [{"subject": 0, "key": "default.audio.source", "value": {"name": name}}]}


BUILTIN = [device(40, "alsa_card.platform-sound", "Built-in Audio", bus_path="platform-sound", form="internal"),
           source(41, 40, "effect_output.j414-mic", "MacBook Pro J414 Microphone"),
           source(42, 40, "alsa_input.platform-sound.HiFi__Headset__source", "Headset Microphone"),
           source(43, None, "easyeffects_source", "Easy Effects Source", media="Audio/Source/Virtual")]
AIRPODS_MUSIC = device(50, "bluez_card.AA_BB", "AirPods Pro", api="bluez5",
                       profiles=["off", "a2dp-sink", "headset-head-unit"], active="a2dp-sink")
AIRPODS_HEADSET = [device(50, "bluez_card.AA_BB", "AirPods Pro", api="bluez5",
                          profiles=["off", "a2dp-sink", "headset-head-unit"], active="headset-head-unit"),
                   source(51, 50, "bluez_input.AA:BB", "AirPods Pro")]
# A webcam that names itself only by its model: known by the camera on the same USB device
WEBCAM = [device(60, "alsa_card.usb-046d_0825", "USB Device 0x46d:0x825", bus="usb",
                 bus_path="pci-0000:00:14.0-usb-0:2:1.2"),
          source(61, 60, "alsa_input.usb-046d_0825-02.mono-fallback", "USB Device 0x46d:0x825 Mono"),
          device(62, "v4l2_device.pci-0000_00_14.0-usb-0_2_1.0", "UVC Camera", api="v4l2",
                 bus_path="pci-0000:00:14.0-usb-0:2:1.0", media="Video/Device")]
DISPLAY = [device(70, "alsa_card.usb-Apple_Studio_Display", "Studio Display", bus="usb",
                  bus_path="pci-0000:00:14.0-usb-0:5:1.3"),
           source(71, 70, "alsa_input.usb-Apple_Studio_Display-00.multichannel-input", "Studio Display Microphone")]
USB_MIC = [device(80, "alsa_card.usb-Blue_Yeti", "Yeti Stereo Microphone", bus="usb",
                  bus_path="pci-0000:00:14.0-usb-0:3:1.0"),
           source(81, 80, "alsa_input.usb-Blue_Yeti-00.analog-stereo", "Yeti Stereo Microphone Analog Stereo")]


class DictateMic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        self.runtime = os.path.join(self.tmp.name, "run")
        os.makedirs(self.home)
        os.makedirs(os.path.join(self.runtime, "nightdrive"))
        self.dump = os.path.join(self.tmp.name, "dump.json")
        self.write_dump(BUILTIN)

    def tearDown(self):
        self.tmp.cleanup()

    def write_dump(self, objs):
        with open(self.dump, "w") as f:
            json.dump(objs, f)

    def run_mic(self, *args):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.home, "XDG_RUNTIME_DIR": self.runtime,
               "DICTATE_MIC_DUMP": self.dump}
        return subprocess.run([SCRIPT, *args], capture_output=True, text=True, env=env, timeout=10)

    def pick(self):
        r = self.run_mic("pick")
        self.assertEqual(r.returncode, 0, r.stderr)
        return [line.split("\t") for line in r.stdout.splitlines()]

    def companion_on(self):
        open(os.path.join(self.runtime, "nightdrive/companion-mic.sock"), "w").close()

    def test_builtin_alone_hears_nothing(self):
        # The laptop's own mic, the headphone jack's and a virtual source are none of the kinds: nothing to pick
        self.assertEqual(self.pick(), [])
        j = json.loads(self.run_mic("mics", "--json").stdout)
        self.assertIsNone(j["first"])
        self.assertEqual([o["kind"] for o in j["order"]], ["companion", "bluetooth", "display", "usb"])

    def test_airpods_in_music_mode_are_switched(self):
        self.write_dump(BUILTIN + [AIRPODS_MUSIC])
        self.assertEqual(self.pick(), [["bluetooth", "bluez_card.AA_BB", "AirPods Pro"]])

    def test_airpods_in_headset_mode_are_a_source(self):
        self.write_dump(BUILTIN + AIRPODS_HEADSET)
        self.assertEqual(self.pick(), [["source", "bluez_input.AA:BB", "AirPods Pro"]])

    def test_kinds(self):
        self.write_dump(BUILTIN + USB_MIC + DISPLAY + WEBCAM)
        j = json.loads(self.run_mic("mics", "--json").stdout)
        got = {o["kind"]: o["connected"] for o in j["order"]}
        self.assertEqual(got["display"], ["Studio Display Microphone", "USB Device 0x46d:0x825 Mono"])
        self.assertEqual(got["usb"], ["Yeti Stereo Microphone Analog Stereo"])

    def test_order_companion_first_then_the_rest(self):
        self.companion_on()
        self.write_dump(BUILTIN + USB_MIC + [AIRPODS_MUSIC] + DISPLAY)
        self.assertEqual([c[0] + ":" + c[2] for c in self.pick()],
                         ["companion:the app", "bluetooth:AirPods Pro", "source:Studio Display Microphone",
                          "source:Yeti Stereo Microphone Analog Stereo"])

    def test_changed_order_and_off(self):
        self.companion_on()
        self.write_dump(BUILTIN + USB_MIC + [AIRPODS_MUSIC] + DISPLAY)
        self.assertEqual(self.run_mic("order", "usb", "bluetooth").returncode, 0)
        self.assertEqual(self.run_mic("off", "companion").returncode, 0)
        self.assertEqual(self.run_mic("toggle", "display").returncode, 0)
        self.assertEqual([c[2] for c in self.pick()], ["Yeti Stereo Microphone Analog Stereo", "AirPods Pro"])
        with open(os.path.join(self.home, ".config/nightdrive/dictation.json")) as f:
            self.assertEqual(json.load(f), {"order": ["usb", "bluetooth", "companion", "display"],
                                            "off": ["companion", "display"]})
        self.assertEqual(self.run_mic("on", "display").returncode, 0)
        self.assertEqual(len(self.pick()), 3)

    def test_move(self):
        self.assertEqual(self.run_mic("move", "usb", "-1").returncode, 0)
        j = json.loads(self.run_mic("mics", "--json").stdout)
        self.assertEqual([o["kind"] for o in j["order"]], ["companion", "bluetooth", "usb", "display"])
        self.assertEqual(self.run_mic("move", "companion", "-1").returncode, 1)   # already first

    def test_default_first_within_its_kind(self):
        self.write_dump(BUILTIN + USB_MIC + [
            device(90, "alsa_card.usb-Rode", "NT-USB", bus="usb", bus_path="pci-0000:00:14.0-usb-0:4:1.0"),
            source(91, 90, "alsa_input.usb-Rode-00.analog-stereo", "NT-USB Analog Stereo"),
            default("alsa_input.usb-Rode-00.analog-stereo")])
        self.assertEqual(self.pick()[0][1], "alsa_input.usb-Rode-00.analog-stereo")

    def test_bad_settings_and_arguments(self):
        os.makedirs(os.path.join(self.home, ".config/nightdrive"))
        with open(os.path.join(self.home, ".config/nightdrive/dictation.json"), "w") as f:
            f.write('{"order": ["usb", "nonsense"], "off": "all"}')
        j = json.loads(self.run_mic("mics", "--json").stdout)
        self.assertEqual([o["kind"] for o in j["order"]], ["usb", "companion", "bluetooth", "display"])
        self.assertTrue(all(o["on"] for o in j["order"]))
        self.assertEqual(self.run_mic("order", "speakers").returncode, 2)
        self.assertEqual(self.run_mic("on").returncode, 2)


if __name__ == "__main__":
    unittest.main()
