#!/usr/bin/env python3
"""Text loses nothing typed (#4771): over a reload, with two saves in a row, what a closed window kept, and
what a killed one was writing (#5045). In the sandbox only, as it starts Quickshell windows and reloads them:

    nightdrive sandbox exec python3 nightdrive/plugins/text/app/keep_sandbox_test.py

A copy of Text runs from a folder of its own, with its own state folder and an IPC target that types, saves and tells
what is open. Elsewhere the test skips itself.
"""
import contextlib
import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
PROBE = """
        IpcHandler {
            target: "probe"
            function docs(): string {
                return JSON.stringify(win.docs.map(d => ({ path: d.path, name: d.name, untitled: d.untitled, dirty: d.dirty,
                    conflicted: d.conflicted, text: d.area.text, cursor: d.area.cursorPosition, shown: d === win.doc,
                    status: d.status, saveName: d.saveName })))
            }
            function type(text: string): string { win.doc.area.text = text; win.doc.area.cursorPosition = 3; return "typed" }
            function show(i: int): void { win.show(i) }
            function fresh(): void { win.newDoc() }
            function saveTwice(a: string, b: string): void {
                win.doc.area.text = a; win.doc.save(); win.doc.area.text = b; win.doc.save(); win.doc.save()
            }
            function saveAndQuit(a: string, b: string): void {
                win.doc.area.text = a; win.doc.save(); win.doc.area.text = b; win.quit(); win.answered(true)
            }
            function save(): void { win.doc.save() }
            function discard(): void { win.close(win.doc); win.answered(false) }
            function theirs(): void { win.doc.keepTheirs() }
            function quitAndClose(): void { win.quit(); win.answered(false); win.closed() }
            function quitUnsaved(): void { win.quit(); win.answered(false) }
            function close(): void { win.visible = false; win.closed() }
        }
"""


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


def read(path):
    with open(path) as f:
        return f.read()


def save(path, text):
    with open(path, "w") as f:
        f.write(text)


def until(check, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    return check()


@unittest.skipUnless(IN_SANDBOX, "starts Quickshell windows: only in the sandbox (nightdrive sandbox exec)")
class KeepTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="text4771-")
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        for part in ("plugins/text", "config/quickshell"):
            shutil.copytree(os.path.join(REPO, part), os.path.join(self.root, part), symlinks=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*_test.py"))
        self.app = os.path.join(self.root, "plugins", "text", "app")
        shell = os.path.join(self.app, "shell.qml")
        src = read(shell)
        mark = "        IpcHandler {\n"
        self.assertEqual(src.count(mark), 1)
        save(shell, src.replace(mark, PROBE + mark))
        self.env = dict(os.environ, XDG_STATE_HOME=os.path.join(self.root, "state"))
        self.unsaved = os.path.join(self.root, "state", "nightdrive", "text", "unsaved")
        self.proc = None
        self.addCleanup(self.stop)
        self.file = self.make("a.txt", "hello")

    def make(self, name, text):
        path = os.path.join(self.root, name)
        save(path, text)
        return path

    def start(self):
        self.proc = subprocess.Popen(["qs", "-p", self.app], env=self.env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.assertTrue(until(lambda: self.ipc("probe", "docs").startswith("[")), "Text's copy didn't start")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(10)

    def ipc(self, target, *args):
        r = subprocess.run(["qs", "ipc", "-p", self.app, "call", target, *args], capture_output=True, text=True, env=self.env)
        return r.stdout.strip() if r.returncode == 0 else ""

    def docs(self):
        try:
            return json.loads(self.ipc("probe", "docs"))
        except ValueError:              # in the middle of a reload qs answers that it isn't ready
            return []

    def log(self):
        return subprocess.run(["qs", "log", "-p", self.app], capture_output=True, text=True, env=self.env).stdout

    def kept(self, *entries):
        subprocess.run(["python3", os.path.join(self.root, "plugins/text/lib/kept.py"), "keep"], env=self.env,
                       input=json.dumps(entries).encode(), check=True)

    def on_disk(self):
        return [n for n in os.listdir(self.unsaved) if n.endswith(".json")] if os.path.isdir(self.unsaved) else []

    def texts(self):
        out = []
        for n in self.on_disk():
            with contextlib.suppress(OSError):              # dropped meanwhile
                out.append(json.loads(read(os.path.join(self.unsaved, n)))["text"])
        return sorted(out)

    def kill(self, sig=signal.SIGKILL):
        self.proc.send_signal(sig)
        self.proc.wait(20)

    def state(self):
        return [(d["name"], d["text"], d["dirty"], d["conflicted"]) for d in self.docs()]

    def open(self, path):
        self.ipc("text", "open", path)
        self.assertTrue(until(lambda: any(d["path"] == path for d in self.docs())), path)

    def reload(self):
        done = self.log().count("Configuration Loaded")
        with open(os.path.join(self.root, "config/quickshell/kit/AppButton.qml"), "a") as f:
            f.write("\n// changed (#4771's test)\n")
        self.assertTrue(until(lambda: self.log().count("Configuration Loaded") > done, 15), self.log())

    def test_a_reload_keeps_the_files_and_their_text(self):
        other = self.make("b.txt", "other")
        self.start()
        self.open(self.file)
        self.ipc("probe", "type", "unsaved edit")
        self.open(other)
        self.ipc("probe", "fresh")
        self.ipc("probe", "type", "in no file")
        self.ipc("probe", "show", "0")
        before = self.docs()
        for _ in range(2):                  # the second starts from what the first put back
            self.reload()
            until(lambda: len(self.docs()) == 3)
            key = lambda d: d["name"]
            self.assertEqual(sorted(self.docs(), key=key), sorted(before, key=key), self.log())
        self.assertEqual([d["dirty"] for d in sorted(before, key=lambda d: d["name"])], [True, True, False])
        self.assertEqual(read(self.file), "hello")
        self.assertNotIn("TypeError", self.log())
        self.assertNotIn("ReferenceError", self.log())

    def test_a_reload_keeps_what_was_typed_right_before_it(self):
        self.start()
        self.open(self.file)
        with open(os.path.join(self.root, "config/quickshell/kit/AppButton.qml"), "a") as f:
            f.write("\n// changed (#4771's test)\n")
        # Typed until the reload, when nobody answers or the new window has no file yet: the last one answered is kept
        last, end = "", time.time() + 15
        while time.time() < end:
            text = f"typed {time.time()}"
            if self.ipc("probe", "type", text) != "typed":
                break
            last = text
            if "reloading" in self.log():
                break
        self.assertTrue(until(lambda: "reloading" in self.log()), self.log())
        got = until(self.docs)
        self.assertEqual([(d["text"], d["dirty"]) for d in got], [(last, True)], self.log())

    def test_two_saves_in_a_row(self):
        self.start()
        self.open(self.file)
        self.ipc("probe", "saveTwice", "first", "first second")
        self.assertTrue(until(lambda: read(self.file) == "first second"), read(self.file))
        self.assertTrue(until(lambda: self.docs()[0]["status"] == ""), self.docs())
        self.assertFalse(self.docs()[0]["conflicted"])

    def test_quits_with_a_save_running(self):
        self.start()
        self.open(self.file)
        self.ipc("probe", "saveAndQuit", "first", "first second")
        self.assertEqual(self.proc.wait(10), 0)
        self.assertEqual(read(self.file), "first second")

    def test_a_closed_window_comes_back(self):
        self.start()
        self.open(self.file)
        self.ipc("probe", "type", "closed on")
        self.ipc("probe", "close")
        self.proc.wait(10)
        self.assertEqual(len(self.on_disk()), 1)
        self.start()
        got = until(self.docs)[0]
        self.assertEqual((got["path"], got["text"], got["dirty"], got["conflicted"], got["cursor"]),
                         (self.file, "closed on", True, False, 3))
        self.assertTrue(self.on_disk())                         # and stays on disk until it is saved (#5045)
        self.ipc("probe", "save")
        self.assertTrue(until(lambda: not self.on_disk()))

    def test_kept_text_goes_over_the_file_opened_first(self):
        self.kept({"path": self.file, "text": "KEPT EDIT", "base": md5("hello")})
        # list answers only once the file is open, as `text FILE` can be quicker than it
        script = os.path.join(self.root, "plugins/text/lib/kept.py")
        save(script, read(script).replace('    elif args == ["take"]:\n', '    elif args == ["take"]:\n        __import__("time").sleep(2)\n'))
        self.start()
        self.open(self.file)
        self.assertEqual(self.docs()[0]["text"], "hello")
        self.assertTrue(until(lambda: self.docs()[0]["text"] == "KEPT EDIT"), self.docs())
        self.assertEqual([(d["dirty"], d["conflicted"]) for d in self.docs()], [(True, False)])
        self.assertEqual(self.texts(), ["KEPT EDIT"])

    def test_kept_text_and_text_typed_first_both_stay(self):
        self.kept({"path": self.file, "text": "KEPT EDIT", "base": md5("hello")})
        script = os.path.join(self.root, "plugins/text/lib/kept.py")
        save(script, read(script).replace('    elif args == ["take"]:\n', '    elif args == ["take"]:\n        __import__("time").sleep(2)\n'))
        self.start()
        self.open(self.file)
        self.ipc("probe", "type", "typed now")
        self.assertTrue(until(lambda: len(self.docs()) == 2), self.docs())
        self.assertEqual([(d["text"], d["untitled"]) for d in self.docs()], [("typed now", False), ("KEPT EDIT", True)])

    def test_kept_text_of_a_file_that_is_gone(self):
        gone = os.path.join(self.root, "gone.conf")
        self.kept({"path": gone, "text": "KEPT EDIT", "base": md5("was")})
        self.start()
        got = until(self.docs)[0]
        self.assertEqual((got["untitled"], got["text"], got["dirty"], got["conflicted"], got["saveName"]),
                         (True, "KEPT EDIT", True, False, "gone.conf"))
        self.assertEqual(self.texts(), ["KEPT EDIT"])

    def test_killed_right_after_opening(self):
        self.kept({"path": self.file, "text": "DRAFT", "base": md5("hello")},
                  {"untitled": "Untitled", "dir": self.root, "text": "in no file", "base": md5("")})
        want = [("Untitled", "in no file", True, False), ("a.txt", "DRAFT", True, False)]
        for wait in (0, 0, 3):                              # at once, again, and after the window kept them itself
            self.start()
            self.assertTrue(until(lambda: len(self.docs()) == 2), self.docs())
            self.assertEqual(sorted(self.state()), want)
            time.sleep(wait)
            self.kill()
            self.assertEqual(self.texts(), ["DRAFT", "in no file"])

    def test_killed_while_typing(self):
        self.start()
        self.open(self.file)
        typed, end = [], time.time() + 6
        while time.time() < end:                            # never a pause to keep it in
            typed.append((time.time(), f"typed {len(typed)}"))
            self.ipc("probe", "type", typed[-1][1])
        self.kill()
        dead = time.time()
        self.start()
        self.assertTrue(until(self.docs))
        text = self.docs()[0]["text"]
        at = dict((t, when) for when, t in typed)
        self.assertIn(text, at)
        self.assertLess(dead - at[text], 3)
        self.assertEqual(len(self.docs()), 1)

    def test_a_crash(self):
        # Quickshell may start itself again after one: the draft is there for whichever window comes first
        self.start()
        self.open(self.file)
        self.ipc("probe", "type", "before the crash")
        self.assertTrue(until(self.texts))
        self.kill(signal.SIGSEGV)
        self.addCleanup(subprocess.run, ["qs", "kill", "-p", self.app], env=self.env, capture_output=True)
        if not until(self.docs, 5):
            self.start()
        self.assertTrue(until(self.docs))
        self.assertEqual(self.state(), [("a.txt", "before the crash", True, False)])

    def test_saved_or_thrown_away_does_not_come_back(self):
        for how in ("save", "discard", "quitUnsaved", "quitAndClose"):
            self.start()
            self.open(self.file)
            self.ipc("probe", "type", how)
            self.assertTrue(until(self.texts), how)
            self.ipc("probe", how)
            self.assertTrue(until(lambda: not self.on_disk(), 3), how)
            if how.startswith("quit"):
                self.assertEqual(self.proc.wait(10), 0)
            else:
                time.sleep(2)                               # nor kept again by the timer
                self.kill()
            self.assertEqual(self.on_disk(), [], how)
        self.start()
        time.sleep(1)
        self.assertEqual(self.docs(), [])
        self.assertEqual(read(self.file), "save")

    def test_a_conflict_is_still_one_after_a_kill(self):
        self.kept({"path": self.file, "text": "MINE", "base": md5("what it was")})
        for _ in range(2):
            self.start()
            self.assertTrue(until(self.docs))
            self.assertEqual(self.state(), [("a.txt", "MINE", True, True)])
            time.sleep(3)                                   # kept by this window by now
            self.kill()

    def test_take_theirs_on_a_conflict_put_back(self):
        self.kept({"path": self.file, "text": "MINE", "base": md5("what it was")})
        self.start()
        self.assertTrue(until(self.docs))
        self.ipc("probe", "theirs")
        self.assertTrue(until(lambda: self.state() == [("a.txt", "hello", False, False)]), self.state())
        self.assertTrue(until(lambda: not self.on_disk()))

    def test_killed_between_the_save_and_its_answer(self):
        self.start()
        self.open(self.file)
        self.ipc("probe", "type", "older")
        self.assertTrue(until(self.texts))
        # The save is written, its answer late (its signal may take seconds)
        script = os.path.join(self.root, "plugins/text/lib/textfile.py")
        save(script, read(script).replace("            saved_signal(path, out)\n", "            __import__('time').sleep(5)\n"))
        self.ipc("probe", "type", "newer")
        self.ipc("probe", "save")
        self.assertTrue(until(lambda: read(self.file) == "newer"))
        self.assertTrue(until(lambda: self.texts() == ["newer"], 1), self.texts())
        self.kill()
        self.start()
        self.assertTrue(until(self.docs))
        self.assertEqual(self.state(), [("a.txt", "newer", False, False)])
        self.assertTrue(until(lambda: not self.on_disk()))

    def test_text_quit_keeps_the_last_words(self):
        self.start()
        self.open(self.file)
        self.ipc("probe", "type", "last words")
        subprocess.run([os.path.join(self.root, "plugins/text/bin/text"), "quit"], env=self.env, check=True)
        self.proc.wait(10)
        self.assertEqual(self.texts(), ["last words"])

    def test_not_kept_is_tried_again(self):
        self.start()
        self.open(self.file)
        os.makedirs(os.path.dirname(self.unsaved), exist_ok=True)
        shutil.rmtree(self.unsaved, ignore_errors=True)
        save(self.unsaved, "")                              # a file where the folder goes: nothing can be kept
        self.ipc("probe", "type", "kept later")
        time.sleep(3)
        os.remove(self.unsaved)
        self.assertTrue(until(lambda: self.texts() == ["kept later"]), self.texts())

    def test_two_windows_open_a_draft_once(self):
        self.kept({"path": self.file, "text": "DRAFT", "base": md5("hello")})
        self.start()
        self.assertTrue(until(self.docs))
        first, app = self.proc, self.app
        other = os.path.join(self.root, "other")            # as a worktree's Try: the same state, another path
        for part in ("plugins/text", "config/quickshell"):
            shutil.copytree(os.path.join(self.root, part), os.path.join(other, part), symlinks=True)
        self.app = os.path.join(other, "plugins", "text", "app")
        self.start()
        self.addCleanup(first.wait, 10)
        self.addCleanup(first.kill)
        time.sleep(2)
        self.assertEqual(self.state(), [("a.txt", "hello", False, False)])   # the first one's place, not its draft
        # Its own text of the same file is beside the first one's, not over it
        self.open(self.file)
        self.ipc("probe", "type", "OTHER")
        self.assertTrue(until(lambda: self.texts() == ["DRAFT", "OTHER"]), self.texts())
        self.kill()
        first.kill()
        first.wait(10)
        self.app = app
        self.start()
        self.assertTrue(until(lambda: len(self.docs()) == 2), self.docs())
        self.assertEqual(sorted(d["text"] for d in self.docs()), ["DRAFT", "OTHER"])

    def test_a_reload_does_not_open_a_draft_twice(self):
        self.start()
        self.ipc("probe", "fresh")
        self.ipc("probe", "type", "in no file")
        self.assertTrue(until(self.texts))
        self.reload()
        self.assertTrue(until(self.docs))
        time.sleep(3)
        self.assertEqual(self.state(), [("Untitled", "in no file", True, False)])
        self.assertEqual(self.texts(), ["in no file"])
        self.ipc("probe", "discard")
        self.assertTrue(until(lambda: not self.on_disk()))


if __name__ == "__main__":
    unittest.main()
