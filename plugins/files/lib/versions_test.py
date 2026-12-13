#!/usr/bin/env python3
"""Files' Previous versions (versions.py, #5042) against a real restic repository in a folder of a throwaway home:
a version beside the present one, in its place and back, a deleted file back, a look, Stop, and nothing lost when the
backup is out of reach. Run: .github/ci/check.py --test plugins/files/lib/versions_test.py"""
import json, os, shutil, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path

CLI = Path(__file__).resolve().parent / "cli.py"


@unittest.skipUnless(shutil.which("restic"), "restic isn't installed")
class Versions(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="files-versions-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home, self.repo = self.tmp / "home", self.tmp / "repo"
        (self.home / ".config/nightdrive").mkdir(parents=True)
        (self.home / ".config/nightdrive/backup.conf").write_text(
            f"repository = {self.repo}\npassword-cmd = echo t\npath = {self.home}\n")
        keep = {k: v for k, v in os.environ.items() if not k.startswith("XDG_") and k not in ("DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        (self.tmp / "run").mkdir(mode=0o700)
        self.env = dict(keep, HOME=str(self.home), XDG_RUNTIME_DIR=str(self.tmp / "run"))
        self.docs = self.home / "Docs"
        self.docs.mkdir()
        self.file = self.docs / "a b%41.txt"       # a "%" the wire has to carry
        self.file.write_text("then")
        self.restic("init")
        self.sid = json.loads(self.restic("backup", "--json", str(self.home)).splitlines()[-1])["snapshot_id"]
        self.file.write_text("now")

    def restic(self, *args):
        return subprocess.run(["restic", "-q", *args], check=True, capture_output=True, text=True,
                              env=dict(self.env, RESTIC_REPOSITORY=str(self.repo), RESTIC_PASSWORD="t")).stdout

    def cli(self, *args, ok=True):
        wire = [str(a).replace("%", "%25") for a in args]
        r = subprocess.run([sys.executable, CLI, "--wire", *wire], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode == 0, ok, r.stderr)
        return [json.loads(ln) for ln in r.stdout.splitlines()] if ok else r.stderr

    def names(self):
        return sorted(p.name for p in self.docs.iterdir())

    def trashed(self):
        d = self.home / ".local/share/Trash/files"
        return [p.read_text() for p in sorted(d.iterdir())] if d.is_dir() else []

    def test_the_versions_and_what_a_folder_had(self):
        out = self.cli("version-list", self.file)
        self.assertEqual([o["version"]["snapshot"] for o in out if "version" in o], [self.sid])
        self.file.unlink()
        entries = self.cli("version-contents", self.sid, self.docs)[-1]["entries"]
        self.assertEqual([(e["name"], e["here"]) for e in entries], [(self.file.name, False)])

    def test_beside_and_undone(self):
        d = self.cli("version-restore", self.sid, self.file)[-1]
        self.assertEqual(self.file.read_text(), "now")
        self.assertEqual(Path(d["made"][0]).read_text(), "then")
        self.assertNotEqual(d["made"][0], str(self.file))
        self.cli(*d["undo"])
        self.assertEqual(self.names(), [self.file.name])

    def test_in_its_place_and_undone(self):
        d = self.cli("version-restore", "--replace", self.sid, self.file)[-1]
        self.assertEqual((self.names(), self.file.read_text(), self.trashed()), ([self.file.name], "then", ["now"]))
        self.cli(*d["undo"])
        self.assertEqual((self.names(), self.file.read_text(), self.trashed()), ([self.file.name], "now", ["then"]))

    def test_an_undo_after_the_trash_was_emptied_keeps_the_version(self):
        d = self.cli("version-restore", "--replace", self.sid, self.file)[-1]
        self.cli("trash-empty")
        self.assertIn("isn't in the trash any more", self.cli(*d["undo"], ok=False))
        self.assertEqual(self.file.read_text(), "then")
        other = self.home / "Other" / self.file.name        # takes the same name in the trash
        other.parent.mkdir()
        other.write_text("other")
        self.cli("trash", "--", other)
        self.assertIn("isn't in the trash any more", self.cli(*d["undo"], ok=False))
        self.assertEqual((self.file.read_text(), other.exists(), self.trashed()), ("then", False, ["other"]))

    def test_through_a_linked_folder(self):
        link = self.home / "link"
        link.symlink_to(self.docs)
        out = self.cli("version-list", link / self.file.name)
        self.assertEqual(out[-1]["versions"], 1)
        self.assertEqual(self.cli("version-list", f"{link}/")[-1]["versions"], 1)
        d = self.cli("version-restore", "--replace", self.sid, link / self.file.name)[-1]
        self.assertEqual((d["made"], self.file.read_text()), ([str(link / self.file.name)], "then"))
        self.cli(*d["undo"])
        self.assertEqual(self.file.read_text(), "now")

    def test_a_deleted_one_goes_to_its_place(self):
        self.file.unlink()
        self.assertEqual(self.cli("version-restore", self.sid, self.file)[-1]["made"], [str(self.file)])
        self.assertEqual(self.file.read_text(), "then")

    def test_home_isnt_replaced(self):
        self.assertIn("Home can't go", self.cli("version-restore", "--replace", self.sid, self.home, ok=False))
        self.assertEqual(self.file.read_text(), "now")

    def test_out_of_reach_changes_nothing(self):
        self.repo.rename(self.tmp / "unplugged")
        for args in (["version-list", self.file], ["version-restore", "--replace", self.sid, self.file]):
            self.assertIn("can't be reached now", self.cli(*args, ok=False))
        self.assertEqual((self.names(), self.file.read_text(), self.trashed()), ([self.file.name], "now", []))

    def test_a_look_leaves_the_folder_as_it_is(self):
        d = self.cli("version-peek", self.sid, self.file, "--slot", "v1", "--long")[-1]
        self.assertEqual((d["text"], d["path"]), ("then", f"{self.sid}:{self.file}"))
        self.assertEqual(self.names(), [self.file.name])
        self.assertIn("Larger", self.cli("version-peek", self.sid, self.file, "--slot", "v1", "--size", 10**9, ok=False))
        self.cli("member-clean", "--slot", "v1")
        self.assertFalse(Path(d["file"]).exists())

    def test_stop(self):
        # A restic that never ends: the toast's Stop (SIGTERM) leaves the present file alone and no part behind
        slow = self.tmp / "slow"
        slow.mkdir()
        (slow / "restic").write_text('#!/bin/bash\ncase " $* " in *" restore "*) touch %s/on; exec sleep 60;; esac\nexec %s "$@"\n'
                                     % (slow, shutil.which("restic")))
        (slow / "restic").chmod(0o755)
        p = subprocess.Popen([sys.executable, CLI, "version-restore", "--replace", self.sid, self.file],
                             env=dict(self.env, PATH=f"{slow}:{self.env['PATH']}"), stdout=subprocess.PIPE, text=True)
        for _ in range(100):
            if (slow / "on").exists():
                break
            time.sleep(0.1)
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=15)
        self.assertTrue(json.loads(out.splitlines()[-1])["stopped"])
        self.assertEqual((self.names(), self.file.read_text(), self.trashed()), ([self.file.name], "now", []))


if __name__ == "__main__":
    unittest.main()
