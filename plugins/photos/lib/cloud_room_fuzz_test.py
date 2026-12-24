"""Removing and fetching under what nobody thought of: the library changed at random, by Photos too, which moves and deletes what is
only in the cloud (cloud/moved.py), photos removed and fetched, and rclone broken
or Photos killed at any question it asks. Whatever comes, each photo is here or whole in the cloud, and the runs after the last
fault leave the two in step. A failure names its seed: SEED=N runs that one alone"""
import json
import os
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_room_case import Room, picture  # noqa: E402

FAULTS = [f"{cmd} {how}" for cmd, hows in {"copy": ("down", "kill", "half"), "move": ("down", "kill"), "moveto": ("down", "kill"),
                                           "hashsum": ("down", "down always", "kill"), "lsjson": ("down", "kill", "kill-before"),
                                           "cat": ("down", "kill", "cut", "short"), "rcat": ("down", "kill"),
                                           "backend": ("down", "kill")}.items() for how in hows]
SEEDS = [int(os.environ["SEED"])] if os.environ.get("SEED") else range(3)


BIN = ".photos-trash/files/"


class Fuzz(Room):
    @staticmethod
    def new(r):
        return picture() + r.randbytes(r.choice((10, 10, 1000)))

    def change(self, r):
        """A photo here added, edited, moved or copied: self.mine is what the user has"""
        here = [p for p in self.mine if (self.top / p).is_file() and not p.startswith(BIN)]
        what = r.choice(("add", "add", "edit", "move", "move", "copy", "delete"))
        new = f"{r.choice('AB')}/{r.randrange(100)}.jpg"
        if new in self.mine:
            return
        if what == "add" or not here:
            self.mine[new] = self.new(r)
            self.add(new, self.mine[new])
            os.utime(self.top / new, (r.randrange(1, 10**9),) * 2)
            return
        old = r.choice(here)
        if what == "edit":
            self.mine[old] = self.new(r)
            (self.top / old).write_bytes(self.mine[old])
        elif what == "delete":
            (self.top / old).unlink()
            del self.mine[old]
        else:
            self.mine[new] = self.mine[old]
            (self.top / new).parent.mkdir(exist_ok=True)
            if what == "copy":
                (self.top / new).write_bytes(self.mine[old])
            else:
                (self.top / old).rename(self.top / new)
                del self.mine[old]

    def act(self, r):
        """Photos of any place moved, to the Trash, back, or deleted, by Photos itself"""
        self.run_photos("timeline", "--json")
        gone = [p for p in self.mine if p.startswith(BIN)]
        what = r.choice(("restore", "delete")) if gone and r.random() < 0.5 else r.choice(("trash", "move", "move"))
        some = sorted(gone if what in ("restore", "delete") else self.mine.keys() - set(gone))
        args = ["--new", "--to", self.top / r.choice("ABC")] if what == "move" else []
        got = self.run_photos(what, *args, *(self.top / p for p in r.sample(some, min(3, len(some)))), "--json")
        for was, now in json.loads(got.stdout)["done"] if some else ():
            photo = self.mine.pop(was)
            if now:
                self.mine[now] = photo
        self.assertWhole()

    def go(self, *args):
        """A run, its end whatever. It may put back a photo that a killed one had out of its place"""
        self.run_photos("cloud", *args, "--json")
        self.assertSafe()
        self.assertWhole()

    def test_random(self):
        for seed in SEEDS:
            with self.subTest(seed=seed):
                r = random.Random(seed)
                self.setUp()
                self.mine = {}
                for _ in range(12):
                    self.change(r)
                self.set_up()
                self.room(4 * len(picture()))
                for _ in range(9):
                    if not (self.top / ".photos-cloud/away").exists():      # else what is here can't be told by its place
                        for _ in range(r.randrange(4)):
                            self.change(r)
                    if r.random() < 0.7:
                        self.act(r)
                    if r.random() < 0.8:
                        n = r.choice(("", "", " 1", " 2", " 4", " 7"))
                        fault = r.choice(FAULTS)
                        self.fault.write_text(fault + ("" if "always" in fault else n) + "\n")
                    if r.random() < 0.7:
                        self.a_day_on()
                    what = r.choice(("upload", "upload", "free", "fetch"))
                    self.go(*(["fetch", *(self.top / p for p in r.sample(sorted(self.mine), min(3, len(self.mine))))]
                              if what == "fetch" else [what] + ["--deleted"] * (what == "upload")))
                    self.fault.unlink(missing_ok=True)
                for _ in range(3):
                    self.go("upload", "--deleted")
                self.assertEqual(self.cloud(), self.mine)
                if not self.mine:
                    continue
                got = self.photos("fetch", *(self.top / p for p in self.mine), changes=True)
                self.assertEqual(got["failed"], [])
                # The parts of fetches that were killed stay for a day
                self.assertEqual({p: b for p, b in self.tree(self.top).items()
                                  if not p.startswith((".photos-cloud/part/", ".photos-trash/info/"))}, self.mine)


if __name__ == "__main__":
    unittest.main()
