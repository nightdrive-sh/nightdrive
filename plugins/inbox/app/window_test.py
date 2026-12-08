#!/usr/bin/env python3
"""Inbox's whole window (shell.qml) while its messages change under it (#4798): Unread marks only the open message read
and keeps it, a run card's yes runs what the card showed or nothing, and a file whose name has # ? or % shows. Run in
Quickshell offscreen: the app's files, its shell.qml with a case's steps put in, beside the real config/inbox, on a
throwaway home and XDG_RUNTIME_DIR, so nothing reaches the desktop's Inbox or its signal bus."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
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
                onTriggered: {
                    if (!t.steps.length) return t.end()
                    if (t.steps[0][0]()) t.steps.shift()[1]()
                }
            }
            Timer { running: true; interval: 30000; onTriggered: { t.out.stuck = [t.steps.length, store.picked, t.open(), store.messages.map(m => m.title), store.error]; t.end() } }
            Component.onCompleted: { %s }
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


if __name__ == "__main__":
    unittest.main()
