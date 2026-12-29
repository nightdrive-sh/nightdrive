"""Photos from iCloud that were here and aren't now, or can't be told: deleted, moved, on a disk that is away, another account's
(lib/icloud/fetch.py, here.py, ledger.py)"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from icloud import fetch, session  # noqa: E402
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


    def test_its_place_taken_by_another_of_the_same_name(self):
        for moved in (False, True):
            with self.subTest(moved=moved):
                name = f"IMG_{2 + moved}.HEIC"
                self.id = self.icloud.add(name)
                self.fetch()
                (self.top / "Norway").mkdir(exist_ok=True)
                if moved:
                    (self.top / MONTH / name).rename(self.top / "Norway" / name)
                else:
                    (self.top / MONTH / name).unlink()
                other = self.icloud.add(name)
                self.fetch()
                self.assertEqual(self.tree()[f"{MONTH}/{name}"], self.icloud.data[OWN, other, "original"])
                before = self.files()
                self.edit()
                self.assertEqual(set(self.files()) - set(before), {f"Norway/IMG_{2 + moved}_edited.heic"} if moved else set())


class Unread(Case):
    def test_a_disks_own_folder_that_is_closed_to_the_user(self):
        self.begin()
        (self.top / "lost+found").mkdir(mode=0)
        self.addCleanup((self.top / "lost+found").chmod, 0o700)
        self.icloud.add("IMG_1.HEIC")
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "library")          # the user's own may have photos
        with mock.patch("icloud.here.os.getuid", return_value=os.getuid() + 1):     # as root's
            self.assertEqual(self.fetch()["photos"], 1)

    def test_a_file_that_cant_be_read_may_be_the_photo(self):
        self.begin()
        self.icloud.add("IMG_1.HEIC", data=b"the same")
        self.add("mine.HEIC", b"the same")
        with mock.patch("icloud.here.names.checksum", side_effect=PermissionError(13, "Permission denied")):
            got = self.fetch()
        self.assertEqual((got["photos"], self.files()), (0, ["mine.HEIC"]))
        self.assertIn("mine.HEIC can't be read", got["failed"][0]["why"])
        self.assertEqual(self.fetch()["known"], 1)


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


    def test_away_in_the_middle_of_a_run(self):
        self.begin()
        first = self.icloud.add("first.HEIC", "2027-01-12 12:00")
        self.icloud.broken[first, "original"] = self.away
        got = self.fetch()
        self.assertEqual(([f["file"] for f in got["failed"]], self.files()), (["IMG_1.HEIC"], [f"{MONTH}/first.HEIC"]))

    def test_an_edit_of_one_that_is_there_waits_for_the_disk(self):
        self.begin()
        self.fetch()
        id = self.icloud.zones[OWN][0]["id"]
        self.icloud.put(id, "edited", HEIC, b"edited on the phone")
        self.away()
        self.assertEqual(len(self.fetch()["failed"]), 1)
        self.back()
        self.assertEqual(self.fetch()["photos"], 1)
        self.assertEqual((self.disk / "mine_edited.heic").read_bytes(), b"edited on the phone")


class Mount(Case):
    """A disk whose folder is there, empty, while it is away"""

    def setUp(self):
        super().setUp()
        self.on = {"Old"}
        patch = mock.patch("icloud.here.local.mounted", lambda _, d: d in self.on)
        patch.start()
        self.addCleanup(patch.stop)
        self.icloud.add("IMG_1.HEIC", "2026-02-01 12:00", data=b"copied there by hand")
        self.add("Old/mine.HEIC", b"copied there by hand")

    def away(self):
        self.on.clear()
        (self.top / "Old/mine.HEIC").unlink()

    def test_choosing_again_while_it_is_away_doesnt_forget_it(self):
        self.begin()
        self.fetch()
        self.away()
        self.photos("setup", "--all")
        got = self.fetch()
        self.assertEqual((got["photos"], len(got["failed"])), (0, 1))
        (self.top / "Old").rmdir()                              # out of use
        self.photos("setup", "--all")
        self.assertEqual(self.fetch()["photos"], 1)

    def test_a_first_run_cut_short_knows_it(self):
        self.begin("2026-01-01")
        self.icloud.broken["page"] = "network"
        self.fetch(ok=False)
        self.icloud.broken = {}
        self.away()
        self.assertEqual(self.fetch()["photos"], 0)

    def test_the_librarys_own_disk_going_meanwhile(self):
        self.on = {""}
        self.begin()
        self.icloud.broken[self.icloud.add("new.HEIC"), "original"] = self.on.clear
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "library")
        self.assertNotIn(f"{MONTH}/new.HEIC", self.files())
        for p in self.top.iterdir():
            fetch.shutil.rmtree(p)
        self.assertEqual(self.photos("setup", "--all", ok=False)["error"]["kind"], "library")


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

    def test_a_failed_one_from_before_the_day_chosen_since_is_forgotten(self):
        self.begin(None)
        self.icloud.broken[self.icloud.add("old.HEIC", "2020-01-01 12:00"), "original"] = "part"
        self.fetch()
        self.assertEqual(len(self.photos("status")["failed"]), 1)
        self.photos("setup", "--since", "2027-01-01")
        self.fetch()
        self.assertEqual(self.photos("status")["failed"], [])


if __name__ == "__main__":
    unittest.main()
