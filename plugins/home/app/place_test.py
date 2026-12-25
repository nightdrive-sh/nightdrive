#!/usr/bin/env python3
"""Home's place over a crash, a restart and the user's close (HomeKeep.qml, #5906; kit/placeapp.py runs it): the last
group's page scrolled to a block in a section that was closed, the keys on it. No Home Assistant is set up in the test's
home, so nothing can be switched."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402


class Home(placeapp.Case):
    name = "home"
    fields = """
            function read(): string {
                return JSON.stringify({ ready: store.loaded && homeKeep.kept === null, room: win.room ? win.room.id : "", key: page.key,
                    inPage: win.inPage, open: page.open, y: Math.round(page.view.contentY) })
            }
            function go(): void { win.pickRoom("group2"); page.toggleOpen("shut"); page.show("shut30"); win.inPage = true }
            function shut(): void { win.closed() }
            function asked(): void { homeKeep.drop(); win.pickRoom("group1") }"""

    def make(self):
        self.plugin("home")
        self.probe()
        self.env["XDG_CONFIG_HOME"] = str(self.root / "home/.config")
        self.settings = self.root / "home/.config/nightdrive/settings/home.json"
        self.settings.parent.mkdir(parents=True)
        self.rooms(range(4))

    def rooms(self, which):
        def blocks(r, s):
            return [{"id": f"{s}{i}", "type": "light", "entity": f"light.{s}_{r}_{i}", "name": f"Lamp {i}"} for i in range(40)]
        self.settings.write_text(json.dumps({"rooms": [
            {"id": f"group{r}", "name": f"Group {r}", "lights": [{"id": b["entity"]} for s in ("top", "shut") for b in blocks(r, s)],
             "sections": [{"id": "s1", "blocks": blocks(r, "top")}, {"id": "s2", "title": "Shut", "closed": True, "blocks": blocks(r, "shut")}]}
            for r in which]}))

    def there(self, now):
        return (now["room"], now["key"], now["inPage"]) == ("group2", "shut30", True) and now["y"] > 300

    def rest(self, now):
        return (now["room"], now["key"], now["inPage"], now["open"], now["y"]) == ("group2", "top0", False, {}, 0)

    def test_a_group_that_is_gone(self):
        self.went()
        self.restart()
        self.rooms((0, 1, 3))
        self.start()
        now = self.still()
        self.assertEqual((now["room"], now["key"], now["inPage"]), ("group0", "top0", False))


if __name__ == "__main__":
    unittest.main()
