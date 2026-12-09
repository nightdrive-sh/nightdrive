"""The receiver (#4807): an expired session ends without a deadlock, each upload has its own temp file and never
overwrites, a bad discovery packet is dropped, and a received text stays out of command lines."""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import receiver  # noqa: E402

IP = "192.168.1.20"
WAIT = 5    # seconds a step may take before the test calls it stuck


def body(name="a.txt", size=3, **extra):
    f = {"id": "f1", "fileName": name, "size": size, "fileType": "application/octet-stream", **extra}
    return {"info": {"alias": "Phone"}, "files": {"f1": f}}


class Base(unittest.TestCase):
    def setUp(self):
        self.dest = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dest)
        self.notify = mock.Mock(return_value=(mock.Mock(), "7"))
        for name, value in (("certificate", mock.Mock(return_value=("c", "k", "OWN"))),
                            ("downloads", mock.Mock(return_value=self.dest)), ("notify", self.notify),
                            ("follow", mock.Mock()), ("close_notification", mock.Mock())):
            p = mock.patch.object(receiver, name, value)
            p.start()
            self.addCleanup(p.stop)
        for name in ("told", "shows"):   # never the signal bus (#3816)
            p = mock.patch.object(receiver.received_signal, name, mock.Mock(return_value=True))
            p.start()
            self.addCleanup(p.stop)
        self.r = receiver.Receiver()
        self.r.codes = mock.Mock()
        self.r.codes.check.return_value = "ok"

    def prepare(self, b=None, ip=IP):
        status, answer = self.r.prepare(ip, b or body(), "123456")
        self.assertEqual(status, 200)
        return {"sessionId": answer["sessionId"], "fileId": "f1", "token": answer["files"]["f1"]}

    def in_thread(self, fn, *a):
        """fn(*a) in a thread: its result in out["r"], or nothing when it raised or hangs."""
        out = {}
        t = threading.Thread(target=lambda: out.update(r=fn(*a)), daemon=True)
        t.start()
        return t, out

    def titles(self):
        return [c.args[0] for c in self.notify.call_args_list]


class Expiry(Base):
    def stale(self):
        self.prepare()
        self.r.session.touched = time.monotonic() - receiver.SESSION_IDLE - 1

    def test_send_after_an_unfinished_one_answers(self):
        """current() ran under the lock and called end(), which takes it again: every send after hung for good"""
        self.stale()
        t, out = self.in_thread(self.r.prepare, "192.168.1.30", body("b.txt"), "123456")
        t.join(WAIT)
        self.assertFalse(t.is_alive(), "prepare hangs on the lock")
        self.assertEqual(out["r"][0], 200)
        self.assertIn("Transfer from Phone stopped", self.titles())

    def test_expired_by_the_clock(self):
        """Receiving… (no timeout) goes once the session is idle, without waiting for another request"""
        class Stop(Exception):
            pass
        self.stale()
        with mock.patch.object(receiver.time, "sleep", side_effect=[None, Stop()]):
            t, _ = self.in_thread(lambda: self.assertRaises(Stop, self.r.expire))
            t.join(WAIT)
        self.assertFalse(t.is_alive(), "expire hangs on the lock")
        self.assertIsNone(self.r.session)
        self.assertIn("Transfer from Phone stopped", self.titles())


class Uploads(Base):
    def test_received(self):
        q = self.prepare()
        self.assertEqual(self.r.upload(IP, q, 3, lambda n: [b"abc"]), 200)
        with open(os.path.join(self.dest, "a.txt"), "rb") as f:
            self.assertEqual(f.read(), b"abc")
        self.assertEqual(os.listdir(self.dest), ["a.txt"])   # no temp file left

    def test_old_upload_failing_late_keeps_the_new_one(self):
        """The same file sent again while the first upload still sat in its read: when that one failed it removed
        "a.txt.part", by then the new upload's, and the new file was lost"""
        started1, fail1, started2, go2 = (threading.Event() for _ in range(4))

        def first(n):
            yield b"x"
            started1.set()
            fail1.wait(WAIT)
            raise OSError("connection reset")

        def second(n):
            yield b"ab"
            started2.set()
            go2.wait(WAIT)
            yield b"c"

        q1 = self.prepare()
        t1, _ = self.in_thread(self.r.upload, IP, q1, 3, first)
        self.assertTrue(started1.wait(WAIT))
        q2 = self.prepare()   # the phone starts again: the first session ends
        t2, out2 = self.in_thread(self.r.upload, IP, q2, 3, second)
        self.assertTrue(started2.wait(WAIT))
        fail1.set()
        t1.join(WAIT)
        go2.set()
        t2.join(WAIT)
        self.assertEqual(out2.get("r"), 200)
        with open(os.path.join(self.dest, "a.txt"), "rb") as f:
            self.assertEqual(f.read(), b"abc")

    def test_another_programs_part_file_is_left_alone(self):
        """yt-dlp's film.mkv.part in Downloads isn't ours to write or remove"""
        theirs = os.path.join(self.dest, "film.mkv.part")
        with open(theirs, "wb") as f:
            f.write(b"half a film")
        q = self.prepare(body("film.mkv"))
        self.assertEqual(self.r.upload(IP, q, 3, lambda n: [b"new"]), 200)
        with open(theirs, "rb") as f:
            self.assertEqual(f.read(), b"half a film")
        with open(os.path.join(self.dest, "film.mkv"), "rb") as f:
            self.assertEqual(f.read(), b"new")

    def test_failed_upload_leaves_nothing(self):
        q = self.prepare()

        def broken(n):
            yield b"a"
            raise OSError("gone")
        self.assertEqual(self.r.upload(IP, q, 3, broken), 500)
        self.assertEqual(os.listdir(self.dest), [])

    def test_name_taken_meanwhile_is_not_overwritten(self):
        mine = os.path.join(self.dest, "a.txt")

        def chunks(n):
            with open(mine, "wb") as f:   # another program saves a.txt while the upload runs
                f.write(b"mine")
            yield b"abc"
        q = self.prepare()
        self.assertEqual(self.r.upload(IP, q, 3, chunks), 200)
        with open(mine, "rb") as f:
            self.assertEqual(f.read(), b"mine")
        with open(os.path.join(self.dest, "a (2).txt"), "rb") as f:
            self.assertEqual(f.read(), b"abc")

    def test_broken_link_under_the_name_is_kept(self):
        """A dangling link named a.txt: the name check said free while the link said taken, and place() looped"""
        os.symlink("/nonexistent", os.path.join(self.dest, "a.txt"))
        q = self.prepare()
        t, out = self.in_thread(self.r.upload, IP, q, 3, lambda n: [b"abc"])
        t.join(WAIT)
        self.assertEqual(out.get("r"), 200)
        self.assertTrue(os.path.islink(os.path.join(self.dest, "a.txt")))
        with open(os.path.join(self.dest, "a (2).txt"), "rb") as f:
            self.assertEqual(f.read(), b"abc")

    def test_long_non_latin_name(self):
        """244 bytes in 122 characters fits a name; its temp file has to fit too"""
        name = "ä" * 120 + ".jpg"
        q = self.prepare(body(name))
        self.assertEqual(self.r.upload(IP, q, 3, lambda n: [b"abc"]), 200)
        self.assertEqual(os.listdir(self.dest), [name])

    def test_upload_of_an_ended_session_is_not_saved(self):
        q = self.prepare()

        def chunks(n):
            self.r.cancel(IP, {"sessionId": q["sessionId"]})
            yield b"abc"
        self.assertEqual(self.r.upload(IP, q, 3, chunks), 409)
        self.assertEqual(os.listdir(self.dest), [])


class Text(Base):
    def test_text_stays_out_of_arguments(self):
        """The text may be a password: a command's arguments are readable by every local user"""
        text = "あ" * 30000   # 90 000 bytes: past TEXT_MAX in bytes, within it in characters
        status, _ = self.r.prepare(IP, body("t.txt", 90000, fileType="text/plain", preview=text), "123456")
        self.assertEqual(status, 204)
        shown = self.notify.call_args.args[1]
        self.assertLessEqual(len(shown), receiver.PREVIEW_MAX)
        copy = receiver.follow.call_args.args[1]["copy"]
        with mock.patch.object(receiver.subprocess, "run") as run:
            copy()
        self.assertEqual(run.call_args.args[0], ["wl-copy"])
        copied = run.call_args.kwargs["input"]
        self.assertLessEqual(len(copied), receiver.TEXT_MAX)
        self.assertTrue(copied.decode().startswith("あああ"))


class Socket:
    def __init__(self, data):
        self.data = data

    def recvfrom(self, n):
        return self.data, (IP, 53317)


class Discovery(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(common, "DEVICES", os.path.join(self.dest, "devices.json"))
        p.start()
        self.addCleanup(p.stop)

    def test_bad_packets_are_dropped(self):
        """Each of these ended the discovery thread: the service stayed up but no longer answered"""
        for data in (b'{"alias": "x", "fingerprint": "A", "port": 1e999}', b"[" * 100000 + b"]" * 100000,
                     b'{"alias": "\\ud800", "fingerprint": "B"}'):
            with mock.patch.object(receiver.threading, "Thread"):
                self.r.heard(Socket(data))
        with open(common.DEVICES) as f:
            devs = json.load(f)
        self.assertEqual(devs["A"]["port"], common.PORT)
        self.assertEqual(devs["B"]["alias"], "?")

    def test_full_disk_is_dropped(self):
        with mock.patch.object(receiver, "remember", side_effect=OSError(28, "No space left on device")):
            self.r.heard(Socket(b'{"alias": "x", "fingerprint": "C"}'))

    def test_numbers_out_of_range(self):
        self.assertEqual(common.port_of(float("inf")), common.PORT)
        self.assertIsNone(receiver.size_of({"size": float("inf")}))


if __name__ == "__main__":
    unittest.main()
