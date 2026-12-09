"""Nightdrive's own notifications as rules (Dashboard #3747 › Ilmoitukset ja oletussäännöt, #3776).

A source no longer calls notify-send for something that happened: it sends its signal, and the catalogue entry's
`notify` template (catalog.py) is a default rule that shows the notification. So the user can mute one (`nightdrive
rules mute default:mail.new`), or replace it with a rule of their own that says "instead": true (an alarm, a sound to
the headphones, a quieter notification). With neither, it shows as before.

- A default rule's id is default:TOPIC, its by "default". It isn't in rules.json: it comes from the catalogue, and
  only what the user changed is kept, in rules-defaults.json ({"muted": [ids]}).
- The fallback (emit_or_notify, `signals emit --or-notify`): when the signal can't be sent (no bus), the source shows
  the same notification itself, from the same template, so a notification is never lost. Muting needs the bus.
- An entry's "sent_on" ({"on": TOPIC, "run": argv}) is the default rule that sends it (#3287: Today's morning
  invitation runs `today invite` on day.first_unlock, which sends today.morning, whose notification invites): a run
  rule on that other topic, under the same id, so muting the notification stops the command as well.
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
    return {m for m in muted if isinstance(m, str)} if isinstance(muted, list) else set()


def muted(topic):
    """Whether the user muted TOPIC's default notification: a source's own many-at-once notification (Mail's "5 new
    messages", which is no signal) follows its topic's choice (#3777)."""
    return PREFIX + topic in read_muted()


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
    act = {"type": "notify", **{k: v for k, v in n.items() if k in actions.TYPES["notify"][1] | {"title"}}}
    return {"id": PREFIX + entry["name"], "on": entry["name"], "do": [act], "by": "default",
            "label": entry.get("summary", entry["name"])[:120], "created": 0, **({"if": n["when"]} if n.get("when") else {}),
            **({"shown_by": n["shown_by"]} if n.get("shown_by") else {})}


def rules(entries, muted=None):
    """Every default rule, by topic, those muted left out (muted None: all, for listing)."""
    out = {}
    for e in entries:
        r = rule_of(e)
        if r and (muted is None or r["id"] not in muted):
            out[r["on"]] = r
    return out


def trigger_of(entry):
    """The run rule an entry's sent_on makes, on the other topic, or None."""
    s = entry.get("sent_on")
    if not isinstance(s, dict) or not s.get("on") or not s.get("run") or entry["name"].endswith(".*"):
        return None
    return {"id": PREFIX + entry["name"], "on": s["on"], "do": [{"type": "run", "argv": list(s["run"])}],
            "by": "default", "sends": entry["name"], "label": "Sends " + entry["name"], "created": 0}


def triggers(entries, muted=None):
    """The sent_on rules by the topic they wait for, a list each (several entries may wait for one topic), those
    muted left out (muted None: all)."""
    out = {}
    for e in entries:
        r = trigger_of(e)
        if r and (muted is None or r["id"] not in muted):
            out.setdefault(r["on"], []).append(r)
    return out


def set_muted(rid, on, entries):
    """Mutes (on) or unmutes a default rule → None, or what is wrong."""
    if rid not in {PREFIX + e["name"] for e in entries if rule_of(e) or trigger_of(e)}:
        return f"no default rule {rid} (rules list shows them)"
    with locked_muted() as muted:
        (muted.add if on else muted.discard)(rid)
    return None


# --- the fallback ----------------------------------------------------------------------------------------------------

def fallback(topic, data, src="unknown", key=None):
    """The source's own notification when the bus can't take the signal: the default rule's, run as the bus would
    (actions.py, detached, so a button's wait doesn't hold the source). False when the topic has no template."""
    import catalog, shutil, subprocess
    entries, _ = catalog.load()
    r = rules(entries).get(topic)
    if r is None or r.get("shown_by"):   # one a source shows itself (rules_shown.py) has no fallback here
        return False
    import rules_match, wire
    # Cleaned as the bus would: notify-send (D-Bus) refuses text that isn't UTF-8, and nothing would show
    msg = wire.clean({"t": topic, "kind": "event", "src": src, "data": data, **({"key": key} if key else {})})
    if not rules_match.matches(r, msg, lambda topic, key="": None):   # its when, as the bus would check it
        return True
    if actions.broker_may_send(r):
        a = r["do"][0]
        subprocess.run(actions.notify_of(actions.named(actions.filled(a, msg), r), actions.cause_of(a, r, msg)),
                       capture_output=True)
        return True
    job = json.dumps({"rule": r, "signal": msg, "why": "fired"}, ensure_ascii=False)
    runner = [sys.executable, "-I", actions.__file__]
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # In a unit of its own, as the bus starts one: many sources are oneshot units (Mail's fetch, the minute timers),
    # and systemd ends a unit's whole cgroup with its main process, so a child waiting for the click would go too.
    # systemd-run is waited for (it returns once the unit is there); without it (a container, the tests) a process
    if os.environ.get("NIGHTDRIVE_RULES_DIRECT") != "1" and shutil.which("systemd-run"):
        try:
            if subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--setenv=NIGHTDRIVE_RULE_JOB={job}",
                               "--", *runner], timeout=20, **quiet).returncode == 0:
                return True
        except subprocess.TimeoutExpired:
            return True   # started, probably: a second one would show it twice
        except OSError:
            pass
    subprocess.Popen(runner, env={**os.environ, "NIGHTDRIVE_RULE_JOB": job}, start_new_session=True, **quiet)
    return True


def emit_or_notify(topic, data, src="unknown", key=None):
    """For a Python source: the signal to the bus, or, with no bus, its notification here. True when it was sent."""
    import socket, time
    import wire
    line = wire.encode(topic, "event", json.dumps(data, ensure_ascii=False), src, time.time(), wire.new_id(), key)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(line.encode(errors="replace"), wire.emit_path())
        return True
    except OSError:
        fallback(topic, data, src, key)
        return False
    finally:
        s.close()
