"""The scan for the running Claude Code sessions (topbar/scripts/claude-sessions), as Companion reads it: a scan that
didn't answer says nothing of the sessions, so the ones found before stay. Taken for an empty list, it had the page say
"No sessions" while many ran, each time the desktop was so busy that a scan took over TIMEOUT (#5954).
"""
import json
import os
import subprocess

TIMEOUT = 5         # seconds a look waits for the scan
YOUNG = "5000"      # ms: the bar's last scan does while it is this young (topbar/scripts/cached, #3999)


def scan(script):
    """(rows, whole): what the scan found, and whether that is all of it. claude-sessions exits with an error when
    Hyprland or Tasks didn't answer it, and still prints the rows it has."""
    try:
        done = subprocess.run([os.path.join(os.path.dirname(script), "cached"), "claude-sessions", YOUNG, script],
                              capture_output=True, text=True, timeout=TIMEOUT)
        rows = json.loads(done.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return [], False
    if not isinstance(rows, list):
        return [], False
    return [r for r in rows if isinstance(r, dict)], done.returncode == 0


def _key(row):
    """A session across scans: its window, a Tasks run (which has none) by its session's id"""
    return row.get("address") or row.get("id")


class Scan:
    """known: a scan has answered whole once, so no rows means no sessions; whole: the last one did"""

    def __init__(self):
        self.rows, self.known, self.whole = [], False, False

    def read(self, script):
        """The sessions' rows; after a scan that failed, what it did find and the rest as they were"""
        if not script:              # no claude-sessions here: there is nothing to wait for
            self.known = self.whole = True
            return []
        rows, self.whole = scan(script)
        if self.whole:
            self.known = True
        else:
            found = {_key(r) for r in rows}
            rows = rows + [r for r in self.rows if _key(r) not in found]
        self.rows = rows
        return rows
