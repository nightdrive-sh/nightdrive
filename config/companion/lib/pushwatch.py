"""What goes to the phone (#4361): the signals of Nightdrive's own notifications, watched on the signal bus
(docs/signals.md), each made the push's plaintext (protocol.md › Push) and handed to push.Pusher, which sends it while
Do not disturb is off: a reminder and a stopped desktop always, the rest only while nobody is at the computer.

  task.asking          a Tasks run asks: a question, or Allow / Deny (plugins/tasks/lib/permit.py)  → tasks, its task
  task.ready           Claude says a task is done (tasks_done)                                   → tasks, its task
  session.waiting      a Claude session in a window asks (the sessions bar)                     → claude, its session
  session.done         a Claude session finished with ✅                                         → claude, its session
  askclaude.answered   an Ask Claude turn ended with its answer                                 → claude
  remind.came          a reminder came (remind_open.py; under the lock as it starts to wait)    → remind, its id;
                       not again after the unlock, nor one the Hub told (told_by)
  forge.print.done     a 3D print is ready (plugins/forge/lib/watch.py)                         → forge
  forge.print.failed   a 3D print stopped or failed; not `lost`, which may still be printing     → forge
  graphics.stuck       the GPU stopped and Hyprland doesn't answer; a state, tried until it goes (stuckpush.py) → desktop

A device with that conversation in front, its page says when asked (front.py), gets no notification of it (#6092).

Nothing else: no other topic is watched, and `payload` answers None for anything else. A permission's notification
names the tool only, never its command: the phone's lock screen shows it. Do not disturb is the bus's `dnd` state,
read as the watch connects and kept as it changes.

Forge's go from the one computer that follows the print (its watch service, where it was started), as its signals are on
that computer's bus only: one notification per print, whichever computers have Companion (#4578). Except for one that the
printer's computer began for it, later, whose end that one pushes itself (Outside) when the other sleeps through it; the
other's done or failed then say told_by, and go only to the devices not in their told_to (plugins/forge/lib/ends.py,
#4981).
"""
import json
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.append(os.path.realpath(os.path.join(HERE, "../../signals")))   # last: none of its names hide ours
import follow  # noqa: E402  config/signals
import phones  # noqa: E402
import remind_hub  # noqa: E402  config/signals
import wire  # noqa: E402  the bus's socket paths: through XDG_RUNTIME_DIR only (#3816)
import stuckpush  # noqa: E402  it needs wire

TOPICS = ["task.asking", "task.ready", "session.waiting", "session.done", "askclaude.answered", "remind.came", "forge.print.done",
          "forge.print.failed", stuckpush.TOPIC, "dnd"]
UNIT = "nightdrive-companion.service"


def _name(d, fallback):
    return str(d.get("name") or "").strip() or fallback


def payload(msg):
    """A signal ({t, data}) as the push's plaintext {title, body, app, task?, open?, remind?}, or None when it isn't one"""
    t, d = msg.get("t"), msg.get("data")
    if not isinstance(d, dict):
        return None
    n = d.get("number") if isinstance(d.get("number"), int) else 0
    if t == "task.asking":
        sid = str(d.get("sid") or "")
        body = (str(d.get("what") or "A question") if d.get("reason") == "question"
                else f"Asks to use {d.get('tool') or 'a tool'}: Allow or Deny")
        return {"title": _name(d, f"#{n}" if n else "Tasks"), "body": body, "app": "tasks", "task": n,
                "open": f"run-{sid}" if sid else ""}
    if t == "task.ready":
        return {"title": f"#{n} is ready" if n else "A task is ready", "body": str(d.get("title") or ""),
                "app": "tasks", "task": n}
    if t in ("session.waiting", "session.done"):
        window = str(d.get("window") or "")
        if not window:      # a Tasks run (no window): task.asking and task.ready tell of it
            return None
        if t == "session.done":
            body = str(d.get("last") or "Done")
        elif d.get("reason") == "question":
            body = "Asks you a question"
        else:
            body = f"Asks to use {d.get('what') or 'a tool'}: Allow or Deny"
        return {"title": _name(d, "Claude"), "body": body, "app": "claude", "open": window}
    if t == "askclaude.answered":
        if d.get("status") != "done":
            return None
        # its tap opens Ask Claude's view (web/ask.js), the conversation it answered in (#4397)
        # the body never names it: the signal carries no name, which may be the question's first words (#4735)
        return {"title": "Ask Claude", "body": "The answer is ready", "app": "claude", "open": "ask"}
    if t == "remind.came":
        # its id: the notification's Done and Later answer it (remindapi.py, #4498), on the Hub under this computer's
        # name when it is off by then (#5733)
        of = phones.host() if remind_hub.on() else ""
        return others(phones.reminder(str(d.get("id") or ""), str(d.get("text") or ""), of), d)
    if t in ("forge.print.done", "forge.print.failed"):
        return others(forge(t, d), d)
    return None


def shows(msg):
    """The conversations on Companion's pages that show what this signal tells, as front.js names them: a device with
    one of them in front gets no notification of it (#6092). [] for the rest, a reminder's or a print's."""
    t, d = msg.get("t"), msg.get("data") or {}
    keys = []
    if t in ("task.asking", "task.ready") and d.get("number"):
        keys.append(f"task:{d['number']}")
    if t == "task.asking" and d.get("sid"):         # a project manager's page too
        keys.append(f"session:run-{d['sid']}")
    if t in ("session.waiting", "session.done") and d.get("window"):
        keys.append(f"session:{d['window']}")
    if t == "askclaude.answered" and d.get("id"):
        keys.append(f"ask:{d['id']}")
    return keys


def others(p, d):
    """p, one that the phone may have already (told_by: a print's from the printer's computer, #4981; a reminder's from
    the Hub, or from here as it began to wait for the unlock, #5733): to the devices not in told_to only, and to none
    when it doesn't say which."""
    if p and d.get("told_by"):
        told = d.get("told_to")
        if not isinstance(told, list):
            return None
        p["skip"] = [x for x in told if isinstance(x, str)]
    return p


def forge(t, d):
    """A print's end, as the desktop's banner says it (plugins/forge/signals.json); its tap opens Companion (#4578)"""
    name = _name(d, "The print")
    copies = d.get("copies") if isinstance(d.get("copies"), int) else 1
    if copies > 1:
        name += f" × {copies}"
    if t == "forge.print.done":
        took = str(d.get("took") or "").strip()
        return {"title": f"{name} is ready", "body": f"Printed in {took}" if took else "Printed", "app": "forge"}
    if d.get("reason") == "lost":       # its server is silent: it may still be printing, and its real end comes later
        return None
    if d.get("reason") == "stopped":
        return {"title": f"{name} stopped", "body": "The print was stopped", "app": "forge"}
    return {"title": f"{name} failed", "body": "The print ended: " + (str(d.get("message") or "").strip() or "failed"),
            "app": "forge"}


def bus():
    """A connection to the bus's stream"""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.connect(wire.stream_path())
    except OSError:
        s.close()
        raise
    return s


def ask(f, topic):
    """A state's data now, over a connection's file; {} when there is none"""
    f.write(json.dumps({"op": "state", "patterns": [topic]}).encode() + b"\n")
    f.flush()
    now = json.loads(f.readline() or b"{}")
    return next((m.get("data") or {} for m in now.get("signals") or []), {})


def ask_dnd(f):
    """Whether Do not disturb is on"""
    return bool(ask(f, "dnd").get("on"))


def dnd_now(connect=bus):
    """For a push from outside the server: Do not disturb asked of the bus now; off without a bus"""
    try:
        with connect() as s, s.makefile("rwb") as f:
            s.settimeout(5)
            return ask_dnd(f)
    except (OSError, ValueError):
        return False


def server_on():
    """Whether Companion is on here (`companion on`): `companion off` keeps the subscriptions, but nothing may go"""
    try:
        return subprocess.run(["systemctl", "--user", "is-active", "--quiet", UNIT], stdin=subprocess.DEVNULL,
                              timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class Outside:
    """A signal pushed by a service outside the server, as the watch would push it, when it can't count on its bus: Forge's
    awake service, for a print's end that the computer it was set on sleeps through (#4981). why_not() says whether it
    would go now, before the service takes it on: "" when it would."""

    def __init__(self, pusher=None, on=server_on):
        import push         # here: the server hands the watch a Pusher of its own
        self.pusher, self.on = pusher or push.Pusher(push.Store(), dnd=dnd_now), on

    def why_not(self, t, d):
        p = payload({"t": t, "data": d})
        if not p:
            return "not one the phone gets"
        if not self.on():
            return "Companion is off"
        return self.pusher.why_not(p) or ("" if self.pusher.store.read() else "no phone subscribed")

    def push(self, t, d, took_by=None):
        """→ how many relays took it; took_by, a list, gets the devices it reached"""
        p = payload({"t": t, "data": d})
        return self.pusher.push(p, took_by) if p else 0


class Watch:
    """The bus's signals into pusher.push, for as long as the server runs; the bus may come and go"""

    def __init__(self, pusher, connect=None):
        self.pusher = pusher
        self.dnd = False
        self.seen = 0           # signals handled: the tests wait on it
        self.connect = connect or bus
        self.wait = follow.FIRST_S      # s before the next try of the bus, as follow.py's
        self.stuck = stuckpush.Stuck(pusher)
        pusher.dnd = lambda: self.dnd

    def handle(self, msg):
        """One signal: Do not disturb's state kept, anything else pushed when it is one"""
        self.seen += 1
        if msg.get("t") == "dnd":
            self.dnd = bool((msg.get("data") or {}).get("on"))
            return 0
        if msg.get("t") == stuckpush.TOPIC:
            self.stuck.handle(msg.get("data") or {})
            return 0
        p = payload(msg)
        return self.pusher.push(p, front=shows(msg)) if p else 0

    def once(self):
        """One connection: the states now, then each signal until the bus goes"""
        with self.connect() as s, s.makefile("rwb") as f:
            self.wait = follow.FIRST_S
            self.dnd = ask_dnd(f)
            self.stuck.handle(ask(f, stuckpush.TOPIC))
            f.write(json.dumps({"op": "watch", "patterns": TOPICS}).encode() + b"\n")
            # Asked again once watching, answered among the signals: one that changed in between would be missed
            f.write(json.dumps({"op": "state", "patterns": ["dnd", stuckpush.TOPIC]}).encode() + b"\n")
            f.flush()
            for line in f:
                try:
                    msg = json.loads(line)
                    for m in msg["signals"] if isinstance(msg.get("signals"), list) else [msg]:
                        self.handle(m)
                except (ValueError, AttributeError, KeyError, TypeError) as e:
                    print("companion: push:", e, flush=True)

    def run(self):
        while True:
            try:
                self.once()
            except (OSError, ValueError):     # no bus yet, or it restarted
                pass
            # Soon at first: what is sent before the watch is back never reaches the phone (#6100)
            time.sleep(self.wait)
            self.wait = min(self.wait * 2, follow.MAX_S)
