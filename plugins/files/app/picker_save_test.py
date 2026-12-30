#!/usr/bin/env python3
"""⏎ in another app's Save window (#6338): `.github/ci/check.py --test plugins/files/app/picker_save_test.py`.
picker.qml itself, offscreen, with real keys and clicks: it opens with the name picked, ⏎ saves from the field, from a
place clicked in the sidebar and from the list with no row picked, and a file that is there is asked about first."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/files/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

APP = "plugins/files/app"
MARK = "\n    // For tests, as the keys"
PROBE = """
    IpcHandler {
        target: "probe"
        function state(): string {
            const w = win.item, f = w.pickBar.field
            return JSON.stringify({ focus: f.activeFocus, name: f.text, selected: f.selectedText, path: w.path,
                                    picked: w.picked ? w.picked.name : "", listed: w.shown.length, pane: w.pane })
        }
        // Real clicks: on the sidebar's place of that name, and on the list, at y of it or up from its foot
        function place(label: string): void { const r = shell.find(win.item.contentItem, label); mouse.mouseClick(r, r.width / 2, r.height / 2, Qt.LeftButton, Qt.NoModifier, -1) }
        function list(y: int): void { const v = win.item.view; mouse.mouseClick(v, 60, y < 0 ? v.height + y : y, Qt.LeftButton, Qt.NoModifier, -1) }
    }
    TestEvent { id: mouse }
    function find(o, label) {
        if (o.glyphItem !== undefined && o.label === label) return o
        for (let i = 0; i < o.children.length; i++) { const r = find(o.children[i], label); if (r) return r }
        return null
    }
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class PickerSave(unittest.TestCase):
    def open(self, folder="Work", **request):
        def fill(home, env):
            appkeys_test.Files.fill(home, env)
            (home / "Play/draft.txt").write_text("There already\n")
            (home / "Empty").mkdir()
            pick = home / "pick"
            pick.mkdir()
            (pick / "request.json").write_text(json.dumps({
                "mode": "save", "title": "Save", "accept": "", "multiple": False, "directory": False, "name": "draft.txt",
                "folder": str(home / folder) if folder else "", "file": "", "filters": [], "files": [], **request}))
            env["FILES_PICK"] = str(pick)
        text = (ROOT / APP / "picker.qml").read_text()
        self.assertIn(MARK, text)
        text = text.replace(MARK, PROBE + MARK, 1).replace("import QtQuick\n", "import QtQuick\nimport QtTest\n", 1)
        self.app = appkeys.App(APP, fill, stubs=appkeys_test.Files.STUBS, stays=("listing.py", "findmnt"),
                               stand_ins={APP + "/shell.qml": text})
        self.addCleanup(self.app.close)
        self.home = self.app.home

    def probe(self):
        return json.loads(self.app.call("probe", "state") or "{}")

    def until(self, test, what):
        self.app.until(lambda s: test(self.probe()))
        s = self.probe()
        self.assertTrue(test(s), "%s: %s" % (what, s))
        return s

    def click(self, *at):
        self.app.call("probe", *at)
        self.app.state()

    def goes_to(self, place):
        self.click("place", place)
        self.until(lambda s: s["path"] == str(self.home / place) and s["listed"], place)

    def answer(self):
        """What the app gets, once the window has closed with it."""
        self.app.proc.wait(30)
        return json.loads((self.home / "pick/answer.json").read_text()).get("paths")

    def test_opens_on_the_name(self):
        self.open()
        self.until(lambda s: s["focus"] and s["selected"] == "draft" and s["listed"], "the name without its ending")
        self.app.press("Return")
        self.assertEqual(self.answer(), [str(self.home / "Work/draft.txt")])

    def test_after_a_place_clicked(self):
        self.open()
        self.until(lambda s: s["listed"], "Work")
        self.goes_to("Rest")
        self.app.press("Return")
        self.assertEqual(self.answer(), [str(self.home / "Rest/draft.txt")])

    def test_after_a_click_on_free_space(self):
        """Jari's picture: no row lit, and the name without the keys."""
        self.open()
        self.until(lambda s: s["listed"], "Work")
        self.click("list", -20)
        self.until(lambda s: not s["focus"] and not s["picked"], "the list has the keys")
        self.app.press("Return")
        self.assertEqual(self.answer(), [str(self.home / "Work/draft.txt")])

    def test_a_file_there_is_asked_about(self):
        self.open()
        self.until(lambda s: s["listed"], "Work")
        self.goes_to("Play")
        asks = lambda s: any(t.startswith("Replace draft.txt") for t in s["texts"])  # noqa: E731
        self.app.press("Return")
        self.assertTrue(asks(self.app.until(asks)))
        self.assertFalse((self.home / "pick/answer.json").exists())
        self.app.press("Escape")
        self.until(lambda s: s["focus"], "No goes back to the name")
        self.assertFalse((self.home / "pick/answer.json").exists())

    def test_a_picked_row_is_opened(self):
        self.open()
        self.until(lambda s: s["listed"], "Work")
        self.goes_to("Play")
        self.app.press("j", "Return")
        self.until(lambda s: s["path"] == str(self.home / "Play/Alpha") and s["listed"], "into the folder picked")
        # Alpha's Inner and note.txt: the file gives its name
        self.app.press("j", "j")
        self.until(lambda s: s["picked"] == "note.txt", "the file")
        self.app.press("Return")
        self.until(lambda s: s["focus"] and s["name"] == "note.txt", "its name")

    def test_a_filter_picks_its_first(self):
        self.open()
        self.until(lambda s: s["listed"], "Work")
        self.click("list", -20)
        self.app.press("/", "g", "a", "m")
        self.until(lambda s: s["picked"] == "Gamma", "the one found")
        self.app.press("Return", "Return")
        self.until(lambda s: s["path"] == str(self.home / "Work/Gamma"), "into it")

    def test_a_folder_asked_for(self):
        for request in ({"mode": "saveFiles", "directory": True, "files": ["a.txt"]}, {"mode": "open", "directory": True}):
            with self.subTest(request["mode"]):
                self.open(name="", **request)
                self.until(lambda s: s["listed"], "Work")
                self.goes_to("Rest")
                self.app.press("Return")
                self.assertEqual(self.answer(), [str(self.home / "Rest")])

    def several(self, *names):
        """An app's several files (the portal's SaveFiles), with Play on show."""
        self.open(name="", mode="saveFiles", directory=True, files=list(names))
        self.until(lambda s: s["listed"], "Work")
        self.goes_to("Play")
        self.app.press("Return")

    def shows(self, start):
        test = lambda s: any(t.startswith(start) for t in s["texts"])  # noqa: E731
        s = self.app.until(test)
        self.assertTrue(test(s), "%s: %s" % (start, s["texts"]))
        self.assertFalse((self.home / "pick/answer.json").exists())

    def test_several_files_there_are_asked_about(self):
        """#6346: the app would have written over them."""
        self.several("new.txt", "draft.txt")
        self.shows("Replace draft.txt?")
        self.app.press("Escape")
        self.until(lambda s: s["pane"] == "list", "No goes back to the list")
        self.assertFalse((self.home / "pick/answer.json").exists())
        (self.home / "Play/new.txt").write_text("There by now\n")
        self.app.press("Return")
        self.shows("Replace 2 files?")
        self.app.press("Return")
        self.assertEqual(self.answer(), [str(self.home / "Play")])

    def test_several_files_and_a_folder_of_the_name(self):
        self.several("draft.txt", "Alpha")
        self.shows("A folder named Alpha is here already")

    def test_open_takes_a_file(self):
        self.open("Work/Alpha", mode="open", name="")
        self.until(lambda s: s["picked"] == "Inner", "the first row is picked, as in Files")
        self.app.press("j", "Return")
        self.assertEqual(self.answer(), [str(self.home / "Work/Alpha/note.txt")])


if __name__ == "__main__":
    unittest.main()
