"""What the tests of the screen's recording share (screen_record_test.py, screen_record_claude_test.py): slurp, wf-recorder,
hyprctl, notify-send and qs as stubs, so nothing touches the screen, and a recording begun and ended with them."""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "screen-record")
STATUS = os.path.join(HERE, "../../topbar/scripts")

# The recorder is a copy of bash named wf-recorder, as its name in /proc is how a stale state is told from a running one
RECORDER = r'''echo "wf-recorder $*" >> "$STUB_LOG"
for path; do :; done
if [[ $* == *libx264* && -n $STUB_NO_X264 ]]; then sleep 0.6; echo "Failed to find the given codec: libx264" >&2; exit 255; fi
if [[ -n $STUB_BROKEN ]]; then : > "$path"; echo "no such output" >&2; exit 1; fi
trap 'printf "\0\0\0\14ftypisom\0\0\0\10moov" > "$path"; exit 0' INT
[[ -n $STUB_FULL ]] && trap 'printf "\0\0\0\14ftypisom" > "$path"; echo "No space left on device" >&2; exit 0' INT
echo "Output #0, mp4, to '$path':" >&2
while :; do sleep 0.02; done'''
STUBS = {
    "slurp": 'echo "slurp" >> "$STUB_LOG"; eval "${STUB_SLURP:-echo 10 10 100 100}"',
    "hyprctl": 'cat "$STUB_DIR/$2"',
    "notify-send": 'printf "notify" >> "$STUB_LOG"; printf " [%s]" "$@" >> "$STUB_LOG"; echo >> "$STUB_LOG"; echo "$STUB_CLICK"',
    "xdg-open": 'echo "xdg-open $*" >> "$STUB_LOG"',
    "nautilus": 'echo "nautilus $*" >> "$STUB_LOG"',
    "xdg-user-dir": 'echo "$STUB_VIDEOS"',
    "qs": 'echo "qs $*" >> "$STUB_LOG"',
    "pw-dump": 'cat "$STUB_DIR/graph" 2>/dev/null || echo "[]"',
    "pw-link": 'echo "pw-link $*" >> "$STUB_LOG"',
    "systemd-run": "exit 1",      # no user manager: Claude's recording gets a session of its own
    "pkill": 'exit ${STUB_PKILL:-1}',
}
DISPLAY = {"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 2000, "height": 1200, "scale": 2, "transform": 0,
           "activeWorkspace": {"name": "1"}, "specialWorkspace": {"name": ""}}
HYPR = {
    "monitors": [DISPLAY, {**DISPLAY, "id": 1, "name": "DP-1", "x": 1000, "width": 5120, "height": 2880, "scale": 1}],
    "clients": [{"mapped": True, "hidden": False, "visible": True, "at": [10, 40], "size": [400, 300],
                 "workspace": {"name": "1"}, "floating": False, "monitor": 0, "pinned": False, "fullscreen": 0}],
    "cursorpos": {"x": 50, "y": 60},
}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="rec")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        shutil.copy(shutil.which("bash"), os.path.join(self.tmp, "wf-recorder"))
        self.write("recorder.sh", RECORDER)
        for name, body in STUBS.items():
            self.program(os.path.join(bin_dir, name), body)
        self.program(os.path.join(bin_dir, "wf-recorder"), f'exec {self.tmp}/wf-recorder {self.tmp}/recorder.sh "$@"')
        for what, answer in HYPR.items():
            self.write(what, json.dumps(answer))
        self.log = os.path.join(self.tmp, "log")
        self.videos = os.path.join(self.tmp, "Videot")
        self.state = os.path.join(self.tmp, "nightdrive", "screen-record")
        # The bar's status reads its emit from the home
        os.makedirs(os.path.join(self.tmp, ".config/topbar"))
        os.symlink(os.path.realpath(STATUS), os.path.join(self.tmp, ".config/topbar/scripts"))
        self.env = {**os.environ, "HOME": self.tmp, "XDG_RUNTIME_DIR": self.tmp, "STUB_DIR": self.tmp,
                    "PATH": bin_dir + ":" + os.environ["PATH"], "STUB_LOG": self.log, "STUB_VIDEOS": self.videos}

    def write(self, name, text):
        with open(os.path.join(self.tmp, name), "w") as f:
            f.write(text)

    def program(self, path, body):
        with open(path, "w") as f:
            f.write("#!/bin/bash\n" + body + "\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def lines(self, what):
        try:
            with open(self.log) as f:
                return [line for line in f.read().splitlines() if line.startswith(what)]
        except FileNotFoundError:
            return []

    def until(self, ready, what):
        end = time.monotonic() + 15   # a loaded machine's slack
        while not ready():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.02)

    def run_it(self, *args, **env):
        return subprocess.run([SCRIPT, *args], env={**self.env, **env}, timeout=20)

    def recording(self):
        """The state names a wf-recorder that runs: one left by a crash is there before the recording is."""
        try:
            with open(self.state) as f, open(f"/proc/{f.read().split()[0]}/comm") as comm:
                return comm.read().strip() == "wf-recorder"
        except (OSError, IndexError):
            return False

    def begin(self, **env):
        p = subprocess.Popen([SCRIPT, "toggle"], env={**self.env, **env})
        self.addCleanup(lambda: (self.run_it("stop"), p.wait(20)))
        self.until(lambda: self.recording() or p.poll() is not None, "no recording began")
        return p

    def recorded(self, **env):
        """wf-recorder's arguments for one recording, begun and stopped with the key."""
        p = self.begin(**env)
        self.assertIsNone(p.poll())
        self.run_it("toggle", **env)
        self.assertEqual(p.wait(20), 0)
        return self.lines("wf-recorder")[-1]

    def bar(self):
        out = subprocess.run(["bash", os.path.join(STATUS, "status"), "screenrecord"], env=self.env,
                             capture_output=True, text=True, timeout=10).stdout
        return json.loads(out)
