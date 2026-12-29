"""What the tests of photos from iCloud share: a library in a throwaway home, and a made-up iCloud in the place of remote.ICloud, so that
nothing asks Apple anything. `photos icloud …` runs in this process, where the time and the network are the test's."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import photos  # noqa: E402
from cloud import auto as cloud_auto  # noqa: E402
from cloud import tell as cloud_tell  # noqa: E402
from icloud import Stop, clock, fetch, install, ledger, names, remote, session  # noqa: E402

DAY = 86400
HEIC, JPEG, PNG, MOV = "public.heic", "public.jpeg", "public.png", "com.apple.quicktime-movie"
OWN, SHARED = "PrimarySync", "SharedSync-1234"


def at(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()


def summed(data):
    with tempfile.NamedTemporaryFile() as f:
        f.write(data)
        f.flush()
        return names.checksum(f.name)


class ICloud:
    """remote.ICloud, with what a test puts in it"""

    def __init__(self):
        self.zones = {OWN: []}          # {zone: [photo]}, in any order
        self.data = {}                  # {(zone, id, part): bytes}
        self.broken = {}                # {(id, part) or op: a Stop's kind, or a function}
        self.asked = []                 # what was asked: an op, or the (id, part) of a file
        self.ready = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def add(self, name, taken="2027-01-10 12:00", added=None, zone=OWN, id=None, offset=0, parts=None, data=None, **more):
        """A photo; parts: {part: (type, bytes)}, or its original's bytes alone as data"""
        kind = {".heic": HEIC, ".jpg": JPEG, ".jpeg": JPEG, ".png": PNG, ".mov": MOV}.get(os.path.splitext(name)[1].lower(), HEIC)
        id = id or f"{len(self.data) + 0xA0000000:08X}-0000-4000-8000-{len(self.data):012d}"
        parts = parts or {"original": (kind, data if data is not None else f"{name} {id}".encode() * 20)}
        self.zones.setdefault(zone, []).append(
            {"id": id, "name": name, "taken": at(taken) * 1000 + 587, "added": (at(added or taken)) * 1000 + 587, "zone_offset": offset, "hidden": False,
             "deleted": False, "burst": False, "parts": {}, **more})
        for part, (kind, data) in parts.items():
            self.put(id, part, kind, data, zone)
        return id

    def photo(self, id, zone=OWN):
        return next(p for p in self.zones[zone] if p["id"] == id)

    def put(self, id, part, kind, data, zone=OWN):
        self.photo(id, zone)["parts"][part] = {"size": len(data), "sum": summed(data), "type": kind}
        self.data[zone, id, part] = data

    def remove(self, id, zone=OWN):
        self.zones[zone].remove(self.photo(id, zone))

    def _breaks(self, what):
        self.asked.append(what)
        how = self.broken.get(what)
        if callable(how):
            how()
        elif how:
            raise Stop(how, f"made up: {how}")

    def open(self):
        self._breaks("open")
        return [{"zone": z, "shared": z != OWN, "ready": self.ready} for z in self.zones]

    def count(self, zone):
        self._breaks("count")
        return len(self.zones[zone])

    def page(self, zone, rank):
        self._breaks("page")
        got = sorted(self.zones[zone], key=lambda p: -p["added"])[rank:rank + fetch.PAGE]
        return json.loads(json.dumps(got))

    def get(self, zone, photo, part, to, told=None):
        data = self.data[zone, photo, part]
        with open(to, "xb") as f:
            f.write(data[:len(data) // 2])
            f.flush()
            self._breaks((photo, part))
            f.write(data[len(data) // 2:])
        if told:
            told(len(data))

    def fetched(self):
        """The files asked for since the last time"""
        got = [a for a in self.asked if isinstance(a, tuple)]
        self.asked = []
        return got


class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        self.top = self.home / "Pictures"
        self.top.mkdir()
        self.icloud, self.said = ICloud(), []
        self.now, self.online, self.metered = int(at("2027-01-15 12:00")), True, False
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("PHOTOS_", "XDG_", "DBUS_")) and k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        clean.update(HOME=str(self.home), PHOTOS_BACKGROUND="0", TZ="UTC")
        for patch in (mock.patch.dict(os.environ, clean, clear=True),
                      mock.patch.object(remote, "ICloud", self._open),
                      mock.patch.object(install, "ensure", lambda *_: None),
                      mock.patch.object(cloud_tell, "emit", lambda topic, data: self.said.append((topic.rpartition(".")[2], data))),
                      mock.patch.object(clock, "now", lambda: self.now),
                      mock.patch.object(cloud_auto, "_online", lambda: self.online), mock.patch.object(cloud_auto, "_metered", lambda: self.metered),
                      # The machine's own disk may be nearly full
                      mock.patch.object(fetch, "SPARE", 0)):
            patch.start()
            self.addCleanup(patch.stop)
        time.tzset()

    def _open(self, folder, lock):
        self.assertTrue((Path(folder) / "account").exists())
        return self.icloud

    def signed_in(self):
        session._made()
        session.folder().mkdir(exist_ok=True)
        (session.folder() / "account").write_text("me@example.com")

    def begin(self, since="2027-01-01", auto_=False):
        self.signed_in()
        self.photos("setup", *(["--since", since] if since else ["--all"]))
        if auto_:
            self.photos("auto", "on")

    def command(self, *args):
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = photos.main(["icloud", *args])
        return code, out.buffer.getvalue().decode(), err.getvalue()

    def photos(self, *args, ok=True):
        code, out, err = self.command(*args, "--json")
        self.assertEqual(code == 0, ok, out + err)
        return json.loads(out)

    def fetch(self, *args, **more):
        """A fetch's answer. Whatever becomes of it, nothing halfway is seen in the library"""
        before = self.tree()
        got = self.photos("fetch", *args, **more)
        whole = set(self.icloud.data.values())
        for p, data in self.tree().items():
            self.assertTrue(before.get(p) == data or p not in before and data in whole, f"{p} was changed, or isn't whole")
        self.assertEqual(before.keys() - self.tree().keys(), set())
        self.assertFalse((self.top / fetch.ASIDE).exists())
        return got

    def auto(self):
        code, out, _ = self.command("fetch", "--auto")
        self.assertEqual((code, out), (0, ""))

    def tree(self):
        """{path: bytes} of the library's files, those of the folders nothing shows too"""
        return {str(p.relative_to(self.top)): p.read_bytes() for p in self.top.rglob("*") if p.is_file()}

    def files(self):
        return sorted(p for p in self.tree())

    def add(self, file, data, mtime=None):
        p = self.top / file
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        if mtime is not None:
            os.utime(p, (mtime, mtime))
        return p

    def rows(self):
        with ledger.using(str(self.top)) as led:
            return {(z, i, part): how for z, i, part, how in led.db.execute("SELECT zone, id, part, how FROM files")}


__all__ = ["Case", "ICloud", "at", "DAY", "HEIC", "JPEG", "MOV", "OWN", "PNG", "SHARED"]
