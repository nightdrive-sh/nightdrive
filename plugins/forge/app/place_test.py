#!/usr/bin/env python3
"""Forge's place over a crash, a restart and the user's close (ForgeKeep.qml, #5906; kit/placeapp.py runs it): a print's
page over the library scrolled to it, a group with marks, History, a template with its fields as typed. nightforge is a
stand-in over made-up prints, which notes what it is asked: nothing is printed."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

FORGE = """#!%s
import json, os, sys, time
home = os.path.expanduser("~/")
a = sys.argv[1:]
prints = json.load(open(home + "prints.json"))
with open(home + "asked", "a") as f:
    f.write(" ".join(a) + "\\n")
if a[0] == "list": print(json.dumps(prints))
elif a[0] == "show": print(json.dumps(next(p for p in prints if p["id"] == a[1])))
elif a[0] == "status":
    if os.path.exists(home + "slow"): time.sleep(3)
    print(open(home + "status.json").read())
elif a[0] == "materials": print("[]")
elif a[0] == "history": print(json.dumps([{"id": p["id"], "name": p["name"], "at": 1000 + i, "state": "done", "seconds": 60, "copies": 1, "material": "pla"} for i, p in enumerate(prints)][::-1]))
elif a[0] == "templates": print(open(home + "templates.json").read())
elif a[0] == "make": print(json.dumps({"mesh": None, "size": [1, 2, 3], "layout": None, "name": "x", "values": {}}))
else: sys.exit("nightforge: no")
""" % sys.executable
FIELD = {"id": "width", "name": "Width", "kind": "number", "default": 20, "min": 1, "max": 90, "step": 1}


class Data(placeapp.Base):
    name = "forge"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string { const h = history.current, v = win.pageOpen ? page.view : win.view === "history" ? history.list : win.view === "templates" ? templates.list : library.list
                return JSON.stringify({ ready: store.loaded && forgeKeep.live, view: win.view, picked: store.picked, group: store.group, query: store.query, marks: Object.keys(marks.ids),
                    page: win.pageOpen ? draft.printId : "", template: win.templateOpen && form.template ? form.template.id : "", width: win.templateOpen ? form.values.width || "" : "",
                    history: h && win.view === "history" ? h.id : "", rows: history.rows.length, y: Math.round(v.contentY - (v.originY || 0)), listY: Math.round(library.list.contentY - library.list.originY) }) }
            function go(): void { """ + self.go + """ }
            function pick(i: int): void { store.pickAt(i) }
            function shut(): void { win.closed() }"""

    def prints(self, *gone):
        (self.root / "home/prints.json").write_text(json.dumps([
            {"id": f"p{i}", "name": f"Print {i}", "model": "a.stl", "models": ["a.stl"], "material": "pla", "copies": 1, "max_copies": 4,
             "size": [10, 10, 10], "settings": {}, "changes": [], "group": "Set" if i >= 50 else "",
             "estimate": {"seconds": 600, "grams": 5}} for i in range(60) if i not in gone]))

    def templates(self, *ids):
        (self.root / "home/templates.json").write_text(json.dumps({"ready": True, "templates": [
            {"id": t, "name": t, "about": "", "icon": "shapes", "own": False, "error": "", "sha256": t, "fields": [FIELD]} for t in ids]}))

    def make(self):
        top = self.plugin("forge")
        (top / "bin").unlink()
        (top / "bin").mkdir()
        (top / "bin/nightforge").write_text(FORGE)
        (top / "bin/nightforge").chmod(0o755)
        self.probe()
        self.prints()
        self.templates("hook", "box")
        (self.root / "home/status.json").write_text(json.dumps({"state": "idle", "busy": False, "printer": "Made up", "left": None}))

    def tearDown(self):
        asked = {l.split()[0] for l in (self.root / "home/asked").read_text().splitlines()}
        self.assertLessEqual(asked, {"list", "show", "status", "materials", "history", "templates", "make", "chat", "design", "camera"})


class Page(Data, placeapp.Case):
    """A print's page, over the library scrolled to it"""
    go = 'store.pickAt(40); Qt.callLater(() => win.openPrint("p40"))'

    def there(self, now):
        return now.get("page") == "p40" and now["listY"] > 300

    def rest(self, now):
        return (now["view"], now["page"], now["picked"], now["listY"]) == ("library", "", "p0", 0)

    def test_a_print_gone(self):
        self.went()
        self.restart()
        self.prints(40)
        self.start()
        now = self.still()
        self.assertEqual((now["view"], now["page"]), ("library", ""))

    def test_a_print_asked_for_at_the_start(self):
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: (self.ipc("open", "p3", target="forge"), self.read().get("page"))[1] == "p3"), self.log())
        self.assertTrue(until(lambda: self.read().get("ready")), self.log())
        self.assertEqual(self.still()["page"], "p3")


class Group(Data, placeapp.Round):
    go = 'store.openGroup("Set"); store.pickAt(4); marks.only(["p52", "p53"])'

    def there(self, now):
        return (now.get("group"), now.get("picked"), now.get("marks")) == ("Set", "p54", ["p52", "p53"])

    def rest(self, now):
        return (now["view"], now["group"], now["marks"]) == ("library", "", [])


class History(Data, placeapp.Round):
    go = 'win.show("history")'

    def there(self, now):
        return now.get("view") == "history" and now["rows"] == 60

    def went(self):
        super().went()
        self.ipc("at")
        self.assertTrue(until(lambda: self.read()["history"] == "p29"), self.read())
        return self.still()

    @property
    def fields(self):
        return super().fields + """
            function at(): void { history.pickAt(30) }"""

    def rest(self, now):
        return (now["view"], now["history"], now["y"]) == ("history", "p59", 0)


class Template(Data, placeapp.Round):
    go = 'form.read(() => { win.openTemplate("box", null); form.set("width", "42") })'

    def there(self, now):
        return (now.get("view"), now.get("template"), now.get("width")) == ("templates", "box", "42")

    def rest(self, now):
        return (now["view"], now["template"]) == ("templates", "")

    def test_a_template_gone(self):
        self.went()
        self.restart()
        self.templates("hook")
        self.start()
        self.assertTrue(self.rest(self.still()), self.read())


class Printing(Data, placeapp.Round):
    """Its view is there only while something prints"""
    go = 'win.show("printing")'

    def make(self):
        super().make()
        self.status = self.root / "home/status.json"
        self.status.write_text(json.dumps({"state": "printing", "busy": True, "printer": "Made up", "left": None, "progress": 5, "project": "p1"}))

    def went(self):
        self.start()
        self.assertTrue(until(lambda: (self.ipc("go"), self.read().get("view"))[1] == "printing"))
        return self.still()

    def there(self, now):
        return now["view"] == "printing"

    def rest(self, now):
        return now["view"] == "printing"

    def test_a_print_picked_before_the_printer_answers(self):
        self.went()
        self.restart()
        (self.root / "home/slow").touch()
        self.start()
        self.ipc("pick", "7")
        self.assertEqual((self.read()["view"], self.read()["picked"]), ("library", "p7"))
        now = self.still(5)
        self.assertEqual((now["view"], now["picked"]), ("library", "p7"))

    def test_it_ended_meanwhile(self):
        self.went()
        self.restart()
        self.status.write_text(json.dumps({"state": "idle", "busy": False, "printer": "Made up", "left": None}))
        self.start()
        self.assertEqual(self.still(2)["view"], "library")


if __name__ == "__main__":
    unittest.main()
