#!/usr/bin/env python3
"""Studio's songs to the Hub (songsync.py, #5328): when a song is exported and when it is skipped (unchanged, edited
less than a minute ago), a rename taking its export along without a render, a deleted song's export going, the switch
(off, on by default only with a Hub) and another computer's folder left alone. The whole sync runs with a stand-in
for the engine's render (a WAV of the song's bars) and the real ffmpeg, in a throwaway home.

    .github/ci/check.py --test plugins/studio/app/songsync_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "songsync.py"
sys.path.insert(0, str(HERE))
import songsync  # noqa: E402

# The stand-in render: a silent 48 kHz stereo WAV two seconds a bar, and a line in a log for each render
RENDER = r'''
import json, sys, wave
song, out, log = sys.argv[1], sys.argv[2], sys.argv[3]
bars = json.load(open(song))["bars"]
with open(log, "a") as f:
    f.write(song + "\n")
with wave.open(out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
    w.writeframes(b"\0\0\0\0" * 48000 * 2 * bars)
'''


def song(folder, name, bars=2, age=120):
    p = folder / (name + ".studio")
    p.write_text(json.dumps({"version": 1, "name": name, "bars": bars, "tracks": []}), encoding="utf-8")
    t = time.time() - age
    os.utime(p, (t, t))
    return p


class Plan(unittest.TestCase):
    """The rules alone: plan() reads the folders and renders nothing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.songs = Path(self.tmp.name) / "Studio"
        self.out = Path(self.tmp.name) / "hub/host"
        self.songs.mkdir()
        self.out.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def exported(self, stem, path, name=None):
        (self.out / (stem + ".m4a")).write_bytes(b"m4a")
        (self.out / (stem + ".json")).write_text(json.dumps({"name": name or stem, "sha": songsync.sha(path)}))

    def test_a_new_song_left_alone_a_minute_is_exported(self):
        song(self.songs, "Tune", age=61)
        self.assertEqual([("export", "Tune")], songsync.plan(self.songs, self.out, True))

    def test_a_song_edited_within_the_minute_waits(self):
        song(self.songs, "Tune", age=20)
        (what, stem, left), = songsync.plan(self.songs, self.out, True)
        self.assertEqual(("later", "Tune"), (what, stem))
        self.assertAlmostEqual(40, left, delta=2)

    def test_an_unchanged_song_is_skipped_and_a_changed_one_exported_again(self):
        p = song(self.songs, "Tune")
        self.exported("Tune", p)
        self.assertEqual([("skip", "Tune")], songsync.plan(self.songs, self.out, True))
        os.utime(p)     # saved again, the same bytes: still skipped (its sha, not its time)
        self.assertEqual([("skip", "Tune")], songsync.plan(self.songs, self.out, True, now=time.time() + 120))
        song(self.songs, "Tune", bars=4)
        self.assertEqual([("export", "Tune")], songsync.plan(self.songs, self.out, True))

    def test_half_an_export_is_made_again(self):
        p = song(self.songs, "Tune")
        self.exported("Tune", p)
        (self.out / "Tune.m4a").unlink()
        self.assertEqual([("export", "Tune")], songsync.plan(self.songs, self.out, True))

    def test_a_renamed_song_takes_its_export_along_at_once(self):
        p = song(self.songs, "Tune")
        self.exported("Tune", p)
        p.rename(self.songs / "Better.studio")
        os.utime(self.songs / "Better.studio")      # just now: a rename needs no quiet minute
        self.assertEqual([("move", "Tune", "Better")], songsync.plan(self.songs, self.out, True))

    def test_a_deleted_songs_export_goes(self):
        p = song(self.songs, "Tune")
        self.exported("Tune", p)
        p.unlink()
        self.assertEqual([("delete", "Tune")], songsync.plan(self.songs, self.out, True))

    def test_off_takes_every_export_away_and_exports_nothing(self):
        p = song(self.songs, "Tune")
        self.exported("Tune", p)
        song(self.songs, "New")
        self.assertEqual([("delete", "Tune")], songsync.plan(self.songs, self.out, False))

    def test_only_its_own_exports_are_deleted_or_written_over(self):
        # Another computer of the same name shares the folder (no `sync join` name): its songs aren't this one's
        theirs = song(self.songs.parent, "Theirs")
        self.exported("Theirs", theirs)
        other = song(self.songs.parent, "Tune-elsewhere", bars=5)
        self.exported("Tune", other)
        p = song(self.songs, "Tune")
        self.assertEqual([("theirs", "Tune")], songsync.plan(self.songs, self.out, True, mine={}))
        self.assertEqual([], songsync.plan(self.songs, self.out, False, mine={}))
        # This computer's own: deleted when its song goes, and all of them when off
        self.exported("Tune", p)
        p.unlink()
        self.assertEqual([("delete", "Tune")], songsync.plan(self.songs, self.out, True, mine={"Tune": "x"}))
        self.assertEqual([("delete", "Tune")], songsync.plan(self.songs, self.out, False, mine={"Tune": "x"}))


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Sync(unittest.TestCase):
    """The whole sync as the window runs it, in a throwaway home."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.songs = self.root / "Music/Studio"
        self.songs.mkdir(parents=True)
        self.hub = self.root / ".local/share/nightdrive/studio-hub"
        self.log = self.root / "renders.log"
        render = self.root / "render.py"
        render.write_text(RENDER)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "STUDIO_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(self.root), NIGHTDRIVE_HOST="desk")
        # A wrapper that gives the render its log after the song and WAV songsync adds
        self.env["STUDIO_RENDER"] = "%s -I %s" % (sys.executable, self.root / "wrap.py")
        (self.root / "wrap.py").write_text("import subprocess, sys\nsys.exit(subprocess.call([sys.executable, '-I', %r, "
                                           "sys.argv[1], sys.argv[2], %r]))\n" % (str(render), str(self.log)))

    def tearDown(self):
        self.tmp.cleanup()

    def hub_set(self, on=True):
        conf = self.root / ".config/nightdrive/hub.json"
        conf.parent.mkdir(parents=True, exist_ok=True)
        if on:
            conf.write_text('{"url": "https://hub.example"}')
        else:
            conf.unlink(missing_ok=True)

    def setting(self, value):
        subprocess.run([sys.executable, "-I", str(HERE.parents[2] / "config/hypr/scripts/ndsettings.py"), "set",
                        "studio", "hubSync=" + ("" if value is None else json.dumps(value))],
                       env=self.env, check=True, capture_output=True)

    def run_sync(self, *more):
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "sync", "--songs", str(self.songs), *more],
                           env=self.env, capture_output=True, text=True, timeout=120)
        self.assertEqual(0, p.returncode, p.stderr)
        return json.loads(p.stdout)

    def renders(self):
        return len(self.log.read_text().splitlines()) if self.log.exists() else 0

    def files(self):
        return sorted(str(p.relative_to(self.hub)) for p in self.hub.rglob("*")) if self.hub.exists() else []

    def test_without_a_hub_nothing_is_exported_until_switched_on(self):
        song(self.songs, "Tune")
        self.assertTrue(self.run_sync()["off"])
        self.assertEqual([], self.files())
        self.setting(True)
        self.assertEqual(["Tune"], self.run_sync()["exported"])

    def test_export_skip_rename_delete_and_off(self):
        self.hub_set()
        song(self.songs, "Tune", bars=3)
        fresh = song(self.songs, "Fresh", age=5)
        got = self.run_sync()
        self.assertEqual((["Tune"], []), (got["exported"], got["errors"]))
        self.assertAlmostEqual(55, got["later"], delta=3)      # Fresh: the window's timer comes back for it
        self.assertEqual(["desk", "desk/Tune.json", "desk/Tune.m4a"], self.files())
        meta = json.loads((self.hub / "desk/Tune.json").read_text())
        self.assertEqual(("Tune", 6.0), (meta["name"], meta["seconds"]))
        # The AAC is as long as the song (ffprobe ships with ffmpeg)
        if shutil.which("ffprobe"):
            secs = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                   str(self.hub / "desk/Tune.m4a")], capture_output=True, text=True).stdout
            self.assertAlmostEqual(6.0, float(secs), delta=0.1)
        # Nothing changed: no render
        fresh.unlink()
        self.assertEqual([], self.run_sync()["exported"])
        self.assertEqual(1, self.renders())
        # Renamed: the export follows without a render, under the song's new name inside
        p = self.songs / "Tune.studio"
        project = json.loads(p.read_text())
        p.unlink()
        (self.songs / "Night.studio").write_text(json.dumps(project))
        got = self.run_sync()
        self.assertEqual([["Tune", "Night"]], got["moved"])
        self.assertEqual(["desk", "desk/Night.json", "desk/Night.m4a"], self.files())
        self.assertEqual(1, self.renders())
        # Another computer's songs, come from the Hub, are never touched
        (self.hub / "laptop").mkdir()
        (self.hub / "laptop/Tune.m4a").write_bytes(b"m4a")
        (self.hub / "laptop/Tune.json").write_text("{}")
        # A same-named computer's song in this folder (come from the Hub): never deleted nor written over
        (self.hub / "desk/Other.m4a").write_bytes(b"m4a")
        (self.hub / "desk/Other.json").write_text('{"name": "Other", "sha": "elsewhere"}')
        # Deleted: its export goes
        (self.songs / "Night.studio").unlink()
        self.assertEqual(["Night"], self.run_sync()["deleted"])
        self.assertEqual(["desk", "desk/Other.json", "desk/Other.m4a", "laptop", "laptop/Tune.json", "laptop/Tune.m4a"],
                         self.files())
        # Off: this computer's exports go, and none are made
        song(self.songs, "Again")
        self.run_sync()
        self.assertIn("desk/Again.m4a", self.files())
        self.setting(False)
        got = self.run_sync()
        self.assertEqual((True, ["Again"], []), (got["off"], got["deleted"], got["exported"]))
        self.assertEqual(["desk", "desk/Other.json", "desk/Other.m4a", "laptop", "laptop/Tune.json", "laptop/Tune.m4a"],
                         self.files())

    def test_wait_exports_a_song_once_its_minute_is_over(self):
        self.hub_set()
        song(self.songs, "Tune", age=58)
        start = time.time()
        got = self.run_sync("--wait")
        self.assertEqual(["Tune"], got["exported"])
        self.assertGreaterEqual(time.time() - start, 2)

    def test_a_render_that_fails_is_said_and_leaves_nothing(self):
        self.hub_set()
        song(self.songs, "Tune")
        self.env["STUDIO_RENDER"] = "false"
        got = self.run_sync()
        self.assertEqual(([], 1), (got["exported"], len(got["errors"])))
        self.assertEqual([], [f for f in self.files() if f.endswith((".m4a", ".json", ".part"))])


if __name__ == "__main__":
    unittest.main()
