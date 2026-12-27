#!/usr/bin/env python3
"""Dictation on a Mac with Aurora takes the Mac's own mic, whichever is the default one (#6155): dictate-mic builtin
reads its name from a made-up pw-dump, and `dictate daemon` gives it to a stand-in Voxtype. Asahi and a PC as before.
Nothing of the machine's PipeWire, Voxtype or processes is touched."""
import json
import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "../../.."))
MAC = "apple,j716c\0apple,arm-platform\0"
MACHINES = {"aurora": ("VARIANT_ID=aurora\n", MAC), "asahi": ("ID=fedora-asahi-remix\n", MAC), "": ("ID=fedora\n", "")}
ALIAS = {"aurora": "asoundrc.aurora", "asahi": "asoundrc", "": "asoundrc.generic"}


def node(name, media="Audio/Source"):
    return {"id": 1, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": name, "media.class": media}}}


WEBCAM = node("alsa_input.usb-Lenovo_Webcam-02.mono-fallback")
DEFAULT_WEBCAM = {"id": 0, "type": "PipeWire:Interface:Metadata", "info": {"props": {"metadata.name": "default"}},
                  "metadata": [{"subject": 0, "key": "default.audio.source",
                                "value": {"name": "alsa_input.usb-Lenovo_Webcam-02.mono-fallback"}}]}
RAW = node("sgv2.mic.raw.j999")
OPEN = [DEFAULT_WEBCAM, WEBCAM, RAW, node("sgv2.mic.j999.in", "Stream/Input/Audio"), node("sgv2.mic.j999"),
        node("sgv2.voicing.j999", "Audio/Sink")]


class Builtin(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for d in ("bin", "run", ".local/bin", ".config/voxtype"):
            os.makedirs(os.path.join(self.dir, d))
        self.write(".config/voxtype/config.toml", 'engine = "parakeet"\n')
        self.write(".local/bin/voxtype-onnx", '#!/bin/bash\necho "mic=${NIGHTDRIVE_BUILTIN_MIC-unset}"\n', 0o755)
        # No package of Aurora's, no plugin, no processes: never this machine's own
        for cmd in ("rpm", "systemctl", "pgrep"):
            self.write("bin/" + cmd, "#!/bin/bash\nexit 1\n", 0o755)

    def write(self, name, text, mode=0o644):
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)
        return path

    def env(self, objs, remix="aurora"):
        release, compatible = MACHINES[remix]
        return {"PATH": self.dir + "/bin:" + os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.dir, "USER": "nobody",
                "XDG_RUNTIME_DIR": self.dir + "/run", "DICTATE_MIC_DUMP": self.write("dump.json", json.dumps(objs)),
                "NIGHTDRIVE_OS_RELEASE": self.write("os-release", release),
                "NIGHTDRIVE_COMPATIBLE": self.write("compatible", compatible)}

    def run_it(self, *cmd, **kw):
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=self.env(**kw))

    def name(self, objs):
        r = self.run_it(HERE + "/dictate-mic", "builtin", objs=objs)
        self.assertEqual(r.returncode, 0 if r.stdout else 1, r.stderr)
        return r.stdout.strip()

    def test_the_macs_own_though_another_is_the_default(self):
        self.assertEqual(self.name(OPEN), "sgv2.mic.j999")

    def test_lid_closed_leaves_only_the_raw_mics(self):
        self.assertEqual(self.name([DEFAULT_WEBCAM, WEBCAM, RAW]), "sgv2.mic.j999")

    def test_none(self):
        for objs in ([], [DEFAULT_WEBCAM, WEBCAM], [node("sgv2.mic.j999.in", "Stream/Input/Audio")],
                     [node("sgv2.mic.raw")], [node("effect_output.j414-mic")]):
            self.assertEqual(self.name(objs), "", objs)

    def daemon(self, **kw):
        r = self.run_it(HERE + "/dictate", "daemon", **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_the_daemon_gets_it_on_aurora_only(self):
        kept = self.dir + "/run/dictate-builtin"   # start's mute check reads it (#6160)
        self.assertEqual(self.daemon(objs=OPEN), "mic=sgv2.mic.j999")
        with open(kept) as f:
            self.assertEqual(f.read(), "sgv2.mic.j999")
        for remix in ("asahi", ""):
            self.assertEqual(self.daemon(objs=OPEN, remix=remix), "mic=unset", remix)
            self.assertFalse(os.path.exists(kept))

    def test_the_daemon_starts_without_one(self):
        # Empty is the default mic to asoundrc.aurora (getenv's default). The wait is cut short: it is the login's
        text = open(HERE + "/dictate").read()
        cut = re.sub(r"^BUILTIN_WAIT=\d+", "BUILTIN_WAIT=0", text, flags=re.M)
        self.assertNotEqual(cut, text)
        os.symlink(HERE + "/dictate-mic", self.dir + "/dictate-mic")
        os.symlink(HERE + "/platform", self.dir + "/platform")
        r = self.run_it(self.write("dictate", cut, 0o755), "daemon", objs=[WEBCAM])
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "mic="), r.stderr)

    def test_link_picks_the_alias(self):
        block = re.search(r'^case \$\("\$repo/config/hypr/scripts/platform" remix\) in\n.*?^esac$',
                          open(REPO + "/link.sh").read(), re.M | re.S).group(0)
        for remix, alias in ALIAS.items():
            r = self.run_it("bash", "-c", f'repo="{REPO}"\n{block}\necho "$asound"', objs=[], remix=remix)
            self.assertEqual(r.stdout.strip(), alias, r.stderr)
            with open(f"{REPO}/config/alsa/{alias}") as f:
                text = f.read()
            self.assertIn("pcm.macbook_mic", text)
            self.assertEqual("NIGHTDRIVE_BUILTIN_MIC" in text, remix == "aurora")


if __name__ == "__main__":
    unittest.main()
