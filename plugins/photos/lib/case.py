"""What the photos tests share: a made-up library in a throwaway home, and the `photos` command run in it"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import index  # noqa: E402
import library  # noqa: E402
import sample  # noqa: E402

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
except (ImportError, ValueError):
    GdkPixbuf = None
import meta  # noqa: E402

READY = bool(GdkPixbuf and meta.gexiv2())


@unittest.skipUnless(READY, "needs python3-gobject, gdk-pixbuf2 and libgexiv2")
class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        self.top = self.home / "Pictures"
        self.top.mkdir()
        env = {"HOME": str(self.home), "XDG_CACHE_HOME": str(self.home / ".cache"),
               "XDG_CONFIG_HOME": str(self.home / ".config"), "PHOTOS_BACKGROUND": "0"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("PHOTOS_DIR", "XDG_STATE_HOME"):
            os.environ.pop(name, None)      # patch.dict puts them back

    def open(self, source=None):
        self.source = source or library.DiskSource()
        db = index.connect(self.source)
        self.addCleanup(db.close)
        return db

    def add(self, file, taken="2024:06:15 12:00:00", size=(80, 60), data=b"", mtime=None, **tags):
        """A JPEG in the library; data after its end makes it another photo than the same picture elsewhere"""
        p = self.top / file
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(sample.with_exif(sample.picture(*size), taken=taken, **tags) + data)
        if mtime:
            os.utime(p, (mtime, mtime))
        return p

    def hide(self, *folders):
        p = self.home / ".config/nightdrive/settings/photos.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"hidden": folders}))

    def run_photos(self, *args, **more):
        return subprocess.run([str(LIB.parent / "bin/photos"), *map(str, args)], capture_output=True, text=True,
                              timeout=60, **more)

    def photos(self, *args):
        r = self.run_photos(*args, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    @staticmethod
    def files(got):
        return [p["file"] for m in got["months"] for p in m["photos"]]
