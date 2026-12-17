"""Tests for `dictate field` and post-process (#4221): the window in front, one of Nightdrive's apps, is asked over its
own IPC for its dictation field just before the words are typed, and any other window is left alone.

hyprctl and qs are stand-ins on PATH: hyprctl names the window in front's pid, and qs logs how it was called. A window
"of Quickshell" is a process whose name is qs (a sleep under that name), as the real check reads it from ps. The signal
bus is never reached: NIGHTDRIVE_SIGNALS is true(1).
"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictate")


@unittest.skipUnless(shutil.which("jq") and shutil.which("ps"), "needs jq and ps")
class DictateField(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.mkdir(self.bin)
        self.log = os.path.join(self.tmp, "qs.log")
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            p.kill()
            p.wait()
        shutil.rmtree(self.tmp)

    def tool(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write("#!/bin/bash\n" + body + "\n")
        os.chmod(path, 0o755)

    def front(self, pid):
        self.tool("hyprctl", f'echo \'{{"class": "org.quickshell", "pid": {pid}}}\'')

    def app(self):
        """A process named qs, as an app's window would have: its pid"""
        exe = os.path.join(self.tmp, "app", "qs")
        os.makedirs(os.path.dirname(exe), exist_ok=True)
        if not os.path.exists(exe):
            os.symlink(shutil.which("sleep"), exe)
        p = subprocess.Popen([exe, "30"])
        self.procs.append(p)
        time.sleep(0.05)
        return p.pid

    def run_dictate(self, *args, stdin=""):
        self.tool("qs", f'echo "$*" >> {self.log}; echo pm')
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.tmp, "XDG_RUNTIME_DIR": self.tmp,
               "NIGHTDRIVE_SIGNALS": "/bin/true"}
        return subprocess.run(["bash", SCRIPT, *args], input=stdin, capture_output=True, text=True, env=env, timeout=10)

    def calls(self):
        try:
            with open(self.log) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def test_asks_the_app_in_front(self):
        pid = self.app()
        self.front(pid)
        out = self.run_dictate("field")
        self.assertEqual(out.stdout.strip(), "pm")
        self.assertEqual(self.calls(), [f"ipc --pid {pid} call dictation focus"])

    def test_leaves_other_windows_alone(self):
        self.front(os.getpid())         # python, not qs: a browser, a terminal
        self.run_dictate("field")
        self.assertEqual(self.calls(), [])

    def test_no_window_in_front(self):
        self.tool("hyprctl", "echo '{}'")
        out = self.run_dictate("field")
        self.assertEqual(out.returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_post_process_prints_the_words_and_asks_first(self):
        pid = self.app()
        self.front(pid)
        out = self.run_dictate("post-process", stdin="Hello there")
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stdout, "Hello there")      # the field's name never mixes into what Voxtype types
        # then the text before its cursor, to fit the words to (#3813): "pm" is no answer to that, so they stay
        self.assertEqual(self.calls(), [f"ipc --pid {pid} call dictation focus", f"ipc --pid {pid} call dictation before"])

    def test_post_process_with_nothing_heard_asks_nothing(self):
        self.front(self.app())
        out = self.run_dictate("post-process", stdin="  ")
        self.assertEqual(out.returncode, 0)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
