"""A collection's folder changed or emptied under the sync (root_check.py, #4674): Recorder's folder changed in its
settings, a disk not mounted whose mount point is an empty folder. Nothing may go from the Hub and the other computers
because of it, and the usual deletions still go. Two throwaway homes, the Hub in memory (testhub.py).

    .github/ci/check.py --test config/hub/lib/root_check_test.py
"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import root_check  # noqa: E402
import testhub  # noqa: E402
from notes_sync_test import Notes  # noqa: E402
from recorder_sync_test import Recordings, wav  # noqa: E402

RECORDER_SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/recorder/lib/settings.py")


class Folders(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.a, self.b = devices.Device("a"), devices.Device("b")

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.hub.stop()

    def join_both(self):
        self.a.run("join", self.hub.url)
        self.b.run("join", self.hub.url)

    def test_recorders_folder_changed_deletes_nothing_and_the_new_one_fills(self):
        ra, rb = Recordings(self.a), Recordings(self.b)
        for i in range(5):
            ra.save("Talk %d" % i, wav("talk %d" % i), "words %d\n" % i)
        self.join_both()
        audio = os.path.join(self.a.home, "Audio")
        os.makedirs(audio)
        # As Recorder's Settings changes it
        subprocess.run([sys.executable, "-I", RECORDER_SETTINGS, "set", "folder", "~/Audio"], env=self.a.env,
                       check=True, capture_output=True)
        rep = self.a.sync()["collections"]["recorder"]
        self.assertEqual(rep["deleted_there"], 0)
        self.assertEqual(rep["moved"], os.path.realpath(ra.root))
        self.assertTrue(rep["fresh"])
        self.assertEqual(sorted(os.listdir(audio)), rb.names())     # filled from the Hub
        self.assertEqual(len(rb.names()), 10)
        self.b.sync()
        self.assertEqual(len(rb.names()), 10)       # nothing went on the other computer
        self.assertEqual(rb.trashed(), [])
        # And from then on a deletion in the new folder is one as before
        os.unlink(os.path.join(audio, "Talk 0.wav"))
        self.assertEqual(self.a.sync()["collections"]["recorder"]["deleted_there"], 1)
        self.b.sync()
        self.assertNotIn("Talk 0.wav", rb.names())

    def test_an_empty_folder_holds_its_deletions_however_few(self):
        na, nb = Notes(self.a), Notes(self.b)
        for i in range(15):
            na.write("Note %d.md" % i, "# Note %d\n" % i)
        self.join_both()
        for name in os.listdir(na.root):
            na.remove(name)     # the mount point of a disk not mounted: the folder is there, empty
        nb.write("New on b.md", "# New on b\n")
        self.b.sync()
        rep = self.a.sync()["collections"]["notes"]
        self.assertTrue(rep["emptied"])
        self.assertEqual((rep["held_deletes"], rep["deleted_there"], rep["fetched"]), (15, 0, 0))
        self.assertEqual(os.listdir(na.root), [])       # nothing fetched onto the wrong disk
        self.assertIn("none of its 15 files", self.a.run("sync").stdout)
        self.b.sync()
        self.assertEqual(len(nb.files()), 16)
        # Asked: the folder was emptied on purpose
        rep = self.a.sync("--allow-deletes")["collections"]["notes"]
        self.assertEqual((rep["deleted_there"], rep["fetched"]), (15, 1))
        self.b.sync()
        self.assertEqual(list(nb.files()), ["New on b.md"])

    def test_single_and_ordinary_deletions_go_as_before(self):
        na, nb = Notes(self.a), Notes(self.b)
        na.write("Only.md", "# Only\n")
        self.join_both()
        na.remove("Only.md")        # the last file of a folder: one, not a folder emptied by a missing disk
        self.assertEqual(self.a.sync()["collections"]["notes"]["deleted_there"], 1)
        self.b.sync()
        self.assertEqual(nb.files(), {})
        for i in range(4):
            na.write("N%d.md" % i, "# N%d\n" % i)
        self.a.sync()
        self.b.sync()
        for i in range(3):
            na.remove("N%d.md" % i)
        self.assertEqual(self.a.sync()["collections"]["notes"]["deleted_there"], 3)
        self.b.sync()
        self.assertEqual(list(nb.files()), ["N3.md"])

    def test_tasks_own_folder_emptied_by_tasks_goes(self):
        # Tasks' folder is its own, and deleting its last list empties it: not held (Rule.holds_emptied)
        for i in range(3):
            self.a.add("home", "Task %d" % i)
        self.join_both()
        for d, _, names in os.walk(self.a.tasks):
            for n in names:
                os.unlink(os.path.join(d, n))
        rep = self.a.sync()["collections"]["tasks"]
        self.assertEqual((rep["emptied"], rep["deleted_there"]), (False, 4))       # 3 tasks and displayname
        self.b.sync()
        self.assertEqual(len(self.b.trashed()), 3)


class Check(unittest.TestCase):
    """root_check.check's answers, the disk under the folder made up (a test can't mount one)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "Recordings")
        os.makedirs(self.root)
        self.addCleanup(self.tmp.cleanup)
        self.was = root_check.place(self.root)

    def check(self, live, mount=None):
        now = dict(self.was, mount=mount or self.was["mount"])
        with mock.patch.object(root_check, "place", return_value=now):
            return root_check.check(self.root, lambda p: True, self.was, live)

    def put(self, name):
        with open(os.path.join(self.root, name), "w") as f:
            f.write("x")

    def test_answers(self):
        self.assertEqual(self.check(2), root_check.EMPTY)
        self.assertIsNone(self.check(1))       # one file, the last, deleted
        self.assertEqual(self.check(1, mount="/elsewhere"), root_check.EMPTY)      # its disk isn't there
        self.put(".hidden")
        self.assertEqual(self.check(2), root_check.EMPTY)      # nothing the collection takes
        self.put("a.wav")
        self.assertIsNone(self.check(2))
        self.assertEqual(self.check(2, mount="/elsewhere"), root_check.MOVED)     # another disk with files: afresh
        self.assertIsNone(root_check.check(self.root, lambda p: True, None, 5))     # a manifest from before
        os.unlink(os.path.join(self.root, "a.wav"))
        with mock.patch.object(root_check, "place", return_value=self.was):
            self.assertIsNone(root_check.check(self.root, lambda p: True, self.was, 2, holds_emptied=False))
        with mock.patch.object(root_check, "place", return_value=dict(self.was, mount="/elsewhere")):
            self.assertEqual(root_check.check(self.root, lambda p: True, self.was, 2, holds_emptied=False),
                             root_check.EMPTY)      # an app's own folder too, when its disk isn't there
        self.tmp.cleanup()
        self.assertEqual(root_check.check(self.root, lambda p: True, self.was, 5), root_check.MISSING)

    def test_unreadable_folder_is_not_empty(self):
        sub = os.path.join(self.root, "locked")
        os.makedirs(sub)
        os.chmod(sub, 0)
        self.addCleanup(os.chmod, sub, 0o755)
        if os.access(sub, os.R_OK):
            self.skipTest("running as root: no folder is unreadable")
        self.assertTrue(root_check.has_files(self.root, lambda p: True))


if __name__ == "__main__":
    unittest.main()
