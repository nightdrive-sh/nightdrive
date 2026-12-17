"""The Studio view's songs from the Hub's folder (studioview.py, #5328): every computer's, newest first, a song only
with both its files; a file asked for only as one computer's .m4a, never a path or a link out of the folder; and the
home's Studio card on a computer without the plugin once the Hub brought the folder (state.py).

    .github/ci/check.py --test config/companion/lib/studioview_test.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studioview  # noqa: E402


class Songs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "studio-hub"
        for host, name, changed in (("desk", "Old", 100), ("desk", "New", 300), ("laptop", "Middle", 200)):
            (self.root / host).mkdir(parents=True, exist_ok=True)
            (self.root / host / (name + ".m4a")).write_bytes(b"m4a")
            (self.root / host / (name + ".json")).write_text(json.dumps({"name": name + " song", "seconds": 61.5,
                                                                         "changed": changed}))
        (self.root / "desk/Half.m4a").write_bytes(b"m4a")                 # no description yet
        (self.root / "desk/Gone.json").write_text("{}")                   # its sound deleted first
        (self.root / ".hidden").mkdir()
        outside = Path(self.tmp.name) / "secret.m4a"
        outside.write_bytes(b"secret")
        os.symlink(outside, self.root / "desk/Link.m4a")
        (self.root / "desk/Link.json").write_text("{}")

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_computers_songs_newest_first(self):
        got = studioview.songs(self.root)
        self.assertEqual(["New song", "Middle song", "Old song"], [s["name"] for s in got["songs"]])
        self.assertEqual(2, got["hosts"])
        self.assertEqual({"id": "desk/New", "host": "desk", "seconds": 61.5, "changed": 300,
                          "url": "/api/studio/desk/New.m4a"},
                         {k: got["songs"][0][k] for k in ("id", "host", "seconds", "changed", "url")})

    def test_a_file_only_inside_one_computers_folder(self):
        self.assertEqual(str((self.root / "desk/New.m4a").resolve()), studioview.file(["desk", "New.m4a"], self.root))
        self.assertEqual(str((self.root / "desk/New.m4a").resolve()), studioview.file(["desk", "New%2Em4a"], self.root))
        for parts in (["desk", "New.json"], ["..", "secret.m4a"], ["desk", "..%2F..%2Fsecret.m4a"], ["desk", "Link.m4a"],
                      [".hidden", "x.m4a"], ["desk"], ["desk", "New.m4a", "x"], ["%2E%2E", "secret.m4a"]):
            self.assertIsNone(studioview.file(parts, self.root), parts)

    def test_the_card_without_the_plugin_once_the_folder_is_there(self):
        import state
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("deck\n")
        try:
            s = state.State.__new__(state.State)
            s.demo = False
            with mock.patch.object(state, "PLUGINS", f.name), \
                    mock.patch.object(studioview, "root", lambda: Path(self.tmp.name) / "none"):
                self.assertEqual(["deck"], s._plugins())
            with mock.patch.object(state, "PLUGINS", f.name), mock.patch.object(studioview, "root", lambda: self.root):
                self.assertEqual(["deck", "studio"], s._plugins())
        finally:
            os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()
