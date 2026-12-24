#!/usr/bin/env python3
"""Studio's place over a crash, a restart and the user's close (StudioKeep.qml, #5906; kit/placeapp.py runs it): a song
that isn't the newest, its second track, the marker, the panel's page and the roll zoomed in. A stand-in for the sound
engine reads and writes the made-up songs, so nothing sounds."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402

ENGINE = """#!%s
import json, pathlib, sys
def say(**m): print(json.dumps(m), flush=True)
say(ev="ready", protocol=14, audio={"ok": True}, soundfont="Made up", kits=[], programs=[], drumRows=[])
for line in sys.stdin:
    m = json.loads(line)
    path = pathlib.Path(m.get("path") or "/")
    if m["cmd"] == "songs":
        say(ev="songs", songs=[{"path": str(p), "name": p.stem, "modified": 0} for p in sorted(path.glob("*.studio"))])
    elif m["cmd"] == "load":
        try: say(ev="loaded", path=str(path), project=json.loads(path.read_text()))
        except ValueError: say(ev="error", message="no song")
    elif m["cmd"] == "save":
        path.write_text(json.dumps(m["project"]))
        say(ev="saved", path=str(path))
    elif m["cmd"] == "play":
        (path.home() / "played").touch()
    elif m["cmd"] == "quit":
        break
""" % sys.executable


class Studio(placeapp.Case):
    name = "studio"
    fields = """
            function read(): string { const s = studio.songModel, r = studio.pianoRoll.zoomState()
                return JSON.stringify({ ready: !!s.project && studioKeep.live, song: s.project ? s.project.name : "", track: s.picked, marker: studio.marker, grid: studio.grid,
                    page: studio.panelPage, zoom: r.zoom, x: Math.round(r.viewX), y: Math.round(studio.pianoRoll.viewY) }) }
            function go(): void {
                studio.engine.send({ cmd: "load", path: studio.folder + "/B.studio" })
            }
            function there(): void {
                studio.songModel.pick(1); studio.marker = 9; studio.grid = 0.5; studio.showPage("mixer")
                Qt.callLater(() => studio.pianoRoll.resume({ zoom: 4, beat: 8, row: 3 }))
            }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("studio")
        self.probe()
        home = self.root / "home"
        engine = home / "engine"
        engine.write_text(ENGINE)
        engine.chmod(0o755)
        self.songs = home / "Songs"
        self.songs.mkdir()
        self.env.update(STUDIO_ENGINE=str(engine), STUDIO_SONGS=str(self.songs))
        for name in "ABC":
            (self.songs / f"{name}.studio").write_text(json.dumps({
                "version": 1, "name": name, "tempo": 110, "bars": 8, "beatsPerBar": 4, "scale": {"root": 9, "mode": "minor"},
                "tracks": [{"id": i, "kind": "synth", "name": f"Track {i}", "notes": [{"t": 0, "key": 60, "len": 1, "vel": 100}]} for i in (1, 2)]}))

    def there(self, now):
        return now.get("song") == "B"

    def went(self):
        super().went()
        self.ipc("there")
        now = self.still()
        self.assertEqual([now[k] for k in ("track", "marker", "grid", "page", "zoom")], [1, 9, 0.5, "mixer", 4])
        self.assertGreater(now["x"], 100)
        self.assertGreater(now["y"], 10)
        return now

    def rest(self, now):
        return [now[k] for k in ("song", "track", "marker", "page", "zoom", "x")] == ["A", 0, 0, "sound", 1, 0]

    def tearDown(self):
        self.assertFalse((self.root / "home/played").exists())

    def test_a_song_gone_or_broken(self):
        self.went()
        for spoil in (lambda: (self.songs / "B.studio").write_text("{"), lambda: (self.songs / "B.studio").unlink()):
            self.restart()
            d = json.loads(self.file.read_text())
            d["place"]["song"] = str(self.songs / "B.studio")
            self.file.write_text(json.dumps(d))
            spoil()
            self.start()
            now = self.still()
            self.assertEqual((now["song"], now["track"], now["page"]), ("A", 0, "sound"))


if __name__ == "__main__":
    unittest.main()
