#!/usr/bin/env python3
"""A long copy in Files' window (OpRun, OpRow, Uploads; #6170): `.github/ci/check.py --test plugins/files/app/ops_test.py`.
The real app offscreen (kit/draftapp.py) with the real cli.py, only slowed down, on made-up files: two copies at once are
two rows, a Stop ends its own, no toast while they go, a short one shows nothing, and a copy into a network drive (made up)
is followed by its uploads. And what becomes of a copy or an extract when Files reloads or its window is closed (#6172):
it goes on, its row, Stop, end and Undo are any other window's, and an end nobody saw waits for the next one."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import appkeys_test  # noqa: E402
import draftapp  # noqa: E402
from draftapp import until  # noqa: E402

LIB = ROOT / "plugins/files/lib"
# cli.py, a chunk at a time with a sleep after each, and the network drives a file tells of
SLOW = """
import json, os, runpy, sys, time
sys.path.insert(0, %(lib)r)
import subprocess
import fsops, netdrives, rclonefs
fsops.CHUNK = 1 << 14
add = fsops.Progress.add
def slow(self, n, name):
    add(self, n, name)
    time.sleep(0.05)
fsops.Progress.add = slow
ran = subprocess.run
def run(cmd, *a, **k):
    if cmd[0] != "notify-send":
        return ran(cmd, *a, **k)
    with open(%(notes)r, "a") as f:
        f.write(json.dumps(cmd) + chr(10))
subprocess.run = run
def drives():
    try:
        return json.load(open(%(drives)r))
    except OSError:
        return []
netdrives.uploads = lambda: None if drives() == "no answer" else [
    dict(d, failed=0, filling=rclonefs.being_filled(d["path"]), partly=rclonefs.partly(d["name"], d["left"])) for d in drives()]
netdrives.mounted = lambda: {d["path"]: d["name"] for d in drives() if isinstance(d, dict)}
netdrives.rows = lambda: [{"name": d["name"], "path": d["path"], "device": "netdrive:" + d["name"], "glyph": "server",
                           "unmount": True, "uploads": 0} for d in drives() if isinstance(d, dict)]
runpy.run_path(%(lib)r + "/cli.py", run_name="__main__")
"""


class Ops(draftapp.Base):
    fields = """
            function read(): string {
                const w = instances.instances[0]
                return JSON.stringify({ ready: place.live && !!w && w.path !== "" && !w.loading, toast: w ? w.toast.text : "",
                    rows: w ? w.ops.shown.map(j => ({ title: j.title, status: j.status, stop: j.stoppable, details: j.details })) : [],
                    side: w ? w.sidebarShown : false })
            }
            function copy(from: string, into: string): void { instances.instances[0].ops.copy([from], into) }
            function move(from: string, into: string): void { instances.instances[0].ops.move([from], into) }
            function extract(path: string): void { instances.instances[0].ops.extract(path) }
            function window(): void { shell.open("", "") }
            // As while a c still takes the clipboard: Files stays with no window
            function hold(): void { shell.copying = Qt.createQmlObject("import QtQuick; QtObject { signal over() }", shell) }
            function undo(): void { instances.instances[0].undo() }
            function count(): int { return instances.instances.length }
            // Each window's rows and toast
            function all(): string { return JSON.stringify(instances.instances.map(w => ({ toast: w.toast.text, rows: w.ops.shown.map(j => j.title) }))) }
            function stop(i: int): void { instances.instances[0].ops.shown[i].stop() }
            function shut(): void { instances.instances[0].closed() }
            // Where the sidebar takes drops down to, and where the first copy's row starts
            function edges(): string {
                const found = {}, walk = it => { for (let i = 0; it.children && i < it.children.length; i++) { const k = it.children[i], n = String(k).split("_")[0].split("(")[0]
                    if ((n === "SidebarDrop" || n === "OpRow") && !found[n]) found[n] = [k.mapToItem(instances.instances[0].contentItem, 0, 0).y, k.height]
                    if (k) walk(k) } }
                walk(instances.instances[0].contentItem)
                return JSON.stringify(found)
            }"""

    def make(self):
        self.home = self.root / "home"
        top = self.plugin("files")
        (top / "lib").unlink()
        (top / "lib").mkdir()
        for f in LIB.iterdir():
            if f.name != "cli.py":
                (top / "lib" / f.name).symlink_to(f)
        self.drives, self.notes = self.root / "drives.json", self.root / "notes"
        (top / "lib/cli.py").write_text(SLOW % {"lib": str(LIB), "drives": str(self.drives), "notes": str(self.notes)})
        self.probe()
        look = self.app / "QuickLook.qml"
        look.write_text(appkeys_test.look(look.read_text()))
        self.env["XDG_CACHE_HOME"] = str(self.home / "cache")
        self.env["NIGHTDRIVE_SIGNALS"] = "/bin/true"
        self.one, self.two = self.home / "One", self.home / "Two"
        for d in (self.one, self.two):
            d.mkdir()

    def photos(self, name, files, chunks=20):
        """A folder of files, each chunks × 50 ms to copy"""
        d = self.home / name
        d.mkdir()
        for i in range(files):
            (d / ("a very long name " * (i % 3) + f"{i}.jpg")).write_bytes(b"x" * (chunks << 14))
        return d

    def rows(self, n, seconds=15):
        self.assertTrue(until(lambda: len(self.read().get("rows", [])) == n, seconds), f"{self.read()}\n{self.log()}")
        return self.read()["rows"]

    def clean(self):
        bad = [l for l in self.log().splitlines() if "Error" in l or "Unable to assign" in l or "Binding loop" in l]
        self.assertEqual(bad, [])

    def test_two_copies_are_two_rows_and_a_stop_is_its_own(self):
        a, b = self.photos("A", 12), self.photos("B", 12)
        self.start()
        self.ipc("copy", str(a), str(self.one))
        self.ipc("copy", str(b), str(self.two))
        rows = self.rows(2)
        self.assertEqual([r["title"] for r in rows], ["Copying to One", "Copying to Two"])
        self.assertEqual(self.read()["toast"], "")
        told = self.ipc("edges")
        self.assertTrue(told, self.log())
        edges = json.loads(told)      # a file let go on a copy isn't dropped on a place scrolled under it
        self.assertLessEqual(sum(edges["SidebarDrop"]), edges["OpRow"][0])
        self.assertTrue(until(lambda: " %" in self.read()["rows"][0]["status"]))
        self.assertNotIn(".jpg", rows[0]["title"] + rows[0]["status"])
        self.assertIn(["To", "~/One"], rows[0]["details"])
        self.ipc("stop", "0")
        self.assertEqual([r["title"] for r in self.rows(1)], ["Copying to Two"])
        self.assertEqual(self.read()["toast"], "Stopped")
        self.rows(0, 25)
        self.assertEqual(self.read()["toast"], "Copied B")
        self.assertEqual(sorted(p.name for p in (self.two / "B").iterdir()), sorted(p.name for p in b.iterdir()))
        self.assertEqual(list(self.one.iterdir()), [])
        self.clean()

    def test_a_short_copy_shows_only_its_end(self):
        a = self.photos("A", 1, 10)
        self.start()
        self.ipc("copy", str(a), str(self.one))
        seen = []
        self.assertTrue(until(lambda: seen.append(self.read()) or seen[-1].get("toast") == "Copied A"), self.log())
        self.assertFalse([s for s in seen if s.get("rows")])

    def test_a_network_drives_uploads_follow_its_copy(self):
        def queue(n):
            self.drives.write_text(json.dumps([{"name": "Files", "path": str(self.one), "left": n}]))
        a = self.photos("A", 4)
        queue(0)
        self.start()
        self.ipc("copy", str(a), str(self.one))
        self.assertEqual(self.rows(1)[0]["title"], "Copying to Files")
        queue(83554)
        self.assertTrue(until(lambda: [r["title"] for r in self.read()["rows"]] == ["Uploading to Files"], 25), self.read())
        row = self.read()["rows"][0]
        self.assertEqual((row["status"], row["stop"]), ("83 554 files left", False))
        # No answer is not an empty queue: from the drive's rclone, then from Network Drives
        for silent in (lambda: queue(None), lambda: self.drives.write_text('"no answer"')):
            silent()
            until(lambda: not self.read()["rows"], 6)
            self.assertEqual([r["status"] for r in self.read()["rows"]], ["83 554 files left"])
        queue(0)
        self.rows(0)
        self.assertEqual(self.read()["toast"], "All uploaded to Files")
        self.clean()

    def test_a_copy_not_whole_is_never_all_uploaded(self):
        def queue(n):
            self.drives.write_text(json.dumps([{"name": "Files", "path": str(self.one), "left": n}]))
        a = self.photos("A", 2)
        os.mkfifo(a / "z-pipe")                # what can't be copied: the copy fails at its end
        queue(0)
        self.start()
        self.ipc("copy", str(a), str(self.one))
        self.assertTrue(until(lambda: "isn't copied" in self.read()["toast"], 20), self.read())
        queue(5)
        self.assertTrue(until(lambda: [r["title"] for r in self.read()["rows"]] == ["Uploading to Files"], 25), self.read())
        queue(0)
        self.rows(0)
        self.assertEqual(self.read()["toast"], "Uploaded to Files, but not everything was copied there")
        self.clean()

    def whole(self, a):
        """The copy is at its end, every file of it"""
        want = sorted(p.name for p in a.iterdir())
        return until(lambda: (self.one / "A").is_dir() and sorted(p.name for p in (self.one / "A").iterdir()) == want, 20)

    def shut_in_the_middle(self, *what):
        self.start()
        self.ipc(*what)
        self.rows(1)
        self.ipc("shut")
        self.proc.wait(10)

    def records(self):
        return [json.loads(p.read_text()) for p in (self.home / "state/nightdrive/files/running").glob("*.json")]

    def test_closed_the_next_window_has_the_row_the_end_and_undo(self):
        a = self.photos("A", 10)
        self.shut_in_the_middle("copy", str(a), str(self.one))
        self.start()
        row = self.rows(1)[0]
        self.assertEqual((row["title"], row["stop"]), ("Copying to One", True))
        self.assertIn(["From", "~"], row["details"])
        self.assertTrue(until(lambda: " %" in self.read()["rows"][0]["status"]), self.read())
        self.rows(0, 25)
        self.assertTrue(until(lambda: self.read()["toast"] == "Copied A"), self.read())
        self.assertTrue(self.whole(a))
        self.ipc("undo")
        self.assertTrue(until(lambda: not list(self.one.iterdir())), self.read())
        self.assertEqual(self.records(), [])
        self.clean()

    def test_closed_the_next_window_stops_it(self):
        a = self.photos("A", 20)
        self.shut_in_the_middle("copy", str(a), str(self.one))
        self.start()
        self.rows(1)
        self.ipc("stop", "0")
        self.rows(0)
        self.assertTrue(until(lambda: self.read()["toast"] == "Stopped"), self.read())
        self.assertEqual(list(self.one.iterdir()), [])
        self.clean()

    def test_over_with_files_closed_is_told_by_the_next_window(self):
        a = self.photos("A", 3)
        os.mkfifo(a / "z-pipe")
        self.shut_in_the_middle("copy", str(a), str(self.one))
        self.assertTrue(until(lambda: self.notes.exists(), 25))         # and at once by a notification, as it failed
        self.assertIn("Not copied whole", self.notes.read_text())
        self.assertEqual(len(self.records()), 1)
        self.start()
        self.assertTrue(until(lambda: "isn't copied" in self.read()["toast"]), self.read())
        self.assertEqual(self.records(), [])
        self.clean()

    def test_over_with_no_window_but_files_there_waits_for_one(self):
        a = self.photos("A", 6)
        self.start()
        self.ipc("copy", str(a), str(self.one))
        self.rows(1)
        self.ipc("hold")
        self.ipc("shut")
        self.assertTrue(until(lambda: [r for r in self.records() if "ended" in r], 20), self.log())
        until(lambda: not self.records(), 3)
        self.assertEqual(len(self.records()), 1)
        self.assertIsNone(self.proc.poll())
        self.ipc("window")
        self.assertTrue(until(lambda: self.read().get("toast") == "Copied A"), self.read())

    def test_an_extract_goes_on_too(self):
        a = self.photos("A", 6)
        with zipfile.ZipFile(self.home / "a.zip", "w") as z:
            for p in sorted(a.iterdir()):
                z.write(p, "Out/" + p.name)
        self.shut_in_the_middle("extract", str(self.home / "a.zip"))
        self.start()
        self.assertEqual(self.rows(1)[0]["title"], "Extracting a.zip")
        self.assertTrue(until(lambda: self.read()["toast"] == "Extracted Out", 25), self.read())
        self.assertEqual(len(list((self.home / "Out").iterdir())), 6)
        self.clean()

    def undo_shut_in_the_middle(self):
        """A folder moved to another disk, its Undo begun and the window closed; the folder where it was, and is"""
        shm = Path("/dev/shm")
        if not os.access(shm, os.W_OK) or shm.stat().st_dev == self.home.stat().st_dev:
            self.skipTest("no other disk to write to (/dev/shm)")
        d = tempfile.TemporaryDirectory(dir=shm)
        self.addCleanup(d.cleanup)
        a, there = self.photos("A", 8), Path(d.name) / "A"
        self.start()
        self.ipc("move", str(a), d.name)
        self.assertTrue(until(lambda: self.read()["toast"] == "Moved A", 25), self.read())
        self.assertFalse(a.exists())
        self.ipc("undo")
        row = self.rows(1)[0]
        self.assertEqual((row["title"], row["stop"]), ("Moving back to Home", True))
        self.assertTrue(until(lambda: " %" in self.read()["rows"][0]["status"]), self.read())
        self.ipc("shut")
        self.proc.wait(10)
        self.start()
        self.assertEqual(self.rows(1)[0]["title"], "Moving back to Home")
        return a, there

    def test_an_undo_between_disks_goes_on_too(self):
        a, there = self.undo_shut_in_the_middle()
        self.assertTrue(until(lambda: self.read()["toast"] == "Undone: moved back A", 25), self.read())
        self.assertEqual(len(list(a.iterdir())), 8)
        self.assertFalse(there.exists())
        self.assertEqual(self.records(), [])
        self.clean()

    def test_an_undo_stopped_by_the_next_window_can_go_on(self):
        a, there = self.undo_shut_in_the_middle()
        self.ipc("stop", "0")
        self.assertTrue(until(lambda: self.read()["toast"] == "Stopped: A not moved back"), self.read())
        self.assertFalse(a.exists())
        self.assertEqual(len(list(there.iterdir())), 8)
        self.ipc("undo")
        self.assertTrue(until(lambda: self.read()["toast"] == "Undone", 25), self.read())
        self.assertEqual(len(list(a.iterdir())), 8)
        self.assertFalse(there.exists())
        self.clean()

    def test_the_other_windows_show_it_and_take_it_over(self):
        def all_():
            try:
                return json.loads(self.ipc("all"))
            except ValueError:
                return []
        a = self.photos("A", 14)
        self.start()
        self.ipc("window")
        self.assertTrue(until(lambda: self.ipc("count") == "2"), self.log())
        self.ipc("copy", str(a), str(self.one))
        self.assertTrue(until(lambda: [w["rows"] for w in all_()] == [["Copying to One"]] * 2), all_())
        self.ipc("shut")                       # the one that began it
        self.assertTrue(until(lambda: self.ipc("count") == "1"), self.log())
        self.assertTrue(until(lambda: [w["rows"] for w in all_()] == [["Copying to One"]]), all_())
        self.assertTrue(until(lambda: [w["toast"] for w in all_()] == ["Copied A"], 25), all_())
        self.assertTrue(self.whole(a))
        self.clean()

    def test_reloaded_in_the_middle_the_row_comes_back(self):
        a = self.photos("A", 10)
        self.start()
        self.ipc("copy", str(a), str(self.one))
        self.rows(1)
        self.ipc("reload")
        self.assertTrue(until(lambda: [r["title"] for r in self.after_reload().get("rows", [])] == ["Copying to One"], 20), self.log())
        self.assertTrue(until(lambda: self.after_reload().get("toast") == "Copied A", 25), self.log())
        self.assertTrue(self.whole(a), list(self.one.iterdir()))


if __name__ == "__main__":
    unittest.main()
