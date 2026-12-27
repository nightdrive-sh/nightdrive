#!/usr/bin/env python3
"""Settings' place over a crash, a restart and the user's close (SettingsKeep.qml, #5906; kit/placeapp.py runs it): a row
far down a page, a page inside a page, a view, and a search. The home and the commands are testhome's: no setting of the
desk is read or changed."""
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "config/settings")]
import appkeys  # noqa: E402
import placeapp  # noqa: E402
import testhome  # noqa: E402
from placeapp import until  # noqa: E402


class Data(placeapp.Base):
    name = "settings"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string {
                const v = win.grid ? walls : list, r = win.shown[win.index]
                return JSON.stringify({ ready: model.pages.length > 0 && settingsKeep.kept === null, page: win.page, trail: win.trail.map(r => r.id), row: r ? r.id : "",
                    view: win.view ? win.view.at : "", rows: win.shown.length, search: search.text, top: win.view ? -1 : v.indexAt(100, v.contentY + 8) })
            }
            function go(): void { """ + self.go + """ }
            function into(id: string): bool { const r = win.shown.find(r => r.id === id); if (!r) return false; win.enter(r); return true }
            function nth(i: int): void { win.pick(i) }
            function pick(i: int): void { win.view.pick(i) }
            function shut(): void { win.closed() }"""

    @property
    def file(self):
        return self.root / "home/.local/state/settings/place.json"

    def make(self):
        # The appkeys tests' home, as testhome fills it, under this test's own folder
        made, env = appkeys.testwin_home.make(repo=str(ROOT), window="settings-place")
        self.addCleanup(shutil.rmtree, made, ignore_errors=True)
        shutil.rmtree(self.root / "home")
        (self.root / "home").symlink_to(env["HOME"])
        self.env = {k: v for k, v in env.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
        self.env.update(appkeys.OFFSCREEN)
        home = Path(self.env["HOME"])
        for name, text in testhome.STUBS.items():
            path = home / ".local/bin" / name
            path.unlink(missing_ok=True)
            path.write_text(text)
            path.chmod(0o755)
        self.app = appkeys.mirror(ROOT, "config/settings", self.root / "tree", {**appkeys.STAND_INS, **testhome.STAND_INS})
        shell = self.app / "shell.qml"
        shell.unlink()                      # a link to the checkout's: a copy for the probe
        shutil.copy(ROOT / "config/settings/shell.qml", shell)
        testhome.fill(home, self.env)
        self.probe()

    def do(self, *args):
        self.assertTrue(until(lambda: self.ipc(*args) == "true"), (args, self.read(), self.log()))


class Row(Data, placeapp.Case):
    """A row in the middle of a long page, scrolled past its first ones"""
    go = 'win.show("behaviour", ""); Qt.callLater(() => { win.pick(9); list.positionViewAtIndex(5, ListView.Beginning) })'

    def there(self, now):
        return now["page"] == "behaviour" and now["top"] == 5

    def rest(self, now):
        return (now["page"], now["trail"], now["top"]) == ("behaviour", [], 0) and now["row"] != self.row

    def went(self):
        was = super().went()
        self.row = was["row"]
        self.assertTrue(self.row)
        return was

    def test_settings_name_goes_over_it(self):
        """`settings NAME` once it runs, and before anything is back"""
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: self.read()), self.log())
        self.ipc("openView", "sound", "volume", "", target="settings")
        self.assertTrue(until(lambda: self.read().get("row") == "volume"), f"{self.read()}\n{self.log()}")     # Sound's rows are read first (#6167)
        now = self.still()
        self.assertEqual((now["page"], now["row"]), ("sound", "volume"))

    def test_the_users_pick_before_the_row_comes(self):
        """The kept row still to come (a network, read late): the user's own pick meanwhile stays theirs"""
        self.went()
        self.restart()
        text = self.file.read_text()
        self.assertIn(f'"row":"{self.row}"', text)
        self.file.write_text(text.replace(f'"row":"{self.row}"', '"row":"late"'))
        self.launch()
        self.assertTrue(until(lambda: (self.read() or {}).get("rows")), self.log())
        self.assertFalse(self.read()["ready"])
        self.ipc("nth", "0")
        self.assertTrue(until(lambda: self.read()["ready"], 2), "given up at once, not after the wait")
        self.assertEqual(self.read()["top"], 0)

    def test_what_is_gone(self):
        self.went()
        self.restart()
        text = self.file.read_text()
        for was, now in (('"page":"behaviour"', '"page":"made-up"'), ('"trail":[]', '"trail":["made-up"]')):
            self.assertIn(was, text)
            self.file.write_text(text.replace(was, now))
            self.start()
            self.assertEqual(self.still()["trail"], [])
            self.assertEqual(self.read()["page"], "appearance" if "page" in was else "behaviour")
            self.kill()


class Inside(Data, placeapp.Round):
    """The first page inside a page that has rows of its own to read: Startup's apps"""
    go = 'win.show("apps", "")'

    def there(self, now):
        return now["page"] == "apps" and now["rows"] > 3

    def went(self):
        super().went()
        self.do("into", "startup")
        self.assertTrue(until(lambda: self.read()["rows"] > 2), self.read())
        self.ipc("nth", "2")
        now = self.still()
        self.assertEqual(now["trail"], ["startup"])
        self.assertTrue(now["row"].startswith("startup:"), now)
        return now

    def rest(self, now):
        return (now["page"], now["trail"]) == ("apps", [])


class View(Data, placeapp.Round):
    """Claude's access, on its third area"""
    go = 'win.show("claude", "")'

    def there(self, now):
        return now["page"] == "claude" and now["rows"] > 3

    def went(self):
        super().went()
        self.do("into", "claude-access")
        self.assertTrue(until(lambda: self.read()["view"]), self.read())
        self.ipc("pick", "2")
        now = self.still()
        self.assertEqual(now["trail"], ["claude-access"])
        self.assertTrue(now["view"])
        return now

    def rest(self, now):
        return (now["page"], now["trail"], now["view"]) == ("claude", [], "")


class Search(Data, placeapp.Round):
    go = 'search.text = "sound"; Qt.callLater(() => win.pick(2))'

    def there(self, now):
        return now["search"] == "sound" and now["rows"] > 2 and now["row"] != ""

    def rest(self, now):
        return (now["page"], now["search"]) == ("appearance", "")


if __name__ == "__main__":
    unittest.main()
