#!/usr/bin/env python3
"""dictate start looks at the mute of the microphone that records, not the default one's (#6160): the Mac's own on Asahi
and Aurora, the one taken with the lid closed, the default elsewhere. pactl, qs, Voxtype and the rest are stand-ins:
nothing of the machine's sound or desktop is touched."""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ALSA = os.path.realpath(os.path.join(HERE, "../../alsa"))
WEBCAM = "alsa_input.usb-webcam"
ASAHI = "effect_output.j414-mic"
AURORA = "sgv2.mic.j999"

PACTL = """#!/bin/bash
name=${2/@DEFAULT_SOURCE@/$DEFAULT}
case $1 in
  get-default-source) echo "$DEFAULT" ;;
  get-source-mute)
    [[ " $SOURCES " == *" $name "* ]] || { echo "No such entity" >&2; exit 1; }
    [[ " $MUTED " == *" $name "* ]] && echo "Mute: yes" || echo "Mute: no" ;;
esac
"""


class Muted(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for d in ("bin", "run", "scripts", ".local/bin", ".config/alsa"):
            os.makedirs(os.path.join(self.dir, d))
        shutil.copy(HERE + "/dictate", self.dir + "/scripts/dictate")
        self.script("bin/pactl", PACTL)
        # The old check's: the default one's mute
        self.script("bin/wpctl", '#!/bin/bash\n[[ " $MUTED " == *" $DEFAULT "* ]] && echo "Volume: 1.00 [MUTED]"\n')
        self.script("bin/qs", '#!/bin/bash\necho "${*:3}" >>"$HOME/said"\nexit "${QS_EXIT:-0}"\n')
        self.script(".local/bin/voxtype-onnx", '#!/bin/bash\necho "$*" >>"$HOME/recorded"\n')
        for name in ("dictate-media", "dictate-mic"):
            self.script("scripts/" + name, '#!/bin/bash\n[[ $1 == pick ]] && printf "%b" "$PICK"\nexit 0\n')

    def script(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def read(self, name):
        try:
            with open(os.path.join(self.dir, name)) as f:
                return f.read().strip()
        except FileNotFoundError:
            return ""

    def start(self, muted, alias="asoundrc", builtin=None, sources=(WEBCAM, ASAHI, AURORA), default=WEBCAM, **env):
        """(whether it recorded, what the card said)"""
        shutil.copy(f"{ALSA}/{alias}", self.dir + "/.config/alsa/asoundrc")
        if builtin is not None:
            with open(self.dir + "/run/dictate-builtin", "w") as f:
                f.write(builtin)
        for name in ("said", "recorded"):
            if os.path.exists(f"{self.dir}/{name}"):
                os.remove(f"{self.dir}/{name}")
        subprocess.run([self.dir + "/scripts/dictate", "start"], timeout=30, capture_output=True, env={
            "PATH": self.dir + "/bin:/usr/bin:/bin", "HOME": self.dir, "USER": "nobody",
            "XDG_RUNTIME_DIR": self.dir + "/run", "DEFAULT": default, "MUTED": " ".join(muted),
            "SOURCES": " ".join(sources), **env})
        recorded = "record start" in self.read("recorded")
        self.assertNotEqual(recorded, os.path.exists(self.dir + "/run/dictate-blocked"))
        return recorded, self.read("said")

    def test_a_muted_default_doesnt_stop_the_macs_own(self):
        self.assertEqual(self.start([WEBCAM]), (True, ""))
        self.assertEqual(self.start([WEBCAM], "asoundrc.aurora", AURORA), (True, ""))

    def test_the_macs_own_muted_is_said_by_name(self):
        said = (False, "osd micnone Unable to listen - the Mac's own mic muted")
        self.assertEqual(self.start([ASAHI]), said)
        self.assertEqual(self.start([AURORA], "asoundrc.aurora", AURORA), said)

    def test_the_macs_own_as_the_default(self):
        self.assertEqual(self.start([ASAHI], default=ASAHI), (False, "osd micblocked"))

    def test_the_default_one_where_it_records(self):
        # A PC; Aurora without its mic's name; the Mac's filter gone
        for kw in ({"alias": "asoundrc.generic"}, {"alias": "asoundrc.aurora", "builtin": ""}, {"sources": [WEBCAM]}):
            self.assertEqual(self.start([WEBCAM], **kw), (False, "osd micblocked"), kw)
            self.assertEqual(self.start([], **kw), (True, ""), kw)

    def test_the_lid_closed_looks_at_the_one_taken(self):
        with open(self.dir + "/run/nightdrive-lid", "w") as f:
            f.write("closed")
        pick = "source\\tusb-mic\\tDesk mic\\n"
        there = [WEBCAM, ASAHI, "usb-mic"]
        self.assertEqual(self.start([WEBCAM, ASAHI], sources=there, PICK=pick), (True, ""))
        self.assertEqual(self.start(["usb-mic"], sources=there, PICK=pick),
                         (False, "osd micnone Unable to listen - Desk mic muted"))

    def test_muted_stops_it_without_quickshell_too(self):
        self.assertEqual(self.start([ASAHI], QS_EXIT="1")[0], False)


if __name__ == "__main__":
    unittest.main()
