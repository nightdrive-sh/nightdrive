"""Photos from iCloud: what comes, where it goes, and what is known to be here already (lib/icloud/fetch.py, here.py, names.py)"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import state  # noqa: E402
from icloud import fetch, names  # noqa: E402
from icloud_case import DAY, HEIC, JPEG, MOV, OWN, PNG, SHARED, Case, at  # noqa: E402


class New(Case):
    def test_a_new_photo_comes_once(self):
        self.begin()
        id = self.icloud.add("IMG_1.HEIC", "2027-01-10 12:00")
        got = self.fetch()
        self.assertEqual((got["photos"], got["known"], got["error"]), (1, 0, None))
        self.assertEqual(self.files(), ["iCloud/2027/01/IMG_1.HEIC"])
        st = os.stat(self.top / "iCloud/2027/01/IMG_1.HEIC")
        self.assertEqual((st.st_mtime, st.st_mode & 0o600), (at("2027-01-10 12:00"), 0o600))
        self.assertEqual(self.icloud.fetched(), [(id, "original")])
        self.assertEqual(self.fetch()["photos"], 0)
        self.assertEqual(self.icloud.fetched(), [])

    def test_names_as_the_earlier_ones_have(self):
        self.begin()
        self.icloud.add("IMG_1.HEIC", parts={"original": (HEIC, b"still"), "live": (MOV, b"moves"), "edited": (HEIC, b"turned"), "edited_live": (MOV, b"moves turned")})
        self.icloud.add("IMG_2.PNG", parts={"original": (PNG, b"shot"), "edited": (JPEG, b"cropped")})
        self.icloud.add("IMG_3.MOV", parts={"original": (MOV, b"film"), "edited": (MOV, b"cut")})
        self.icloud.add("IMG_4.DNG.JPG", parts={"original": (JPEG, b"both"), "raw": ("com.adobe.raw-image", b"raw")})
        self.fetch()
        self.assertEqual([f.removeprefix("iCloud/2027/01/") for f in self.files()], [
            "IMG_1.HEIC", "IMG_1.mov", "IMG_1_edited.heic", "IMG_1_edited.mov", "IMG_2.PNG", "IMG_2_edited.jpeg", "IMG_3.MOV", "IMG_3_edited.mov",
            "IMG_4.DNG.JPG", "IMG_4.DNG.dng"])

    def test_the_month_is_the_photos_own(self):
        self.begin("2026-12-01")
        self.icloud.add("NY.HEIC", "2027-01-01 03:30", offset=-5 * 3600)       # still New Year's Eve there
        self.icloud.add("HEL.HEIC", "2026-12-31 22:30", offset=2 * 3600)
        self.icloud.add("UTC.HEIC", "2026-12-31 23:59", offset=None)
        self.icloud.add("OLD.HEIC", "1969-07-20 20:17", "2027-01-02 12:00")
        self.fetch()
        self.assertEqual(self.files(), ["iCloud/1969/07/OLD.HEIC", "iCloud/2026/12/NY.HEIC", "iCloud/2026/12/UTC.HEIC", "iCloud/2027/01/HEL.HEIC"])
        self.assertEqual(os.stat(self.top / "iCloud/1969/07/OLD.HEIC").st_mtime, at("1969-07-20 20:17"))

    def test_by_when_it_was_added(self):
        self.begin("2027-01-05")
        self.icloud.add("before.HEIC", "2027-01-04 23:00")
        self.icloud.add("scan.HEIC", "1998-06-01 12:00", "2027-01-06 12:00")
        self.fetch()
        self.assertEqual(self.files(), ["iCloud/1998/06/scan.HEIC"])

    def test_the_shared_library_and_a_photo_moved_there(self):
        self.begin()
        self.icloud.add("IMG_1.HEIC", data=b"mine")
        self.fetch()
        self.icloud.add("IMG_1.HEIC", zone=SHARED, data=b"mine")               # another id there
        self.icloud.add("IMG_9.HEIC", zone=SHARED, data=b"ours")
        self.assertEqual(self.fetch()["photos"], 1)
        self.assertEqual(self.files(), ["iCloud/2027/01/IMG_1.HEIC", "iCloud/2027/01/IMG_9.HEIC"])

    def test_hidden_and_deleted_ones_stay(self):
        self.begin()
        self.icloud.add("a.HEIC", hidden=True)
        self.icloud.add("b.HEIC", deleted=True)
        self.assertEqual(self.fetch()["photos"], 0)
        self.assertEqual(self.files(), [])

    def test_a_name_leads_nowhere_else(self):
        self.begin()
        for n, name in enumerate(("../../../out.HEIC", "/etc/x.HEIC", ".hidden.HEIC", "a\nb.HEIC", "a\u201bb.HEIC", "....HEIC", "x" * 300 + ".HEIC")):
            self.icloud.add(name, data=b"%d" % n)
        self.assertEqual(self.fetch()["photos"], 7)
        self.assertEqual({os.path.dirname(f) for f in self.files()}, {"iCloud/2027/01"})
        self.assertFalse([f for f in self.files() if os.path.basename(f).startswith(".") or len(os.path.basename(f)) > 200])
        self.assertEqual([p.name for p in self.home.iterdir() if p.name == "out.HEIC"], [])


class Known(Case):
    def test_deleted_moved_and_trashed_here_dont_come_again(self):
        self.begin()
        for n in range(3):
            self.icloud.add(f"IMG_{n}.HEIC")
        self.fetch()
        month = self.top / "iCloud/2027/01"
        (month / "IMG_0.HEIC").unlink()
        (self.top / "Norway").mkdir()
        (month / "IMG_1.HEIC").rename(self.top / "Norway/fjord.HEIC")
        self.icloud.fetched()
        self.assertEqual(self.fetch()["photos"], 0)
        self.assertEqual(self.files(), ["Norway/fjord.HEIC", "iCloud/2027/01/IMG_2.HEIC"])

    def test_what_was_here_before_is_known(self):
        self.begin()
        taken, big = at("2027-01-10 12:00"), b"by its name, size and time, not read" * 40000
        self.icloud.add("IMG_1.HEIC", data=big)
        self.add("iCloud/2027/01/IMG_1.HEIC", big[:-1] + b"?", taken)
        self.icloud.add("IMG_2.HEIC", data=b"by its bytes")
        self.add("Norway/other.HEIC", b"by its bytes", 5)
        self.icloud.add("IMG_3.HEIC", data=b"a date was written into it since")
        self.add("iCloud/2027/01/IMG_3.HEIC", b"a date was written into it", taken)
        self.icloud.add("IMG_4.HEIC", parts={"original": (HEIC, b"deleted here"), "live": (MOV, b"its video")})
        self.add(".photos-trash/files/IMG_4.HEIC", b"deleted here", taken)
        self.icloud.add("IMG_5.HEIC", data=b"the same size!")
        self.add("iCloud/2027/01/IMG_6.HEIC", b"the same size?", taken)
        got = self.fetch()
        self.assertEqual((got["photos"], got["known"]), (1, 4))
        self.assertEqual(self.icloud.data[OWN, self.icloud.zones[OWN][4]["id"], "original"], self.tree()["iCloud/2027/01/IMG_5.HEIC"])
        self.assertEqual(sorted(self.rows().values()), ["dated", "fetched", "here", "here", "trash"])

    def test_only_in_photos_cloud(self):
        self.begin()
        self.icloud.add("IMG_1.HEIC", data=b"went to make room")
        self.icloud.add("IMG_2.HEIC", data=b"the name is taken")
        row = lambda size: mock.Mock(here=0, size=size, mtime=None)         # noqa: E731
        st = mock.MagicMock()
        st.__enter__.return_value.rows.return_value = {"iCloud/2027/01/IMG_1.HEIC": row(17), "iCloud/2027/01/IMG_2.HEIC": row(3)}
        st.__enter__.return_value.place = lambda p: p
        with mock.patch("icloud.here.cloud.get", return_value={"id": "x"}), mock.patch.object(state, "beside", return_value=st):
            got = self.fetch()
        self.assertEqual((got["photos"], got["known"]), (1, 1))
        self.assertEqual(self.files(), [f"iCloud/2027/01/IMG_2_{self.icloud.zones[OWN][1]['id'][:8]}.HEIC"])

    def test_another_photo_of_the_same_name(self):
        self.begin()
        self.add("iCloud/2027/01/IMG_1.HEIC", b"another", 5)
        self.add("iCloud/2027/01/img_2_edited.jpeg", b"another's edit", 5)
        a = self.icloud.add("IMG_1.HEIC", parts={"original": (HEIC, b"still"), "live": (MOV, b"moves")})
        b = self.icloud.add("IMG_2.HEIC")
        c = self.icloud.add("IMG_3.HEIC", "2027-01-10 12:00")
        d = self.icloud.add("IMG_3.HEIC", "2027-01-11 12:00")
        self.fetch()
        there = {f.removeprefix("iCloud/2027/01/") for f in self.files()}
        self.assertEqual(there, {"IMG_1.HEIC", "img_2_edited.jpeg", f"IMG_1_{a[:8]}.HEIC", f"IMG_1_{a[:8]}.mov", f"IMG_2_{b[:8]}.HEIC", "IMG_3.HEIC",
                                 f"IMG_3_{c[:8]}.HEIC"})
        self.assertNotEqual(c, d)

    def test_an_edit_on_the_phone(self):
        self.begin()
        id = self.icloud.add("IMG_1.HEIC")
        self.fetch()
        self.icloud.put(id, "edited", HEIC, b"first edit")
        self.assertEqual(self.fetch()["photos"], 1)
        self.icloud.put(id, "edited", HEIC, b"another edit")
        self.assertEqual(self.fetch()["photos"], 1)
        self.assertEqual(self.files(), [f"iCloud/2027/01/IMG_1{e}" for e in (".HEIC", "_edited.heic", "_edited_2.heic")])
        self.assertEqual(self.tree()["iCloud/2027/01/IMG_1_edited.heic"], b"first edit")
        self.assertEqual(self.fetch()["photos"], 0)

    def test_an_edit_goes_beside_an_original_found_elsewhere(self):
        self.begin()
        self.add("Norway/fjord.HEIC", b"still", 5)
        self.icloud.add("IMG_1.HEIC", parts={"original": (HEIC, b"still"), "edited": (HEIC, b"turned")})
        self.fetch()
        self.assertEqual(self.files(), ["Norway/fjord.HEIC", "Norway/fjord_edited.heic"])

    def test_two_of_one_name_and_one_second(self):
        self.begin()
        for n in range(3):
            self.icloud.add("IMG_1.HEIC", data=b"%d" % n * (2 << 20))
        self.assertEqual(self.fetch()["photos"], 3)
        self.assertEqual(len(self.files()), 3)


class Whole(Case):
    """How far down the list a run goes"""

    def test_an_edit_within_thirty_days_and_an_older_one_within_a_week(self):
        self.begin("2026-06-01")
        old, new = self.icloud.add("old.HEIC", "2026-11-01 12:00"), self.icloud.add("new.HEIC", "2027-01-01 12:00")
        self.fetch()
        for id in (old, new):
            self.icloud.put(id, "edited", HEIC, f"edited {id}".encode())
        self.icloud.fetched()
        self.fetch()
        self.assertEqual(self.icloud.fetched(), [(new, "edited")])
        self.now += 7 * DAY
        self.fetch()
        self.assertEqual(self.icloud.fetched(), [(old, "edited")])

    def test_a_photo_that_arrives_late_with_an_old_time(self):
        self.begin("2026-06-01")
        self.fetch()
        self.icloud.add("late.HEIC", "2026-11-01 12:00")
        self.now += 7 * DAY
        self.fetch()
        self.assertEqual(self.files(), ["iCloud/2026/11/late.HEIC"])

    def test_a_run_cut_short_goes_on_to_the_end(self):
        self.begin("2026-01-01")
        old = self.icloud.add("old.HEIC", "2026-02-01 12:00")
        self.icloud.add("new.HEIC")
        self.icloud.broken[old, "original"] = "full"
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "full")
        self.assertEqual(self.files(), ["iCloud/2027/01/new.HEIC"])
        self.icloud.broken = {}
        self.assertEqual(self.fetch()["photos"], 1)

    def test_a_list_that_moves_meanwhile(self):
        self.begin()
        for n in range(350):
            self.icloud.add(f"IMG_{n:03}.HEIC", f"2027-01-{1 + n // 30:02} {n % 24:02}:{n % 60:02}")
        first = sorted(self.icloud.zones[OWN], key=lambda p: -p["added"])
        changes = [lambda: [self.icloud.remove(p["id"]) for p in first[:60]], lambda: [self.icloud.add(f"new{n}.HEIC", "2027-01-14 12:00") for n in range(130)]]
        pages = [0]

        def page():
            pages[0] += 1
            if pages[0] in (2, 4):
                changes[pages[0] // 2 - 1]()
        self.icloud.broken["page"] = page
        self.fetch()
        self.icloud.broken = {}
        there = {os.path.basename(f) for f in self.files()}
        self.assertEqual({p["name"] for p in first} - there, set())
        self.fetch()
        self.assertEqual(len(self.files()), 350 + 130)

    def test_one_that_isnt_ready_is_gone_through_again_the_next_day(self):
        self.begin("2026-01-01")
        self.icloud.ready = False
        self.fetch()
        self.icloud.ready = True
        self.icloud.add("old.HEIC", "2026-02-01 12:00")
        self.assertEqual(self.fetch()["photos"], 0)
        self.now += DAY
        self.assertEqual(self.fetch()["photos"], 1)

    def test_an_earlier_day_brings_more(self):
        self.begin("2027-01-05")
        self.icloud.add("a.HEIC", "2026-02-01 12:00")
        self.assertEqual(self.fetch()["photos"], 0)
        self.photos("setup", "--all")
        self.assertEqual(self.fetch()["photos"], 1)


class Trouble(Case):
    def test_a_file_that_isnt_as_in_icloud(self):
        self.begin()
        id = self.icloud.add("IMG_1.HEIC")
        good = self.icloud.data[OWN, id, "original"]
        self.icloud.data[OWN, id, "original"] = good[:-1] + b"?"
        got = self.fetch()
        self.assertEqual((got["photos"], [f["file"] for f in got["failed"]]), (0, ["IMG_1.HEIC"]))
        self.assertEqual(len(self.icloud.fetched()), 2)         # tried again with a new address
        self.assertEqual(self.files(), [])
        self.assertEqual(self.photos("status")["failed"][0]["tries"], 1)
        self.icloud.data[OWN, id, "original"] = good
        self.assertEqual(self.fetch()["photos"], 1)
        self.assertEqual(self.photos("status")["failed"], [])

    def test_a_file_cut_short_leaves_nothing_and_comes_later(self):
        self.begin()
        a = self.icloud.add("IMG_1.HEIC", parts={"original": (HEIC, b"still"), "live": (MOV, b"moves")})
        self.icloud.add("IMG_2.HEIC")
        self.icloud.broken[a, "live"] = "network"
        self.fetch()
        self.assertEqual(self.files(), ["iCloud/2027/01/IMG_2.HEIC"])           # not a still without its video
        self.icloud.broken = {}
        self.fetch()
        self.assertEqual(len(self.files()), 3)

    def test_the_network_away_ends_it(self):
        self.begin()
        for n in range(5):
            self.icloud.broken[self.icloud.add(f"IMG_{n}.HEIC"), "original"] = "network"
        self.icloud.broken["count"] = "network"
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "network")
        self.assertEqual(len(self.icloud.fetched()), fetch.CUTS)

    def test_a_few_that_never_come_whole_dont_stop_the_rest(self):
        self.begin()
        for n in range(fetch.CUTS + 1):
            self.icloud.broken[self.icloud.add(f"bad{n}.HEIC", "2027-01-12 12:00"), "original"] = "network"
        self.icloud.add("old.HEIC", "2027-01-02 12:00")
        got = self.fetch()
        self.assertEqual((got["photos"], len(got["failed"]), self.files()), (1, fetch.CUTS + 1, ["iCloud/2027/01/old.HEIC"]))

    def test_killed_between_the_photos_place_and_the_ledger(self):
        self.begin()
        self.icloud.add("IMG_1.HEIC", parts={"original": (HEIC, b"still"), "live": (MOV, b"moves")})
        with mock.patch("icloud.ledger.Ledger.put", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.command("fetch")
        self.assertEqual(self.files(), ["iCloud/2027/01/IMG_1.HEIC"])
        self.assertEqual(self.fetch()["failed"], [])
        self.assertEqual(self.files(), ["iCloud/2027/01/IMG_1.HEIC", "iCloud/2027/01/IMG_1.mov"])
        self.assertEqual(sorted(self.rows().values()), ["fetched", "here"])

    def test_what_a_killed_run_left_goes(self):
        self.begin()
        self.add(f"{fetch.ASIDE}/x.part", b"half")
        self.photos("fetch")
        self.assertEqual(self.files(), [])

    def test_no_room(self):
        self.begin()
        self.icloud.add("IMG_1.HEIC")
        with mock.patch.object(fetch, "SPARE", 1 << 60):
            self.assertEqual(self.fetch(ok=False)["error"]["kind"], "full")
        self.assertEqual(self.icloud.fetched(), [])

    def test_a_ledger_that_is_gone_stops_it(self):
        self.begin()
        self.icloud.add("IMG_1.HEIC")
        self.fetch()
        ledger = next((self.home / ".local/state/nightdrive/photos").glob("icloud-*.db"))
        ledger.write_bytes(b"not a database, though it is long enough to be taken for one" * 20)
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "state")
        self.photos("setup", "--all", ok=False)                 # nor is it made again over the broken one
        ledger.unlink()
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "state")
        self.assertEqual(self.photos("status")["trouble"]["kind"], "state")

    def test_the_librarys_disk_away(self):
        with mock.patch("icloud.here.local.mounted", return_value=True):
            self.begin()
            self.icloud.add("IMG_1.HEIC")
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "library")
        self.assertEqual(self.icloud.fetched(), [])


class Dry(Case):
    def test_says_what_would_come_and_changes_nothing(self):
        self.signed_in()
        self.icloud.add("IMG_1.HEIC", parts={"original": (HEIC, b"still"), "live": (MOV, b"moves")})
        self.icloud.add("IMG_1.HEIC", zone=SHARED, parts={"original": (HEIC, b"still"), "live": (MOV, b"moves")})
        self.icloud.add("old.HEIC", "2026-01-10 12:00")
        got = self.fetch("--dry-run", "--since", "2027-01-01")
        self.assertEqual((got["photos"], got["bytes"], [f["file"] for f in got["files"]]), (1, 10, ["iCloud/2027/01/IMG_1.HEIC", "iCloud/2027/01/IMG_1.mov"]))
        self.assertEqual(self.fetch("--dry-run", "--all")["photos"], 2)
        self.assertEqual((self.files(), self.icloud.fetched(), self.photos("status")["setUp"]), ([], [], False))
        self.photos("setup", "--since", "2027-01-01")
        self.assertEqual(self.fetch("--dry-run")["photos"], 1)
        self.assertEqual(self.fetch()["photos"], 1)
        self.assertEqual(self.fetch("--dry-run")["photos"], 0)
        self.assertEqual(self.fetch("--dry-run", "--all")["photos"], 1)

    def test_needs_a_day_and_a_real_one(self):
        self.signed_in()
        self.assertEqual(self.fetch("--dry-run", ok=False)["error"]["kind"], "setup")
        for day in ("yesterday", "2027-02-30", "2099-01-01"):
            self.assertEqual(self.photos("setup", "--since", day, ok=False)["error"]["kind"], "setup")
        self.assertEqual(self.fetch(ok=False)["error"]["kind"], "setup")


class Names(unittest.TestCase):
    def test_the_checksum(self):
        self.assertTrue(names.countable("AQAAAAAAAAAAAAAAAAAAAAAAAAAA"))
        for other in ("", "AAAA", "AgAAAAAAAAAAAAAAAAAAAAAAAAAA", "not base64!"):
            self.assertFalse(names.countable(other), other)


if __name__ == "__main__":
    unittest.main()
