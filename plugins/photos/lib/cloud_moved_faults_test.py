"""Photos that are only in the cloud moved and deleted while something goes wrong: the network, a killed run, the
record lost. Each stays the one whole copy it was"""
import contextlib
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acts  # noqa: E402
import index  # noqa: E402
import library  # noqa: E402
from cloud import remote, run, state  # noqa: E402
from cloud_moved_case import BIN, Away  # noqa: E402
from cloud_room_case import data  # noqa: E402


class Breaks(Away):
    """An upload that something goes wrong in"""

    def begin_moves(self):
        self.move("A/0.jpg")
        self.act("trash", self.top / "A/1.jpg")

    def test_moves_that_break(self):
        for fault in ("move down", "move kill", "move kill-before", "moveto kill", "hashsum down", "hashsum kill", "lsjson down",
                      "lsjson kill 3", "lsjson down 4", "rcat down", "cat down 1"):
            with self.subTest(fault):
                self.setUp()
                self.begin_moves()
                self.act("move", "--to", self.top / "B", self.top / "A/2.jpg")
                if fault == "moveto kill":                  # a new name
                    self.shot(0, "A", b"x")
                    self.mine["A/0.jpg"] = data(0, b"x")
                    self.ask("sync")
                    self.move("A/0.jpg")
                    self.photos("upload")
                    self.act("move", "--back", self.top / "B/0.jpg", self.top / "A/9.jpg")
                self.fault.write_text(fault + "\n")
                self.run_photos("cloud", "upload", "--json")
                # The counted ones come where they are meant to: at the look before the first move, and at the one after the last
                if fault in ("lsjson kill 3", "lsjson down 4"):
                    self.assertFalse(self.fault.exists())
                    self.assertEqual([(self.box / f"{d}/0.jpg").exists() for d in "AB"], [fault == "lsjson kill 3", fault == "lsjson down 4"])
                self.assertSafe()
                self.assertWhole()
                self.fault.unlink(missing_ok=True)
                self.assertEqual(self.photos("verify", ok=not self.under_way())["mismatched"], 0)
                got = self.photos("fetch", self.top / "B/0.jpg" if fault != "moveto kill" else self.top / BIN / "1.jpg", changes=True)
                self.assertEqual(got["failed"], [])
                self.photos("upload")
                self.photos("upload")
                self.assertWhole()
                self.assertFollowed()

    def test_a_deletion_that_breaks(self):
        for fault in ("move down", "move kill", "move kill-before", "lsjson kill 2"):
            with self.subTest(fault):
                self.setUp()
                self.act("trash", self.top / "A/0.jpg")
                self.act("delete", "0.jpg")
                self.had = set(self.sent.values()) - {b for p, b in self.sent.items() if p.startswith(remote.CONTROL)}
                self.fault.write_text(fault + "\n")
                self.run_photos("cloud", "upload", "--json")
                if fault == "lsjson kill 2":            # it comes before the move to the trash
                    self.assertEqual((self.fault.exists(), (self.box / "A/0.jpg").exists()), (False, True))
                self.assertSafe()
                self.fault.unlink(missing_ok=True)
                self.photos("upload")
                self.assertEqual(self.trashed(), [("A/0.jpg", data(0))])
                self.assertFollowed()

    def test_a_move_that_cannot_be_read_back(self):
        self.move("A/0.jpg")
        with mock.patch.object(remote.Remote, "look", lambda there, wanted, *a: dict.fromkeys(wanted, remote.UNREAD)):
            got, _ = run.upload(library.DiskSource(self.top))
        self.assertIn("can't be read back", got["failed"][0]["why"])
        self.assertWhole()
        self.assertEqual(self.photos("verify")["failed"], [])
        self.assertFollowed()

    def test_a_record_that_cannot_be_written(self):
        """Nothing is half in the Trash, and a photo that is here goes all the same"""
        real = state.State.want
        source = library.DiskSource(self.top)

        def full(*args):
            real(*args)
            raise state.sqlite3.OperationalError("database or disk is full")
        with contextlib.closing(index.connect(source)) as db, mock.patch.object(state.State, "want", full):
            got = acts.put(db, source, ["A/0.jpg", "A/2.jpg"])
        self.assertEqual((got["done"], got["failed"][0]["file"]), ([["A/2.jpg", BIN + "2.jpg"]], "A/0.jpg"))
        self.assertEqual([p.name for p in (self.top / library.TRASH_INFO).iterdir()], ["2.jpg.json"])
        self.assertEqual(self.places(), {})
        self.record().write_bytes(b"broken")
        self.assertIn("rebuild", self.ask("trash", self.top / "A/1.jpg", ok=False)["failed"][0]["why"])

    # ── A record made again ──

    def test_made_again_in_between(self):
        self.begin_moves()
        self.photos("rebuild")
        self.assertEqual(self.timeline(), {"B/0.jpg": False, "A/2.jpg": True, "A/3.jpg": True})
        self.assertEqual(self.ask("trash")["photos"][0]["from"], "A/1.jpg")
        self.upload(moved=2)
        self.assertFollowed()

    def test_made_again_with_places_that_changed_hands(self):
        """A/2's place in the cloud is another's to have, and one that a killed run moved is where it was put"""
        self.move("A/1.jpg", to="C")
        self.act("move", "--back", self.top / "A/0.jpg", self.top / "A/1.jpg")
        self.photos("rebuild")
        self.assertEqual(self.places(), {"C/1.jpg": "A/1.jpg", "A/1.jpg": "A/0.jpg"})
        self.photos("upload")
        self.act("trash", self.top / "A/1.jpg")
        self.fault.write_text("move kill\n")
        self.run_photos("cloud", "upload")
        self.fault.unlink(missing_ok=True)
        self.photos("rebuild")
        self.assertEqual(self.ask("trash")["photos"][0]["from"], "A/1.jpg")
        self.photos("upload")
        self.assertFollowed()

    def test_a_copy_that_could_not_be_read_then(self):
        """A remote that moves by copying was cut, and what came couldn't be read back: it is the photo's own all the same"""
        self.move("A/0.jpg")
        real = remote.Remote.move

        def copy(there, pairs):
            real(there, pairs)
            shutil.copy(self.box / "B/0.jpg", self.box / "A/0.jpg")
        with mock.patch.object(remote.Remote, "move", copy), \
                mock.patch.object(remote.Remote, "look", lambda there, wanted, *a: dict.fromkeys(wanted, remote.UNREAD)):
            got, _ = run.upload(library.DiskSource(self.top))
        self.assertIn("can't be read", got["failed"][0]["why"])
        self.upload(moved=1)
        self.upload(trashed=1)
        self.assertFollowed()

    def test_made_again_from_nothing(self):
        """Where the user had put them is lost, and the photos aren't: they are where the cloud has them"""
        self.begin_moves()
        self.record().write_bytes(b"broken")
        self.photos("rebuild")
        self.mine = {f"A/{n}.jpg": data(n) for n in range(4)}
        self.assertWhole()
        self.photos("fetch", "--all", changes=True)
        self.assertEqual(self.here(), [0, 1, 2, 3])

    def test_made_again_after_a_deletion(self):
        """The old record may be older than what the user did since, so nothing is deleted by it"""
        self.act("trash", self.top / "A/0.jpg", self.top / "A/1.jpg")
        self.act("delete", "0.jpg")
        (self.top / library.TRASH_INFO / "1.jpg.json").unlink()
        self.photos("rebuild")
        self.assertEqual(set(self.timeline()), {f"A/{n}.jpg" for n in range(4)})
        self.assertEqual(self.places(), {})


if __name__ == "__main__":
    unittest.main()
