"""Photos Cloud under what nobody thought of: the library changed at random and rclone broken at random, run after run. Whatever
comes, the cloud loses nothing it has had, the library here is as it was, and the runs after the last fault make the cloud the
same as it. A failure names its seed: SEED=N runs that one alone"""
import os
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_case import Case  # noqa: E402

FAULTS = [f"{cmd} {how}" for cmd, hows in {"copy": ("down", "kill", "kill-before", "half", "full", "rot"),
                                           "move": ("down", "kill", "kill-before"), "moveto": ("down", "kill", "kill-before"),
                                           "hashsum": ("down", "down always", "kill"), "lsjson": ("down", "kill"),
                                           "cat": ("down",), "rcat": ("down", "kill")}.items() for how in hows]
SEEDS = [int(os.environ["SEED"])] if os.environ.get("SEED") else range(3)


class Fuzz(Case):
    def change(self, r):
        files = sorted(p for p in self.top.rglob("*") if p.is_file() and ".photos-trash" not in p.parts)
        what = r.choice(("add", "add", "edit", "rename", "rename", "folder", "swap", "delete", "copy"))
        new = self.top / r.choice(("", "A", "B", "A/C")) / f"{r.randrange(12)}.jpg"
        if what == "add" or len(files) < 4:
            if not new.exists():
                self.add(new.relative_to(self.top), r.randbytes(r.choice((10, 10, 2000))))
        elif what == "edit":
            r.choice(files).write_bytes(r.randbytes(10))
        elif what == "delete":
            r.choice(files).unlink()
        elif what == "swap":
            a, b = r.sample(files, 2)
            a.rename(self.top / "x")
            b.rename(a)
            (self.top / "x").rename(b)
        elif what == "folder":
            old, to = self.top / r.choice("AB"), self.top / r.choice("DE")
            if old.is_dir() and not to.exists():
                old.rename(to)
        elif not new.exists():
            old = r.choice(files)
            new.parent.mkdir(parents=True, exist_ok=True)
            new.write_bytes(old.read_bytes()) if what == "copy" else old.rename(new)

    def test_random(self):
        for seed in SEEDS:
            with self.subTest(seed=seed):
                r = random.Random(seed)
                self.setUp()
                for n in range(8):
                    self.add(f"A/{n}.jpg", r.randbytes(10))
                self.set_up()
                for _ in range(8):
                    for _ in range(r.randrange(5)):
                        self.change(r)
                    if r.random() < 0.8:
                        self.fault.write_text(r.choice(FAULTS) + "\n")
                    self.last = self.run_photos("cloud", "upload", "--deleted")
                    self.fault.unlink(missing_ok=True)
                    self.assertSafe()
                self.fault.unlink(missing_ok=True)
                for _ in range(3):          # a swap, or what a crash left, takes more than one
                    got = self.photos("upload", "--deleted")
                self.assertEqual(got["failed"], [])
                self.assertMirrored()
                self.assertEqual(self.photos("verify")["failed"], [])


if __name__ == "__main__":
    unittest.main()
