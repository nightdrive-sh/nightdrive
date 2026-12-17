"""Studio's songs for listening between two devices through a Hub (studio_rule.py, #5328), the Hub in memory
(testhub.py): a's exports (<host>/NAME.m4a and NAME.json) reach b, the half-written and stray files don't, a renamed
and a deleted export follow, and a's folder emptied (its switch off) empties it on b too. A computer without the
folder or Studio gets nothing.

    .github/ci/check.py --test config/hub/lib/studio_sync_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

FOLDER = ".local/share/nightdrive/studio-hub"


def write(dev, rel, data):
    p = os.path.join(dev.home, FOLDER, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def files(dev):
    root = os.path.join(dev.home, FOLDER)
    out = []
    for d, _, names in os.walk(root):
        out += [os.path.relpath(os.path.join(d, n), root) for n in names]
    return sorted(out)


class StudioSyncTest(unittest.TestCase):
    def setUp(self):
        hub = testhub.TestHub()
        self.url, self.stop_hub = hub.url, hub.stop
        self.a, self.b = devices.Device("a"), devices.Device("b")

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def on_hub(self):
        hub = hubclient.Client(self.url)
        live = {}
        try:
            for changes, _ in hub.changes("studio", 0):
                for c in changes:
                    live[c["path"]] = not c["deleted"]
        finally:
            hub.close()
        return sorted(p for p, alive in live.items() if alive)

    def test_songs_reach_the_other_computer_and_follow_a_rename_and_a_delete(self):
        write(self.a, "a/Tune.m4a", b"\0\0\0 ftypM4A " + b"x" * 3000)
        write(self.a, "a/Tune.json", b'{"name": "Tune", "seconds": 12.5}')
        write(self.a, "a/Other.m4a", b"m4a")
        write(self.a, "a/Other.json", b"{}")
        write(self.a, "a/.Next.m4a.part", b"half")
        write(self.a, "a/cover.png", b"png")
        write(self.a, "loose.m4a", b"not in a computer's folder")
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        self.a.sync()
        self.assertEqual(["a/Other.json", "a/Other.m4a", "a/Tune.json", "a/Tune.m4a"], self.on_hub())
        # b has neither Studio nor the folder: nothing comes
        self.b.sync()
        self.assertEqual([], files(self.b))
        os.makedirs(os.path.join(self.b.home, FOLDER))
        self.b.sync()
        self.assertEqual(["a/Other.json", "a/Other.m4a", "a/Tune.json", "a/Tune.m4a"], files(self.b))
        with open(os.path.join(self.b.home, FOLDER, "a/Tune.m4a"), "rb") as f:
            self.assertEqual(3012, len(f.read()))
        # Renamed and deleted on a (songsync.py's move and delete)
        root = os.path.join(self.a.home, FOLDER, "a")
        os.rename(os.path.join(root, "Tune.m4a"), os.path.join(root, "Song.m4a"))
        os.rename(os.path.join(root, "Tune.json"), os.path.join(root, "Song.json"))
        os.unlink(os.path.join(root, "Other.json"))
        os.unlink(os.path.join(root, "Other.m4a"))
        self.a.sync()
        self.b.sync()
        self.assertEqual(["a/Song.json", "a/Song.m4a"], files(self.b))
        # Not kept in b's Hub trash: an export is made again from its song, and renames would pile up there
        trash = os.path.join(self.b.home, ".local/state/nightdrive/hub/trash/studio")
        self.assertEqual([], [f for _, _, fs in os.walk(trash) for f in fs])
        # Its switch off: a's folder emptied, and b's copy goes with it, not held as a disk gone
        os.unlink(os.path.join(root, "Song.json"))
        os.unlink(os.path.join(root, "Song.m4a"))
        self.a.sync()
        self.b.sync()
        self.assertEqual([], self.on_hub())
        self.assertEqual([], [f for f in files(self.b) if f.endswith((".m4a", ".json"))])


if __name__ == "__main__":
    unittest.main()
