"""The Ask service's copy kept in step with the Hub: one sync before and after each turn (turn.py), and the first one,
which fetches everything.

The first may take long (3 GB took more than a turn's SYNC_WAIT, #6180), so it runs in a thread of its own, from the
service's start or from the first turn that finds the copy unsynced (the Hub was out of reach, `ask on` named another).
The service answers meanwhile, and a turn says the first sync is still under way rather than that it failed. It counts
as done once a sync of every app went through with the Hub the copy is joined to now.
"""
import json
import subprocess
import sys
import threading
from pathlib import Path

import joined

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SYNC_WAIT = 120         # seconds a sync may take before the turn goes on without it
FIRST_WAIT = 20         # and the first one, which goes on after that: a small copy is there by then
FIRST = "the first sync with the Hub is still under way"


class Copy:
    """env: a function of the conversation's id (or None) that gives the syncs' environment (turn.child_env)."""

    def __init__(self, home, hub, hub_id, env):
        self.home, self.hub, self.hub_id, self.env = Path(home), hub, hub_id, env
        self.lock = threading.Lock()
        self.first = None       # the first sync's thread
        self.first_why = None   # why it didn't go, once it ended
        self.ended = False      # it takes no more turns' changes along
        self.again = False      # a turn went on beside it: what Claude changed in an app already gone through is unsent

    def fetched(self):
        """Whether the first sync with the Hub `ask on` named went through."""
        cfg = joined.config(self.home)
        if not joined.fits(cfg, self.hub, self.hub_id):
            return False
        try:
            st = json.loads((self.home / ".local/state/nightdrive/hub/status.json").read_text())
        except (OSError, ValueError):
            return False
        return isinstance(st, dict) and bool(st.get("last_ok")) and st.get("server") == cfg.get("server")

    def begin(self):
        """Starts the first sync when it is still to be done; its thread, or None."""
        with self.lock:
            if self.first and self.first.is_alive():
                return self.first
            if not self.hub or self.fetched():
                return None
            self.first_why, self.ended, self.again = None, False, False
            self.first = threading.Thread(target=self._first, name="first-sync", daemon=True)
            self.first.start()
            return self.first

    def _first(self):
        why = joined.ensure(self.home, self.hub, self.hub_id, env=self.env(None))
        if not why and not self.fetched():      # the join's own sync broke off, or a restart did it
            why = self._run(None, joined.JOIN_WAIT)
        while True:
            with self.lock:
                if why or not self.again:
                    self.first_why, self.ended = why, True
                    break
                self.again = False
            why = self._run(None, joined.JOIN_WAIT)
        print("The first sync with the Hub: %s" % (why or "done"), flush=True)

    def sync(self, cid=None):
        """One sync of the copy with the Hub: None when it went, FIRST while the first one runs, else why not in a line
        (the turn goes on with the copy as it is)."""
        first = self.begin()
        if first:
            first.join(FIRST_WAIT)
            with self.lock:
                if not self.ended:
                    self.again = True       # one more sync at its end: nothing else would send this turn's changes
                    return FIRST
                if self.first_why:
                    return self.first_why
            # It went, but maybe past an app before the turn changed it: a sync of the turn's own, as always
        return self._run(cid, SYNC_WAIT)

    def _run(self, cid, wait):
        cmd = [sys.executable, str(REPO / "config/hub/lib/cli.py"), "sync", "--quiet", "--json"]
        try:
            r = subprocess.run(cmd, env=self.env(cid), cwd=str(self.home), timeout=wait,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
        except subprocess.TimeoutExpired:
            return "it took over %d seconds" % wait
        except (OSError, subprocess.SubprocessError) as e:
            return str(e)
        return sync_failure(r.returncode, r.stdout, r.stderr)


def sync_failure(code, out, err):
    """None for a sync that went (`hub sync --quiet --json`), else why not. Nothing printed and 0: another sync held
    the lock, which syncs the same."""
    try:
        st = json.loads(out)
    except ValueError:
        st = None
    if isinstance(st, dict) and st.get("state") in ("ok", None) and not code:
        return None
    if isinstance(st, dict) and st.get("state") == "offline":
        return "the Hub is out of reach (%s)" % (st.get("error") or "")
    if isinstance(st, dict) and st.get("state") == "hub_changed":
        return ("another Hub answers at %s (its id changed): once your computer has joined it, run nightdrive hub "
                "setup … ask on again there" % st.get("url"))
    if isinstance(st, dict) and st.get("error"):
        return str(st["error"])[:300]
    if not code and not out.strip():
        return None
    lines = [ln for ln in (err or "").splitlines() if ln.strip()]
    return (lines[-1][:300] if lines else "exit %d" % code)
