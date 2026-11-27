"""Nightdrive's own notifications as rules (Dashboard #3747 › Ilmoitukset ja oletussäännöt, #3776).

A source no longer calls notify-send for something that happened: it sends its signal, and the catalogue entry's
`notify` template (catalog.py) is a default rule that shows the notification. So the user can mute one (`nightdrive
rules mute default:mail.new`), or replace it with a rule of their own that says "instead": true (an alarm, a sound to
the headphones, a quieter notification). With neither, it shows as before.

- A default rule's id is default:TOPIC, its by "default". It isn't in rules.json: it comes from the catalogue, and
  only what the user changed is kept, in rules-defaults.json ({"muted": [ids]}).
- The fallback (emit_or_notify, `signals emit --or-notify`): when the signal can't be sent (no bus), the source shows
  the same notification itself, from the same template, so a notification is never lost. Muting needs the bus.
- No loop: what the rules show is marked x-nightdrive-src=signals (actions.notify_argv), and notification.received
  (#3769) leaves such ones out.
"""
import contextlib, fcntl, json, os, sys

import actions

PREFIX = "default:"


def path():
    return os.path.expanduser("~/.local/state/nightdrive/rules-defaults.json")


def read_muted(p=None):
    try:
        with open(p or path()) as f:
            muted = json.load(f).get("muted", [])
    except (OSError, ValueError, AttributeError):
        return set()
    return {m for m in muted if isinstance(m, str)}


@contextlib.contextmanager
def locked_muted():
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        muted = read_muted(p)
        before = sorted(muted)
        yield muted
        if sorted(muted) != before:
            tmp = p + ".tmp"
            with open(tmp, "w") as f:
                json.dump({"muted": sorted(muted)}, f, indent=1)
            os.replace(tmp, p)


def rule_of(entry):
    """The default rule of one catalogue entry with a notify template, or None."""
    n = entry.get("notify")
    if not n or entry["name"].endswith(".*"):
        return None
    act = {"type": "notify", **{k: v for k, v in n.items() if k in ("title", "body", "icon", "urgency", "actions")}}
    return {"id": PREFIX + entry["name"], "on": entry["name"], "do": [act], "by": "default",
            "label": entry.get("summary", entry["name"])[:120], "created": 0}


def rules(entries, muted=None):
    """Every default rule, by topic, those muted left out (muted None: all, for listing)."""
    out = {}
    for e in entries:
        r = rule_of(e)
        if r and (muted is None or r["id"] not in muted):
            out[r["on"]] = r
    return out


def set_muted(rid, on, entries):
    """Mutes (on) or unmutes a default rule → None, or what is wrong."""
    if rid not in {PREFIX + e["name"] for e in entries if rule_of(e)}:
        return f"no default rule {rid} (rules list shows them)"
    with locked_muted() as muted:
        (muted.add if on else muted.discard)(rid)
    return None


# --- the fallback ----------------------------------------------------------------------------------------------------

def fallback(topic, data, src="unknown", key=None):
    """The source's own notification when the bus can't take the signal: the default rule's, run as the bus would
    (actions.py, detached, so a button's wait doesn't hold the source). False when the topic has no template."""
    import catalog, subprocess
    entries, _ = catalog.load()
    r = rules(entries).get(topic)
    if r is None:
        return False
    msg = {"t": topic, "kind": "event", "src": src, "data": data, **({"key": key} if key else {})}
    if actions.broker_may_send(r):
        a = actions.filled(r["do"][0], msg)
        subprocess.run(actions.notify_argv(a["title"], a.get("body", ""), a.get("icon"), a.get("urgency", "normal")),
                       capture_output=True)
        return True
    job = json.dumps({"rule": r, "signal": msg, "why": "fired"}, ensure_ascii=False)
    subprocess.Popen([sys.executable, "-I", actions.__file__], env={**os.environ, "NIGHTDRIVE_RULE_JOB": job},
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return True


def emit_or_notify(topic, data, src="unknown", key=None):
    """For a Python source: the signal to the bus, or, with no bus, its notification here. True when it was sent."""
    import socket, time
    import wire
    line = wire.encode(topic, "event", json.dumps(data, ensure_ascii=False), src, time.time(), wire.new_id(), key)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(line.encode(), wire.emit_path())
        return True
    except OSError:
        fallback(topic, data, src, key)
        return False
    finally:
        s.close()
