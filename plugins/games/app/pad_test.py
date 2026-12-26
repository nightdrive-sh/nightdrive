#!/usr/bin/env python3
"""Games with a controller only (#5940): `.github/ci/check.py --test plugins/games/app/pad_test.py`. The real window offscreen on
a made-up library, and a made-up controller: its events go through the Xbox button's service (gamepad-home's Pads) to the
window's IPC as in use. No device of the kernel's is made, as the desktop's own service would read that one too, and no game
starts: what was asked of the games command is written down."""
import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "config/hypr/scripts")]
import draftapp  # noqa: E402
from draftapp import until  # noqa: E402
from gamepad_home_test import CODES, XBOX, load  # noqa: E402

NAMES = {"a": "BTN_SOUTH", "b": "BTN_EAST", "x": "BTN_NORTH", "y": "BTN_WEST", "lb": "BTN_TL", "rb": "BTN_TR"}
WAYS = {"left": ("ABS_HAT0X", -1), "right": ("ABS_HAT0X", 1), "up": ("ABS_HAT0Y", -1), "down": ("ABS_HAT0Y", 1)}


class Window(draftapp.Base):
    """The window and the controller; settings_test.py has its own tests on it"""
    name = "games"
    fields = """
            function bigPicture(): void { store.openBigPicture() }
            function read(): string {
                return JSON.stringify({ ready: store.loaded, view: win.view, game: (win.picked || {}).name || "", page: win.onPage,
                                        row: win.onPage ? gamePage.rows[gamePage.at].id : "", facts: gamePage.facts, error: store.error,
                                        rows: win.onPage ? gamePage.rows.map(r => [r.id, r.value || ""]) : [], typing: gamePage.typing, toast: toast.text || "" })
            }"""

    def make(self):
        self.plugin("games")
        self.probe()
        home = self.root / "home"
        games = self.games = [{"id": f"steam:{i}", "name": f"Game {i}", "source": "steam", "installed": i < 5, "state": "installed" if i < 5 else "library",
                  **({"size": 12_345_678_901, "played": 1766000000} if i < 5 else {})} for i in range(20)]
        (home / "games.json").write_text(json.dumps({"games": games}))
        script = home / ".config/hypr/scripts/games"
        script.parent.mkdir(parents=True)
        script.write_text('#!/bin/sh\nif [ "$1" = list ]; then exec cat "$HOME/games.json"; fi\n[ "$1 $2" = "big-picture status" ] && { echo "{\\"available\\": true}"; exit; }\n[ "$1 $3" = "settings --json" ] || echo "$*" >> "$HOME/asked"\nif [ "$1" = settings ]; then [ -e "$HOME/settings.json" ] || exit 1; case "$3" in options=refused*) echo "changed in Steam" >&2; exit 1;; esac; exec cat "$HOME/settings.json"; fi\n[ -e "$HOME/broken" ] && { echo "Steam is away" >&2; exit 1; }\necho "{}"\n')
        script.chmod(0o755)

    def setUp(self):
        super().setUp()
        self.start()
        self.service = load()
        self.service.ipc = lambda _app, *args: self.ipc(*args, target="games")
        self.pads = self.service.Pads()
        self.pads.armed = True          # as after its Xbox button
        self.dev = types.SimpleNamespace(info=types.SimpleNamespace(vendor=XBOX))

    def press(self, *buttons):
        for b in buttons:
            kind, code, on = ("EV_ABS", *WAYS[b]) if b in WAYS else ("EV_KEY", NAMES[b], 1)
            for value in (on, 0):
                self.pads.event(self.dev, types.SimpleNamespace(type=CODES[kind], code=CODES[code], value=value))
        self.assertTrue(self.pads.armed, self.log())
        return self.read()

    def asked(self):
        path = self.root / "home/asked"
        return path.read_text().split("\n")[:-1] if path.exists() else []

    def closed(self):
        self.proc.wait(10)
        self.no_errors()


class Pad(Window):
    def test_choose_and_start(self):
        self.assertEqual(self.press("right", "right")["game"], "Game 2")
        self.press("a")
        self.closed()
        self.assertEqual(self.asked(), ["launch steam:2 --json"])

    def test_a_games_page(self):
        now = self.press("right", "x")
        self.assertEqual((now["game"], now["page"], now["row"]), ("Game 1", True, "play"))
        self.assertIn("12 GB", now["facts"])
        self.assertIn("last played", now["facts"])
        now = self.press("down", "down", "right")
        self.assertEqual((now["game"], now["page"], now["row"]), ("Game 2", True, "play"), "the game beside, from its first row")
        now = self.press("b")
        self.assertEqual((now["game"], now["page"]), ("Game 2", False), "back to the covers")
        self.assertEqual(self.press("x", "rb")["page"], False, "the other view's covers")
        self.assertEqual(self.press("lb")["game"], "Game 2")
        self.press("x", "down", "a")
        self.closed()
        self.assertEqual(self.asked(), ["properties steam:2"])

    def test_the_row_holds_as_the_list_changes(self):
        self.assertEqual(self.press("right", "x", "down")["row"], "properties")
        self.games[1]["size"] = 99_000_000_000
        (self.root / "home/games.json").write_text(json.dumps({"games": self.games}))
        self.assertTrue(until(lambda: "99 GB" in self.read().get("facts", "")), self.read())
        self.assertEqual((self.read()["game"], self.read()["row"]), ("Game 1", "properties"))
        (self.root / "home/broken").touch()
        self.press("a")
        self.assertTrue(until(self.asked))
        self.assertTrue(until(lambda: self.read().get("error") == "Steam is away"), self.read())
        self.assertIsNone(self.proc.poll(), "it stays open to say why")

    def test_start_from_the_page(self):
        self.press("x", "a")
        self.closed()
        self.assertEqual(self.asked(), ["launch steam:0 --json"])

    def test_big_picture(self):
        """Offered once the command has said Steam is here"""
        self.assertTrue(until(lambda: self.ipc("bigPicture") or self.asked()))
        self.assertEqual(set(self.asked()), {"big-picture"})

    def test_back_goes_out(self):
        self.press("x", "b")
        self.ipc("pad", "b", target="games")
        self.closed()
        self.assertEqual(self.asked(), [])

    def test_one_not_installed_asks_twice_there_too(self):
        now = self.press("rb", *["right"] * 6, "x")
        self.assertEqual((now["game"], now["row"], "not installed" in now["facts"]), ("Game 6", "play", True))
        self.press("a")
        self.assertEqual(self.asked(), [])
        self.press("a")
        self.assertTrue(until(self.asked))
        self.closed()
        self.assertEqual(self.asked(), ["launch steam:6 --json"])


if __name__ == "__main__":
    unittest.main()
