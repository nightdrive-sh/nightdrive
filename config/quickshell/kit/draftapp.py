"""For the tests of what is written and not saved or sent (AppDraft, #5048): each app's draft_test.py runs the real app
offscreen, a copy with a probe in its IPC that writes in its fields as a user would and tells what they hold. Killed
(SIGKILL) a moment after, or closed right after the last key, the next start must have it all again; saved, sent or
thrown away, nothing may be left on the disk. Nothing of the user's is in it: a home and a runtime folder of its own."""
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
QUICKSHELL = HERE.parent


def until(check, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    return check()


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Base(unittest.TestCase):
    name = ""
    fields = ""         # the probe's functions, in the app's own ids: ready, what is written, writing it

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nd5048-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        # The checkout's own, but for the big preview: a layer over the screen, which offscreen has none of. The QML is
        # copied, not linked: a rebase of the checkout during the run reloaded the app in the middle of a test (#5075)
        kit = self.root / "config/quickshell/kit"
        kit.mkdir(parents=True)
        for at, put in ((REPO / "config", "quickshell"), (QUICKSHELL, "kit"), (HERE, "AppImagePreview.qml")):
            for f in at.iterdir():
                if f.name == put:
                    continue
                to = self.root / f.relative_to(REPO)
                if at == REPO / "config" or f.is_dir():
                    to.symlink_to(f)
                else:
                    shutil.copy2(f, to)
        (kit / "AppImagePreview.qml").write_text("import QtQuick\nItem { property var c; signal dismissed(); function open(l, i) {} }\n")
        home = self.root / "home"
        home.mkdir()
        self.env = dict(os.environ, HOME=str(home), QT_QPA_PLATFORM="offscreen", NO_COLOR="1",
                        XDG_STATE_HOME=str(home / "state"), XDG_CONFIG_HOME=str(home / "config"),
                        XDG_DATA_HOME=str(home / "data"), XDG_RUNTIME_DIR=str(home))
        for name in ("DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"):
            self.env.pop(name, None)
        self.proc = None
        self.addCleanup(self.end)
        self.make()

    def plugin(self, name):
        """A copy of the app, its probe in, over the checkout's kit"""
        top = self.root / "plugins" / name
        top.mkdir(parents=True)
        shutil.copytree(REPO / "plugins" / name / "app", top / "app", symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*_test.py"))
        for part in ("bin", "lib"):
            (top / part).symlink_to(REPO / "plugins" / name / part)
        self.app = top / "app"
        return top

    def put_in(self, file, mark, text, after=False):
        path = self.app / file
        src = path.read_text()
        self.assertEqual(src.count(mark), 1, mark)
        path.write_text(src.replace(mark, mark + text if after else text + mark))

    def probe(self, file="shell.qml"):
        self.put_in(file, "IpcHandler {\n", 'IpcHandler {\n            id: probe\n            target: "probe"\n'
                    "            function reload(): void { reloader.start() }" + self.fields + """
        }
        Timer { id: reloader; interval: 50; onTriggered: Quickshell.reload(false) }
        Timer { running: true; interval: 200; repeat: true; onTriggered: console.warn("STATE " + probe.read()) }
        """)

    def start(self):
        self.launch()
        self.assertTrue(until(lambda: self.read().get("ready"), 30), self.log())

    def launch(self):
        self.out = open(self.root / "log", "ab")        # noqa: SIM115: it stays open for as long as qs runs
        self.addCleanup(self.out.close)
        self.proc = subprocess.Popen(["qs", "-p", str(self.app)], env=self.env, stdin=subprocess.DEVNULL, stdout=self.out,
                                     stderr=self.out, start_new_session=True)

    def ipc(self, *args, target="probe"):
        r = subprocess.run(["qs", "ipc", "-p", str(self.app), "call", target, *args], capture_output=True, text=True, env=self.env)
        return r.stdout.strip() if r.returncode == 0 else ""

    def read(self):
        try:
            return json.loads(self.ipc("read"))
        except ValueError:
            return {}

    def after_reload(self):
        """What the reloaded window holds, from its log: offscreen Quickshell answers no IPC after a reload"""
        log = (self.root / "log").read_text(errors="replace").rpartition("Reloading configuration")
        told = [l for l in log[2].partition("Configuration Loaded")[2].splitlines() if "STATE {" in l]
        return json.loads(told[-1].partition("STATE ")[2]) if log[1] and told else {}

    def log(self):
        return "\n".join(l for l in (self.root / "log").read_text(errors="replace").splitlines() if "STATE" not in l)[-4000:]

    def kill(self):
        self.proc.send_signal(signal.SIGKILL)
        self.proc.wait(10)

    def end(self):
        if self.proc and self.proc.poll() is None:
            self.kill()

    def disk(self):
        """The drafts on the disk, as text"""
        return [p.read_text() for p in (self.root / "home/state/nightdrive/drafts").glob("*/*.json")]

    def on_disk(self, text):
        self.assertTrue(until(lambda: any(text in d for d in self.disk()), 8), f"{text!r} isn't on the disk: {self.disk()}\n{self.log()}")

    def nothing_left(self):
        self.assertTrue(until(lambda: not self.disk(), 8), self.disk())

    def no_errors(self):
        self.assertFalse([l for l in (self.root / "log").read_text(errors="replace").splitlines()
                          if re.search(r"AppDraft|TypeError|ReferenceError", l)], self.log())


class Editors:
    """An editor open with something written in it, in a window of its own"""
    said = ""
    settle = 0          # how long after a key a reload of any kind has it

    def test_killed_while_writing(self):
        self.start()
        self.ipc("type", "half an idea")
        self.on_disk("half an idea")
        self.kill()
        self.start()
        self.assertTrue(until(lambda: self.read().get("text") == "half an idea"), self.log())
        self.assertEqual(self.read().get("more", self.said), self.said)
        # Still there as it is open again: killed once more before a word, it isn't lost
        self.kill()
        self.start()
        self.assertTrue(until(lambda: self.read().get("text") == "half an idea"), self.log())
        self.ipc("drop")
        self.nothing_left()
        self.kill()
        self.start()
        time.sleep(1)
        self.assertFalse(self.read()["open"])
        self.no_errors()

    def test_closed_right_after_the_last_key(self):
        self.start()
        self.ipc("type", "last words")
        self.ipc("quit", target="leave")
        self.proc.wait(10)
        self.on_disk("last words")
        self.start()
        self.assertTrue(until(lambda: self.read().get("text") == "last words"), self.log())
        self.no_errors()

    def test_a_reload_has_the_last_keys_and_the_disk_keeps_them(self):
        self.start()
        self.ipc("type", "typed and reloaded")
        time.sleep(self.settle)
        self.ipc("reload")
        self.assertTrue(until(lambda: self.after_reload().get("text") == "typed and reloaded"), self.log())
        self.on_disk("typed and reloaded")
        time.sleep(1.5)
        self.assertEqual(len(self.disk()), 1)
        self.no_errors()


class Forms(Editors):
    def test_saved_is_off_the_disk(self):
        self.start()
        self.ipc("type", "to be saved")
        self.on_disk("to be saved")
        self.ipc("save")
        self.nothing_left()

    def test_opened_and_left_as_it_was_is_nothing_to_keep(self):
        self.start()
        self.ipc("blank")
        time.sleep(1.6)
        self.assertEqual(self.disk(), [])

    def test_an_editor_in_use_is_not_taken_over(self):
        self.start()
        self.ipc("type", "the first one")
        self.on_disk("the first one")
        self.kill()
        # The next window's editor is open by the time the draft could come: it waits for that to end
        self.put_in(self.app / "shell.qml", "    AppReload {", "    Timer { interval: 1; repeat: true; running: !win.loaded; "
                    "onRunningChanged: if (!running) { " + self.opens + " } }\n")
        self.start()
        self.assertTrue(until(lambda: self.read().get("open")), self.log())
        time.sleep(1.5)
        self.assertNotEqual(self.read()["text"], "the first one")
        self.on_disk("the first one")
        self.ipc("drop")
        self.assertTrue(until(lambda: self.read().get("text") == "the first one"), self.log())
