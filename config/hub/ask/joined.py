"""The Ask service's copy joined to the Hub that `ask on` named (#4679).

`ask on` puts the Hub's address and id (the one the person's computer syncs with) in the unit's --hub and --hub-id.
The copy joins again (`hub join --yes`) whenever its hub.json says another address or id: a Hub restored from a
backup or set up again gets a new id, and nobody is there to answer the copy's own "join it again?". It joins only a
Hub that answers with that id, so the service restarting, with the unit as it was, never takes another machine
given the Hub's name for it (#4348): only `ask on` again, the person's choice, does.

A unit from before --hub-id joins only when it has no hub.json or another address, as it did.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
JOIN_WAIT = 6 * 3600    # seconds: the first join fetches everything, in copysync.py's own thread


def config(home):
    try:
        c = json.loads((Path(home) / ".config/nightdrive/hub.json").read_text())
    except (OSError, ValueError):
        return None
    return c if isinstance(c, dict) and c.get("url") else None


def fits(cfg, url, want=None):
    """Whether the copy's hub.json is joined to url (and the Hub `want`, when given)."""
    return bool(cfg) and cfg["url"] == url.rstrip("/") and (not want or cfg.get("server") == want)


def hub_id(url):
    """(the id the Hub at url answers with, None) or (None, why not)."""
    sys.path.insert(0, str(REPO / "config/hub/lib"))
    import client
    hub = None
    try:
        hub = client.Client(url)
        return hub.info()["server"], None
    except (client.Offline, client.HubError, ValueError) as e:
        return None, "The Hub at %s doesn't answer: %s" % (url, e)
    finally:
        if hub:
            hub.close()


def ensure(home, url, want=None, env=None):
    """None when the copy is joined to url (and the Hub `want`, when given), joining it again if it isn't; else why
    not, in a line."""
    url = url.rstrip("/")
    if fits(config(home), url, want):
        return None
    if want:
        got, why = hub_id(url)
        if why:
            return why
        if got != want:
            return ("Another Hub answers at %s (its id is %s, not %s, which your computer syncs with): once your "
                    "computer has joined it, run nightdrive hub setup … ask on again there" % (url, got, want))
    try:
        r = subprocess.run([sys.executable, str(REPO / "config/hub/lib/cli.py"), "join", url, "--no-timer", "--yes"],
                           env=env, cwd=str(home), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=JOIN_WAIT)
    except (OSError, subprocess.SubprocessError) as e:
        return "Couldn't join the Hub at %s: %s" % (url, e)
    out = (r.stdout + r.stderr).strip().splitlines()
    print("Joining %s: %s" % (url, out[-1] if out else "exit %d" % r.returncode), flush=True)
    if not fits(config(home), url, want):
        return "Couldn't join the Hub at %s: %s" % (url, out[-1] if out else "exit %d" % r.returncode)
    return None
