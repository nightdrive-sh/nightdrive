"""One awkward file doesn't stop the sync (trouble.py, #4676): the other files and the apps after it go on, the file and
its reason are in the status, it is never taken for deleted, and it comes once what was in the way is gone.

    .github/ci/check.py --test config/hub/lib/trouble_sync_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import testhub  # noqa: E402
from inbox_sync_test import M1, Inbox  # noqa: E402
from notes_sync_test import Notes  # noqa: E402

FILES_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/files/lib")
sys.path.insert(0, FILES_LIB)
import trash  # noqa: E402

ROOT = os.geteuid() == 0
NEEDS_USER = "root reads every file, whatever its permissions"
M2 = "20261202-130000-bbbb"


class TroubleTest(unittest.TestCase):
    """Two devices with Tasks, Notes and Inbox, synced in that order: the trouble is in Notes."""

    def setUp(self):
        self.hub = testhub.TestHub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.na, self.nb = Notes(self.a), Notes(self.b)
        self.ia, self.ib = Inbox(self.a), Inbox(self.b)
        self.shut = []

    def tearDown(self):
        for p in self.shut:
            os.chmod(p, 0o700)
        self.a.close()
        self.b.close()
        self.hub.stop()

    def join(self):
        self.na.write("Plan.md", "# Plan\n")
        self.a.run("join", self.hub.url)
        self.b.run("join", self.hub.url)

    def close_to_all(self, *rel):
        p = os.path.join(self.nb.root, *rel)
        os.chmod(p, 0)
        self.shut.append(p)
        return p

    def skipped(self, device, path, why):
        """device's last sync went through, and its status has the path with the reason, in words too."""
        st = device.status()
        self.assertEqual((st["state"], st["error"]), ("ok", None))
        self.assertEqual(st["collections"]["notes"]["skipped"], {path: why})
        self.assertIn("1 skipped: %s (%s)" % (path, why), device.run("status").stdout)
        self.assertIn("%s (%s)" % (path, why), st["lines"]["notes"])

    def test_a_name_as_long_as_they_come(self):
        names = ["%s.md" % ("a" * n) for n in (250, 252)]       # 253 and 255 bytes: no room for a longer temporary name
        # Each its own text: the same one would let the deletion below pass for a rename into the other (#4685)
        for n in names:
            self.na.write(n, "long %s\n" % len(n))
        self.ia.post(M1, "Report")
        self.join()
        self.assertEqual(sorted(self.nb.files()), sorted(names + ["Plan.md"]))
        self.assertIsNotNone(self.ib.msg(M1))
        self.assertEqual(self.b.status()["collections"]["notes"]["skipped"], {})
        # Deleted there: to the freedesktop trash, its name there cut to leave room for ".trashinfo" (#4720) while
        # Path= keeps the whole one, so Files' restore puts it back under its own name
        self.na.remove(names[1])
        self.a.sync()
        self.b.sync()
        self.assertNotIn(names[1], self.nb.files())
        self.assertFalse(os.path.exists(os.path.join(self.b.home, ".local/state/nightdrive/hub/trash")))
        info_dir = os.path.join(self.b.home, ".local/share/Trash/info")
        infos = os.listdir(info_dir)
        self.assertEqual(len(infos), 1)
        info = os.path.join(info_dir, infos[0])
        self.assertEqual(trash.read_info(info)[0], os.path.join(self.nb.root, names[1]))
        self.assertEqual(trash.restore([info])["restored"], [os.path.join(self.nb.root, names[1])])
        self.assertEqual(self.nb.files()[names[1]], "long %s\n" % len(names[1]))

    def test_a_name_that_isnt_utf8(self):
        self.join()
        with open(os.fsencode(self.na.root) + b"/caf\xe9.md", "w") as f:
            f.write("x")
        self.na.write("Other.md", "other\n")
        self.ia.post(M1, "Report")
        self.a.sync()
        self.skipped(self.a, "caf\\xe9.md", "its name isn't UTF-8")
        self.assertEqual(self.a.status()["pending"]["notes"], {"changed": 0, "deleted": 0})
        self.b.sync()
        self.assertEqual(sorted(self.nb.files()), ["Other.md", "Plan.md"])
        self.assertIsNotNone(self.ib.msg(M1))

    @unittest.skipIf(ROOT, NEEDS_USER)
    def test_a_file_without_permission(self):
        self.join()
        self.close_to_all("Plan.md")
        self.nb.write("Other.md", "other\n")
        self.ib.post(M2, "From b")
        rep = self.b.sync()["collections"]["notes"]
        self.assertEqual((rep["sent"], rep["deleted_there"]), (1, 0))
        self.skipped(self.b, "Plan.md", "Permission denied")
        # Changed there meanwhile: the change waits, and the Hub's cursor is past it when it can be read again
        self.na.write("Plan.md", "# Plan\n\nnew\n")
        self.a.sync()
        self.assertIsNotNone(self.ia.msg(M2))
        self.b.sync()
        self.na.write("Third.md", "third\n")
        self.a.sync()
        self.assertEqual(self.b.sync()["collections"]["notes"]["fetched"], 1)
        self.skipped(self.b, "Plan.md", "Permission denied")
        os.chmod(self.shut.pop(), 0o600)
        self.assertEqual(self.b.sync()["collections"]["notes"]["skipped"], {})
        self.assertEqual(self.nb.files(), {"Plan.md": "# Plan\n\nnew\n", "Other.md": "other\n", "Third.md": "third\n"})
        self.assertIn("up to date", self.b.run("sync").stdout)

    @unittest.skipIf(ROOT, NEEDS_USER)
    def test_a_folder_without_permission_isnt_a_deletion(self):
        self.na.write("Work/One.md", "1\n")
        self.na.write("Work/Deep/Two.md", "2\n")
        self.join()
        self.close_to_all("Work")
        self.assertEqual(self.b.sync()["collections"]["notes"]["deleted_there"], 0)
        self.skipped(self.b, "Work", "Permission denied")
        self.assertIn("Work/One.md", self.hub.live("notes"))
        os.chmod(self.shut.pop(), 0o700)
        self.close_to_all()         # the whole folder
        self.assertEqual(self.b.sync()["collections"]["notes"]["deleted_there"], 0)
        self.skipped(self.b, "its folder", "Permission denied")
        self.assertIn("Plan.md", self.hub.live("notes"))

    @unittest.skipIf(ROOT, NEEDS_USER)
    def test_a_deletion_that_cant_be_made_here_is_made_later(self):
        self.na.write("Work/One.md", "1\n")
        self.join()
        work = os.path.join(self.nb.root, "Work")
        os.chmod(work, 0o500)
        self.shut.append(work)
        self.na.remove("Work/One.md")
        self.a.sync()
        self.b.sync()
        self.skipped(self.b, "Work/One.md", "Permission denied")
        self.assertNotIn("Work/One.md", self.hub.live("notes"))     # and not sent back
        os.chmod(self.shut.pop(), 0o700)
        self.b.sync()
        self.assertEqual(sorted(self.nb.files()), ["Plan.md"])

    def test_a_folder_where_the_hub_has_a_file(self):
        self.join()
        os.makedirs(os.path.join(self.nb.root, "List.md"))
        self.na.write("List.md", "list\n")
        self.na.write("Other.md", "other\n")
        self.ia.post(M1, "Report")
        self.a.sync()
        self.b.sync()
        self.skipped(self.b, "List.md", "Is a directory")
        self.assertIsNotNone(self.ib.msg(M1))
        self.assertEqual(self.nb.read("Other.md"), "other\n")
        self.assertEqual([n for n in os.listdir(self.nb.root) if n.startswith(".")], [])    # no temporary left
        self.b.sync()
        self.skipped(self.b, "List.md", "Is a directory")       # still said when nothing new came
        os.rmdir(os.path.join(self.nb.root, "List.md"))
        self.b.sync()
        self.assertEqual(self.nb.read("List.md"), "list\n")

    def test_a_held_change_gives_way_to_a_newer_one(self):
        self.join()
        os.makedirs(os.path.join(self.nb.root, "List.md"))
        self.na.write("List.md", "list\n")
        self.a.sync()
        self.b.sync()
        self.na.remove("List.md")
        self.a.sync()
        self.assertEqual(self.b.sync()["collections"]["notes"]["skipped"], {})
        os.rmdir(os.path.join(self.nb.root, "List.md"))
        self.b.sync()
        self.assertIsNone(self.nb.read("List.md"))

    def test_a_folder_that_is_a_link_out(self):
        self.na.write("Work/One.md", "1\n")
        self.join()
        out = os.path.join(self.b.home, "Elsewhere")
        os.rename(os.path.join(self.nb.root, "Work"), out)
        os.symlink(out, os.path.join(self.nb.root, "Work"))
        self.assertEqual(self.b.sync()["collections"]["notes"]["deleted_there"], 0)
        self.skipped(self.b, "Work", "a link here, which isn't synced")
        self.na.write("Work/Two.md", "2\n")
        self.ia.post(M1, "Report")
        self.a.sync()
        self.b.sync()
        self.assertEqual(self.b.status()["collections"]["notes"]["skipped"],
                         {"Work": "a link here, which isn't synced",
                          "Work/Two.md": "a link here leads it out of the folder"})
        self.assertEqual(os.listdir(out), ["One.md"])
        self.assertIsNotNone(self.ib.msg(M1))

    def test_a_pipe_isnt_waited_on(self):
        self.join()
        os.mkfifo(os.path.join(self.na.root, "Pipe.md"))
        self.na.write("Other.md", "other\n")
        self.assertEqual(self.a.sync()["collections"]["notes"]["sent"], 1)

    @unittest.skipIf(ROOT, NEEDS_USER)
    def test_a_lists_name_without_permission_still_numbers_tasks(self):
        # Tasks reads every list to number what came (after_pull): one unreadable name failed them all
        self.a.add("home", "Seed")
        self.join()
        p = os.path.join(self.b.tasks, "home/displayname")
        os.chmod(p, 0)
        self.shut.append(p)
        self.a.write("home/new.ics", devices.vtodo("new", "From Companion", number=False))
        self.a.run("leave")     # a doesn't number it first
        with self.hub.mem.lock:
            self.hub.mem.version += 1
            body = devices.vtodo("new", "From Companion", number=False).encode()
            self.hub.mem.files[("tasks", "home/new.ics")] = {"version": self.hub.mem.version, "body": body,
                                                             "hash": testhub.hashlib.sha256(body).hexdigest(),
                                                             "deleted": False}
        st = self.b.sync()
        self.assertEqual((st["state"], st["collections"]["tasks"]["adjusted"]), ("ok", ["home/new.ics"]))

    def test_one_apps_error_leaves_the_others(self):
        self.join()
        t = self.a.add("home", "Task")
        self.ia.post(M1, "Report")
        self.hub.mem.garbage.add("notes")
        r = self.a.run("sync", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Sync failed: Notes: Not a Hub's answer", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        st = self.a.status()
        self.assertEqual(st["state"], "error")
        self.assertIn("failed: Not a Hub's answer", st["lines"]["notes"])
        self.assertEqual(st["lines"]["inbox"], "1 sent")
        self.assertIn(t, self.hub.live())
        self.assertIn(M1 + "/message.json", self.hub.live("inbox"))
        self.hub.mem.garbage.clear()
        self.assertEqual(self.a.sync()["state"], "ok")


if __name__ == "__main__":
    unittest.main()
