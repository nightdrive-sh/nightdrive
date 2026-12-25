#!/usr/bin/env python3
"""Viewer's place over a crash, a restart and the user's close (shell.qml, #5906; kit/placeapp.py runs it): two windows,
each on its file, page and zoom. Closed by the user, the next start has one window with nothing in it; a file gone
meanwhile takes its window with it, and `viewer FILE` after a crash shows that file."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import placeapp  # noqa: E402
import viewer_test  # noqa: E402
from placeapp import until  # noqa: E402


@unittest.skipUnless(viewer_test.cairo, "needs pycairo (python3-cairo) to make the PDFs")
@unittest.skipUnless(Path("/usr/lib64/qt6/qml/QtQuick/Pdf").is_dir(), "needs QtQuick.Pdf (qt6-qtpdf)")
class Viewer(placeapp.Case):
    name = "viewer"
    fields = """
            function read(): string {
                return JSON.stringify({ ready: place.live && app.windows.every(w => w.idle || !w.placing && w.at === null),
                    windows: app.windows.map(w => { const s = JSON.parse(w.api.state())
                        return { file: w.path.slice(w.path.lastIndexOf("/") + 1), page: s.page, y: Math.round(s.pageY / 3), own: s.own, fit: s.fit, pages: s.pages, problem: s.problem ? s.problem.title : "" } }) })
            }
            function go(): void { app.open("%(dir)s/one.pdf"); app.open("%(dir)s/two.pdf") }
            function put(): void {
                app.windows[0].api.goTo(5); app.windows[0].api.contents(0)
                app.windows[1].api.zoom("150"); app.windows[1].api.thumb(7); app.windows[1].scroll(300)
            }
            function shut(): void { for (const w of app.windows.slice()) app.closed(w) }"""

    def make(self):
        self.fields = self.fields % {"dir": self.root}
        self.plugin("viewer")
        self.put_in("ViewerWindow.qml", "    function clear() {", "    function scroll(dy) { pages.contentY += dy }\n")
        self.put_in("shell.qml", "    ViewerIpc { app: app }\n", "    IpcHandler {\n    }\n", after=True)
        self.probe()
        for name, pages in (("one", 9), ("two", 12)):
            viewer_test.make_pdf(self.root / f"{name}.pdf", pages)

    def windows(self):
        return self.read().get("windows", [])

    def there(self, now):
        return [w["pages"] for w in now.get("windows", [])] == [9, 12]

    def went(self):
        super().went()
        self.ipc("put")
        now = self.still()
        one, two = now["windows"]
        self.assertEqual((one["page"], one["fit"]), (5, "width"))
        self.assertEqual((two["page"], two["own"]), (7, 1.5))
        self.assertGreater(two["y"], 20)
        return now

    def back(self, was):
        super().back(was)
        self.assertEqual(self.ipc("title", target="viewer"), "two.pdf")

    def rest(self, now):
        return [(w["file"], w["problem"]) for w in now["windows"]] == [("", "")]

    def test_a_file_gone_takes_its_window(self):
        self.went()
        self.restart()
        (self.root / "two.pdf").unlink()
        self.start()
        self.assertTrue(until(lambda: [w["file"] for w in self.windows()] == ["one.pdf"]), f"{self.read()}\n{self.log()}")
        self.still()
        self.restart()
        (self.root / "one.pdf").unlink()
        self.start()
        self.assertTrue(until(lambda: self.rest(self.read())), f"{self.read()}\n{self.log()}")
        self.no_errors()

    def test_a_file_asked_for_as_viewer_starts(self):
        self.went()
        self.restart()
        viewer_test.make_pdf(self.root / "three.pdf", 3)
        self.start()
        self.assertEqual(self.ipc("open", str(self.root / "three.pdf"), target="viewer"), "three.pdf")
        self.still()
        self.assertEqual([w["file"] for w in self.windows()], ["one.pdf", "two.pdf", "three.pdf"])
        self.assertEqual(self.ipc("title", target="viewer"), "three.pdf")


if __name__ == "__main__":
    unittest.main()
