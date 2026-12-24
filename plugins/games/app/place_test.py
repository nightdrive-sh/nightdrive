#!/usr/bin/env python3
"""Games' place over a crash, a restart and the user's close (GamesKeep.qml, #5906; kit/placeapp.py runs it): the view,
the game picked in each and the scroll, on a made-up library. No game starts."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402


class Games(placeapp.Case):
    name = "games"
    fields = """
            function read(): string {
                return JSON.stringify({ ready: store.loaded, view: win.view, game: (win.picked || {}).name || "", y: Math.round(grid.contentY - grid.originY), other: win.kept[0].id })
            }
            function go(): void {
                grid.currentIndex = 2; win.keep(); win.setView(1)
                Qt.callLater(() => { grid.currentIndex = 50; win.keep(); grid.positionViewAtIndex(50, GridView.Center) })
            }
            function shut(): void { win.closed() }"""

    def games(self, *gone):
        (self.root / "home/games.json").write_text(json.dumps({"games": [
            {"id": f"g{i}", "name": f"Game {i}", "source": "steam", "installed": i < 5, "state": "installed" if i < 5 else "library"}
            for i in range(80) if i not in gone]}))

    def make(self):
        self.plugin("games")
        self.probe()
        self.games()
        script = self.root / "home/.config/hypr/scripts/games"
        script.parent.mkdir(parents=True)
        script.write_text('#!/bin/sh\n[ "$1" = list ] && cat "$HOME/games.json"\n')
        script.chmod(0o755)

    def there(self, now):
        return (now.get("view"), now.get("game"), now.get("other")) == (1, "Game 50", "g2") and now["y"] > 300

    def rest(self, now):
        return (now["view"], now["game"], now["y"] <= 0) == (1, "Game 0", True)

    def test_a_game_gone(self):
        self.went()
        self.restart()
        self.games(50)
        self.start()
        self.assertEqual(self.still()["game"], "Game 51")


if __name__ == "__main__":
    unittest.main()
