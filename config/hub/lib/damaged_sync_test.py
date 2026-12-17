"""A file whose newest content the Hub lost (#4916): a computer that has the same content sends it again, one with an
edit or deletion on an older version makes it over the lost one, and one with nothing newer keeps its own and says
so (sync_damaged.py).

    .github/ci/check.py --test config/hub/lib/damaged_sync_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import sync_damaged  # noqa: E402
import testhub  # noqa: E402
from notes_sync_test import Notes  # noqa: E402

V1, V2 = "# Plan\n", "# Plan\n\nSecond.\n"


class DamagedSyncTest(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.na, self.nb = Notes(self.a), Notes(self.b)
        self.na.write("Plan.md", V1)
        self.a.run("join", self.hub.url)
        self.b.run("join", self.hub.url)

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.hub.stop()

    def notes(self, rep):
        return rep["collections"]["notes"]

    def lost(self):
        return bool(self.hub.mem.files[("notes", "Plan.md")].get("lost"))

    def newer_on_a_lost(self):
        """a wrote V2 and b hasn't seen it; then the Hub lost V2's content."""
        self.na.write("Plan.md", V2)
        self.a.sync()
        self.hub.mem.lose("notes", "Plan.md")

    def test_the_same_content_is_sent_again_by_a_computer_past_it(self):
        self.na.write("Plan.md", V2)
        self.a.sync()
        self.b.sync()
        self.hub.mem.lose("notes", "Plan.md")       # both agreed on V2 before: neither would send it
        rep = self.notes(self.b.sync())
        self.assertEqual((rep["mended"], rep["skipped"]), (["Plan.md"], {}))
        self.assertFalse(self.lost())
        self.assertEqual(self.notes(self.a.sync())["mended"], [])      # nothing left to send

    def test_a_computer_on_an_older_version_keeps_its_own_and_says_so(self):
        self.newer_on_a_lost()
        rep = self.notes(self.b.sync())         # the read was a damaged skip, held, each time
        self.assertEqual(rep["skipped"], {"Plan.md": sync_damaged.LOST})
        self.assertEqual(self.nb.read("Plan.md"), V1)
        self.assertEqual(self.notes(self.a.sync())["mended"], ["Plan.md"])
        self.assertEqual(self.notes(self.b.sync())["skipped"], {})
        self.assertEqual(self.nb.read("Plan.md"), V2)

    def test_an_edit_on_an_older_version_goes_over_the_lost_one(self):
        self.newer_on_a_lost()
        self.nb.write("Plan.md", "# Plan\n\nFrom b.\n")
        rep = self.notes(self.b.sync())         # a 500 on its 409 before: stuck for good
        self.assertEqual((rep["skipped"], rep["sent"]), ({}, 1))
        self.assertEqual(self.hub.live("notes")["Plan.md"], b"# Plan\n\nFrom b.\n")
        self.assertFalse(self.lost())

    def test_a_deletion_on_an_older_version_goes_on_the_lost_one(self):
        self.newer_on_a_lost()
        self.nb.remove("Plan.md")
        rep = self.notes(self.b.sync())
        self.assertEqual((rep["skipped"], rep["deleted_there"]), ({}, 1))
        self.assertNotIn("Plan.md", self.hub.live("notes"))

    def test_the_last_copy_of_a_lost_version_is_kept_when_an_edit_goes_over_it(self):
        self.newer_on_a_lost()
        self.nb.write("Plan.md", "# Plan\n\nFrom b.\n")
        self.b.sync()                           # before a could send V2 again
        rep = self.notes(self.a.sync())
        self.assertEqual(rep["kept_both"], ["Plan.md"])
        self.assertEqual(self.na.read("Plan.md"), "# Plan\n\nFrom b.\n")
        copies = [f for f in self.na.files() if f != "Plan.md"]       # Notes keeps it as a note of its own
        self.assertEqual(len(copies), 1)
        self.assertIn("Second.", self.na.read(copies[0]))
        self.b.sync()
        self.assertEqual(self.nb.read(copies[0]), self.na.read(copies[0]))     # and sends it

    def test_the_last_copy_of_a_lost_version_comes_back_over_a_deletion(self):
        self.newer_on_a_lost()
        self.nb.remove("Plan.md")
        self.b.sync()
        rep = self.notes(self.a.sync())
        self.assertEqual((rep["revived"], rep["deleted_here"]), (["Plan.md"], 0))
        self.assertEqual(self.na.read("Plan.md"), V2)
        self.assertEqual(self.hub.live("notes")["Plan.md"], V2.encode())

    def test_a_plain_update_after_it_is_taken_as_usual(self):
        self.newer_on_a_lost()
        self.nb.write("Plan.md", "# Plan\n\nFrom b.\n")
        self.b.sync()
        self.a.sync()
        self.nb.write("Plan.md", "# Plan\n\nAgain.\n")
        self.b.sync()
        self.assertEqual(self.notes(self.a.sync())["kept_both"], [])
        self.assertEqual(self.na.read("Plan.md"), "# Plan\n\nAgain.\n")

    def test_a_big_file_is_sent_again_in_pieces(self):
        big = "x" * (sync_damaged.sync_big.transfer.BIG + 10)
        self.na.write("Big.md", big)
        self.a.sync()
        self.b.sync()
        self.hub.mem.lose("notes", "Big.md")
        self.assertEqual(self.notes(self.b.sync())["mended"], ["Big.md"])
        self.assertFalse(self.hub.mem.files[("notes", "Big.md")].get("lost"))


if __name__ == "__main__":
    unittest.main()
