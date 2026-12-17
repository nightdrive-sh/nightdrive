"""The broker's states kept across its own restart (#3801): $XDG_RUNTIME_DIR/nightdrive/states.json.

When nightdrive-signals.service restarted (a crash's Restart=on-failure, a manual restart, an update), the bus came
back with no states: the sensors had sent theirs once, at their start or on a change, so `signals state` stayed
almost empty and every rule's while on presence, power.ac or place.current failed until each value changed again.
Many senders can't send theirs again (a hook's one `signals emit`, Quickshell's dnd, Deck, Companion), so the
broker keeps them itself: each state topic's latest, never the ring of events, saved at most once a SAVE_S while
something changed and again as it stops, and read at its start. What changed while it was down comes from the
sensors themselves (sensors/sender.py sends a missed state again), so a value read here is replaced as soon as
there is a newer one.

The runtime dir is memory (tmpfs), the user's own (0700) and gone at logout, as the sockets are: the states don't
reach the disk and don't outlive the session, as history.py promises. The file is 0600 and written whole, by rename,
so a crash in the middle leaves the last one.

The runtime dir can outlive a session, though (loginctl linger, which Hub's remote setup turns on; an ssh or remote
Tasks session still open; a login back within UserStopDelaySec), and the next login's bus then finds the last
session's states (#4943). So the file says which login wrote it: LOGIN, a fresh id autostart.lua writes before it
restarts nightdrive-session.target. Kept under another id, the states are still how things stood (while reads them),
but this start is a login, not the bus's restart (rules_engine.Engine.restored). Without the marker (an older
autostart, a test) both ids are "", the same login, as before.
"""
import json, os, time

import wire

SAVE_S = 1.0          # s between saves at most while states change; a crash loses at most this much
NAME = "states.json"
LOGIN = "login"       # beside it: this login's id, from autostart.lua


def current_login(directory):
    """This login's id (LOGIN in the bus's dir), "" without one."""
    try:
        with open(os.path.join(directory, LOGIN), encoding="utf-8") as f:
            return f.read(200).strip()
    except (OSError, ValueError):
        return ""


def load(path, now=None):
    """The saved states, normalised as the broker accepts them (wire.normalise), or [] when there are none or the
    file is broken: a bad file must never stop the bus."""
    return load_kept(path, now)[0]


def load_kept(path, now=None):
    """load()'s states and the login that saved them ("" when it didn't say)."""
    now = time.time() if now is None else now
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return [], ""
    login = saved.get("login") if isinstance(saved, dict) else None
    login = login if isinstance(login, str) else ""
    out = []
    states = saved.get("states") if isinstance(saved, dict) else None
    for raw in states if isinstance(states, list) else []:
        # A state's ts can be a day old or more (presence since the morning): normalise would put now in its place
        ts = raw.get("ts") if isinstance(raw, dict) else None
        msg, _ = wire.normalise(raw, now)
        if msg is None or msg["kind"] != "state":
            continue
        if isinstance(ts, (int, float)) and not isinstance(ts, bool):
            msg["ts"] = round(float(ts), 3)
        out.append(msg)
    return out, login


def save(path, states, login=""):
    """All the states, written whole: a temporary file of 0600 renamed over the last."""
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "login": login, "states": states}, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


class Keeper:
    """When to save: dirty after a state passes, saved by tick() once SAVE_S has gone since the last save."""

    def __init__(self, path, save_s=SAVE_S, login=""):
        self.path = path
        self.login = login            # this login's id, saved with the states (#4943)
        self.save_s = save_s
        self.dirty = False
        self.saved_at = 0.0

    def changed(self):
        self.dirty = True

    def tick(self, states, mono, force=False):
        """states(): every state now, called only when a save is due: sorting them all each turn of the loop would
        cost for nothing (#4690)."""
        if not self.dirty or (not force and mono - self.saved_at < self.save_s):
            return
        try:
            save(self.path, states(), self.login)
        except Exception as e:        # a full runtime dir, a value JSON can't take: the bus runs on, it only won't remember
            from limits import log
            log(f"signals: states not saved: {e}")
        self.dirty = False
        self.saved_at = mono

    def wait(self, mono):
        """Seconds until a save is due, or None when nothing waits: the broker's select timeout."""
        if not self.dirty:
            return None
        return max(0.0, self.saved_at + self.save_s - mono)
