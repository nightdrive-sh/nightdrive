"""The broker's side of the rules (Dashboard #3747 › Säännöt, #3752): each signal against the rules, and the fired ones
started without waiting for them.

- The rules are read from rules_store's file at start, when it changes (looked at once a second, and at once on the
  stream's {"op": "reload"}, which the rules command sends after a write).
- A signal fires the rules whose on, if and while hold (rules_match.py); each firing passes the bus as rule.fired
  {rule, label, signal, topic}, so `signals watch` shows what fired and why. rule.fired itself fires nothing (no loop).
- A rule fires at most RULE_BURST times at once and RULE_PER_MIN a minute after: a rule on a busy topic, or one
  whose own command sends the signal it waits for, can't fill the machine with processes. Over it, a firing is
  dropped and told in the journal.
- A state that comes again unchanged (a sensor's start sends how things stand) fires nothing: "when the charger is
  plugged in" means a change (#4687). Nor does a state's first value in the bus's first FIRST_S after a login (no
  states kept, or another login's: restored(), #4943), as the session's sensors tell how things stand at login: nothing changed. A rule with
  login: true fires on it all the same: "at login, if I'm at work, start Lan Mouse" is on place.current, and at work
  the place never changes after the login (#4931). A for count (rules_time.py) starts from it all the same, and
  the default notifications (none is on a state) don't look at this. A first value later (a new session, an app that
  starts recording) is a change.
- A once rule fires once: it is spent here at once, and the runner takes it out of the file before its actions
  (actions.py), so a restart of the bus meanwhile doesn't fire it again. An expired one is
  spent as its time comes (checked each second, so a suspend over it counts too) and its on_expire runs.
- A rule with unless (rules_wait.py) starts a wait as it fires, written here under the rules lock; the wait's own
  signal coming cancels it here too (rule.wait.started, rule.wait.cancelled), and its expiry runs the rule's actions
  with the signal that started it, passing rule.fired then.
- Starting is actions.py's choice: notify-send from here for a rule of notifications alone; otherwise the runner,
  in a unit of its own (systemd-run), or as a plain child where there is no systemd (tests, NIGHTDRIVE_RULES_DIRECT).
"""
import json, os, subprocess, sys, time

import actions
import phone_notify
import rules_match
import rules_defaults
import rules_store
import rules_wait
from rules_rate import Rate
from rules_time import Clock, Durations

FIRST_S = 60.0            # s after the bus starts in which a state's first value is how things stand, not a change
UNKNOWN = object()        # on_signal's prev when the caller can't tell (a test's): the state counts as changed
QUIET = ("rule.fired", "rule.wait.started", "rule.wait.cancelled", phone_notify.TOPIC)   # the rules' own: they fire nothing (no loop)
STAT_EVERY = 1.0          # s between looks at the rules file's time
RUNNER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "actions.py")


class Engine:
    def __init__(self, deliver, current, log, path=None, alarm=None):
        self.deliver = deliver        # the broker's: a signal to the history, the watchers and the rules
        self.alarm = alarm            # alarm(action, rule, signal): the broker's Alarms (alarms.py); None: the runner's
        self.current = current        # History.current(topic, key): what while reads
        self.log = log
        self.path = path or rules_store.path()
        self.rules, self.index = [], rules_match.Index([])
        self.clock, self.durations = Clock(), Durations()     # rules_time.py: on clock, and for
        self.entries, self.defaults, self.muted_mtime = [], {}, None   # rules_defaults.py: the catalogue's
        self.triggers = {}            # rules_defaults.triggers: an entry's sent_on, by the topic it waits for
        self.spent = set()            # ids fired once or expired, until the file no longer has them
        self.rate = Rate()
        self.children = []
        self.mtime, self.looked = None, 0.0
        self.left_out = []            # what the last read left out, so the journal has it once, not on every reload
        self.direct = os.environ.get("NIGHTDRIVE_RULES_DIRECT") == "1"
        self.started = time.monotonic()
        self.earlier = set()          # (topic, key) whose kept value is another login's (restored)
        self.reload()

    def restored(self, states, same_login=True):
        """The states the bus kept across its restart (states_file.py): the for counts start again from them. With
        any kept, this is a restart, not a login: a first value from now on is a new key's, a change. Kept by another
        login (the runtime dir outlived it: linger, an ssh session, #4943), they are how things stood for while, but
        this is a login all the same: each one's first new value in the first FIRST_S is how things stand, as with
        none kept, and their for counts don't go on across the logout."""
        if not same_login:
            self.earlier = {(m["t"], m.get("key", "")) for m in states}
            return
        if states:
            self.started = float("-inf")
        self.durations.restored(states, self.current, time.time())

    # --- the file ---------------------------------------------------------------------------------------------------

    def set_catalogue(self, entries):
        """The catalogue's entries (the broker's): the default notification rules come from them."""
        self.entries = entries
        self.load_defaults()

    def load_defaults(self):
        p = rules_defaults.path()
        try:
            self.muted_mtime = os.stat(p).st_mtime_ns
        except OSError:
            self.muted_mtime = None
        muted = rules_defaults.read_muted(p)
        self.defaults = rules_defaults.rules(self.entries, muted)
        self.triggers = rules_defaults.triggers(self.entries, muted)

    def reload(self):
        try:
            self.mtime = os.stat(self.path).st_mtime_ns
        except OSError:
            self.mtime = None
        left_out = []
        self.rules = rules_store.read(self.path, left_out)
        if left_out != self.left_out:
            for line in left_out:
                self.log(f"rules: {line}")
            self.left_out = left_out
        self.spent &= {r["id"] for r in self.rules}
        self.live()

    def live(self):
        """The index, clock and durations from the rules not spent. The ones marked for the Hub are its machine's to run
        (rules_hub.py, #5735): never here, also while it can't be reached, or both would switch the light."""
        live = [r for r in self.rules if r["id"] not in self.spent and not r.get("hub")]
        self.index = rules_match.Index(live)
        self.clock.load(live, time.time())
        self.durations.load(live)

    def tick(self, mono=None, now=None):
        """Once a loop: the file looked at now and then, expired rules run, finished children reaped."""
        mono = time.monotonic() if mono is None else mono
        if mono - self.looked >= STAT_EVERY:
            self.looked = mono
            try:
                m = os.stat(self.path).st_mtime_ns
            except OSError:
                m = None
            if m != self.mtime:
                self.reload()
            try:
                m = os.stat(rules_defaults.path()).st_mtime_ns
            except OSError:
                m = None
            if m != self.muted_mtime:
                self.load_defaults()
            now = time.time() if now is None else now
            self.expire(now)
            # A clock rule's while is asked at its time: no signal went through the index for it (#5735)
            due = [(r, m) for r, m in self.clock.tick(now) if rules_match.while_holds(r, m["t"], "", self.current)]
            for r, msg in due + self.durations.tick(now):
                if r["id"] not in self.spent:
                    self.fire(r, msg)
        self.children = [p for p in self.children if p.poll() is None]

    def expire(self, now):
        for r in self.rules:
            if r["id"] not in self.spent and r.get("expires") is not None and r["expires"] <= now:
                self.spend(r)
                msg = {}
                if rules_wait.is_wait(r):     # nothing came: the rule fires, with the signal that started the wait
                    row = r["row"]
                    msg = row.get("signal") or {}
                    self.deliver({"t": "rule.fired", "kind": "event", "src": "signals",
                                  "data": {"rule": row["rule"], "label": row.get("label", ""),
                                           "signal": msg.get("id", ""), "topic": msg.get("t", ""), "wait": r["id"]}})
                self.start(r, msg, "expired")

    def spend(self, r):
        self.spent.add(r["id"])
        self.live()

    # --- signals -------------------------------------------------------------------------------------------------

    def on_signal(self, msg, prev=UNKNOWN):
        """Fires the rules this signal fires → those that fired (a request's answer depends on them: holds.py). prev:
        a state's value before this one (None: it had none), from the broker's history."""
        if msg["t"] == "time.zone":
            # A running Python keeps the zone it started in: the clock rules would stay at the old zone's 18:00
            time.tzset()
            self.clock.retime(time.time())
        if msg["t"] in QUIET or not (self.rules or self.defaults or self.triggers):
            return []
        self.durations.on_signal(msg, self.current, time.time())
        first = False
        if msg.get("kind") == "state" and prev is not UNKNOWN:
            key = (msg["t"], msg.get("key", ""))
            if key in self.earlier:   # the last session's value: at this login, its first is how things stand
                self.earlier.discard(key)
                if time.monotonic() - self.started < FIRST_S:
                    prev = None
            if prev is not None and prev.get("data") == msg.get("data"):
                return []             # the same again: nothing happened
            first = prev is None and time.monotonic() - self.started < FIRST_S
        instead = False
        fired = []
        for r in self.index.fired(msg, self.current):
            if first and not r.get("login"):
                continue
            if r["id"] not in self.spent and self.fire(r, msg):    # one over its rate didn't fire: no instead
                fired.append(r)
                instead = instead or r.get("instead", False)
        default = self.defaults.get(msg["t"])
        # A template's "when" is its default rule's if: Tasks' one by one only when few came at once
        # One with shown_by is its source's to show (rules_shown.py): Bluetooth's, the internet's, the battery's
        if (default is not None and not instead and not default.get("shown_by")
                and rules_match.matches(default, msg, self.current)):
            self.fire(default, msg)
        # A sent_on rule sends its own signal (Today's invitation): a user's "instead" replaces only this topic's
        # notification, not what another topic's entry does on it
        for r in self.triggers.get(msg["t"], ()):
            self.fire(r, msg)
        return fired

    def fire(self, r, msg):
        """r's actions (or its wait) on their way → False when its rate dropped it."""
        if not self.rate.take(r["id"], time.monotonic()):
            self.log(f"rules: {r['id']} fired too often: {msg['t']} dropped")
            return False
        if r.get("once"):
            self.spend(r)
        if "unless" in r or rules_wait.is_wait(r):
            self.wait(r, msg)
            return True
        self.deliver({"t": "rule.fired", "kind": "event", "src": "signals",
                      "data": {"rule": r["id"], "label": r.get("label", ""), "signal": msg.get("id", ""),
                               "topic": msg["t"]}})
        self.start(r, msg, "fired")
        return True

    def wait(self, r, msg):
        """An unless rule fired: its wait begins. A wait woke: it is cancelled. Both in the file, under its lock (a
        moment's write), and read back at once, so the next signal already sees it."""
        try:
            if rules_wait.is_wait(r):
                if rules_wait.cancel(self.path, r["id"]):
                    self.deliver({"t": "rule.wait.cancelled", "kind": "event", "src": "signals",
                                  "data": {"rule": r["row"]["rule"], "label": r["row"].get("label", ""),
                                           "wait": r["id"], "signal": msg.get("id", ""), "topic": msg["t"]}})
            else:
                w, _ = rules_wait.begin(self.path, r, msg, time.time())
                if w is None:
                    self.log(f"rules: {r['id']} has {rules_wait.WAITS_MAX} waits already: {msg['t']} dropped")
                else:
                    self.deliver({"t": "rule.wait.started", "kind": "event", "src": "signals",
                                  "data": {"rule": r["id"], "label": r.get("label", ""), "wait": w["id"],
                                           "until": w["expires"], "topic": msg["t"]}})
        except Exception as e:      # a full disk, a broken row in the file: the signal's other rules still run
            self.log(f"rules: {r['id']}: couldn't keep its wait: {e!r}")
        self.reload()

    def start(self, rule, msg, why):
        """The rule's actions on their way; never waits for them. A hold and an alarm are the broker's (holds.py,
        alarms.py), not the runner's: an alarm is raised here at once, with no process, and a rule of those alone
        starts nothing more, unless it is once or expired (the runner removes it from the file)."""
        key = "on_expire" if why == "expired" else "do"
        mine = [a for a in rule.get(key, []) if a["type"] in ("hold", "alarm")]
        if mine:
            if self.alarm is not None:
                for a in mine:
                    if a["type"] == "alarm":
                        try:
                            self.alarm(actions.named(actions.filled(a, msg), rule), rule, rules_wait.kept_signal(msg))
                        except Exception as e:      # as below: its other actions, and other rules, still run
                            self.log(f"rules: {rule.get('id')}: couldn't raise its alarm: {e!r}")
            else:
                mine = [a for a in mine if a["type"] == "hold"]   # no broker (a test): the runner tells of alarms
            rule = {**rule, key: [a for a in rule[key] if a not in mine]}
            if not rule[key] and not rule.get("once") and why != "expired":
                return
        try:
            if why == "fired" and rule["do"] and actions.broker_may_send(rule):
                for a in rule["do"]:
                    cause = actions.cause_of(a, rule, msg)
                    a = actions.named(actions.filled(a, msg), rule)
                    self.spawn(actions.notify_of(a, cause), {})
                    if a.get("phone"):
                        self.deliver({"t": phone_notify.TOPIC, "kind": "event", "src": "signals",
                                      "data": phone_notify.data(a["title"], a.get("body", ""), "rule", rule["id"])})
                return
            env = {"NIGHTDRIVE_RULE_JOB": job(rule, msg, why)}
            if self.direct:
                self.spawn([sys.executable, "-I", RUNNER], env)
            else:
                unit = f"nightdrive-rule-{rule['id']}-{msg.get('id') or why}"
                self.spawn(["systemd-run", "--user", "--quiet", "--collect", "--unit", unit,
                            "--description", "Nightdrive rule: " + (rule.get("label") or rule["on"]),
                            f"--setenv=NIGHTDRIVE_RULE_JOB={env['NIGHTDRIVE_RULE_JOB']}", "--",
                            sys.executable, "-I", RUNNER], {}, fallback=([sys.executable, "-I", RUNNER], env))
        except Exception as e:      # a rule that can't start mustn't take the bus down
            self.log(f"rules: {rule.get('id')}: couldn't start: {e!r}")

    def spawn(self, argv, env, fallback=None):
        try:
            p = subprocess.Popen(argv, env={**os.environ, **env}, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL if argv[0] == actions.NOTIFY_SEND else None,
                                 stderr=subprocess.DEVNULL if argv[0] == actions.NOTIFY_SEND else None,
                                 start_new_session=True)
        except FileNotFoundError:
            if fallback is None:
                raise
            return self.spawn(*fallback)
        self.children.append(p)


def job(rule, msg, why):
    return json.dumps({"rule": rule, "signal": msg, "why": why}, ensure_ascii=False, separators=(",", ":"))
