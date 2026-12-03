"""A hostile or broken Hub can't write outside a collection's folder or the partial folder (#4347): every hash it sends
must be one, every path must stay inside, and a file's content must match its hash.

    .github/ci/check.py --test config/hub/lib/hostile_test.py
"""
import hashlib
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apps  # noqa: E402
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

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
