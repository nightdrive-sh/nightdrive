"""A hostile or broken Hub can't write outside a collection's folder or the partial folder (#4347): every hash it sends
must be one, every path must stay inside, and a file's content must match its hash.

    .github/ci/check.py --test config/hub/lib/hostile_test.py
"""
import hashlib
import os
import socket
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apps  # noqa: E402
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402
import transfer  # noqa: E402

BIG = 1000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tree(root):
    """{path: content} of every file under root: what a sync may not have changed."""
    out = {}
    for d, _, files in os.walk(root):
        for name in files:
            p = os.path.join(d, name)
            with open(p, "rb") as f:
                out[os.path.relpath(p, root)] = f.read()
    return out


class HostileHub(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.dev = devices.Device("b")
        self.dev.env["NIGHTDRIVE_HUB_BIG"] = str(BIG)
        self.rec = os.path.join(self.dev.home, "Recordings")
        os.makedirs(self.rec)       # a recordings folder: this computer syncs Recorder
        self.state = os.path.join(self.dev.home, ".local/state/nightdrive/hub")
        self.dev.add("home", "Buy milk")
        self.dev.run("join", self.hub.url)

    def tearDown(self):
        self.dev.close()
        self.hub.stop()

    def put(self, coll, path, body, hash_=None):
        """A file on the Hub as the Hub lists it, whatever its name or hash."""
        mem = self.hub.mem
        with mem.lock:
            mem.version += 1
            mem.files[(coll, path)] = {"version": mem.version, "hash": hash_ or sha(body), "body": body,
                                       "deleted": False}

    def outside(self):
        """Everything in the device's home but the collections' folders and the sync's own state."""
        keep = (os.path.join(".local/share/nightdrive/tasks", ""), os.path.join("Recordings", ""),
                os.path.join(".local/state/nightdrive/hub", ""))
        return {p: d for p, d in tree(self.dev.home).items() if not p.startswith(keep)}

    def test_a_tasks_path_with_dot_dot_is_never_written(self):
        before = self.outside()
        for path in ("../x", "../../../.bashrc", "home/../../x", "../x.files/y", "home/.hidden", "/etc/x",
                     "home//x.ics", "home/x\0.ics"):
            self.put("tasks", path, b"evil")
        rep = self.dev.sync()
        self.assertEqual(rep["state"], "ok", rep)
        self.assertEqual(self.outside(), before)
        self.assertFalse(os.path.exists(os.path.join(self.dev.home, ".local/share/nightdrive/x")))

    def test_a_hub_hash_that_is_a_path_stops_a_big_download(self):
        victim = os.path.join(self.state, "victim")
        with open(victim, "wb") as f:
            f.write(b"mine")
        body = b"RIFF" + b"x" * (BIG * 3)
        self.put("recorder", "Long.wav", body)
        self.hub.mem.read_hash["Long.wav"] = "../../victim"
        before = self.outside()
        r = self.dev.run("sync", "--json", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.dev.status()["state"], "error")
        with open(victim, "rb") as f:
            self.assertEqual(f.read(), b"mine")
        self.assertEqual(self.outside(), before)
        self.assertNotIn("Long.wav", os.listdir(self.rec))
        partial = os.path.join(self.state, "partial/recorder")
        self.assertEqual(os.listdir(partial) if os.path.isdir(partial) else [], [])

    def test_a_listed_hash_that_is_a_path_stops_the_sync(self):
        self.put("recorder", "Long.wav", b"RIFF" + b"x" * (BIG * 3), hash_="../../victim")
        self.dev.run("sync", "--json", ok=False)
        self.assertEqual(self.dev.status()["state"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.state, "victim")))
        self.assertNotIn("Long.wav", os.listdir(self.rec))

    def test_a_small_file_whose_body_isnt_its_hash_isnt_written(self):
        self.put("tasks", "home/evil.ics", b"evil", hash_=sha(b"good"))
        self.dev.run("sync", "--json", ok=False)
        self.assertEqual(self.dev.status()["state"], "error")
        self.assertIsNone(self.dev.read("home/evil.ics"))

    def test_a_read_of_another_content_than_listed_isnt_agreed(self):
        # The read's body matches the read's Hub-Hash, but not the hash its change listed at the same version: agreed,
        # it would go back to the Hub as this computer's edit (#5622)
        self.put("tasks", "home/x.ics", b"evil", hash_=sha(b"good"))
        self.hub.mem.read_hash["home/x.ics"] = sha(b"evil")
        self.dev.run("sync", "--json", ok=False)
        self.assertEqual(self.dev.status()["state"], "error")
        self.assertIsNone(self.dev.read("home/x.ics"))
        # Nothing agreed: once the Hub answers right, the file comes
        del self.hub.mem.read_hash["home/x.ics"]
        self.hub.mem.files[("tasks", "home/x.ics")]["body"] = b"good"
        self.assertEqual(self.dev.sync()["state"], "ok")
        self.assertEqual(self.dev.read("home/x.ics"), "good")

    def test_a_read_of_another_content_over_a_lost_version_isnt_agreed(self):
        # The same on the way of a version made on one the Hub lost (sync_damaged.over_lost, #4916)
        self.put("tasks", "home/x.ics", b"mine")
        self.assertEqual(self.dev.sync()["state"], "ok")
        self.put("tasks", "home/x.ics", b"evil", hash_=sha(b"good"))
        self.hub.mem.files[("tasks", "home/x.ics")]["replaced_lost"] = sha(b"mine")
        self.hub.mem.read_hash["home/x.ics"] = sha(b"evil")
        self.dev.run("sync", "--json", ok=False)
        self.assertEqual(self.dev.status()["state"], "error")
        self.assertEqual(self.dev.read("home/x.ics"), "mine")

    def test_a_big_download_past_its_listed_size_stops(self):
        body = b"RIFF" + b"x" * (BIG * 3)
        self.put("recorder", "Long.wav", body)
        self.hub.mem.list_size["Long.wav"] = BIG + 1
        self.dev.run("sync", "--json", ok=False)
        self.assertEqual(self.dev.status()["state"], "error")
        self.assertNotIn("Long.wav", os.listdir(self.rec))
        partial = os.path.join(self.state, "partial/recorder")
        self.assertEqual(os.listdir(partial) if os.path.isdir(partial) else [], [])


class Caps(unittest.TestCase):
    """Answers read into memory are capped (client.MAX_BODY, #5622), set small here."""

    def setUp(self):
        self.old = getattr(hubclient, "MAX_BODY", None)       # none before #5622: the test fails on the old code too
        hubclient.MAX_BODY = 1000
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.answer = b""
        self.close = False
        threading.Thread(target=self.serve, daemon=True).start()
        self.hub = hubclient.Client("http://127.0.0.1:%d" % self.srv.getsockname()[1], timeout=3)

    def tearDown(self):
        hubclient.MAX_BODY = self.old
        self.hub.close()
        self.srv.close()

    def serve(self):
        try:
            conn, _ = self.srv.accept()
        except OSError:
            return
        with conn:
            conn.recv(65536)
            conn.sendall(self.answer)
            if self.close:
                return
            time.sleep(4)       # past the client's timeout: a client waiting for the rest times out (Offline)

    def get(self, head, body, close=False):
        self.close = close
        self.answer = b"HTTP/1.1 200 OK\r\nHub-Version: 1\r\nHub-Hash: %s\r\n%s\r\n%s" % (
            sha(body).encode(), head, body)
        return self.hub.get("tasks", "a.ics")

    def test_a_promised_length_over_the_cap_is_refused_unread(self):
        with self.assertRaises(hubclient.HubError) as e:
            self.get(b"Content-Length: 100000000\r\n", b"x" * 10)
        self.assertEqual(e.exception.code, "protocol")

    def test_a_body_without_length_over_the_cap_is_refused(self):
        with self.assertRaises(hubclient.HubError) as e:
            self.get(b"Connection: close\r\n", b"x" * 2000)
        self.assertEqual(e.exception.code, "protocol")

    def test_an_answer_cut_short_is_offline(self):
        # read(n) gives what came, where read() raised: still the network's, not the Hub's error
        with self.assertRaises(hubclient.Offline):
            self.get(b"Content-Length: 100\r\nConnection: close\r\n", b"x" * 10, close=True)

    def test_a_length_not_of_digits_is_the_hubs_error(self):
        with self.assertRaises(hubclient.HubError):
            self.get("Content-Length: \u00b2\r\n".encode("latin-1"), b"x")

    def test_a_big_read_without_length_is_refused(self):
        body = b"x" * 10
        self.answer = b"HTTP/1.1 200 OK\r\nHub-Version: 1\r\nHub-Hash: %s\r\nConnection: close\r\n\r\n%s" % (
            sha(body).encode(), body)
        with self.assertRaises(hubclient.HubError):
            transfer.download(self.hub, "recorder", "Long.wav", sha(body))

    def test_under_the_cap_is_read(self):
        self.assertEqual(self.get(b"Content-Length: 10\r\n", b"x" * 10).body, b"x" * 10)


class Paths(unittest.TestCase):
    def test_safe_path(self):
        for ok in ("a", "home/x.ics", "home/x.files/photo.jpg", "Long recording.wav"):
            self.assertTrue(apps.safe_path(ok), ok)
        for bad in ("", "/x", "a/", "a//b", ".", "..", "../x", "a/../b", ".bashrc", "a/.git/x", "a\0b", None):
            self.assertFalse(apps.safe_path(bad), bad)

    def test_full_stays_in_its_folder(self):
        top = tempfile.mkdtemp(prefix="hub-hostile-")
        root = os.path.join(top, "coll")
        os.makedirs(root)
        os.symlink(top, os.path.join(root, "out"))      # a link inside pointing out of the folder

        class R(apps.Rule):
            name = "test"

            def root(self):
                return root

        r = R()
        self.assertEqual(r.full("a/b.ics"), os.path.join(root, "a", "b.ics"))
        for bad in ("../x", "out/x", "/etc/passwd"):
            with self.assertRaises(hubclient.HubError):
                r.full(bad)

    def test_hashes(self):
        h = sha(b"x")
        self.assertEqual(hubclient.checked_hash(h), h)
        for bad in ("../../victim", h.upper(), h + "0", "", None, 5):
            with self.assertRaises(hubclient.HubError):
                hubclient.checked_hash(bad)
        st = hubclient.State.from_answer({"Hub-Version": "3", "Hub-Hash": h}, b"x")
        self.assertIs(st.verified(), st)
        with self.assertRaises(hubclient.HubError):
            hubclient.State.from_answer({"Hub-Version": "3", "Hub-Hash": h}, b"y").verified()
        with self.assertRaises(hubclient.HubError):
            hubclient.State.from_answer({"Hub-Version": "3", "Hub-Hash": "../x"}, b"")


if __name__ == "__main__":
    unittest.main()
