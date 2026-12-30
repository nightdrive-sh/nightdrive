#!/usr/bin/env python3
"""A window that narrows stays on the side in use (#6339): the project manager or its list, a task's conversation or its note,
in the main window and a task's own. Tasks runs offscreen on made-up tasks (kit/appkeys.py):
`.github/ci/check.py --test plugins/tasks/app/narrowing_test.py`."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/tasks/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402
from waituntil import until  # noqa: E402

APP = "plugins/tasks/app"
WIDE, NARROW = 1500, 800
# Shared by the main window and a task's own: what shows of a page or the manager, and what is written there
LOOK = r"""
        QtObject {
            id: eyes
            function find(item, test) {
                if (test(item)) return item
                for (const ch of item.children) { const f = find(ch, test); if (f) return f }
                return null
            }
            function shows(item) { for (let i = item; i; i = i.parent) if (!i.visible) return false; return !!item }
            function threadOf(item) { return item ? find(item, i => i.allDrafts !== undefined && i.threadToEnd === undefined && i.follow === undefined) : null }
            function listOf(item) { return find(item, i => i.verticalLayoutDirection === ListView.BottomToTop && i.follow !== undefined) }
            // The row in the middle of the conversation, "" at its newest
            function reading(thread) {
                const list = listOf(thread)
                return list.follow.on ? "" : String(list.count - 1 - list.indexAt(1, list.contentY + list.height / 2))
            }
            // The view rests where it is read: no place held, and the one it would keep is what shows
            function still(thread) {
                const f = listOf(thread).follow
                return !f.on && f.place === null && !!f.read && String(f.read.fromOldest) === reading(thread)
            }
            function scroll(thread) { const l = listOf(thread); l.positionViewAtIndex(20, ListView.Center); l.follow.scrolled() }
            function said() {
                const out = []
                for (let i = 0; i < 40; i++) out.push({ role: i % 2 ? "assistant" : "user", kind: "text", text: i + " " + "some words ".repeat(5 + i * 7 % 60) })
                return out
            }
            function look(thread, note, list) {
                return { talk: shows(thread), note: !!note && shows(note), list: !!list && shows(list), keys: thread.typing && find(thread, i => i.activeFocus && i.cursorPosition !== undefined) !== null,
                         text: thread.draft, cursor: thread.cursor, inUse: thread.inUse,
                         framed: (find(thread, i => i.keyAt !== undefined && i.askKey !== undefined) || { keyAt: -1 }).keyAt, reading: reading(thread), still: still(thread) }
            }
        }
"""
MAIN = LOOK + r"""
        IpcHandler {
            target: "probe"
            function state(): string {
                const page = win.openTask !== null, t = eyes.threadOf(page ? taskPage.item : pmPane.item)
                return JSON.stringify(t ? Object.assign(eyes.look(t, page ? eyes.find(taskPage, i => i.innerList !== undefined) : null, taskList.listView),
                                                        { marked: marked, front: keyRoot.Window.active, width: win.width, choice: win.pmChoice, wide: page ? taskPage.item.wide : win.pmWide, read: page || pmPane.item.readFor === pmPane.listId }) : {})
            }
            function talk(): void { if (win.openTask) win.lines = eyes.said(); else pmPane.item.info = { session: "", thread: eyes.said() } }
            function scroll(): void { eyes.scroll(eyes.threadOf(win.openTask ? taskPage.item : pmPane.item)) }
            function cursor(n: int): void { eyes.threadOf(win.openTask ? taskPage.item : pmPane.item).cursor = n }
            function project(name: string): void { win.keysBack(); win.pickSource(win.sources.findIndex(s => s.name === name)) }
            // As the window opens: Today, nothing written, no choice made
            // The window's width, asked for again when it isn't that
            function size(width: int): int {
                const w = keyRoot.Window.window, was = w.width
                if (was !== width) w.width = width
                return was
            }
            function reset(): void {
                win.keysBack(); win.openId = ""
                if (taskPage.item) taskPage.item.keepDrafts({})
                if (pmPane.item) pmPane.item.keepDrafts({})
                for (const p of [taskPage.item, pmPane.item]) { const t = eyes.threadOf(p); if (t && t.ask) t.ask = null }
                win.pmChoice = null; win.pmKept = null
                win.pickSource(win.sources.findIndex(s => s.name === "Today"))
            }
            // Another window comes in front, as the one that makes this narrow does, and goes again
            function away(): void { taskWindows.open(win.tasks.find(t => t.number === 3)) }
            function back(): void { for (const w of taskWindows.windows) w.visible = false; keyRoot.Window.window.requestActivate() }
            function ask(id: string): void {
                eyes.threadOf(win.openTask ? taskPage.item : pmPane.item).ask = { id: id, tool: "AskUserQuestion",
                    input: { questions: [{ question: "Which?", options: [{ label: "One" }, { label: "Two" }] }] } }
            }
            property bool marked: false
            function mark(): void { marked = true }
            function reload(): void { Quickshell.reload(false) }
            function apart(): void { taskWindows.open(win.tasks.find(t => t.number === 1)) }
        }
"""
APART = LOOK + r"""
    IpcHandler {
        target: "apart"
        function state(): string { return JSON.stringify(Object.assign(eyes.look(eyes.threadOf(taskPage), eyes.find(taskPage, i => i.innerList !== undefined), null), { wide: taskPage.wide, opening: tw.opening })) }
        function width(n: int): void { keyRoot.Window.window.width = n }
        function message(text: string): void { taskPage.focusMessage(); taskPage.draft = text; eyes.threadOf(taskPage).cursor = 2 }
        function note(): void { taskPage.editNote() }
        function clear(): void { taskPage.draft = "" }
    }
"""


def stand_ins():
    out = {}
    for name, probe in (("shell.qml", MAIN), ("TaskWindow.qml", APART)):
        text = (ROOT / APP / name).read_text()
        assert "AppTestKeys {}" in text
        out[APP + "/" + name] = "import Quickshell.Io\n" + text.replace("AppTestKeys {}", probe + "        AppTestKeys {} ", 1)
    return out


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Narrowing(unittest.TestCase):
    # One window for all: starting one takes most of a minute on CI's one core
    @classmethod
    def setUpClass(cls):
        cls.app = appkeys.App(APP, appkeys_test.Tasks.fill, stubs=appkeys_test.Tasks.STUBS, stand_ins=stand_ins(),
                              stays=appkeys_test.Tasks.STAYS)
        cls.addClassCleanup(cls.app.close)
        cls.app.until(lambda s: any(n["label"] == "Plain" for n in s["nav"]))

    def setUp(self):
        self.sized(WIDE)
        self.app.call("probe", "reset")

    def sized(self, n):
        """The window that wide, and still so at the next look: on a slow machine the size before may come after it. Not
        over the keys' socket, which a reload ends."""
        until(lambda: [self.app.call("probe", "size", n) for _ in range(2)] == [str(n)] * 2, "%d px" % n)

    def look(self, target="probe"):
        try:
            return json.loads(self.app.call(target, "state") or "{}")
        except ValueError:                              # between two windows, as it reloads, it answers in words
            return {}

    def is_now(self, target="probe", **want):
        """Asked over IPC alone: a reload takes the keys' socket with it."""
        got = {}

        def there():
            got.update(self.look(target))
            return all(got.get(k) == v for k, v in want.items())
        until(there, str(want), said=lambda: "%s\n%s" % (got, self.app.output()[-1500:]))

    def width(self, n):
        self.sized(n)
        self.app.state(200)

    def project(self):
        self.app.call("probe", "project", "Plain")
        self.is_now(talk=True, list=True, wide=True, read=True)

    def page(self):
        self.app.press("j", "Return", quiet=300)
        self.is_now(talk=True, note=True, wide=True)

    def test_manager_written_to(self):
        self.project()
        self.app.press("ctrl+j", quiet=200)         # shown: hides it, and again shows it with the keys
        self.app.press("ctrl+j", quiet=200)
        self.app.press(*"hello")
        self.app.call("probe", "cursor", 3)
        self.width(NARROW)
        self.is_now(talk=True, list=False, keys=True, text="hello", cursor=3)
        self.app.press("X")
        self.is_now(talk=True, text="helXlo", cursor=4)
        self.width(WIDE)
        self.is_now(talk=True, list=True, keys=True, text="helXlo", cursor=4)

    def test_manager_keeps_no_choice(self):
        """Clicked into, not asked for by a key: the window's own choice stays none, and ⇧M and ⌘J are as ever."""
        self.project()
        self.app.press("Down", "Down", "Down", "Down", "Down", "Down", quiet=200)       # past the last task
        choice = self.look()["choice"]
        self.width(NARROW)
        self.is_now(talk=True, list=False, keys=True, choice=choice)
        self.app.call("probe", "project", "Other")      # another project's is its list
        self.is_now(talk=False, list=True)
        self.app.call("probe", "project", "Plain")
        self.app.press("ctrl+j", quiet=200)
        self.is_now(talk=False, list=True, choice=False)
        self.app.press("ctrl+j", quiet=200)
        self.is_now(talk=True, list=False, keys=True)

    def test_y_manager_kept_over_a_reload(self):
        """After those with keys, as the keys' socket goes with the old window. A change to Tasks' files reloads the window (ViewKeep): narrow, the manager written to is still there."""
        self.project()
        self.app.press("ctrl+j", "ctrl+j", quiet=200)
        self.app.press(*"hello")
        self.width(NARROW)
        self.is_now(talk=True, list=False, text="hello")
        self.app.call("probe", "mark")
        self.app.call("probe", "reload")
        self.is_now(talk=True, list=False, text="hello", wide=False, marked=False)

    def test_list_in_use(self):
        """Also after the manager was written to: asked for with m, which wide is only the keys' way there."""
        self.project()
        self.app.press("m", quiet=200)
        self.is_now(keys=True)
        self.app.press("Escape", "j", quiet=200)
        self.width(NARROW)
        self.is_now(talk=False, list=True)
        self.app.press("M", quiet=200)
        self.is_now(talk=True, list=False)
        self.app.press("M", quiet=200)
        self.width(WIDE)
        self.is_now(talk=False, list=True)              # hidden by the user: stays so

    def test_list_in_use_widens_to_both(self):
        self.project()
        self.width(NARROW)
        self.is_now(talk=False, list=True)
        self.width(WIDE)
        self.is_now(talk=True, list=True)

    def test_manager_unsent(self):
        self.project()
        self.app.press("m", "h", "i", "Escape", quiet=200)
        self.width(NARROW)
        self.is_now(talk=True, list=False, keys=False, text="hi")
        self.width(WIDE)
        self.app.press("M", quiet=200)
        self.width(NARROW)
        self.is_now(talk=False, list=True)              # hidden, with words in it: stays hidden

    def test_page(self):
        self.page()
        self.width(NARROW)
        self.is_now(talk=False, note=True)
        self.width(WIDE)
        self.is_now(talk=True, note=True)
        self.app.press("m", *"hello", quiet=200)
        self.app.call("probe", "cursor", 3)
        self.width(NARROW)
        self.is_now(talk=True, note=False, keys=True, text="hello", cursor=3)
        self.app.press("X")
        self.is_now(text="helXlo", cursor=4)
        self.app.press("ctrl+j", quiet=200)
        self.is_now(talk=False, note=True)
        self.width(WIDE)
        self.is_now(talk=True, note=True)
        self.app.press("Escape", "e", quiet=300)        # in the note, the message still unsent
        self.width(NARROW)
        self.is_now(talk=False, note=True)
        self.width(WIDE)
        self.app.press("Escape", quiet=300)             # in neither: the unsent one
        self.width(NARROW)
        self.is_now(talk=True, note=False)

    def away(self):
        """Another window in front: it has the keyboard before this one narrows."""
        self.app.call("probe", "away")
        self.is_now(front=False)

    def back(self):
        self.app.call("probe", "back")
        self.is_now(front=True)

    def test_another_window_in_front(self):
        """What has the keys here is told by the focus inside the window, which another in front doesn't take."""
        self.addCleanup(self.back)
        self.page()
        self.app.press("m", *"hello", quiet=200)
        self.app.press("Escape", "e", quiet=300)        # in the note, the message unsent
        self.away()
        self.width(NARROW)
        self.is_now(talk=False, note=True)
        self.back()
        self.width(WIDE)
        self.app.press("Escape", "m", quiet=300)
        self.away()
        self.width(NARROW)
        self.is_now(talk=True, note=False)
        self.back()
        self.app.press("X")
        self.is_now(talk=True, keys=True, text="helloX")

    def test_card(self):
        """The keys on Claude's question, nothing written: on a page and at the manager, another window in front."""
        self.addCleanup(self.back)
        for place, other in ((self.page, "note"), (self.project, "list")):
            with self.subTest(place=place.__name__):
                self.width(WIDE)
                place()
                self.app.call("probe", "ask", "a")
                self.app.press("Right" if other == "note" else "m", quiet=300)
                self.is_now(inUse=True, keys=False, text="")
                self.away()
                self.width(NARROW)
                self.is_now(talk=True, inUse=True, framed=0, **{other: False})
                self.app.call("probe", "ask", "b")              # another ask meanwhile: none of its buttons is framed
                self.is_now(talk=True, inUse=True, framed=-1)
                self.back()
                self.app.press("Escape", quiet=200)

    def test_reading_back(self):
        """What is read back in the conversation stays in sight, on a page and at the manager."""
        for place in (self.page, self.project):
            with self.subTest(place=place.__name__):
                place()
                self.app.press("m", quiet=200)
                self.app.call("probe", "talk")
                self.app.state(400)
                self.app.call("probe", "scroll")
                self.is_now(still=True)
                row = self.look()["reading"]
                self.assertNotIn(row, ("", "-1"))
                self.width(NARROW)
                self.is_now(talk=True, keys=True, reading=row)
                self.width(WIDE)
                self.is_now(talk=True, keys=True, reading=row)

    def test_z_a_tasks_own_window(self):
        """Last, as its window takes the keys from the main one; it needs none itself."""
        self.is_now(list=True)
        self.app.call("probe", "apart")
        until(lambda: self.look("apart").get("opening") is False, "its window")       # its size is fixed until then
        self.app.call("apart", "width", WIDE)
        self.is_now("apart", talk=True, note=True, wide=True)
        self.app.call("apart", "message", "hello")
        self.app.call("apart", "width", NARROW)
        self.is_now("apart", talk=True, note=False, text="hello", cursor=2)
        self.app.call("apart", "width", WIDE)
        self.is_now("apart", talk=True, note=True)
        self.app.call("apart", "clear")
        self.app.call("apart", "note")
        self.app.call("apart", "width", NARROW)
        self.is_now("apart", talk=False, note=True)


if __name__ == "__main__":
    unittest.main()
