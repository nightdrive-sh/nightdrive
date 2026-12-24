"""The window on a made-up library, offscreen, with real keys and a real mouse (QtTest's): what actions_test and drag_test
(#5746) are built on."""
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/photos/lib")]
import appkeys  # noqa: E402
import case  # noqa: E402
import sample  # noqa: E402

SHELL = "plugins/photos/app/shell.qml"
# The mouse, and where things are in the window
MOUSE = '''
        TestEvent { id: events; property var touch }           // the finger's, one from its press to its release
        IpcHandler {
            target: "mouse"
            function press(x: int, y: int, button: int, mods: int): void { events.mousePress(win.contentItem, x, y, button, mods, 1) }
            function move(x: int, y: int): void { events.mouseMove(win.contentItem, x, y, 1, Qt.LeftButton, 0) }
            function release(x: int, y: int, button: int, mods: int): void { events.mouseRelease(win.contentItem, x, y, button, mods, 1) }
            function finger(x: int, y: int, down: bool): void {
                if (down) events.touch = events.touchEvent(win.contentItem)
                const t = events.touch
                if (down) t.press(1, win.contentItem, x, y); else t.release(1, win.contentItem, x, y)
                t.commit()
            }
            function menuShown(): bool { return [...menu.resources, ...menu.children].some(m => m.shown === true) }
            function heldAfter(): int { return Qt.application.styleHints.mousePressAndHoldInterval }
            function tile(file: string): string {
                const r = grid.place(grid.lay.at.get(file)), p = r ? grid.mapToItem(null, r.x + r.width / 2, r.y + r.height / 2) : null
                return p ? Math.round(p.x) + " " + Math.round(p.y) : ""
            }
            function row(view: string): string {
                const bar = drawer.shown === 1 ? slid.item : keys.navShown && !viewer.open ? nav : null
                for (let y = 0; bar && y < win.height; y += 4) { const r = bar.dropAt(Qt.point(60, y)); if (r && r.view === view) return "60 " + (y + 8) }
                return ""
            }
        }
'''
PLACE = "        IpcHandler {\n            target: \"photos\""
# The window's `photos`: each command is written in ~/asked, and one named in ~/slow takes a second longer, to act while
# it is on its way
STORE = "plugins/photos/app/Store.qml"
COMMAND = 'Quickshell.shellDir + "/../bin/photos"'
SLOW = """#!/bin/sh
echo "$1" >> "$HOME/asked"
grep -qx -- "$1" "$HOME/slow" 2>/dev/null && sleep 1
exec "%s" "$@"
""" % (ROOT / "plugins/photos/bin/photos")
LEFT, RIGHT, CTRL, SHIFT = 1, 2, 0x04000000, 0x02000000


@unittest.skipUnless(appkeys.available() and case.READY, "needs Quickshell (qs), gdk-pixbuf2 and libgexiv2")
class Window(unittest.TestCase):
    PHOTOS = {"a.jpg": 9, "b.jpg": 8, "Trip/c.jpg": 7, "Trip/In/d.jpg": 6, "e.jpg": 5, "Screenshots/s1.jpg": 4,
              "Screenshots/s2.jpg": 3, "Shots/x.jpg": 2}

    def setUp(self):
        def fill(home, env):
            for file, day in self.PHOTOS.items():
                p = home / "Pictures" / file
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(sample.with_exif(sample.picture(400, 300), taken=f"2026:01:{day:02} 12:00:00") + bytes([day]))
            command = home / "photos"
            command.write_text(SLOW)
            command.chmod(0o755)
        text = (ROOT / SHELL).read_text()
        self.assertIn(PLACE, text)
        text = "import QtTest\n" + text.replace(PLACE, MOUSE + PLACE, 1)
        store = (ROOT / STORE).read_text()
        self.assertIn(COMMAND, store)
        store = store.replace(COMMAND, 'Quickshell.env("HOME") + "/photos"', 1)
        opened = {"xdg-open": "#!/bin/sh\n"}
        self.app = appkeys.App("plugins/photos/app", fill, stubs=opened, stand_ins={SHELL: text, STORE: store})
        self.addCleanup(self.app.close)
        self.top = self.app.home / "Pictures"
        self.until(lambda s: s["count"] == 6 and {"Shots", "Trip", "Trip/In"} <= {*s["folders"]} and not s["reading"])
        self.watch = self.watching()
        self.app.steady |= self.watch           # it stays: press() would wait its 4 s for it to end

    def watching(self):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            for pid in self.app.busy():
                try:
                    if b"watch" in Path("/proc", pid, "cmdline").read_bytes().split(b"\0"):
                        return {pid}
                except OSError:
                    pass
            time.sleep(0.05)
        return set()

    def state(self):
        try:
            return json.loads(self.app.call("photos", "state"))
        except ValueError:
            return {}

    def until(self, test, seconds=20):
        end = time.monotonic() + seconds
        while not ((s := self.state()) and not s["busy"] and test(s)):
            if time.monotonic() > end:
                self.fail("never came; the window: %s\n%s" % (s, self.app.output()))
            time.sleep(0.05)
        return s

    def slow(self, *commands):
        (self.app.home / "slow").write_text("\n".join(commands))

    def reads(self):
        """How many times the window has read the timeline and the folders, once it has read all it is going to"""
        was, still = None, time.monotonic()
        while time.monotonic() - still < 1.5:       # the watch tells of a change 0.4 s after it
            now = (self.app.home / "asked").read_text().split()
            if now != was:
                was, still = now, time.monotonic()
            time.sleep(0.1)
        return was.count("timeline"), was.count("folders")

    def add(self, file, day):
        p = self.top / file
        p.write_bytes(sample.with_exif(sample.picture(400, 300), taken=f"2026:01:{day:02} 12:00:00") + bytes([day]))

    def disk(self):
        return sorted(str(p.relative_to(self.top)) for p in self.top.rglob("*") if p.is_file() and p.suffix != ".json")

    def has(self, *files, without=()):
        """The disk has all the photos but those without, and files"""
        self.assertEqual(self.disk(), sorted({*self.PHOTOS, *files} - {*without}))

    def spot(self, what, name):
        end = time.monotonic() + 5
        while not (got := self.app.call("mouse", what, name)):
            self.assertLess(time.monotonic(), end, f"no {what} {name}: {self.state()}")
            time.sleep(0.05)
        return [int(n) for n in got.split()]

    def click(self, file, button=LEFT, mods=0):
        at = self.spot("tile", file)
        self.app.call("mouse", "press", *at, button, mods)
        self.app.call("mouse", "release", *at, button, mods)

    def drag(self, start, view, drop=True):
        x, y = start
        self.app.call("mouse", "press", x, y, LEFT, 0)
        self.app.call("mouse", "move", x + 5, y)
        self.app.call("mouse", "move", x + 20, y + 5)
        self.assertGreater(self.state()["dragged"], 0)
        x, y = self.spot("row", view) if view is not None else (700, 700)
        self.app.call("mouse", "move", x, y)
        self.app.call("mouse", "release", x, y, LEFT, 0)
        self.assertEqual(self.state()["dragged"], 0)
