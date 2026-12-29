#!/usr/bin/env python3
"""What changes in the folder on show is in its list at once (#6176): `.github/ci/check.py --test
plugins/files/app/folder_changes_test.py`. The real app offscreen (kit/draftapp.py) on made-up pictures: many trashed at
once, put back by Undo, moved away, renamed, and deleted and made by another program, in the list, the grid and the
columns, and after Files has reloaded. And after its own change Files reads the folder itself, whatever the watches
say: with listing.py told to say nothing and Qt's watch losing its changes (folder_missed_test.py tells how)."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import appkeys_test  # noqa: E402
import draftapp  # noqa: E402
from draftapp import until  # noqa: E402

LIB = ROOT / "plugins/files/lib"
PICTURES = [f"IMG_{4890 + i}.jpeg" for i in range(12)] + [f"Na\u0308ytto\u0308kuva {i}.png" for i in range(4)]
# Its first line, as of a folder with nothing the model leaves out, and then never another
MUTE = """
import json, signal, sys
from urllib.parse import unquote
print(json.dumps({"folder": unquote(sys.argv[2]), "there": True, "rows": []}), flush=True)
sys.path.append(%r)
import folderwatch
folderwatch.end_with_parent()       # not left behind as the test kills Files
signal.pause()
""" % str(ROOT / "config/quickshell/kit")
# cli.py, a moment after each file trashed: the reads come in between, as on a busy desk
SLOW = """
import runpy, sys, time
sys.path.insert(0, %(lib)r)
import trash
one = trash.trash_one
def slow(p):
    got = one(p)
    time.sleep(0.002)
    return got
trash.trash_one = slow
runpy.run_path(%(lib)r + "/cli.py", run_name="__main__")
"""


class Changes(draftapp.Base):
    # The names on show, and how many the view in use has
    fields = """
            function read(): string {
                const w = instances.instances[0]
                return JSON.stringify({ ready: !!w && w.path !== "" && !w.loading, toast: w ? w.toast.text : "",
                    names: w ? w.rows.map(r => r.name).sort() : [], shown: w && w.view ? w.view.count : -1 })
            }
            function to(path: string): void { instances.instances[0].go(path, "") }
            function view(v: string): void { instances.instances[0].showView(v) }
            function trash(names: string): void { const w = instances.instances[0]; w.ops.trash(names.split("|").map(n => w.path + "/" + n)) }
            function move(names: string, into: string): void { const w = instances.instances[0]; w.ops.move(names.split("|").map(n => w.path + "/" + n), into) }
            function rename(from: string, to: string): void { const w = instances.instances[0]; w.ops.rename(w.path + "/" + from, to) }
            function undo(): void { instances.instances[0].undo() }"""

    def make(self):
        self.home = self.root / "home"
        self.plugin("files")
        self.probe()
        look = self.app / "QuickLook.qml"
        look.write_text(appkeys_test.look(look.read_text()))
        self.env["XDG_CACHE_HOME"] = str(self.home / "cache")
        self.env["NIGHTDRIVE_SIGNALS"] = "/bin/true"
        self.dir, self.away = self.home / "Pics", self.home / "Away"
        for d in (self.dir, self.away):
            d.mkdir()
        for n in [*PICTURES, "notes.txt", "political.zip"]:
            (self.dir / n).write_bytes(b"x" * 100)

    def lists(self, *names, read=None):
        want = sorted(names)
        got = until(lambda: (lambda s: s if s.get("names") == want and s["shown"] == len(want) else None)((read or self.read)()), 6)
        self.assertTrue(got, f"{(read or self.read)()}\nfor {want}\n{self.log()}")

    def open(self):
        self.start()
        self.ipc("to", str(self.dir))
        self.lists(*PICTURES, "notes.txt", "political.zip")

    def changes_show(self, view):
        rest = ["notes.txt", "political.zip"]
        self.open()
        self.ipc("view", view)
        # By way of a folder that listing.py lists (a # in its name; a network drive's is one too): the list of the next
        # one never changed again (#6221)
        odd = self.home / "Odd #1"
        odd.mkdir()
        (odd / "one").touch()
        self.ipc("to", str(odd))
        self.lists("one")
        self.ipc("to", str(self.dir))
        self.lists(*PICTURES, *rest)
        self.ipc("trash", "|".join(PICTURES))
        self.lists(*rest)
        self.ipc("undo")
        self.lists(*PICTURES, *rest)
        self.ipc("move", "|".join(PICTURES), str(self.away))
        self.lists(*rest)
        self.ipc("undo")
        self.lists(*PICTURES, *rest)
        self.ipc("rename", "notes.txt", "words.txt")
        self.lists(*PICTURES, "words.txt", "political.zip")
        for n in PICTURES:                          # another program's
            (self.dir / n).unlink()
        self.lists("words.txt", "political.zip")
        for n in PICTURES:
            (self.dir / n).write_bytes(b"y")
        self.lists(*PICTURES, "words.txt", "political.zip")

    def test_in_the_list(self):
        self.changes_show("list")

    def test_in_the_grid(self):
        self.changes_show("grid")

    def test_in_the_columns(self):
        self.changes_show("columns")

    def test_after_a_reload(self):
        self.open()
        self.ipc("reload")
        self.lists(*PICTURES, "notes.txt", "political.zip", read=self.after_reload)
        for n in PICTURES:
            (self.dir / n).rename(self.away / n)
        self.lists("notes.txt", "political.zip", read=self.after_reload)
        for n in PICTURES:
            (self.away / n).rename(self.dir / n)
        self.lists(*PICTURES, "notes.txt", "political.zip", read=self.after_reload)

    def test_its_own_change_needs_no_watch(self):
        lib = self.app.parent / "lib"
        lib.unlink()
        lib.mkdir()
        for f in LIB.iterdir():
            if f.name not in ("listing.py", "cli.py"):
                (lib / f.name).symlink_to(f)
        (lib / "listing.py").write_text(MUTE)
        (lib / "cli.py").write_text(SLOW % {"lib": str(LIB)})
        kept = [f"kept {i}" for i in range(600)]
        for n in kept:
            (self.dir / n).touch()
        self.start()
        self.ipc("to", str(self.dir))
        rest = [*kept, "notes.txt", "political.zip"]
        self.lists(*PICTURES, *rest)
        core, readers = {max(os.sched_getaffinity(0))}, 0
        for task in Path(f"/proc/{self.proc.pid}/task").iterdir():
            os.sched_setaffinity(int(task.name), core)
            if (task / "comm").read_text() == "FileInfoThread\n":
                os.sched_setscheduler(int(task.name), os.SCHED_IDLE, os.sched_param(0))
                readers += 1
        self.assertTrue(readers, "Qt's reading thread has another name")
        for _ in range(4):
            self.ipc("trash", "|".join(PICTURES))
            self.lists(*rest)
            self.ipc("undo")
            self.lists(*PICTURES, *rest)


if __name__ == "__main__":
    unittest.main()
