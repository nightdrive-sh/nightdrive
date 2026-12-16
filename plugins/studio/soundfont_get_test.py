#!/usr/bin/env python3
"""Studio's better SoundFont (#5290): soundfont_get.py downloads into Studio's folder only what matches its checksum,
never leaving a half file the engine could pick up; BetterSounds.qml offers it while the system's SoundFont plays,
shows the download's progress, then tells the engine to look again ({"cmd": "soundfont"}) and is gone; and the engine
builds every track's instrument anew with the new bank (control.rs, run here when cargo is there).

Nothing reaches the network: the files are made up and served from 127.0.0.1.

    .github/ci/check.py --test plugins/studio/soundfont_get_test.py
"""
import contextlib
import functools
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
QS = shutil.which("qs")
CARGO = shutil.which("cargo")

spec = importlib.util.spec_from_file_location("soundfont_get", HERE / "soundfont_get.py")
sg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sg)


@contextlib.contextmanager
def serving(folder):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()


def item(url, name, data, sha=None):
    return {"url": f"{url}/{name}", "name": name, "size": len(data), "sha256": sha or hashlib.sha256(data).hexdigest()}


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.web = Path(self.tmp.name) / "web"
        self.dest = Path(self.tmp.name) / "soundfonts"
        self.web.mkdir()
        self.lic, self.bank = b"made-up licence\n", os.urandom(3 << 20)
        (self.web / "LICENSE.txt").write_bytes(self.lic)
        (self.web / "Bank.sf2").write_bytes(self.bank)

    def tearDown(self):
        self.tmp.cleanup()

    def files(self):
        """What lies in the folder, but the lock (hidden, left for the next download, never read by the engine)"""
        return sorted(p.name for p in self.dest.iterdir() if p.name != ".download.lock")

    def run_get(self, files):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                return sg.get(files, self.dest), out.getvalue()
            except Exception as e:  # noqa: BLE001
                return e, out.getvalue()

    def test_a_matching_download_lands_with_its_licence(self):
        with serving(self.web) as url:
            got, out = self.run_get([item(url, "LICENSE.txt", self.lic), item(url, "Bank.sf2", self.bank)])
        self.assertEqual(got, self.dest / "Bank.sf2")
        self.assertEqual((self.dest / "Bank.sf2").read_bytes(), self.bank)
        self.assertEqual((self.dest / "LICENSE.txt").read_bytes(), self.lic)
        self.assertEqual(self.files(), ["Bank.sf2", "LICENSE.txt"], "no .part left")
        lines = [json.loads(line) for line in out.splitlines()]
        self.assertGreater(len(lines), 2, "progress comes as it downloads")
        self.assertEqual(lines[-1], {"got": len(self.lic) + len(self.bank), "size": len(self.lic) + len(self.bank)})

    def test_a_different_file_is_not_kept(self):
        with serving(self.web) as url:
            got, _ = self.run_get([item(url, "LICENSE.txt", self.lic), item(url, "Bank.sf2", self.bank, "0" * 64)])
        self.assertIsInstance(got, ValueError)
        self.assertEqual(self.files(), ["LICENSE.txt"], "neither the bank nor its .part")

    def test_a_second_download_waits_for_none(self):
        # The first holds the folder's lock: the second stops at once instead of truncating its .part under it
        import fcntl
        self.dest.mkdir()
        with open(self.dest / ".download.lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            with serving(self.web) as url:
                got, _ = self.run_get([item(url, "Bank.sf2", self.bank)])
        self.assertIsInstance(got, RuntimeError)
        self.assertFalse((self.dest / "Bank.sf2").exists())

    def test_main_says_what_failed_in_words(self):
        with serving(self.web) as url:
            files = [item(url, "Missing.sf2", b"x")]
            out = io.StringIO()
            old, sg.FILES = sg.FILES, files
            try:
                with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.tmp.name}):
                    rc = sg.main(["soundfont_get.py", "get"])
            finally:
                sg.FILES = old
        self.assertEqual(rc, 1)
        self.assertIn("The download failed", json.loads(out.getvalue().splitlines()[-1])["error"])

    def test_the_offer_says_the_real_size_and_is_pinned(self):
        mib = sum(f["size"] for f in sg.FILES) / (1 << 20)
        qml = (HERE / "app/BetterSounds.qml").read_text(encoding="utf-8")
        self.assertIn(f'"{round(mib)} MB"', qml)
        for f in sg.FILES:
            self.assertIn(sg.COMMIT, f["url"], "a fixed commit, so the checksum holds")
            self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$")


SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    id: root
    QtObject {
        id: eng
        property bool ready: true
        property bool soundfontOwn: false
        property var sent: []
        function send(o) { sent.push(o); if (o.cmd === "soundfont") soundfontOwn = true }
    }
    SoundfontDownload { id: job; engine: eng; script: "FAKE" }
    // Two views of the one download, as the picker has: a click in either starts it once
    BetterSounds { id: offer; c: look; engine: eng; job: job }
    BetterSounds { id: other; c: look; engine: eng; job: job }
    AppLook { id: look }
    property var out: ({})
    Timer {
        interval: 50; running: true
        onTriggered: { root.out.before = offer.visible; offer.start(); other.start(); done.start() }
    }
    Timer {
        id: done; interval: 3000
        onTriggered: {
            root.out.got = job.got; root.out.sent = eng.sent; root.out.after = offer.visible
            console.warn("RESULT " + JSON.stringify(root.out))
            Qt.exit(0)
        }
    }
}
'''

FAKE = '''import json, time
time.sleep(0.3)
print(json.dumps({"got": 1, "size": 2}), flush=True)
print(json.dumps({"got": 2, "size": 2}), flush=True)
print(json.dumps({"done": "/x/GeneralUser-GS.sf2"}), flush=True)
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Offer(unittest.TestCase):
    def test_a_download_switches_the_engine_and_the_offer_goes(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("BetterSounds.qml", "SoundfontDownload.qml"):
                shutil.copy(HERE / "app" / f, d)
            for f in ("Theme.qml", "Icons.qml"):
                os.symlink((HERE / "app" / f).resolve(), Path(d) / f)
            os.symlink((HERE / "app/kit").resolve(), Path(d) / "kit")
            (Path(d) / "shell.qml").write_text(SHELL.replace('"FAKE"', json.dumps(str(Path(d) / "fake.py"))),
                                               encoding="utf-8")
            (Path(d) / "fake.py").write_text(FAKE, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_DATA_HOME=d)
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertTrue(out["before"], "offered over the system's SoundFont")
        self.assertEqual(out["got"], 1)
        self.assertEqual(out["sent"], [{"cmd": "soundfont"}])
        self.assertFalse(out["after"], "gone once the engine plays the downloaded one")


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_a_new_bank_rebuilds_the_instruments(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "control::"],
                           cwd=HERE / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
