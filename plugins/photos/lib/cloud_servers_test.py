"""Photos Cloud on a server and in a bucket, by their own checksums, and one machine that writes"""
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import remote  # noqa: E402
from cloud_case import Bucket, Case, Server  # noqa: E402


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
