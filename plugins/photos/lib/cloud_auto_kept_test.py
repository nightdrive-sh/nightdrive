"""Photos Cloud's uploads by themselves, and what they do beside sending: they bring the photos kept on this computer, and hold many
deleted ones until the user has said"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import Stop, conf, remote, run, state  # noqa: E402
from cloud_auto_case import Auto  # noqa: E402
from cloud_case import Server  # noqa: E402


class Kept(Auto):
    def test_a_kept_photo_whose_fetch_was_cut_comes(self):
        self.begin()
        self.auto()
        with state.beside(self.id) as st:
            st.db.execute("UPDATE photos SET here = 0")
        (self.top / "a.jpg").unlink()
        conf.write(conf.states() / f"keep-{self.id}.json", {"a.jpg": ""})
        self.auto()
        self.assertTrue((self.top / "a.jpg").exists())

    def test_a_kept_photo_does_not_come_over_a_phones_network(self):
        Server(self)
        self.begin("box:")
        self.auto()
        self.only_there("a.jpg")
        conf.write(conf.states() / f"keep-{self.id}.json", {"a.jpg": ""})
        for n in range(2):
            self.add(f"{n}.jpg")
        real = remote.Remote.copy

        def copy(there, *args):
            real(there, *args)
            self.metered = True
        with mock.patch.object(run, "BATCH", 1), mock.patch.object(remote.Remote, "copy", copy):
            self.auto()
        self.assertFalse((self.top / "a.jpg").exists())
        self.metered = False
        self.auto()
        self.assertTrue((self.top / "a.jpg").exists())

    def test_a_kept_photo_that_is_damaged_there_is_told_of_once(self):
        self.begin()
        self.auto()
        self.only_there("a.jpg")
        conf.write(conf.states() / f"keep-{self.id}.json", {"a.jpg": ""})
        self.had.clear()
        (self.box / "a.jpg").write_bytes(b"rotten")
        with mock.patch.object(self, "assertSafe"):
            for _ in range(3):
                self.auto()
        self.assertEqual([(k, d["count"], d["lost"]) for k, d in self.said], [("mismatch", 1, 1)])
        self.assertEqual(self.photos("status")["wrong"], ["a.jpg"])
        self.assertEqual(self.photos("status")["not_come"], [])

    def test_a_kept_photo_that_cannot_come_says_why(self):
        self.begin()
        self.auto()
        self.only_there("a.jpg")
        conf.write(conf.states() / f"keep-{self.id}.json", {"a.jpg": ""})
        (self.top / "a.jpg").mkdir()
        self.auto()
        self.assertEqual([f["file"] for f in self.photos("status")["not_come"]], ["a.jpg"])
        (self.top / "a.jpg").rmdir()
        self.auto()
        self.assertTrue((self.top / "a.jpg").exists())
        self.assertEqual(self.photos("status")["not_come"], [])

    def test_a_kept_photo_that_is_missing_there_is_told_of(self):
        self.begin()
        self.auto()
        self.only_there("a.jpg")
        conf.write(conf.states() / f"keep-{self.id}.json", {"a.jpg": ""})
        self.had.clear()
        (self.box / "a.jpg").unlink()
        for _ in range(3):
            self.auto()
        self.assertEqual([(k, d["lost"]) for k, d in self.said], [("mismatch", 1)])
        got = self.photos("status")
        self.assertEqual((got["wrong"], got["not_come"]), (["a.jpg"], []))


class Deleted(Auto):
    def test_deleted_goes_for_those_that_were_asked_about(self):
        self.begin()
        for n in range(120):
            self.add(f"{'one' if n < 60 else 'two'}/{n}.jpg")
        self.auto()
        for n in range(60):
            (self.top / f"one/{n}.jpg").unlink()
        self.auto()
        key = self.photos("status")["held_key"]
        self.assertEqual(self.photos("upload", "--deleted", "--if-held", "")["trashed"], 0)
        for n in range(60, 120):
            (self.top / f"two/{n}.jpg").unlink()
        self.assertEqual(self.photos("upload", "--deleted", "--if-held", key)["trashed"], 0)
        got = self.photos("status")
        self.assertEqual(got["held"], 120)
        self.assertEqual(self.photos("upload", "--deleted", "--if-held", got["held_key"])["trashed"], 120)

    def test_the_count_asked_about_is_of_the_same_photos(self):
        """Also after a run that stopped halfway"""
        self.begin()
        for n in range(60):
            self.add(f"many/{n}.jpg")
        self.auto()
        for n in range(60):
            (self.top / f"many/{n}.jpg").unlink()
        self.add("new.jpg")
        with mock.patch.object(run.Run, "send", side_effect=Stop("held", "metered")):
            self.auto()
            got = self.photos("status")
            self.assertEqual(got["held"], 60)
            self.assertEqual(self.command("upload", "--deleted", "--if-held", got["held_key"])[0], 1)
        self.assertEqual(self.photos("status")["held"], 0)
        self.assertEqual(len(self.trashed()), 60)

    def test_many_gone_are_on_record_until_said(self):
        self.begin()
        for n in range(60):
            self.add(f"many/{n}.jpg")
        self.auto()
        for n in range(60):
            (self.top / f"many/{n}.jpg").unlink()
        self.auto()
        self.assertEqual(self.photos("status")["held"], 60)
        self.photos("upload", "--deleted")
        self.assertEqual(self.photos("status")["held"], 0)


if __name__ == "__main__":
    unittest.main()
