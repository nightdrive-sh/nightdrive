#!/usr/bin/python3 -I
"""logind's events on the signal bus (Dashboard #3747 › Luettelo, #3753): nightdrive-signals-logind.service runs it.

  logind.py [--dir DIR]     DIR: the bus's sockets (wire.runtime_dir() unless given: the tests' and a worktree's own)

What it sends (power.json has each one's data):
  sleep.before {why}   logind's PrepareForSleep(true): about to sleep. why: lid (closed), idle, or other (the Sleep
                       button's comes after its sleep.request, holds.py tells them apart)
  wake {slept}         PrepareForSleep(false), slept: seconds asleep
  lock, unlock         the session's LockedHint, which the lock sets (greeter/lock.qml as it is secure and as it opens)
  day.first_unlock     the first unlock of a day ("in the morning, first thing…"), the session's start counting as one
  login                the session started: once per logind session, as the sensor first starts in it
  lid.closed / opened  logind's LidClosed
  presence (state)     {state: idle | active, since}: the session's IdleHint, which hypridle sets after a minute
                       without input (hypridle.conf)

Before sleep, rules on sleep.before get a moment to run: while there are any, the sensor holds a delay inhibitor and
lets it go DELAY_S after sending sleep.before (logind waits for it, at most its InhibitDelayMaxSec). With none, no
inhibitor, so a sleep is exactly as fast as before; hypridle's wait for the lock runs beside it, not after it.
Sending never waits (a datagram, wire.py), and a bus that isn't running loses the signal, nothing else.
"""
import argparse, json, os, socket, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import wire  # noqa: E402

LOGIN1 = "org.freedesktop.login1"
MANAGER = "/org/freedesktop/login1"
DELAY_S = 0.8          # s sleep.before's rules get before the inhibitor goes; logind's own limit is 5 s
RULES_EVERY = 2        # s between looks at the rules file, for whether an inhibitor is wanted
LOCK_SETTLE = 3        # s after the start before the lock's hint is first read (run() says why)
LOGIN_TRIES = 25       # the bus may start a moment after this: login is tried this many times, 0.2 s apart


def state_dir():
    return os.path.expanduser("~/.local/state/nightdrive")


class Logic:
    """What to send for each of logind's changes, apart from D-Bus so the tests can drive it. send(topic, data,
    kind) does the sending; today() and now() are the clock."""

    def __init__(self, send, today=None, now=None, first_unlock_file=None):
        self.send = send
        self.today = today or (lambda: time.strftime("%Y-%m-%d"))
        self.now = now or time.time
        self.first_unlock_file = first_unlock_file or os.path.join(state_dir(), "first-unlock")
        self.slept_at = None
        self.lid = None
        self.idle = None
        self.locked = None

    def prepare_for_sleep(self, starting):
        if starting:
            self.slept_at = self.now()
            why = "lid" if self.lid else "idle" if self.idle else "other"
            self.send("sleep.before", {"why": why})
        else:
            slept = round(self.now() - self.slept_at) if self.slept_at else None
            self.slept_at = None
            self.send("wake", {"slept": slept} if slept is not None else {})

    def lid_closed(self, closed, first=False):
        if closed == self.lid:
            return
        self.lid = closed
        if not first:
            self.send("lid.closed" if closed else "lid.opened", {})

    def idle_hint(self, idle, since_usec, first=False):
        """IdleHint and IdleSinceHint (µs since the epoch, 0 when logind doesn't know)."""
        if idle == self.idle and not first:
            return
        self.idle = idle
        since = round(since_usec / 1e6) if since_usec else round(self.now())
        self.send("presence", {"state": "idle" if idle else "active", "since": since}, "state")

    def locked_hint(self, locked, first=False):
        if locked == self.locked:
            return
        self.locked = locked
        if not first:
            self.send("lock" if locked else "unlock", {})
        if not locked:
            self.first_unlock()

    def first_unlock(self):
        """day.first_unlock once a day: the date of the last one is kept in a file, so a restart doesn't repeat it."""
        today = self.today()
        try:
            with open(self.first_unlock_file) as f:
                if f.read().strip() == today:
                    return
        except OSError:
            pass
        try:
            os.makedirs(os.path.dirname(self.first_unlock_file), exist_ok=True)
            with open(self.first_unlock_file, "w") as f:
                f.write(today + "\n")
        except OSError:
            pass
        self.send("day.first_unlock", {"date": today})


def login_marker(directory, session):
    return os.path.join(directory, f"login-{session}")


def sleep_rules_wanted(rules_path):
    """Whether a rule waits for sleep.before: only then is an inhibitor worth holding."""
    import rules_store
    return any(r["on"] != "clock" and wire.matcher([r["on"]])("sleep.before") for r in rules_store.read(rules_path))


class Sender:
    def __init__(self, directory):
        self.path = os.path.join(directory, "emit.sock")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

    def __call__(self, topic, data, kind="event"):
        msg = {"t": topic, "kind": kind, "src": "logind", "ts": round(time.time(), 3), "data": data}
        try:
            self.sock.sendto(json.dumps(msg).encode(), self.path)
            return True
        except OSError as e:
            print(f"logind: {topic} not sent ({e.strerror or e})", flush=True)
            return False


def run(directory):
    """The D-Bus side: logind's signals to Logic, the inhibitor while sleep.before has rules."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    import rules_store

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    send = Sender(directory)
    logic = Logic(send)

    def call(path, iface, method, args=None, reply=None):
        return bus.call_sync(LOGIN1, path, iface, method, args, reply, Gio.DBusCallFlags.NONE, -1, None)

    def prop(path, iface, name):
        return call(path, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (iface, name)),
                    GLib.VariantType("(v)")).unpack()[0]

    # The user's graphical session: the user manager isn't in one, so session/auto wouldn't find it
    sid, session = prop(MANAGER + "/user/self", LOGIN1 + ".User", "Display")
    if not session or session == "/":
        sys.exit("logind: no graphical session for this user")
    sess_iface = LOGIN1 + ".Session"

    logic.lid_closed(bool(prop(MANAGER, LOGIN1 + ".Manager", "LidClosed")), first=True)
    logic.idle_hint(bool(prop(session, sess_iface, "IdleHint")), prop(session, sess_iface, "IdleSinceHint"), first=True)
    # The lock's hint a moment later: at an autologin start the lock and this start together, and a hint read before
    # the lock has set it would count the login screen as the day's first unlock
    GLib.timeout_add_seconds(LOCK_SETTLE, lambda: logic.locked_hint(
        bool(prop(session, sess_iface, "LockedHint")), first=True) and False)

    marker = login_marker(directory, sid)
    if not os.path.exists(marker):
        for _ in range(LOGIN_TRIES):
            if send("login", {"session": sid}):
                break
            time.sleep(0.2)
        try:
            open(marker, "w").close()
        except OSError:
            pass

    inhibitor = {"fd": None, "mtime": object()}

    def take():
        if inhibitor["fd"] is not None:
            return
        try:
            res, fds = bus.call_with_unix_fd_list_sync(
                LOGIN1, MANAGER, LOGIN1 + ".Manager", "Inhibit",
                GLib.Variant("(ssss)", ("sleep", "Nightdrive", "Rules on sleep.before run first", "delay")),
                GLib.VariantType("(h)"), Gio.DBusCallFlags.NONE, -1, None, None)
            inhibitor["fd"] = fds.get(res.unpack()[0])
        except GLib.Error as e:
            print(f"logind: no inhibitor: {e.message}", flush=True)

    def release():
        if inhibitor["fd"] is not None:
            os.close(inhibitor["fd"])
            inhibitor["fd"] = None
        return False

    def look_at_rules():
        try:
            m = os.stat(rules_store.path()).st_mtime_ns
        except OSError:
            m = None
        if m != inhibitor["mtime"] and logic.slept_at is None:
            inhibitor["mtime"] = m
            (take if sleep_rules_wanted(rules_store.path()) else release)()
        return True

    def on_signal(_conn, _sender, path, iface, name, params):
        args = params.unpack()
        if name == "PrepareForSleep":
            logic.prepare_for_sleep(bool(args[0]))
            if args[0]:
                GLib.timeout_add(int(DELAY_S * 1000), release)
            else:
                inhibitor["mtime"] = object()     # taken again at the next look, if still wanted
                look_at_rules()
        elif name == "PropertiesChanged":
            changed = args[1]
            if path == MANAGER and "LidClosed" in changed:
                logic.lid_closed(bool(changed["LidClosed"]))
            elif path == session:
                if "IdleHint" in changed:
                    since = changed.get("IdleSinceHint") or prop(session, sess_iface, "IdleSinceHint")
                    logic.idle_hint(bool(changed["IdleHint"]), since)
                if "LockedHint" in changed:
                    logic.locked_hint(bool(changed["LockedHint"]))

    bus.signal_subscribe(LOGIN1, LOGIN1 + ".Manager", "PrepareForSleep", MANAGER, None,
                         Gio.DBusSignalFlags.NONE, on_signal)
    for path in (MANAGER, session):
        bus.signal_subscribe(LOGIN1, "org.freedesktop.DBus.Properties", "PropertiesChanged", path, None,
                             Gio.DBusSignalFlags.NONE, on_signal)
    look_at_rules()
    GLib.timeout_add_seconds(RULES_EVERY, look_at_rules)
    print(f"logind: following session {sid} for {directory}", flush=True)
    GLib.MainLoop().run()


def main():
    ap = argparse.ArgumentParser(description="logind's events on the signal bus")
    ap.add_argument("--dir", default=None)
    args = ap.parse_args()
    try:
        run(args.dir or wire.runtime_dir())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
