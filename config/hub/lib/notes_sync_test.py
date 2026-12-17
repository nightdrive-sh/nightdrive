"""Notes between two devices through a Hub (notes_rule.py, #3399): each device a throwaway home with a ~/Notes, the Hub
in memory (testhub.py). Renames on one side with edits on the other, a conflict's copy, a deletion to the trash. The
same scenarios run against the real Hub in e2e_test.py.

    .github/ci/check.py --test config/hub/lib/notes_sync_test.py
"""
import os
import socket
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

HOST = socket.gethostname().split(".")[0]       # apps.host(): the name a conflict's copy gets
PLAN = "# Plan\n\nBuy milk\n"


class Notes:
    """A device's ~/Notes."""

    def __init__(self, device):
        self.d = device
        self.root = os.path.join(device.home, "Notes")
        os.makedirs(self.root, exist_ok=True)       # a notes folder: this computer syncs Notes (notes_rule.wanted)

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(text.encode() if isinstance(text, str) else text)

    def read(self, rel):
        try:
            with open(os.path.join(self.root, rel), encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def rename(self, old, new, text=None):
        """As Notes renames: the new name first, then the old one goes; text: the new heading with it."""
        self.write(new, self.read(old) if text is None else text)
        os.unlink(os.path.join(self.root, old))

    def remove(self, rel):
        os.unlink(os.path.join(self.root, rel))

    def files(self):
        out = {}
        for d, dirs, names in os.walk(self.root):
            for n in names:
                rel = os.path.relpath(os.path.join(d, n), self.root)
                out[rel] = self.read(rel) if rel.endswith(".md") else "…"
        return out

    def trashed(self):
        t = os.path.join(self.d.home, ".local/share/Trash/files")
        return sorted(os.listdir(t)) if os.path.isdir(t) else []


class Scenarios:
    """The scenarios, for any Hub: a subclass gives start_hub() -> (url, stop)."""

    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.na, self.nb = Notes(self.a), Notes(self.b)

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def join_both(self):
        self.a.run("join", self.url)
        self.b.run("join", self.url)

    def on_hub(self):
        """The paths of the live notes on the Hub, asked as a client asks."""
        hub = hubclient.Client(self.url)
        live = {}
        try:
            for changes, _ in hub.changes("notes", 0):
                for c in changes:
                    live[c["path"]] = not c["deleted"]
        finally:
            hub.close()
        return sorted(p for p, alive in live.items() if alive)

    def rep(self, device):
        return device.sync()["collections"]["notes"]

    def test_notes_and_pictures_travel_and_nothing_else(self):
        self.na.write("Plan.md", PLAN)
        self.na.write("Work/Deep/Report.md", "# Report\n")
        self.na.write("Work/cat.png", b"\x89PNG\r\n")
        self.na.write("Work/manual.pdf", b"%PDF")
        self.na.write(".hidden.md", "x")
        os.makedirs(os.path.join(self.na.root, "Empty"))
        self.join_both()
        self.assertEqual(sorted(self.nb.files()), ["Plan.md", "Work/Deep/Report.md", "Work/cat.png"])
        self.assertFalse(os.path.exists(os.path.join(self.nb.root, "Empty")))
        self.assertEqual(self.on_hub(), ["Plan.md", "Work/Deep/Report.md", "Work/cat.png"])

    def test_tasks_still_sync_beside_notes(self):
        t = self.a.add("home", "Buy milk")
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.assertIn(t, self.b.files())
        self.assertEqual(self.nb.read("Plan.md"), PLAN)

    def test_edited_on_both_keeps_both(self):
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.na.write("Plan.md", PLAN + "and bread\n")
        self.nb.write("Plan.md", PLAN + "and eggs\n")
        self.a.sync()
        rep = self.rep(self.b)
        self.assertEqual(rep["kept_both"], ["Plan.md"])
        copy = "Plan (%s).md" % HOST
        self.assertEqual(self.nb.read("Plan.md"), PLAN + "and bread\n")
        self.assertEqual(self.nb.read(copy), "# Plan (%s)\n\nBuy milk\nand eggs\n" % HOST)
        self.a.sync()
        self.assertEqual(self.na.files(), self.nb.files())

    def test_renamed_elsewhere_goes_without_a_copy_in_the_trash(self):
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.na.rename("Plan.md", "Shopping.md", "# Shopping\n\nBuy milk\n")
        self.a.sync()
        rep = self.rep(self.b)
        self.assertEqual(rep["renamed"], [["Plan.md", "Shopping.md"]])
        self.assertEqual(sorted(self.nb.files()), ["Shopping.md"])
        self.assertEqual(self.nb.trashed(), [])

    def test_rename_taken_in_two_syncs_goes_without_a_copy_in_the_trash(self):
        # A live sync between the new name's write and the old name's deletion (#4685)
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.na.write("Shopping.md", PLAN)
        self.a.sync()
        self.b.sync()
        self.na.remove("Plan.md")
        self.a.sync()
        rep = self.rep(self.b)
        self.assertEqual(rep["renamed"], [["Plan.md", "Shopping.md"]])
        self.assertEqual(sorted(self.nb.files()), ["Shopping.md"])
        self.assertEqual(self.nb.trashed(), [])

    def test_renamed_back_to_a_name_used_before_goes_without_a_copy_in_the_trash(self):
        # A → B → A: the old name has a tombstone here, and still counts as new (#4685)
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.na.rename("Plan.md", "Shopping.md")
        self.a.sync()
        self.b.sync()
        self.na.rename("Shopping.md", "Plan.md")
        self.a.sync()
        rep = self.rep(self.b)
        self.assertEqual(rep["renamed"], [["Shopping.md", "Plan.md"]])
        self.assertEqual(sorted(self.nb.files()), ["Plan.md"])
        self.assertEqual(self.nb.trashed(), [])

    def test_renamed_there_edited_here_edit_follows_the_name(self):
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.na.rename("Plan.md", "Shopping.md", "# Shopping\n\nBuy milk\n")      # notes rename: heading and name
        self.nb.write("Plan.md", PLAN + "and bread\n")                           # meanwhile, offline
        self.a.sync()
        rep = self.rep(self.b)
        self.assertEqual(rep["renamed"], [["Plan.md", "Shopping.md"]])
        self.assertEqual(self.nb.files(), {"Shopping.md": "# Shopping\n\nBuy milk\nand bread\n"})
        self.a.sync()
        self.assertEqual(self.na.files(), self.nb.files())
        self.assertEqual(self.on_hub(), ["Shopping.md"])

    def test_renamed_here_edited_there_edit_follows_the_name(self):
        self.na.write("Work/Plan.md", PLAN)
        self.join_both()
        self.na.write("Work/Plan.md", PLAN + "and bread\n")
        self.a.sync()
        self.nb.rename("Work/Plan.md", "Home/Plan.md")          # moved to another folder, before it heard of the edit
        rep = self.rep(self.b)
        self.assertEqual(rep["renamed"], [["Work/Plan.md", "Home/Plan.md"]])
        self.assertEqual(self.nb.files(), {"Home/Plan.md": PLAN + "and bread\n"})
        self.a.sync()
        self.assertEqual(self.na.files(), self.nb.files())
        self.assertEqual(self.on_hub(), ["Home/Plan.md"])

    def test_renamed_and_edited_there_edited_here_keeps_both(self):
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.na.rename("Plan.md", "Shopping.md", "# Shopping\n\nBuy oat milk\n")
        self.nb.write("Plan.md", PLAN + "and bread\n")
        self.a.sync()
        rep = self.rep(self.b)
        self.assertEqual(rep["renamed"], [])
        self.assertEqual(rep["revived"], ["Plan.md"])
        self.assertEqual(sorted(self.nb.files()), ["Plan.md", "Shopping.md"])
        self.a.sync()
        self.assertEqual(self.na.files(), self.nb.files())

    def test_deleted_elsewhere_goes_to_the_trash(self):
        self.na.write("Plan.md", PLAN)
        self.join_both()
        self.na.remove("Plan.md")
        self.a.sync()
        rep = self.rep(self.b)
        self.assertEqual(rep["deleted_here"], 1)
        self.assertEqual(self.nb.files(), {})
        self.assertEqual(self.nb.trashed(), ["Plan.md"])


class MemoryHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        hub = testhub.TestHub()
        return hub.url, hub.stop


if __name__ == "__main__":
    unittest.main()
