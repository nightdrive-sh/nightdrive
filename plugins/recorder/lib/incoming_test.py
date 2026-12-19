#!/usr/bin/env python3
"""Recordings from the phone taken into Recorder (#5511): `.github/ci/check.py --test plugins/recorder/lib/incoming_test.py`.
An m4a waiting in the incoming folder becomes a WAV of Recorder's own format under the phone's name, its time kept,
the m4a removed and recording.done sent with from: phone; one of that name there already isn't made twice; two
imports of the same file make the same bytes; a file ffmpeg can't read stays for the next import; put takes an upload
from stdin, refuses a name that would leave its folder and a body cut short, and fails when its own recording
couldn't be taken in. ffmpeg makes the sound; nothing touches the sound system."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from capture_test import Env                    # noqa: E402
from signal_emit_test import bind, drain        # noqa: E402

NAME = "2026-12-20 09.14 iPhone 3f2a"


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg and ffprobe (ffmpeg-free)")
class Incoming(Env):
    def setUp(self):
        super().setUp()
        root = Path(self.tmp.name)
        self.inc = root / "incoming"
        self.env["RECORDER_INCOMING"] = str(self.inc)
        self.bus = bind(self.env["XDG_RUNTIME_DIR"])

    def tearDown(self):
        self.bus.close()
        self.tmp.cleanup()

    def m4a(self, name=NAME, device="iphone-1a2b3c", seconds=2):
        path = self.inc / device / (name + ".m4a")
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=330:d={seconds}",
                        "-ac", "1", "-ar", "44100", "-c:a", "aac", "-b:a", "64k", str(path)], check=True)
        os.utime(path, (1766214840, 1766214840))
        return path

    def imp(self, *args, ok=True, stdin=None):
        done = subprocess.run([sys.executable, str(HERE / "incoming.py"), *args, "--json"], capture_output=True,
                              env=self.env, timeout=60, input=stdin)
        if ok:
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout)
        return done

    def probe(self, path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                              "stream=codec_name,sample_rate,channels:format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, check=True).stdout
        data = json.loads(out)
        s = data["streams"][0]
        return s["codec_name"], int(s["sample_rate"]), s["channels"], float(data["format"]["duration"])

    def test_takes_it_in(self):
        src = self.m4a()
        out = self.imp("import")
        wav = self.rec / (NAME + ".wav")
        self.assertEqual([r["name"] for r in out["imported"]], [NAME])
        self.assertFalse(out["imported"][0]["transcribing"])     # no Voxtype model in the test's home
        codec, rate, channels, seconds = self.probe(wav)
        self.assertEqual((codec, rate, channels), ("pcm_s16le", 48000, 1))
        self.assertAlmostEqual(seconds, 2, delta=0.2)
        self.assertEqual(int(wav.stat().st_mtime), 1766214840)
        self.assertFalse(src.exists())
        self.assertFalse(src.parent.exists())                     # the emptied device folder goes too
        self.assertEqual(sorted(p.name for p in self.rec.iterdir()), [NAME + ".wav"])    # no half file left
        [msg] = drain(self.bus)
        self.assertEqual((msg["t"], msg["data"]["name"], msg["data"]["from"]), ("recording.done", NAME, "phone"))

    def test_one_there_already_isnt_made_twice(self):
        self.rec.mkdir()
        (self.rec / (NAME + ".wav")).write_bytes(b"from the hub")
        src = self.m4a()
        out = self.imp("import")
        self.assertEqual((out["imported"], out["had"]), ([], [NAME]))
        self.assertFalse(src.exists())
        self.assertEqual((self.rec / (NAME + ".wav")).read_bytes(), b"from the hub")
        self.assertEqual(sorted(p.name for p in self.rec.iterdir()), [NAME + ".wav"])

    def test_same_bytes_on_two_computers(self):
        src = self.m4a()
        keep = src.read_bytes()
        self.imp("import")
        first = hashlib.sha256((self.rec / (NAME + ".wav")).read_bytes()).hexdigest()
        (self.rec / (NAME + ".wav")).rename(self.rec.parent / "first.wav")
        src.parent.mkdir(parents=True)
        src.write_bytes(keep)
        self.imp("import")
        self.assertEqual(hashlib.sha256((self.rec / (NAME + ".wav")).read_bytes()).hexdigest(), first)

    def test_unreadable_stays(self):
        bad = self.inc / "ipad-9f" / "Broken.m4a"
        bad.parent.mkdir(parents=True)
        bad.write_bytes(b"not audio")
        good = self.m4a()
        out = self.imp("import")
        self.assertEqual([r["name"] for r in out["imported"]], [NAME])
        self.assertEqual([f["name"] for f in out["failed"]], ["Broken"])
        self.assertTrue(bad.exists())
        self.assertFalse(good.exists())
        self.assertFalse((self.rec / "Broken.wav").exists())
        self.assertFalse(any(p.name.startswith(".") for p in self.rec.iterdir()))

    def test_put_from_stdin(self):
        data = self.m4a(name="tmp", device="x").read_bytes()
        shutil.rmtree(self.inc)
        out = self.imp("put", "ipad-77", NAME, str(len(data)), stdin=data)
        self.assertEqual([r["name"] for r in out["imported"]], [NAME])
        self.assertTrue((self.rec / (NAME + ".wav")).exists())

    def test_put_cut_short_keeps_nothing(self):
        data = self.m4a(name="tmp", device="x").read_bytes()
        shutil.rmtree(self.inc)
        done = self.imp("put", "ipad-77", NAME, str(len(data)), ok=False, stdin=data[:len(data) // 2])
        self.assertEqual(done.returncode, 1)
        self.assertIn(b"only in part", done.stderr)
        self.assertEqual([p for p in self.inc.rglob("*") if p.is_file()], [])
        self.assertFalse((self.rec / (NAME + ".wav")).exists())

    def test_put_fails_when_its_own_fails(self):
        self.m4a(name="Other", device="ipad-77")          # one waiting that converts
        done = self.imp("put", "ipad-77", NAME, "9", ok=False, stdin=b"not audio")
        self.assertEqual(done.returncode, 1)
        self.assertIn(b"couldn't take it in", done.stderr)
        self.assertTrue((self.rec / "Other.wav").exists())

    def test_put_refuses_a_path(self):
        for device, name in (("..", NAME), ("a/b", NAME), ("ipad", "../x"), ("ipad", ".hidden"), ("", NAME)):
            with self.subTest(device=device, name=name):
                done = self.imp("put", device, name, "1", ok=False, stdin=b"x")
                self.assertEqual(done.returncode, 1)
        self.assertFalse(self.rec.exists())


if __name__ == "__main__":
    unittest.main()
