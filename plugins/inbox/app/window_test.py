#!/usr/bin/env python3
"""Inbox's whole window (shell.qml) while its messages change under it (#4798): Unread marks only the open message read
and keeps it, a run card's yes runs what the card showed or nothing, and a file whose name has # ? or % shows. And a
sender's title, name, button or address with an <img> in it loads nothing, there or in the bar's menu (#4799). Run in
Quickshell offscreen: the app's files, its shell.qml with a case's steps put in, beside the real config/inbox, on a
throwaway home and XDG_RUNTIME_DIR, so nothing reaches the desktop's Inbox or its signal bus."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent          # plugins/inbox/app
REPO = HERE.parents[2]
END = "        IpcHandler {\n"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30"><rect width="40" height="30" fill="red"/></svg>'

# In the window: each step waits for its condition (polled), then acts
STEPS = r'''
        Item {
            id: t
            property var out: ({})
            property var steps: []
            property double since: 0
            function then(cond, act) { steps.push([cond, act]) }
            function wait(ms) { then(() => true, () => { since = Date.now() }); then(() => Date.now() - since > ms, () => {}) }
            function inbox(...args) { Quickshell.execDetached(store.command.concat(args)) }
            function unread() { return store.messages.filter(m => !m.read).map(m => m.title) }
            function open() { return store.message ? store.message.title : "" }
            function images(item) {
                let found = item instanceof Image ? [item] : []
                for (const child of item.children || []) found = found.concat(images(child))
                return found
            }
            function end() { console.warn("RESULT " + JSON.stringify(out)); Qt.quit() }
            Timer {
                interval: 20; running: true; repeat: true
                // A key pressed by a step (QtTest's) lets the window's events run, this timer's too when it is late: the
                // next step, or the end, came in the middle of this one (#6068)
                property bool busy: false
                onTriggered: {
                    if (busy) return
                    if (!t.steps.length) return t.end()
                    busy = true
                    try { if (t.steps[0][0]()) t.steps.shift()[1]() } finally { busy = false }
                }
            }
            Timer { running: true; interval: 30000; onTriggered: { t.out.stuck = [t.steps.length, store.picked, t.open(), store.messages.map(m => m.title), store.error]; t.end() } }
            Component.onCompleted: { %s }
        }
'''

# The bar's menu (InboxMenu.qml) in a window of its own, with a Text that does read HTML once asked to (the control)
MENU = '''
import QtQuick
import Quickshell
ShellRoot {
    FloatingWindow {
        implicitWidth: 400; implicitHeight: 400
        Loader { id: menu; width: 360; source: "file://%s" }
        Text { id: control }
        Timer { interval: 20; running: true; repeat: true; onTriggered: if (menu.item && menu.item.messages.length) { running = false; shown.start() } }
        Timer { id: shown; interval: 1000; onTriggered: { control.text = '<img src="%s">'; end.start() } }
        Timer { id: end; interval: 1000; onTriggered: { console.warn("RESULT " + JSON.stringify({ titles: menu.item.messages.length })); Qt.quit() } }
        Timer { interval: 30000; running: true; onTriggered: Qt.quit() }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        (self.tmp / "run").mkdir(mode=0o700)
        drop = ("XDG_", "CLAUDE", "WAYLAND", "HYPRLAND")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
        self.env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1", HOME=str(self.home),
                        XDG_RUNTIME_DIR=str(self.tmp / "run"))

    def inbox(self, *args):
        p = subprocess.run([sys.executable, str(REPO / "config/inbox/cli.py"), *args, "--json"], env=self.env,
                           cwd=self.home, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def post(self, title, *args):
        """Left a minute before the next one, so the order is the posts'"""
        mid = self.inbox("post", title, "--app", "Test", *args)["id"]
        self.posted = getattr(self, "posted", 0) + 1
        f = self.home / ".local/share/nightdrive/inbox" / mid / "message.json"
        at = f"2026-01-01T10:{self.posted:02}:00+02:00"
        f.write_text(json.dumps({**json.loads(f.read_text()), "at": at, "updated": at}))
        return mid

    def play(self, steps):
        app = self.tmp / "plugins/inbox/app"
        app.mkdir(parents=True)
        (self.tmp / "config").symlink_to(REPO / "config")
        for f in HERE.iterdir():
            if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                (app / f.name).symlink_to(f.resolve())
        # AppReload watches the files for a change: none comes here
        head, rest = (HERE / "shell.qml").read_text().replace("    AppReload {}\n", "").split(END)
        (app / "shell.qml").write_text(head + STEPS % steps + END + rest)
        return self.qs(app)

    def qs(self, app):
        run = subprocess.run(["qs", "-p", str(app)], env=self.env, capture_output=True, text=True, timeout=60)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        out = json.loads(found.group(1))
        self.assertNotIn("stuck", out, run.stdout + run.stderr)
        return out

    def unread(self):
        return [m["title"] for m in self.inbox("list", "--unread")["messages"]]

    def test_unread_marks_only_the_open_message(self):
        for title in ("One", "Two", "Three"):
            self.post(title)
        out = self.play('''
            store.pickView("unread")
            then(() => open() === "Three" && store.message.read, () => {})
            wait(5500)              // past a reread of the list (4 s) and another message's readAfter
            then(() => true, () => { out.open = open(); out.unread = unread(); store.step(1) })
            then(() => open() === "Two" && store.message.read && store.messages.length === 2, () => {})
            wait(2000)
            then(() => true, () => { out.next = open(); out.left = unread() })''')
        self.assertEqual(out, {"open": "Three", "unread": ["Two", "One"], "next": "Two", "left": ["One"]})
        self.assertEqual(self.unread(), ["One"])

    def test_marked_unread_stays_so_while_open(self):
        self.post("One")
        out = self.play('''
            then(() => open() === "One" && store.message.read, () => win.toggleRead())
            then(() => open() === "One" && !store.message.read, () => {})
            wait(2500)
            then(() => true, () => { out.read = !!store.message.read })''')
        self.assertFalse(out["read"])
        self.assertEqual(self.unread(), ["One"])

    def test_a_run_card_never_runs_another_messages_button(self):
        self.post("Below", "--action", "run", "Other", "touch other")
        mid = self.post("Top", "--action", "run", "Mine", "touch mine")
        self.play('''
            then(() => open() === "Top", () => { win.ask(0); inbox("archive", "%s") })
            then(() => open() === "Below" && runPanel.visible, () => runPanel.answered(true))
            then(() => !actions.running, () => {})
            wait(500)''' % mid)
        self.assertEqual([p.name for p in self.home.iterdir() if p.is_file()], ["mine"])

    def test_a_run_card_whose_button_changed_runs_nothing(self):
        mid = self.post("Top", "--action", "run", "Mine", "touch mine")
        f = self.home / ".local/share/nightdrive/inbox" / mid / "message.json"
        other = self.tmp / "other.json"
        other.write_text(f.read_text().replace('"mine"', '"other"'))
        out = self.play('''
            then(() => open() === "Top", () => { win.ask(0); Quickshell.execDetached(["cp", "%s", "%s"]) })
            then(() => store.message && store.message.actions[0].argv[1] === "other", () => {
                out.shown = runPanel.action.argv; runPanel.answered(true) })
            then(() => !actions.running, () => {})
            wait(500)''' % (other, f))
        self.assertEqual(out["shown"], ["touch", "mine"])
        self.assertEqual([p.name for p in self.home.iterdir() if p.is_file()], [])

    def test_a_mac_layouts_option_presses_the_button(self):
        """Its ⌥1 comes as another character with no Alt, after an AltGr (kit/AppOption.qml, AppKeys' option)"""
        self.post("Top", "--action", "run", "First", "true", "--action", "run", "Second", "true")
        out = self.play('''
            const key = (k, text, code) => { const e = { key: k, modifiers: 0, text: text, nativeScanCode: code, isAutoRepeat: false, accepted: false }; keys.pressed(e) }
            then(() => open() === "Top", () => {
                key(Qt.Key_At, "@", 11)
                out.alone = runPanel.visible
                key(Qt.Key_AltGr, "", 108); key(Qt.Key_At, "@", 11)
                out.held = runPanel.visible && runPanel.action.label })''')
        self.assertEqual(out, {"alone": False, "held": "Second"})

    def test_select_all_forgets_the_row_pointed_at(self):
        """⌘A comes as a Shortcut, past the keys: j after it went to the row the pointer was last on"""
        for title in ("One", "Two", "Three", "Four", "Five"):
            self.post(title)
        out = self.play('''
            const press = (k, mods) => Qt.createQmlObject("import QtTest; TestEvent {}", view).keyClick(k, mods, -1)
            then(() => open() === "Five", () => {
                view.forceActiveFocus()
                c.pointedRow = list.view.itemAtIndex(3)
                out.pointed = !!c.pointedRow
                press(Qt.Key_A, Qt.ControlModifier)
                out.all = store.selection.count
                press(Qt.Key_J, Qt.NoModifier)
                out.index = store.index })''')
        self.assertEqual(out, {"pointed": True, "all": 5, "index": 1})

    def test_a_picture_with_signs_in_its_name_shows(self):
        pic = self.home / "a#b?c 50%25.svg"
        pic.write_text(SVG)
        self.post("Shots", "--attach", str(pic))
        out = self.play('''
            then(() => open() === "Shots", () => win.firstImage())
            then(() => images(view).concat(images(viewer)).filter(i => String(i.source).endsWith(".svg")
                       && i.status !== Image.Loading).length === 2, () => {
                out.ready = images(view).concat(images(viewer)).filter(i => String(i.source).endsWith(".svg"))
                    .map(i => i.status === Image.Ready) })''')
        self.assertEqual(out["ready"], [True, True])

    def serve(self):
        """A web server that only notes what is asked of it: (its address, the paths)"""
        asked = []

        class Note(BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)
                self.send_error(404)

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Note)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", asked

    def post_markup(self, url):
        """As another computer's message comes by the Hub: written whole, past post's checks"""
        mid = self.post("Title", "--action", "url", "Label", "https://example.com")
        f = self.home / ".local/share/nightdrive/inbox" / mid / "message.json"
        msg = json.loads(f.read_text())
        msg["title"] = f'<img src="{url}/title">'
        msg["from"]["app"] = f'<img src="{url}/from">'
        msg["actions"][0].update(label=f'<img src="{url}/label">', url=f'<img src="{url}/tip">')
        f.write_text(json.dumps(msg))

    def test_a_senders_markup_loads_nothing_in_the_window(self):
        url, asked = self.serve()
        self.post_markup(url)
        self.play('''
            then(() => open().startsWith("<img"), () => {})
            wait(1000)
            then(() => true, () => { Qt.createQmlObject("import QtQuick; Text {}", t).text = '<img src="%s/control">' })
            wait(1000)''' % url)
        self.assertEqual(asked, ["/control"])

    def test_a_senders_markup_loads_nothing_in_the_bars_menu(self):
        url, asked = self.serve()
        self.post_markup(url)
        bar = self.tmp / "bar"
        bar.mkdir()
        # Only the menus' parts: the bar's whole folder needs a layer-shell, which offscreen has none of
        for name in ("Theme", "Icons", "Sh", "BusyDots", "LevelRing", "MenuPointer", "MenuRow", "MenuPill", "MenuHeader",
                     "MenuNote", "MenuButton", "Toggle"):
            (bar / f"{name}.qml").symlink_to(REPO / f"config/quickshell/{name}.qml")
        (bar / "kit").symlink_to(REPO / "config/quickshell/kit")
        (bar / "shell.qml").write_text(MENU % (HERE.parent / "InboxMenu.qml", url + "/control"))
        self.assertEqual(self.qs(bar), {"titles": 1})
        self.assertEqual(asked, ["/control"])


if __name__ == "__main__":
    unittest.main()
