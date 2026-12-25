"""folderwatch.py: a tree followed as its folders come, go and move, no event of its own making, a root made later, and
a helper that ends with its window."""
import os
import select
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import folderwatch  # noqa: E402


class Below(folderwatch.Tree):
    def folders(self):
        for d, _, _ in os.walk(self.root):
            yield d


class TreeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.join(tmp.name, "a/b")

    def tree(self, kind=Below):
        w = kind(self.root)
        self.addCleanup(os.close, w.fd)
        return w

    def names(self, w):
        return {name for _, name, _ in w.events(0)}

    def watched(self, w):
        return {os.path.relpath(p, self.root) for p in w.dirs.values()}

    def touch(self, *rel):
        with open(os.path.join(self.root, *rel), "w"):
            pass

    def test_folders_that_come_go_and_move(self):
        os.makedirs(os.path.join(self.root, "x/y"))
        w = self.tree()
        self.assertTrue(w.setup())
        self.assertEqual(self.watched(w), {".", "x", "x/y"})
        os.rename(os.path.join(self.root, "x"), os.path.join(self.root, "z"))
        self.assertEqual(self.names(w), {"x", "z", ""})
        w.setup()
        self.assertEqual(self.watched(w), {".", "z", "z/y"})
        self.touch("z/y", "file")
        self.assertIn((os.path.join(self.root, "z/y"), "file"), {(p, n) for p, n, _ in w.events(0)})
        # Moved out of the tree: followed no more
        os.rename(os.path.join(self.root, "z"), self.root + "-out")
        w.events(0)
        w.setup()
        self.assertEqual(self.watched(w), {"."})
        with open(self.root + "-out/file", "w"):
            pass
        self.assertTrue(all(mask & folderwatch.IGNORED for _, _, mask in w.events(0)))

    def test_setup_again_makes_no_events(self):
        """One that did would set off the setup after it, without end"""
        os.makedirs(os.path.join(self.root, "x"))
        w = self.tree()
        w.setup()
        w.setup()
        self.assertEqual(w.events(0), [])

    def test_a_folder_is_watched_before_it_is_read(self):
        os.makedirs(self.root)
        seen = []

        class Named(folderwatch.Tree):
            def folders(self):
                yield self.root
                seen.extend(self.dirs.values())
        self.tree(Named).setup()
        self.assertEqual(seen, [self.root])

    def test_a_root_made_later(self):
        w = self.tree(folderwatch.Tree)
        self.assertFalse(w.setup())
        self.assertEqual(w.toward, "a")
        os.makedirs(self.root)
        self.assertEqual(self.names(w), {"a"})
        self.assertTrue(w.setup())
        self.assertEqual(self.watched(w), {"."})
        w.events(0)
        self.touch("file")
        self.assertEqual(self.names(w), {"file"})

    def test_none_to_be_had(self):
        with mock.patch.object(folderwatch, "libc") as libc:
            libc.inotify_init1.return_value = -1
            self.assertRaises(OSError, folderwatch.instance)

    def test_a_name_that_isnt_utf8(self):
        os.makedirs(self.root)
        fd = folderwatch.instance()
        self.addCleanup(os.close, fd)
        wd = folderwatch.add(fd, os.fsencode(self.root), folderwatch.CREATE)
        with open(os.fsencode(self.root) + b"/caf\xe9", "w"):
            pass
        self.assertEqual(folderwatch.read(fd, 1), [(wd, b"caf\xe9", folderwatch.CREATE, 0)])
        self.assertEqual(folderwatch.read(fd, 0), [])


# A helper that says its pid, waits for a line on stdin (the test's, not its parent's) and only then asks to end with
# its parent, as one whose Python was slow to start
HELPER = """
import os, sys, time
sys.path.append(sys.argv[1])
import folderwatch
os.write(2, b"%d\\n" % os.getpid())
sys.stdin.readline()
folderwatch.end_with_parent()
os.write(2, b"on\\n")
time.sleep(60)
"""
# The window: starts the helper with a pipe of its own to read, and stays until it is killed
WINDOW = """
import subprocess, sys, time
p = subprocess.Popen([sys.executable, "-I", "-c", *sys.argv[1:]], stdout=subprocess.PIPE)
time.sleep(60)
"""


class EndWithParentTest(unittest.TestCase):
    def setUp(self):
        self.window = subprocess.Popen([sys.executable, "-I", "-c", WINDOW, HELPER, os.path.dirname(folderwatch.__file__)],
                                       stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.window.stderr.close)
        self.addCleanup(self.window.stdin.close)
        self.addCleanup(self.window.wait)
        self.addCleanup(self.window.kill)
        self.helper = os.pidfd_open(int(self.window.stderr.readline()))     # not its pid, which may be another's later
        self.addCleanup(os.close, self.helper)
        self.addCleanup(self.stop)

    def stop(self):
        try:
            signal.pidfd_send_signal(self.helper, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def ended(self, seconds):
        return bool(select.select([self.helper], [], [], seconds)[0])

    def go(self):
        self.window.stdin.write(b"\n")
        self.window.stdin.flush()

    def test_a_parent_gone_before_it_asked(self):
        self.window.kill()
        self.window.wait()
        self.go()
        self.assertTrue(self.ended(10), "still running with its parent gone")

    def test_a_parent_that_goes_later(self):
        self.go()
        self.assertEqual(self.window.stderr.readline(), b"on\n")
        self.assertFalse(self.ended(0.3), "ended with its parent there")
        self.window.kill()
        self.assertTrue(self.ended(10), "still running with its parent gone")


if __name__ == "__main__":
    unittest.main()
