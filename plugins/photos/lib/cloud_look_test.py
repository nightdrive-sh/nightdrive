"""Photos Cloud's trash, verify, status, setup and rebuild, a server's own checksums, and one machine that writes"""
import datetime
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library  # noqa: E402
from cloud import conf, remote, run, state  # noqa: E402
from cloud_case import Bucket, Case, Server  # noqa: E402


class Trash(Case):
    def purge_on(self, day):
        """An upload on another day: what it purged"""
        at = datetime.datetime.fromisoformat(f"{day}T12:00:00+00:00").timestamp()
        with mock.patch.object(run, "now", lambda: at):
            got, stop = run.upload(library.DiskSource(self.top))
        self.assertIsNone(stop)
        return got["purged"]

    def begin(self):
        self.add("a.jpg")
        self.add("b.jpg")
        self.set_up()

    def test_stays_30_days(self):
        self.begin()
        self.purge_on("2027-01-01")
        (self.top / "a.jpg").unlink()
        for day in (*(f"2027-01-{d:02}" for d in range(2, 32, 4)), "2027-02-01"):
            self.assertEqual(self.purge_on(day), 0, day)
            self.assertEqual(len(self.trashed()), 1)
        self.assertEqual(self.purge_on("2027-02-02"), 1)
        self.assertEqual(self.trashed(), [])
        self.assertIn("b.jpg", self.cloud())

    def test_what_has_not_come_since_is_kept(self):
        """The version before an edit is the cloud's only one for as long as the new one can't go"""
        self.begin()
        self.purge_on("2027-01-01")
        self.add("a.jpg", b"edited")
        with mock.patch.object(remote.Remote, "copy", lambda *_: None):
            for day in ("2027-01-02", "2027-01-09", "2027-01-16", "2027-01-23", "2027-01-30", "2027-02-06", "2027-02-13"):
                self.assertEqual(self.purge_on(day), 0, day)
        self.assertEqual(len(self.trashed()), 1)
        self.assertEqual(self.purge_on("2027-02-14"), 1)
        self.assertMirrored()

    def test_a_day_that_cannot_be_deleted(self):
        self.begin()
        self.purge_on("2027-01-01")
        (self.top / "a.jpg").unlink()
        for d in (2, 9, 16, 23, 30):
            self.purge_on(f"2027-01-{d:02}")
        with mock.patch.object(remote.Remote, "drop_day", return_value=False):
            self.purge_on("2027-02-06")
        self.assertIn("trash/2027-01-02", self.photos("status")["problems"][0]["file"])

    def test_a_clock_gone_wrong(self):
        self.begin()
        self.purge_on("1970-01-02")                 # a flat battery, before the record knows any other day
        (self.top / "a.jpg").unlink()
        self.purge_on("1970-01-03")
        for day in ("2027-01-01", "2027-01-02", "2037-01-01", "2027-01-03", "2027-01-04"):
            self.assertEqual(self.purge_on(day), 0, day)
        self.assertEqual(len(self.trashed()), 1)


class Looking(Case):
    def test_verify_finds_what_is_wrong(self):
        for n in ("good", "gone", "rotten"):
            self.add(f"{n}.jpg")
        self.set_up()
        self.photos("upload")
        self.assertEqual(self.photos("verify")["failed"], [])
        self.had.clear()                            # it is the cloud itself that loses these
        (self.box / "gone.jpg").unlink()
        rotten = (self.box / "rotten.jpg").read_bytes()
        (self.box / "rotten.jpg").write_bytes(rotten[:-1] + b"!")       # the same size
        for more in ((), ("--download",)):
            got = self.photos("verify", *more, ok=False)
            self.assertEqual(got["error"]["kind"], "mismatch")
        self.assertEqual([f["file"] for f in got["failed"]], ["rotten.jpg"])
        self.assertEqual(self.photos("status")["wrong"], ["rotten.jpg"])
        self.assertEqual(self.photos("upload")["uploaded"], 2)
        self.assertMirrored()
        self.assertEqual(len(self.trashed()), 1)

    def test_a_verify_that_could_not_read_all_is_not_a_whole_one(self):
        for n in "abc":
            self.add(f"{n}.jpg")
        self.set_up()
        self.photos("upload")
        (self.box / "b.jpg").chmod(0)
        with mock.patch.object(self, "assertSafe"):         # which reads them all too
            self.assertEqual(self.photos("verify", ok=False)["error"]["kind"], "unread")
            self.photos("upload")
            got = self.photos("status")
            self.assertEqual((got["verified"], got["ended"]["kind"]), (None, "unread"))
            self.assertIn("read back", self.photos("free", "on", ok=False)["error"]["text"])
            # Nor is it by an upload that goes ill and another that goes well
            self.box.rename(self.home / "away")
            self.add("d.jpg")
            self.photos("upload", ok=False)
            (self.home / "away").rename(self.box)
            self.photos("upload")
            self.assertEqual(self.photos("status")["ended"]["kind"], "unread")
        (self.box / "b.jpg").chmod(0o644)
        self.photos("verify")
        got = self.photos("status")
        self.assertTrue(got["verified"])
        self.assertIsNone(got["ended"])

    def test_a_verify_before_all_sent_is_read_back_is_not_a_whole_one(self):
        self.add("a.jpg")
        self.set_up()
        self.photos("upload")
        with state.beside(conf.get(str(self.top))["id"]) as st:
            st.db.execute("UPDATE photos SET state = 'sending'")
        self.assertEqual(self.photos("verify", ok=False)["error"]["kind"], "unread")
        self.assertIsNone(self.photos("status")["verified"])
        self.photos("upload")
        self.photos("verify")
        self.assertTrue(self.photos("status")["verified"])

    def test_status(self):
        self.assertEqual(self.photos("status"), {"remote": None})
        self.add("a.jpg", b"12345")
        self.set_up()
        got = self.photos("status")
        self.assertEqual((got["cloud"]["count"], got["waiting"]), (0, {"count": 1, "bytes": 5}))
        self.photos("upload")
        (self.top / "a.jpg").unlink()
        got = self.photos("status")
        self.assertEqual((got["cloud"]["count"], got["waiting"]["count"], got["gone"]), (1, 0, 1))
        self.assertIn("Gone from here", self.run_photos("cloud").stdout)

    def test_rebuild_after_the_record_is_lost(self):
        for n in "abc":
            self.add(f"{n}.jpg")
        self.set_up()
        self.photos("upload")
        self.record().unlink()
        (self.top / "a.jpg").unlink()
        self.add("b.jpg", b"changed")
        got = self.photos("rebuild")
        self.assertEqual((got["both"], got["only_cloud"], len(got["failed"])), (1, 2, 1))          # a, and the version of b
        got = self.photos("upload")
        # What went while there was no record is kept, and so is the version of b that nobody knows
        self.assertEqual((got["trashed"], got["uploaded"], [f["file"] for f in got["failed"]]), (0, 0, ["b.jpg"]))
        self.assertEqual(len(self.cloud()), 3)
        self.add("a.jpg", b"another a")             # nor does another photo of the name take its place
        self.assertEqual(len(self.photos("upload")["failed"]), 2)

    def test_setup(self):
        self.add("a.jpg")
        for bad in ("nocolon", "nosuch:x", self.top / "in", self.home):
            self.assertTrue(self.photos("setup", bad, ok=False)["error"])
        self.assertIsNone(self.photos("status")["remote"])
        self.set_up(self.home / "typo")
        self.set_up()                               # nothing was sent there yet
        self.photos("upload")
        self.assertEqual(self.photos("setup", self.home / "other", ok=False)["error"]["kind"], "setup")
        self.set_up()                               # the same again is no harm
        self.assertEqual(self.photos("upload")["uploaded"], 0)

    def test_the_same_cloud_away_or_at_another_address(self):
        self.add("a.jpg")
        self.set_up()
        self.photos("upload")
        away = self.home / "away"
        self.box.rename(away)
        self.box.mkdir()                            # its disk isn't mounted
        self.had.clear()
        got = json.loads(self.run_photos("cloud", "setup", self.box, "--json").stdout)
        self.assertEqual((got["error"]["kind"], list(self.box.iterdir())), ("setup", []))
        self.box = away
        self.set_up()
        self.assertEqual(self.photos("upload")["uploaded"], 0)

    def test_what_is_full_is_not_told_from_a_name(self):
        there = remote.Remote("/box")
        for full, err in ((False, "Storage/full size/a.jpg: Failed to copy: mkdir /box/Storage/full size: permission denied"),
                          (False, "a.jpg: Failed to copy: googleapi: Error 403: Quota exceeded for quota metric 'Queries'"),
                          (True, "a.jpg: Failed to copy: write /box/a.jpg: no space left on device"),
                          (True, "a.jpg: Failed to copy: googleapi: Error 403: The user's Drive storage quota has been exceeded")):
            there._did(1, f"2026/12/23 20:00:00 ERROR : {err}\n", ["Storage/full size/a.jpg", "a.jpg"])
            self.assertEqual(there.full, full, err)

    def test_a_cloud_inside_a_linked_folder(self):
        (self.home / "disk").mkdir()
        (self.top / "Disk").symlink_to(self.home / "disk")
        self.assertEqual(self.photos("setup", self.home / "disk/box", ok=False)["error"]["kind"], "setup")
        (self.top / "Disk").unlink()
        self.photos("setup", self.home / "disk/box")
        (self.top / "Disk").symlink_to(self.home / "disk")      # linked in later
        self.add("a.jpg")
        self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "setup")

    def test_another_library_does_not_get_this_ones_cloud(self):
        self.add("IMG_1.jpg")
        self.set_up()
        self.photos("upload")
        first, self.top = self.top, self.home / "Other"
        self.add("IMG_1.jpg", b"another one")
        os.environ["PHOTOS_DIR"] = str(self.top)
        got = json.loads(self.run_photos("cloud", "setup", self.box, "--json").stdout)
        self.assertEqual(got["error"]["kind"], "setup")
        self.assertEqual(json.loads(self.run_photos("cloud", "--json").stdout), {"remote": None})
        # The same library at another place, when the user says so
        shutil.rmtree(self.top)
        first.rename(self.top)
        self.photos("setup", self.box, "--moved")
        self.assertEqual(self.photos("upload")["uploaded"], 0)

    def test_what_is_there_from_before(self):
        self.add("same.jpg", b"same")
        self.add("other.jpg", b"mine")
        self.box.mkdir()
        (self.box / "same.jpg").write_bytes(b"same")
        (self.box / "other.jpg").write_bytes(b"theirs")
        (self.box / "stranger.jpg").write_bytes(b"stranger")
        self.had |= {b"theirs", b"stranger"}
        self.set_up()
        got = self.photos("upload")
        self.assertEqual([f["file"] for f in got["failed"]], ["other.jpg"])
        self.assertEqual(self.rows()["same.jpg"][0], "verified")
        self.assertEqual(self.cloud()["other.jpg"], b"theirs")
        self.assertIn("stranger.jpg", self.cloud())


class Sftp(Case):
    def test_a_server_that_counts_checksums(self):
        Server(self)
        self.add("Norway/a.jpg")
        self.add("Norway/ä b'c.jpg")
        self.set_up("box:")
        self.assertEqual(self.photos("upload")["uploaded"], 2)
        (self.top / "Norway").rename(self.top / "Norge")
        self.assertEqual(self.photos("upload")["moved"], 2)
        (self.top / "Norge/a.jpg").unlink()
        self.assertEqual(self.photos("upload")["trashed"], 1)
        self.assertEqual(self.photos("verify")["checked"], 1)
        self.assertEqual(self.photos("verify", "--download")["checked"], 1)
        self.assertMirrored()


    def test_a_slow_checksum_is_waited_for(self):
        """The server is silent while it counts; one that can't count at all has the photo read back whole"""
        Server(self, more="md5sum_command = none\nsha1sum_command = none\nsha256sum_command = none\nshell_type = none\n")
        self.add("a.jpg")
        self.set_up("box:")
        self.assertEqual(self.photos("upload")["uploaded"], 1)
        there = remote.Remote("/nowhere")
        with mock.patch.object(there, "_rclone", return_value=(1, "", "")) as asked, \
                mock.patch.object(there, "sizes", return_value={}), mock.patch.object(there, "kinds", return_value=["md5"]):
            there.look({"big.mov": (["md5"], 9_000_000_000)})
        self.assertIn("--timeout=960s", asked.call_args.args)


class S3(Case):
    def begin(self, name):
        Bucket(self)
        self.add("A/a.jpg")
        self.add("A/b.jpg")
        self.add("A/" + "x" * 200 + ".jpg")
        self.set_up(name)

    def go_round(self):
        (self.top / "A").rename(self.top / "B")
        (self.top / "B/a.jpg").unlink()
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], got["trashed"]), (0, 1))
        self.assertEqual(self.photos("verify")["checked"], got["moved"])
        return got["moved"]

    def test_a_bucket(self):
        self.begin("s3:bucket/lib")
        self.assertEqual(self.photos("upload")["uploaded"], 3)
        self.assertEqual(self.go_round(), 2)
        self.assertMirrored()

    def test_an_encrypted_one(self):
        """It has no checksums, and its names are longer than ours: one that is too long is named, the others go"""
        self.begin("secret:")
        self.assertSafe = lambda: None          # what is there isn't to be read from here
        got = self.photos("upload")
        self.assertGreaterEqual(got["uploaded"], 2)
        self.assertEqual(got["uploaded"] + len(got["failed"]), 3)
        self.assertEqual(self.go_round(), got["uploaded"] - 1)


class Machines(Case):
    def test_one_writes(self):
        self.add("a.jpg")
        self.set_up()
        self.photos("upload")
        p = self.box / ".nightdrive-cloud/library.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "machine": "another", "host": "desk"}))
        self.add("b.jpg")
        self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "writer")
        self.assertTrue(self.photos("setup", self.box)["reads"])       # set up again, it only looks (cloud_browse_test)
        self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "writer")
        self.assertEqual(set(self.cloud()), {"a.jpg"})
        # That one is broken for good
        self.assertFalse(self.photos("setup", self.box, "--take-over")["record"])
        self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "state")        # what that one did there isn't on record
        self.photos("rebuild")
        self.assertTrue(self.photos("setup", self.box)["record"])
        self.assertEqual(self.photos("upload")["uploaded"], 1)
        self.assertEqual(json.loads(p.read_text())["machine"], "another")

    def test_a_new_computer_takes_over(self):
        self.add("a.jpg")
        self.add("b.jpg")
        self.set_up()
        self.photos("upload")
        for f in (self.record(), Path(self.home, ".config/nightdrive/photos-cloud.json"), self.top / "a.jpg"):
            f.unlink()
        p = self.box / ".nightdrive-cloud/library.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "machine": "another", "host": "old"}))
        self.assertFalse(self.photos("setup", self.box, "--take-over")["record"])
        self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "state")
        self.assertEqual(self.photos("rebuild")["only_cloud"], 1)
        self.assertEqual(self.photos("upload")["trashed"], 0)
        self.assertEqual(set(self.cloud()), {"a.jpg", "b.jpg"})

    def test_an_old_record_brought_back(self):
        self.add("a.jpg")
        self.set_up()
        self.photos("upload")
        old = self.home / "backup.db"
        shutil.copy(self.record(), old)
        self.add("b.jpg")
        self.photos("upload")
        shutil.copy(old, self.record())
        (self.top / "a.jpg").unlink()
        self.assertEqual(self.photos("upload", ok=False)["error"]["kind"], "state")
        self.assertEqual(self.photos("verify", ok=False)["error"]["kind"], "state")
        self.assertIn("a.jpg", self.cloud())
        self.photos("rebuild")
        self.photos("upload")


if __name__ == "__main__":
    unittest.main()
