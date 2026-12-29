#!/usr/bin/env python3
"""The apps' shared keys (SharedKeys.js, #4245): the list holds together, every app's key sheet is known here, and a
converted app's sheet gives no shared key to something else without an exception in the list.

The sheets are read here, where an app declares its keys as data (["keys", "what"]). What the keys do is pressed in each
app's window by its appkeys_test.py (appkeys_case.py, #5667), which every app must have. An app is converted when its
sheet takes its shared rows with Shared.line / Shared.group; until then it is in PENDING with the task that converts it,
and PENDING may only shrink. A Shared.like row may hold some of its ids' keys and keys of the app's own, but no
other shared key. The list's body is JSON between two marker lines, read here without Quickshell; the helpers
run in Quickshell (offscreen) when it is there."""

# verify-scans: plugins/**/*.qml config/**/*.qml
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIST = HERE / "SharedKeys.js"

# Every app with a key sheet (a KeySheet, kit/KeySheet.qml), and the files its sheet's rows are written in
APPS = {
    "files": ["plugins/files/app/KeyHelp.qml", "plugins/files/app/FilesWindow.qml"],
    "notes": ["plugins/notes/app/KeyHelp.qml", "plugins/notes/app/shell.qml"],
    "mail": ["plugins/mail/app/shell.qml", "plugins/mail/app/MessageWindow.qml"],
    "tasks": ["plugins/tasks/app/KeyHelp.qml", "plugins/tasks/app/shell.qml", "plugins/tasks/app/TaskWindow.qml"],
    "inbox": ["plugins/inbox/app/KeyHelp.qml", "plugins/inbox/app/shell.qml"],
    "recorder": ["plugins/recorder/app/KeyHelp.qml", "plugins/recorder/app/shell.qml"],
    "deck": ["plugins/deck/app/shell.qml"],
    "contacts": ["plugins/contacts/app/shell.qml"],
    "controllers": ["plugins/controllers/app/KeyHelp.qml", "plugins/controllers/app/shell.qml"],
    "calendar": ["plugins/calendar/app/shell.qml"],
    "disk-usage": ["plugins/disk-usage/app/shell.qml"],
    "garage": ["plugins/garage/app/KeyHelp.qml", "plugins/garage/app/shell.qml"],
    "forge": ["plugins/forge/app/KeyHelp.qml", "plugins/forge/app/shell.qml"],
    "story": ["plugins/story/app/KeyHelp.qml", "plugins/story/app/shell.qml"],
    "chat": ["plugins/chat/app/KeyHelp.qml", "plugins/chat/app/shell.qml"],
    "text": ["plugins/text/app/KeyHelp.qml", "plugins/text/app/shell.qml"],
    "logs": ["plugins/logs/app/KeyHelp.qml", "plugins/logs/app/shell.qml"],
    "home": ["plugins/home/app/KeyHelp.qml", "plugins/home/app/shell.qml"],
    "ask-claude": ["config/quickshell/AskClaudeWindow.qml"],
    "today": ["plugins/today/app/KeyHelp.qml", "plugins/today/app/shell.qml"],
    "settings": ["config/settings/KeyHelp.qml", "config/settings/shell.qml"],
    "studio": ["plugins/studio/app/KeyHelp.qml", "plugins/studio/app/Studio.qml"],
    "reader": ["plugins/reader/app/KeyHelp.qml", "plugins/reader/app/shell.qml"],
    "photos": ["plugins/photos/app/KeyHelp.qml", "plugins/photos/app/shell.qml"],
    "podcasts": ["plugins/podcasts/app/KeyHelp.qml", "plugins/podcasts/app/shell.qml"],
    "maps": ["plugins/maps/app/KeyHelp.qml", "plugins/maps/app/shell.qml"],
    "viewer": ["plugins/viewer/app/KeyHelp.qml", "plugins/viewer/app/ViewerWindow.qml"],
    "example": ["config/quickshell/kit-example/KeyHelp.qml", "config/quickshell/kit-example/shell.qml"],    # the kit's, on AppKeys (#5668)
}
# Apps whose sheets don't take the shared rows yet, with the task that converts them (#4245's plan)
PENDING = {}
# Where the shared keys are written for people: the kit's README (for the apps' makers) and docs/app-keys.md
DOCS = {
    "kit README": (HERE / "README.md", "The apps share their keys", "\n\n"),
    "docs/app-keys.md": (ROOT / "docs/app-keys.md", "# Keys in every app", "\0"),
}

MODIFIERS = {"⌘", "⇧", "⌥", "⌃", "Ctrl", "Alt", "Shift", "Super", "Meta"}
NOT_KEYS = re.compile(r"^([…–-]|click|double|.*-click)$", re.I)
ALIASES = {"Delete": "Del", "Enter": "⏎", "Return": "⏎", "Backspace": "⌫"}
SHARED_USE = re.compile(r"\bShared\.(line|group|like)\s*\(")
# Shared.like(ids, "keys", …): ids is "id" or ["id", …]
LIKE = re.compile(r'\bShared\.like\(\s*(\[[^\]]*\]|"[^"]*")\s*,\s*"((?:[^"\\]|\\.)*)"')
# A Shortcut's sequences: ["/", "Ctrl+F"] are the handler's, not a sheet's row
SEQUENCES = re.compile(r"\bsequences\s*:\s*\[[^\]]*\]")
ROW = re.compile(r'\[\s*"((?:[^"\\]|\\.)*)"\s*,\s*"(?:[^"\\]|\\.)*"\s*[\],]')


def load():
    text = LIST.read_text()
    found = re.search(r"^// shared-keys-json-begin\n(.*?)^// shared-keys-json-end$", text, re.S | re.M)
    if not found:
        raise AssertionError("SharedKeys.js: no JSON between the marker lines")
    return json.loads(found.group(1))


def tokens(keys):
    """A sheet row's keys as single keys, in KeyCap's format: alternatives two spaces apart, {words} as text, a
    modifier on its own ("Ctrl ↑ ↓") holding for the rest of its alternative, ranges ("1 … 9", "1–9") as one."""
    keys = re.sub(r"\{[^}]*\}", "  ", keys)
    keys = re.sub(r"(\d)\s*[–…-]\s*(\d)", r"\1–\2", keys)
    out = []
    for alt in re.split(r"\s{2,}", keys.strip()):
        held = ""
        for w in alt.split():
            if NOT_KEYS.match(w):
                continue
            if w in MODIFIERS:
                held += "⌘" if w == "Super" else w
                continue
            out.append(held + ALIASES.get(w, w))
    return out


def shared_key(token):
    """The list's key a token is: ⌥ + a letter is there as one, ⌥A–Z."""
    return "⌥A–Z" if re.fullmatch(r"⌥[^\W\d_]", token) else token


def section(path, start, end):
    text = path.read_text()
    at = text.index(start)
    stop = text.find(end, at + len(start))
    return text[at:stop if stop >= 0 else None].replace("`", "")


def mentions(text, word):
    return re.search(r"(?<![\w])" + re.escape(word) + r"(?![\w])", text, re.I) is not None


class Tokens(unittest.TestCase):
    def test_tokens(self):
        cases = {
            "↑ ↓  j k": ["↑", "↓", "j", "k"],
            "gg  ⇧G  Home  End": ["gg", "⇧G", "Home", "End"],
            "1 … 9  ⌘1 … ⌘6": ["1–9", "⌘1", "⌘6"],
            "Ctrl ↑ ↓": ["Ctrl↑", "Ctrl↓"],
            "⇧N {in the list}  ⌘⇧N": ["⇧N", "⌘⇧N"],
            "d  Delete": ["d", "Del"],
            "⇧-click  ⌘⇧-click": [],
            "c {then} p": ["c", "p"],
            "⌥ A–Z": ["⌥A–Z"],
        }
        for keys, want in cases.items():
            self.assertEqual(tokens(keys), want, keys)


class List(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()
        cls.owner = {}
        for k in cls.data["keys"]:
            for t in tokens(k["keys"]):
                cls.owner.setdefault(t, []).append(k["id"])

    def test_entries(self):
        ids = [k["id"] for k in self.data["keys"]]
        self.assertEqual(len(ids), len(set(ids)), "an id twice")
        for k in self.data["keys"]:
            self.assertTrue(k.get("keys") and k.get("what") and k.get("group"), k)
            self.assertTrue(tokens(k["keys"]), k["id"])

    def test_no_key_twice(self):
        twice = {t: ids for t, ids in self.owner.items() if len(ids) > 1}
        self.assertEqual(twice, {}, "a key with two meanings in the shared list")

    def test_exceptions(self):
        seen = set()
        for e in self.data["exceptions"]:
            self.assertIn(e["app"], APPS, e)
            self.assertIn(e["key"], self.owner, "an exception for a key that isn't shared: %s" % e)
            self.assertTrue(e.get("what") and e.get("why"), e)
            self.assertNotIn((e["app"], e["key"]), seen, e)
            seen.add((e["app"], e["key"]))

    def test_docs_mention(self):
        # Every entry by one of its keys at least, and every app with an exception by name
        for name, (path, start, end) in DOCS.items():
            text = section(path, start, end)
            for k in self.data["keys"]:
                self.assertTrue(any(mentions(text, t) for t in tokens(k["keys"]) + re.split(r"\s{2,}", k["keys"])),
                                "%s doesn't mention %s (%s)" % (name, k["id"], k["keys"]))
            for app in sorted({e["app"] for e in self.data["exceptions"]}):
                self.assertTrue(mentions(text, app.replace("-", " ")), "%s doesn't name %s's exceptions" % (name, app))


class Sheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()
        cls.ids = {k["id"] for k in cls.data["keys"]}
        cls.shared = {t for k in cls.data["keys"] for t in tokens(k["keys"])}
        cls.allowed = {(e["app"], e["key"]) for e in cls.data["exceptions"]}

    def text(self, app):
        return "\n".join((ROOT / f).read_text() for f in APPS[app])

    def test_every_sheet_listed(self):
        listed = {f for files in APPS.values() for f in files}
        for f in APPS.values():
            for p in f:
                self.assertTrue((ROOT / p).is_file(), p)
        users = set()
        for top in ("plugins", "config"):
            for p in (ROOT / top).rglob("*.qml"):
                rel = p.relative_to(ROOT).as_posix()
                if p.is_symlink() or "/kit/" in "/" + rel or "/." in rel:
                    continue
                if re.search(r"\bKeySheet\s*\{", p.read_text(errors="replace")):
                    users.add(rel)
        self.assertEqual(sorted(users - listed), [], "a key sheet not in APPS: list its app and files")

    def test_every_app_pressed(self):
        # The sheet said "Tab: the next story" and nothing held Reader to the rest (#5664): each app's keys are pressed
        pressed = "\n".join(p.read_text() for top in ("plugins", "config") for p in (ROOT / top).rglob("*appkeys_test.py"))
        self.assertEqual([app for app in APPS if '"%s"' % app not in pressed], [], "no appkeys_test.py (kit/appkeys_case.py)")

    def test_pending(self):
        for app, task in PENDING.items():
            self.assertIn(app, APPS)
            self.assertIsInstance(task, int)
            self.assertFalse(SHARED_USE.search(self.text(app)),
                             "%s takes the shared rows now: take it out of PENDING (#%d)" % (app, task))

    def test_converted(self):
        for app in APPS:
            if app in PENDING:
                continue
            text = self.text(app)
            self.assertTrue(SHARED_USE.search(text), "%s isn't in PENDING but has no Shared.line" % app)
            for used in re.findall(r'\bShared\.line\(\s*"([^"]+)"', text):
                self.assertIn(used, self.ids, "%s: Shared.line(%r) names no shared key" % (app, used))
            for ids, keys in LIKE.findall(text):
                ids = re.findall(r'"([^"]+)"', ids)
                for i in ids:
                    self.assertIn(i, self.ids, "%s: Shared.like(%r) names no shared key" % (app, i))
                mine = {t for k in self.data["keys"] if k["id"] in ids for t in tokens(k["keys"])}
                self.assertTrue(any(t in mine for t in tokens(keys)), "%s: Shared.like(%s, %r) has none of their keys"
                                % (app, ids, keys))
                for t in tokens(keys):
                    if t in self.shared and t not in mine:
                        self.assertIn((app, t), self.allowed, "%s: Shared.like(%s, %r) holds %s, another shared key's: "
                                      "split the row, or add an exception with why" % (app, ids, keys, t))
            for row in ROW.findall(SEQUENCES.sub("", LIKE.sub("", text))):
                for t in tokens(row):
                    if shared_key(t) in self.shared:
                        self.assertIn((app, shared_key(t)), self.allowed,
                                      "%s gives the shared key %s to a row of its own (%r): use Shared.line, or "
                                      "add an exception to SharedKeys.js with why" % (app, t, row))


RUNNER = """
import QtQuick
import Quickshell
import "%s" as Shared
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            console.warn("RESULT " + JSON.stringify({
                line: Shared.line("new"), worded: Shared.line("new", "New note"), unknown: Shared.line("nope"),
                group: Shared.group("Window", ["help", ["quit", "Close it"]]), mail: Shared.exceptionsOf("mail").length,
                like: Shared.like(["back", "close"], "h  Esc", "Up") }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Helpers(unittest.TestCase):
    def test_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % LIST.as_uri())
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, "SharedKeys.js didn't run:\n" + run.stdout + run.stderr)
        out = json.loads(found.group(1))
        new = next(k for k in load()["keys"] if k["id"] == "new")
        self.assertEqual(out["line"], [new["keys"], new["what"]])
        self.assertEqual(out["worded"], [new["keys"], "New note"])
        self.assertEqual(out["unknown"], ["?", "nope"])
        self.assertEqual(out["group"], {"title": "Window", "keys": [["?", "These keys"], ["⌘Q", "Close it"]]})
        self.assertEqual(out["mail"], sum(e["app"] == "mail" for e in load()["exceptions"]))
        self.assertEqual(out["like"], ["h  Esc", "Up"])


if __name__ == "__main__":
    unittest.main()
