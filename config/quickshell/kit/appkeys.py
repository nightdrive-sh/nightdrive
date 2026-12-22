"""An app's window run offscreen for its shared keys' test (#5667), as testwin runs it: its throwaway home
(testwin_home.py: none of the user's data, bus, Hub or Claude) with made-up data, and NIGHTDRIVE_TESTWIN set, so
AppTestKeys gives the keys their focus and AppTestProbe.qml says over IPC what shows. No desktop is needed, so CI runs it
too, and no window or key comes near the user's."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "config/hypr/scripts"))
import testwin_home  # noqa: E402

NAME = "TESTWIN-appkeys"
OFFSCREEN = {"QT_QPA_PLATFORM": "offscreen", "QT_QPA_PLATFORMTHEME": "generic", "NO_COLOR": "1"}


class App:
    """qs -p folder in a home that fill(home, env) wrote. stubs: commands that answer in place of the real ones, name →
    script. Use as a context; press() and state() go to the window."""

    def __init__(self, folder, fill=None, stubs=None, env=None, root=ROOT):
        self.folder, self.log = Path(root) / folder, None
        self.root, self.env = testwin_home.make(repo=str(root), window=NAME)
        for k in ("WAYLAND_DISPLAY", "DISPLAY"):
            self.env.pop(k, None)
        self.env.update(OFFSCREEN, **(env or {}))
        self.home = Path(self.env["HOME"])
        for name, text in (stubs or {}).items():
            path = self.home / ".local/bin" / name
            path.unlink(missing_ok=True)
            path.write_text(text)
            path.chmod(0o755)
        self.proc = self.sock = None
        try:
            if fill:
                fill(self.home, self.env)
            self.start()
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def start(self, seconds=20):
        self.log = open(os.path.join(self.root, "log"), "a")
        self.proc = subprocess.Popen(["qs", "-p", str(self.folder)], env=self.env, cwd=self.home, stdout=self.log,
                                     stderr=subprocess.STDOUT)
        end = time.monotonic() + seconds
        # The path from its folder: a socket's whole path may be 107 characters at most
        here = os.open(self.env["XDG_RUNTIME_DIR"], os.O_PATH)
        try:
            while time.monotonic() < end and self.proc.poll() is None and "AppTestProbe.qml[" not in self.output():
                sock = socket.socket(socket.AF_UNIX)
                try:
                    sock.connect("/proc/self/fd/%d/nightdrive/testwin/keys.sock" % here)
                    sock.settimeout(10)
                    self.sock, self.lines = sock, sock.makefile("r")
                    return
                except OSError:
                    sock.close()
                    time.sleep(0.03)
        finally:
            os.close(here)
        raise AssertionError("%s didn't start:\n%s" % (self.folder, self.output()))

    def output(self):
        return Path(self.root, "log").read_text(errors="replace")[-6000:]

    def running(self):
        return self.proc.poll() is None

    def call(self, target, *args):
        """The app's own IPC, for what no key does."""
        r = subprocess.run(["qs", "ipc", "--pid", str(self.proc.pid), "call", target, *map(str, args)], env=self.env,
                           cwd=self.home, capture_output=True, text=True, timeout=20)
        return r.stdout.strip()

    def press(self, *chords, quiet=60, width=0):
        """The keys, and the window's state once it holds still for quiet ms; {} when the program ended."""
        try:
            self.sock.sendall((json.dumps({"keys": chords, "quiet": quiet, "width": width}) + "\n").encode())
            line = self.lines.readline()
        except (BrokenPipeError, ConnectionResetError):
            line = ""
        if not line:
            try:
                self.proc.wait(5)           # quitting: gone in a moment
            except subprocess.TimeoutExpired:
                pass
        return json.loads(line) if line else {}

    def state(self, quiet=60):
        return self.press(quiet=quiet)

    def resize(self, width):
        return self.press(quiet=200, width=width)

    def until(self, test, seconds=10):
        """The state once test holds and it is still, or as it is when the time is out."""
        end, s = time.monotonic() + seconds, self.state()
        while s and not test(s) and time.monotonic() < end:
            s = self.state()
        return self.state(200) if s else s

    def close(self):
        if self.sock:
            self.lines.close()
            self.sock.close()
        if self.proc and self.running():
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if self.log:
            self.log.close()
        testwin_home.remove(self.root)


def available():
    return bool(shutil.which("qs"))
