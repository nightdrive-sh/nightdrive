#!/usr/bin/env python3
"""The shared keys in Deck's window (kit/appkeys_case.py, #5667), on a made-up shelf and queue. Nothing plays: `deck` is a
stand-in that answers with no data and takes a song out of its state file's queue."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

DECK = """#!/usr/bin/env python3
import json, os, sys
args, path = sys.argv[1:], os.environ["XDG_RUNTIME_DIR"] + "/deck/state.json"
if args[:2] == ["ctl", "unqueue"]:
    with open(path) as f:
        state = json.load(f)
    state["info"]["queue"].pop(int(args[2]))
    with open(path + ".new", "w") as f:
        json.dump(state, f)
    os.replace(path + ".new", path)
print({"genre": "[]", "christmas": '{"tracks": [], "season": false}'}.get(args[0], '{"albums": [], "tracks": []}'))
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Deck(appkeys_case.Case):
    APP, FOLDER = "deck", "plugins/deck/app"
    PLACES = {"shelf": ["j"], "queue": ["5", "j"], "sections": ["Tab", "j"], "narrow shelf": ["j"], "narrow sections": ["Tab", "j"]}
    STUBS = {"deck": DECK}
    STILL = {("queue", "l"): "a letter that moves about the lists never starts music (Actions.open, #4129); ⏎ and p do"}

    def right(self, token, a, b):
        # An artist opens to its albums, in the list's place
        if appkeys_case.OWNER[token] == "open" and not self.side(a) and [r["text"] for r in a["rows"]] != [r["text"] for r in b["rows"]]:
            return not self.side(b)
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        data = home / ".local/share/deck"
        data.mkdir(parents=True)
        (data / "shelf.json").write_text(json.dumps([
            {"uri": "spotify:album:%d" % i, "name": "Album %d" % i, "artist": "Artist %d" % i, "year": 2000 + i} for i in range(5)]))
        # Its first start's offer to set it up, put aside
        (home / ".config/deck").mkdir()
        (home / ".config/deck/window.json").write_text('{"setupDismissed": true}')
        run = Path(env["XDG_RUNTIME_DIR"]) / "deck"
        run.mkdir()
        # Paused, so nothing moves by itself; its pid is one that always lives
        (run / "state.json").write_text(json.dumps({"pid": 1, "updated_ms": 0, "info": {
            "playing": False, "title": "Song", "artist": "Artist 0", "album": "Album 0", "album_uri": "spotify:album:0",
            "track_uri": "spotify:track:0", "duration_ms": 180000, "position_ms": 1000, "liked": False,
            "queue": [{"uri": "spotify:track:q%d" % i, "title": "Queued %d" % i, "artist": "Artist 1", "duration_ms": 60000}
                      for i in range(4)]}}))

    def test_from_the_sections(self):
        """With the keys in the sections, no key acts on what shows beside them (#5667)."""
        app, was = self.go("sections")
        for key in ("d", "Delete", "ctrl+BackSpace"):
            now = app.press(key, quiet=300)
            self.assertEqual((now["rows"], now["texts"], now["panels"], now["field"], self.side(now)),
                             (was["rows"], was["texts"], was["panels"], was["field"], True), key)


if __name__ == "__main__":
    appkeys_case.main()
