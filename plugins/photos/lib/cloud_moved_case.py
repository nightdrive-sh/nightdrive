"""What the tests of photos moved while only in the cloud share (cloud_moved_test, cloud_moved_faults_test)"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library  # noqa: E402
from cloud import state  # noqa: E402
from cloud_room_case import Room  # noqa: E402

BIN = f"{library.TRASH}/"


class Away(Room):
    """A/0 and A/1 are only in the cloud, A/2 and A/3 here"""

    def setUp(self):
        super().setUp()
        self.kept("away", self.freed_two)

    def freed_two(self):
        self.sent_away(4, keep=2)
        self.free()
        self.room(10**9)
        self.ask("sync")
        self.sent = self.tree(self.box)

    def offline(self, on=True):
        """The cloud out of reach, or back"""
        self.box = self.box.rename(self.home / ("away" if on else "box"))

    def ask(self, *args, ok=True):
        r = self.run_photos(*args, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        if "failed" in got:
            self.assertEqual(not got["failed"], ok, got)
        return got

    def act(self, *args, ok=True):
        """photos …, and self.mine is what the user then has"""
        got = self.ask(*args, ok=ok)
        for was, now in got["done"]:
            photo = self.mine.pop(was)
            if now:
                self.mine[now] = photo
        self.assertWhole()
        return [now for _, now in got["done"]]

    def move(self, *files, to="B"):
        return self.act("move", "--new", "--to", self.top / to, *(self.top / f for f in files))

    def timeline(self):
        return {p["file"]: p["here"] for m in self.ask("timeline")["months"] for p in m["photos"]}

    def upload(self, **counts):
        got = self.photos("upload", changes=True)
        want = {"uploaded": 0, "moved": 0, "trashed": 0, "held": 0, "failed": [], **counts}
        self.assertEqual({k: got[k] for k in want}, want)
        self.assertWhole()

    def assertFollowed(self):
        """The cloud is the library as the user has it, and nothing is left to do"""
        self.assertEqual(self.cloud(), self.mine)
        self.assertEqual((self.places(), self.under_way()), ({}, {}))
        self.upload()
        self.assertEqual(self.photos("verify")["failed"], [])

    def record_open(self):
        return state.using(self.record().stem.removeprefix("cloud-"))
