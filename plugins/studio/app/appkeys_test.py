#!/usr/bin/env python3
"""The shared keys in Studio's window (kit/appkeys_case.py, #5667), on four made-up songs: the song itself (its tracks and
the roll) and the list of songs over it (⌘O). No sound and no MIDI: a stand-in for the sound engine that only reads and writes songs."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

# engine/docs/protocol.md's few words the window needs to open a song
ENGINE = """#!/usr/bin/env python3
import json, pathlib, sys
def say(**m): print(json.dumps(m), flush=True)
say(ev="ready", protocol=14, audio={"ok": True}, soundfont="Made up", kits=[], programs=[], drumRows=[])
for line in sys.stdin:
    m = json.loads(line)
    path = pathlib.Path(m.get("path") or "/")
    if m["cmd"] == "songs":
        say(ev="songs", songs=[{"path": str(p), "name": p.stem, "modified": int(p.stat().st_mtime)}
                               for p in sorted(path.glob("*.studio"))])
    elif m["cmd"] == "load":
        say(ev="loaded", path=str(path), project=json.loads(path.read_text()))
    elif m["cmd"] == "save":
        path.write_text(json.dumps(m["project"]))
        say(ev="saved", path=str(path))
    elif m["cmd"] == "quit":
        break
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Studio(appkeys_case.Case):
    APP, FOLDER = "studio", "plugins/studio/app"
    PLACES = {"song": ["j"], "songs": ["ctrl+o", "j"]}
    SKIP = {"⌘A": "it selects the roll's notes, drawn on a canvas (select_test.py)"}
    STILL = {("song", "Del"): "it deletes the selected notes; a whole track goes only with ⌘⌫, never by a missed selection"}
    STUBS = {"nightstudio-engine": ENGINE}
    STAYS = ("nightstudio-engine serve",)

    def ready(self, s):
        return len(s["nav"]) == 4

    # The song's own list is its tracks, in the sidebar, with no frame of the keys: they are the roll's too
    def pick(self, s):
        return super().pick(s) if s["rows"] else appkeys_case.nav_pick(s)

    def count(self, s):
        return len(s["rows"] or s["nav"])

    def right(self, token, a, b):
        if appkeys_case.OWNER[token] == "new":
            return not b["panels"] and all(n["label"] != "Track 0" for n in b["nav"])
        if a["panels"] and appkeys_case.OWNER[token] == "open":
            return not b["panels"] and not b["rows"]
        return super().right(token, a, b)

    def test_cut_notes(self):
        app = self.fresh()
        notes = lambda: [(n["t"], n["key"]) for n in json.loads(app.call("studio", "song"))["tracks"][0]["notes"]]
        app.press("Home")
        app.call("studio", "selectBox", 0, 40, 4, 80, "true")
        app.press("ctrl+x")
        self.assertEqual(notes(), [], "cut")
        app.call("studio", "setMarker", 8)
        app.press("ctrl+v")
        self.assertEqual(notes(), [(8, 60)], "pasted at the marker")
        app.press("ctrl+z", "ctrl+z")
        self.assertEqual(notes(), [(2, 60)], "undone")

    @classmethod
    def fill(cls, home, env):
        env["STUDIO_SONGS"] = str(home / "Music/Studio")
        (home / "Music/Studio").mkdir(parents=True)
        for i in range(4):
            (home / ("Music/Studio/Song %d.studio" % i)).write_text(json.dumps({
                "version": 1, "name": "Song %d" % i, "tempo": 110, "bars": 4, "beatsPerBar": 4, "loopStart": 0, "loopEnd": 0,
                "tracks": [{"id": n + 1, "kind": "synth", "name": "Track %d" % n,
                            "notes": [{"t": 2, "len": 1, "key": 60, "vel": 100}]} for n in range(4)]}))


if __name__ == "__main__":
    appkeys_case.main()
