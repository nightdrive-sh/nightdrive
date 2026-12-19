"""Companion's Recorder view on the computer (recorderview.py, #5511): Recorder's recordings newest first with their
state and the transcript's start without its [mm:ss] marks, one recording with its whole transcript and its sound's
path, an unknown name a 404, the demo's made-up ones; an upload taken in by Recorder (incoming.py) and a name that
would leave the incoming folder refused.

    .github/ci/check.py --test config/companion/lib/recorderview_test.py
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recorderview  # noqa: E402


def write_wav(path, seconds, mtime):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(b"\0\0" * int(48000 * seconds))
    os.utime(path, (mtime, mtime))


class View(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.rec = root / "Recordings"
        self.rec.mkdir()
        env = {"HOME": str(root), "XDG_CONFIG_HOME": str(root / "config"), "XDG_STATE_HOME": str(root / "state"),
               "XDG_DATA_HOME": str(root / "data"), "XDG_RUNTIME_DIR": str(root / "run"),
               "RECORDINGS_DIR": str(self.rec), "RECORDER_INCOMING": str(root / "incoming")}
        (root / "run").mkdir()
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        write_wav(self.rec / "Old talk.wav", 1.5, 1_700_000_000)
        (self.rec / "Old talk.txt").write_text("[00:00] First words of it.\n\n[01:00] " + "more " * 60)
        write_wav(self.rec / "2026-12-20 09.14 iPhone.wav", 0.5, 1_700_000_500)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_list(self):
        code, body = recorderview.get([])
        self.assertEqual(200, code)
        self.assertTrue(body["installed"])
        [new, old] = body["recordings"]
        self.assertEqual(("2026-12-20 09.14 iPhone", "recorded", "", 1_700_000_500),
                         (new["name"], new["state"], new["snippet"], new["made"]))
        self.assertEqual("/api/recorder/2026-12-20%2009.14%20iPhone/audio", new["audio"])
        self.assertEqual(("Old talk", "done", 1.5), (old["name"], old["state"], old["seconds"]))
        self.assertTrue(old["snippet"].startswith("First words of it. more more"))
        self.assertTrue(old["snippet"].endswith("…"))
        self.assertLessEqual(len(old["snippet"]), recorderview.SNIPPET + 1)

    def test_one_and_its_sound(self):
        code, body = recorderview.get(["Old talk"])
        self.assertEqual(200, code)
        self.assertTrue(body["transcript"].startswith("[00:00] First words"))
        code, body = recorderview.get(["2026-12-20 09.14 iPhone"])
        self.assertEqual((200, None), (code, body["transcript"]))
        code, body = recorderview.get(["Old talk", "audio"])
        self.assertEqual((200, (str(self.rec / "Old talk.wav"), "audio/wav")), (code, body))

    def test_unknown(self):
        for parts in (["Nope"], ["Nope", "audio"], ["../etc/passwd"], ["Old talk", "other"]):
            with self.subTest(parts=parts):
                self.assertEqual(404, recorderview.get(parts)[0])

    def test_demo(self):
        code, body = recorderview.get([], True, 10_000_000)
        self.assertEqual(3, len(body["recordings"]))
        name = body["recordings"][-1]["name"]       # the oldest: transcribed
        code, one = recorderview.get([name], True, 10_000_000)
        self.assertEqual(200, code)
        self.assertIn("[00:00]", one["transcript"])
        self.assertEqual(404, recorderview.get([name, "audio"], True, 0)[0])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg (ffmpeg-free)")
    def test_upload(self):
        m4a = Path(self.tmp.name) / "a.m4a"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=330:d=1",
                        "-ac", "1", "-c:a", "aac", str(m4a)], check=True)
        data = m4a.read_bytes()
        code, body = recorderview.upload("ipad-3c", "2026-12-20 10.00 iPad", len(data), io.BytesIO(data))
        self.assertEqual(200, code, body)
        self.assertEqual(["2026-12-20 10.00 iPad"], [r["name"] for r in body["imported"]])
        self.assertTrue((self.rec / "2026-12-20 10.00 iPad.wav").exists())

    def test_upload_refused(self):
        for device, name in (("..", "x"), ("ipad", "../x"), ("ipad", ".x")):
            with self.subTest(device=device, name=name):
                code, body = recorderview.upload(device, name, 3, io.BytesIO(b"abc"))
                self.assertEqual(400, code)
                self.assertIn("name", body["error"])
        self.assertEqual(413, recorderview.upload("ipad", "x", 0, io.BytesIO(b""))[0])
        self.assertEqual(400, recorderview.upload("ipad", "x", 10, io.BytesIO(b"abc"))[0])     # came in part
        self.assertFalse((Path(self.tmp.name) / "incoming" / ".." / "x.m4a").exists())


if __name__ == "__main__":
    unittest.main()
