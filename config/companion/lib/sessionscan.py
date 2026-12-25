"""The scan for the running Claude Code sessions (topbar/scripts/claude-sessions), as Companion reads it: a scan that
didn't answer says nothing of the sessions, so the ones found before stay. Taken for an empty list, it had the page say
"No sessions" while many ran, each time the desktop was so busy that a scan took over TIMEOUT (#5954).
"""
import json
import os
import signal
import subprocess
import threading
import time

TIMEOUT = 5         # seconds a look waits for the scan
GIVE_UP = 60        # seconds after which one that never ends is stopped
YOUNG = "5000"      # ms: the bar's last scan does while it is this young (topbar/scripts/cached, #3999)


def _runs_claude(row):
    """Whether a window's session still runs. One known only from before may have ended with its terminal left open, and
    what is sent to it would then go to the shell there"""
    try:
        with open(f"/proc/{int(row.get('pid') or 0)}/comm") as f:
            return f.read() == "claude\n"
    except (OSError, ValueError):
        return False


class Scan:
    """known: a scan has answered whole once, so no rows means no sessions; whole: the last one did"""

    def __init__(self):
        self.rows, self.known, self.whole = [], False, False
        self.running, self.began = None, 0.0
        self.lock = threading.Lock()        # a request's threads may ask at once

    def scan(self, script):
        """(rows, whole): what the scan found, None without an answer, and whether that is all of it: claude-sessions
        ends with an error when Hyprland or Tasks didn't answer it, and prints the windows' rows when only Tasks didn't.
        One too slow for this look goes on, and a later look takes its answer: started again each time, none would ever
        end on a desktop where each takes over TIMEOUT."""
        try:
            if not self.running:
                self.began = time.monotonic()
                self.running = subprocess.Popen(
                    [os.path.join(os.path.dirname(script), "cached"), "claude-sessions", YOUNG, script],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
            out, _ = self.running.communicate(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            if time.monotonic() - self.began > GIVE_UP:
                # the whole group: the scan under cached would hold its lock against the bar's
                try:
                    os.killpg(self.running.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                self.running.communicate()
                self.running = None
            return None, False
        except (OSError, ValueError):
            self.running = None
            return None, False
        code, self.running = self.running.returncode, None
        try:
            rows = json.loads(out)
        except ValueError:
            return None, False
        if not isinstance(rows, list):
            return None, False
        return [r for r in rows if isinstance(r, dict)], code == 0

    def read(self, script):
        """The sessions' rows; after a scan that failed, what it did find and the rest as they were"""
        with self.lock:
            if not script:              # no claude-sessions here: there is nothing to wait for
                self.known = self.whole = True
                return []
            rows, self.whole = self.scan(script)
            if self.whole:
                self.known = True
            elif rows is None:
                rows = [r for r in self.rows if not r.get("address") or _runs_claude(r)]
            else:                       # the windows' are all there: only Tasks' runs are missing
                ids = {r.get("id") for r in rows}
                rows = rows + [r for r in self.rows if not r.get("address") and r.get("id") not in ids]
            self.rows = rows
            return rows
