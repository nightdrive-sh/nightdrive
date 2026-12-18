#!/usr/bin/env python3
"""Every print in one list (#5441): the library's histories gathered, the latest first, each with its state, its own photo
or the model's picture, and a trashed model's prints kept as deleted: `.github/ci/check.py --test plugins/forge/lib/printlog_test.py`."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import printlog as history  # noqa: E402
import library  # noqa: E402

COMMAND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "nightforge")


class History(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["FORGE_LIBRARY"] = os.path.join(self.tmp.name, "Prints")
        self.addCleanup(os.environ.pop, "FORGE_LIBRARY")

    def add(self, name, lines, **data):
        with library.new(name) as p:
            p.data.update({"material": "pla", "copies": 1, **data})
        with open(p.path("history.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps({"material": "pla", "copies": 1, "seconds": None, "result": None, **e}) + "\n" for e in lines)
        return p

    def test_the_latest_first_and_their_states(self):
        self.add("Hook", [{"at": 100, "result": "done", "seconds": 3600, "rating": "loose"},
                          {"at": 300, "result": "failed", "why": "the nozzle clogged", "seconds": 600}])
        self.add("Clamp", [{"at": 200, "result": "stopped", "seconds": 60, "copies": 3, "material": "petg"},
                           {"at": 400}])
        rows = history.gather()
        self.assertEqual([(r["name"], r["at"], r["state"]) for r in rows],
                         [("Clamp", 400, "running"), ("Hook", 300, "failed"), ("Clamp", 200, "stopped"), ("Hook", 100, "done")])
        self.assertEqual(rows[1]["why"], "the nozzle clogged")
        self.assertEqual((rows[2]["copies"], rows[2]["material"]), (3, "petg"))
        self.assertEqual(rows[3]["rating"], "loose")
        self.assertEqual([r["at"] for r in history.gather(2)], [400, 300])
        self.assertIn("failed: the nozzle clogged", history.line(rows[1]))
        self.assertIn("done: came loose", history.line(rows[3]))
        self.assertIn("PETG, 3 copies, 1 min", history.line(rows[2]))

    def test_a_models_own(self):
        # The model's page (#5442): its own prints only, their states told among all of them, so its open line under
        # another's later print isn't under way
        self.add("Hook", [{"at": 100, "result": "done"}, {"at": 300}])
        self.add("Clamp", [{"at": 200, "result": "done"}, {"at": 400}])
        self.assertEqual([(r["at"], r["state"]) for r in history.gather(only="hook")], [(300, "unknown"), (100, "done")])
        self.assertEqual([r["at"] for r in history.gather(1, "clamp")], [400])
        self.assertEqual(history.gather(only="nothing"), [])

    def test_a_deleted_ones_id_isnt_a_live_ones(self):
        # `history --print hook`: the deleted hook's, not hook-2's, whose id begins with it
        p = self.add("Hook", [{"at": 100, "result": "done"}])
        history.keep_trashed(p)
        shutil.rmtree(p.folder)
        self.add("Hook 2", [{"at": 200, "result": "done"}])
        env = dict(os.environ)
        for name, ats in (("hook", [100]), ("Hook 2", [200])):
            out = subprocess.run([COMMAND, "history", "--json", "--print", name], env=env, capture_output=True, text=True, check=True)
            self.assertEqual([r["at"] for r in json.loads(out.stdout)], ats)

    def test_an_old_one_left_open_isnt_under_way(self):
        # The watch follows only the latest: an older line without its end was never seen to end
        self.add("Hook", [{"at": 100}, {"at": 200, "result": "done"}])
        self.assertEqual([r["state"] for r in history.gather()], ["done", "unknown"])

    def test_each_its_own_photo_and_old_ones_what_is_known(self):
        p = self.add("Hook", [{"at": 100, "result": "done"}, {"at": 200, "result": "done"}, {"at": 300, "result": "failed"}])
        with open(p.path("thumb.jpg"), "wb") as f:
            f.write(b"jpg")
        rows = {r["at"]: r for r in history.gather()}
        # Before photos/, thumb.jpg was the latest finished one's
        self.assertEqual(rows[200]["image"], p.path("thumb.jpg"))
        self.assertIsNone(rows[100]["image"])
        self.assertIsNone(rows[300]["image"])
        # Taken before the latest finished one began, it is an earlier print's: not that one's
        os.utime(p.path("thumb.jpg"), (150, 150))
        self.assertIsNone({r["at"]: r for r in history.gather()}[200]["image"])
        os.mkdir(p.path(history.PHOTOS))
        with open(history.photo_path(p, 100), "wb") as f:
            f.write(b"jpg")
        rows = {r["at"]: r for r in history.gather()}
        self.assertEqual(rows[100]["image"], history.photo_path(p, 100))
        self.assertIsNone(rows[200]["image"])

    def test_a_trashed_one_isnt_printing(self):
        # Its end missed by the watch, and trashed with the printer idle: not shown printing for good
        p = self.add("Hook", [{"at": 100}])
        history.keep_trashed(p)
        shutil.rmtree(p.folder)
        self.assertEqual([(r["deleted"], r["state"]) for r in history.gather()], [(True, "unknown")])

    def test_a_trashed_models_prints_stay(self):
        p = self.add("Hook", [{"at": 100, "result": "done"}], parts=[{"id": "a"}, {"id": "b"}])
        self.add("Clamp", [{"at": 200, "result": "done"}])
        history.keep_trashed(p)
        kept = os.path.join(self.tmp.name, "trashed-hook")
        os.rename(p.folder, kept)                           # as the desktop's trash takes it
        rows = history.gather()
        self.assertEqual([(r["name"], r["deleted"]) for r in rows], [("Clamp", False), ("Hook", True)])
        self.assertEqual((rows[1]["id"], rows[1]["models"], rows[1]["state"]), ("hook", 2, "done"))
        self.assertIn("Hook (deleted)", history.line(rows[1]))
        self.assertIn("2 models", history.line(rows[1]))
        # Back from the trash: its own folder's line, once
        os.rename(kept, p.folder)
        rows = history.gather()
        self.assertEqual([(r["name"], r["deleted"]) for r in rows], [("Clamp", False), ("Hook", False)])
        # Trashed again: still one line
        history.keep_trashed(p)
        shutil.rmtree(p.folder)
        self.assertEqual([(r["name"], r["deleted"]) for r in history.gather()], [("Clamp", False), ("Hook", True)])

    def test_the_command(self):
        self.add("Hook", [{"at": 100, "result": "done"}, {"at": 200, "result": "stopped"}])
        env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        env["HOME"] = self.tmp.name

        def forge(*args):
            r = subprocess.run([COMMAND, "history", *args], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout
        self.assertEqual([(r["at"], r["state"]) for r in json.loads(forge("--json"))], [(200, "stopped"), (100, "done")])
        self.assertEqual(len(json.loads(forge("--json", "--limit", "1"))), 1)
        self.assertEqual(len(forge().splitlines()), 2)
        r = subprocess.run([COMMAND, "history", "--limit", "0"], env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--limit is 1 or more", r.stderr)


if __name__ == "__main__":
    unittest.main()
