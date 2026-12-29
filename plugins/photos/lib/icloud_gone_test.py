"""Photos from iCloud that were here and aren't now, or can't be told: deleted, moved, on a disk that is away, another account's
(lib/icloud/fetch.py, here.py, ledger.py)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from icloud import session  # noqa: E402
from icloud_case import DAY, HEIC, OWN, Case  # noqa: E402

MONTH = "iCloud/2027/01"


class Edited(Case):
    """A photo edited on the phone after something was done to it here"""

    def setUp(self):
        super().setUp()
        self.begin()
        self.id = self.icloud.add("IMG_1.HEIC")
        self.fetch()
        self.here = self.top / MONTH / "IMG_1.HEIC"
        self.trash = self.top / ".photos-trash/files/IMG_1.HEIC"

    def edit(self):
        self.icloud.put(self.id, "edited", HEIC, b"edited on the phone")
        return self.fetch()

    def test_one_deleted_here_stays_away(self):
        self.here.unlink()
        self.assertEqual(self.edit()["photos"], 0)
        self.assertEqual(self.files(), [])

    def test_one_in_the_trash_gets_it_once_it_is_back(self):
        self.trash.parent.mkdir(parents=True)
        self.here.rename(self.trash)
        self.assertEqual(self.edit()["photos"], 0)
        self.trash.rename(self.here)
        self.assertEqual(self.fetch()["photos"], 1)
        self.assertEqual(self.files(), [f"{MONTH}/IMG_1.HEIC", f"{MONTH}/IMG_1_edited.heic"])

    def test_a_moved_one_gets_it_beside_itself(self):
        (self.top / "Norway").mkdir()
        self.here.rename(self.top / "Norway/fjord.HEIC")
        self.assertEqual(self.edit()["photos"], 1)
        self.assertEqual(self.files(), ["Norway/fjord.HEIC", "Norway/fjord_edited.heic"])


class Disk(Case):
    """A folder linked in from another disk"""

    def setUp(self):
        super().setUp()
        self.disk = self.home / "disk"
        self.disk.mkdir()
        (self.top / "Old").symlink_to(self.disk)
        self.icloud.add("IMG_1.HEIC", data=b"copied there by hand")
        (self.disk / "mine.HEIC").write_bytes(b"copied there by hand")

    def away(self):
        self.disk.rename(self.home / "unplugged")

    def back(self):
        (self.home / "unplugged").rename(self.disk)

    def test_away_from_the_first_nothing_comes(self):
        self.away()
        self.begin()
        got = self.fetch(ok=False)
        self.assertEqual(got["error"]["kind"], "library")
        self.assertIn("Old", got["error"]["text"])
        self.back()
        self.assertEqual((self.fetch()["known"], self.icloud.fetched()), (1, []))

    def test_away_later_only_what_was_added_since_comes(self):
        self.begin()
        self.fetch()
        self.icloud.add("late.HEIC", "2027-01-12 12:00", data=b"it too, before iCloud had it")
        (self.disk / "late.HEIC").write_bytes(b"it too, before iCloud had it")
        self.away()
        self.now += DAY
        self.icloud.add("new.HEIC", "2027-01-16 11:00")
        self.icloud.fetched()
        got = self.fetch()
        self.assertEqual((got["photos"], [f["file"] for f in got["failed"]]), (1, ["late.HEIC"]))
        self.assertEqual(self.files(), [f"{MONTH}/new.HEIC"])
        self.back()
        got = self.fetch()
        self.assertEqual((got["photos"], got["known"], got["failed"], self.photos("status")["failed"]), (0, 1, [], []))


class Others(Case):
    def test_another_account_is_gone_through_from_the_beginning(self):
        self.begin("2026-01-01")
        self.icloud.add("new.HEIC")
        self.fetch()
        self.icloud.zones[OWN].clear()
        self.icloud.add("theirs.HEIC", "2026-03-01 12:00")
        self.assertEqual(self.fetch()["photos"], 0)             # the same account: older than the window, till the week is over
        (session.folder() / "account").write_text("other@example.com")
        self.assertEqual(self.fetch("--dry-run")["photos"], 1)
        self.assertEqual(self.fetch()["photos"], 1)

    def test_a_failed_one_deleted_from_icloud_is_forgotten(self):
        self.begin()
        a, b = self.icloud.add("IMG_1.HEIC"), self.icloud.add("IMG_2.HEIC", zone="SharedSync-1")
        self.icloud.broken = {(a, "original"): "part", (b, "original"): "part"}
        self.fetch()
        self.assertEqual(len(self.photos("status")["failed"]), 2)
        self.icloud.remove(a)
        del self.icloud.zones["SharedSync-1"]                   # and the library it was in has been left
        self.fetch()
        self.assertEqual(self.photos("status")["failed"], [])


if __name__ == "__main__":
    unittest.main()
