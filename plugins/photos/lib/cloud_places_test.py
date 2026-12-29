"""Photos Cloud's places: rclone's remotes, and one made for a Storage Box, on rclone's own SFTP server"""
import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import Stop, places  # noqa: E402
from cloud_case import Case, Server  # noqa: E402


class Places(Case):
    def server(self):
        s = Server(self)
        self.conf = self.home / ".config/rclone/rclone.conf"
        self.conf.unlink()
        return f"127.0.0.1:{s.port}", s

    def make(self, password="word", host=None, ok=True):
        r = subprocess.run([str(Path(__file__).resolve().parents[1] / "bin/photos"), "cloud", "storage-box", "me", "--host", host, "--json"],
                           input=f"{password}\n", capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_makes_a_remote_that_works(self):
        host, _ = self.server()
        self.conf.write_text("[storagebox]\ntype = memory\n")
        self.conf.chmod(0o640)
        self.assertEqual(self.make(host=host), {"remote": "storagebox2:"})
        self.assertIn("[storagebox]\ntype = memory\n", self.conf.read_text())
        self.assertNotIn("word\n", self.conf.read_text())
        self.assertEqual(stat.S_IMODE(self.conf.stat().st_mode), 0o640)
        self.assertEqual(self.photos("remotes")["remotes"], [{"name": "storagebox", "type": "memory"}, {"name": "storagebox2", "type": "sftp"}])
        self.add("a.jpg")
        self.photos("setup", "storagebox2:Photos")
        self.box = self.box / "Photos"
        self.photos("upload")
        self.assertTrue((self.box / "a.jpg").exists())

    def test_what_a_remote_is(self):
        conf = self.home / "rclone.conf"
        self.enterContext(mock.patch.dict(os.environ, RCLONE_CONFIG=str(conf)))
        conf.write_text("[a]\ntype = sftp\nhost = u1.your-storagebox.de\n[b]\ntype = drive\n[b]\ntype = s3\n%odd = %(\n")
        self.assertEqual([places.kind(x) for x in ("a:Library", "b:", "c:x", "/mnt/a")], ["storagebox", "s3", "", ""])
        # Nothing but words depend on it: one that can't be read says nothing
        for text in (b"RCLONE_ENCRYPT_V0:\nabc", b"\xff\xfe", b"key = 1\n"):
            conf.write_bytes(text)
            self.assertEqual(places.kind("a:Library"), "")
        conf.unlink()
        self.assertEqual(places.kind("a:Library"), "")

    def test_the_same_box_again_is_the_same_remote(self):
        host, _ = self.server()
        self.conf.write_text("[before]\ntype = memory\n")
        self.make(host=host)
        self.photos("setup", "storagebox:Photos")
        self.box = self.box / "Photos"
        self.add("a.jpg")
        self.photos("upload")               # rclone adds what it finds out of the server
        self.assertIn("shell_type", self.conf.read_text())
        self.conf.write_text(self.conf.read_text() + "# mine\n\n[after]\ntype = memory\n")
        old = self.conf.read_text()
        self.assertEqual(self.make(host=host), {"remote": "storagebox:"})
        new = self.conf.read_text()
        self.assertNotEqual(new, old)               # rclone hides a password another way each time
        without = lambda text: [x for x in text.splitlines() if not x.startswith("pass")]       # noqa: E731
        self.assertEqual(without(new), without(old))

    def test_a_new_settings_file_is_the_users_alone(self):
        host, _ = self.server()
        self.make(host=host)
        self.assertEqual(stat.S_IMODE(self.conf.stat().st_mode), 0o600)

    def test_a_wrong_password_keeps_nothing(self):
        host, _ = self.server()
        self.assertIn("password isn't right", self.make("wrong", host, ok=False)["error"]["text"])
        self.assertFalse(self.conf.exists())

    def test_nobody_there(self):
        host, server = self.server()
        server.stop()
        self.assertIn("SSH support", self.make(host=host, ok=False)["error"]["text"])
        self.assertFalse(self.conf.exists())

    def test_another_server_in_its_place_gets_no_password(self):
        host, _ = self.server()
        self.make(host=host)
        file = places.hosts()
        who, kind, key = file.read_text().split()
        file.write_text(f"{who} {kind} {key[:-6]}AAAAAA\n")
        with mock.patch.object(places, "_tried", side_effect=AssertionError("the password was sent")):
            with self.assertRaisesRegex(Stop, "another key"):
                places.storage_box("me", "word", host)
            # and a server of the box's own name, whose key isn't the one Hetzner gives
            port = host.partition(":")[2]
            with mock.patch.object(places, "HOST", "127.0.0.1"), mock.patch.object(places, "PORT", port):
                with self.assertRaisesRegex(Stop, "isn't a Storage Box's"):
                    places.storage_box("me", "word")

    def test_encrypted_settings_are_left_alone(self):
        host, _ = self.server()
        text = "# Encrypted rclone configuration File\n\nRCLONE_ENCRYPT_V0:\nabc\n"
        real = places._rclone
        with mock.patch.object(places, "_rclone", lambda *a, **k: str(self.conf) if a[:2] == ("config", "file") else real(*a, **k)):
            name = places._kept("storagebox", {"type": "sftp"})
            self.assertEqual(name, "storagebox:")
            self.conf.write_text(text)
            with self.assertRaisesRegex(Stop, "encrypted"):
                places._kept("storagebox", {"type": "sftp"})
        self.assertEqual(self.conf.read_text(), text)

    def test_names_that_are_not(self):
        for user, host in (("", None), ("-x", None), ("a b", None), ("a\n[x]", None), ("me", "-oProxy"), ("me", "a/b"), ("me", "h:99999999")):
            with self.assertRaises(Stop):
                places.storage_box(user, "word", host)

    def test_without_rclone(self):
        with mock.patch.dict(os.environ, PATH="/nonexistent"):
            self.assertEqual(places.listed(), {"rclone": False, "remotes": []})


if __name__ == "__main__":
    unittest.main()
