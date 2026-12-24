"""What the reminders' service's tests share (rules_test.py, computer_test.py; #5733): the service against the Hub in memory
(testhub.py), with computers (devices.py) whose remind and Hub client are the real ones, each in a home of its own, and
a relay that only notes what it is sent. Nobody waits: the service's clock is the test's."""
import contextlib
import fcntl
import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(REPO, "config/hub/lib"))
import devices  # noqa: E402
import server  # noqa: E402  first: it puts phones.py on the path
import testhub  # noqa: E402

REMIND = os.path.join(REPO, "config/hypr/scripts/remind")
SIGNALS = os.path.join(REPO, "config/signals")
SERVICE = "5e41ce"         # the id of the service that tells
FOLDER = ".local/share/nightdrive/remind-hub"
# The desktop's commands a remind runs, none of which may reach the real desktop: systemd's timers (each start and stop
# noted), the lock (remind asks pgrep, which finds the desktop's own from here: with the user away each reminder waited for
# their unlock until the timeout, #5893), the banner and the notification; `signals` notes what it is told to send
FAKES = {"systemd-run": 'echo "run $*" >> "$HOME/calls"', "systemctl": 'echo "systemctl $*" >> "$HOME/calls"; exit 3',
         "loginctl": "echo no", "pgrep": "exit 1", "qs": 'echo "qs $*" >> "$HOME/calls"; echo ok', "notify-send": "true",
         "signals": 'echo "$4" >> "$HOME/came"'}


class Computer(devices.Device):
    """A device with a reminder command, a phone subscribed, and a name of its own in the shared folder."""

    def __init__(self, name, url):
        super().__init__(name)
        bin_ = os.path.join(self.home, "bin")
        os.makedirs(bin_)
        for n, body in FAKES.items():
            with open(os.path.join(bin_, n), "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(os.path.join(bin_, n), 0o755)
        self.env.update(PATH=bin_ + ":/usr/bin:/bin", NIGHTDRIVE_SIGNALS=os.path.join(bin_, "signals"),
                        NIGHTDRIVE_REMIND_HUB_WAIT="3", XDG_RUNTIME_DIR=os.path.join(self.home, "run"))
        os.makedirs(self.env["XDG_RUNTIME_DIR"], 0o700)
        state = os.path.join(self.home, ".local/state/nightdrive")
        os.makedirs(state)
        with open(os.path.join(state, "companion-vapid.pem"), "w") as f:
            f.write("PEM-" + name)
        with open(os.path.join(state, "companion-push.json"), "w") as f:
            json.dump({"phone": {"endpoint": "https://notify.nightdrive.sh/" + name, "at": 1}}, f)
        self.run("join", url)

    def turn_on(self):
        with open(os.path.join(self.home, ".config/nightdrive/hub.json")) as f:
            hub = json.load(f)["server"]
        self.put("service.json", {"on": True, "hub": hub, "service": SERVICE, "code": 1, "setup": {"where": "jari@hub"}})
        self.only()     # its phones are put there after this sync (rules_setup does that itself)
        self.only()

    def only(self):
        return self.run("sync", "--only", "remind")

    def path(self, rel):
        return os.path.join(self.home, FOLDER, rel)

    def put(self, rel, data):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "w") as f:
            json.dump(data, f)

    def folder(self, kind):
        """{id: the file's JSON} of one kind, whichever computer's."""
        out = {}
        for d, _, names in os.walk(self.path(kind)):
            for n in names:
                with open(os.path.join(d, n)) as f:
                    out[n[:-5]] = json.load(f)
        return out

    def remind(self, *args, ok=True):
        r = subprocess.run([sys.executable, "-I", REMIND, *args], env=self.env, capture_output=True, text=True,
                           timeout=60)
        if ok and r.returncode:
            raise AssertionError("remind %s: %s%s" % (" ".join(args), r.stdout, r.stderr))
        return json.loads(r.stdout) if "--json" in args and r.returncode == 0 else r

    def add(self, message, minutes=10):
        return self.remind("add", str(minutes), message, "--json")

    def sleep_past(self, rid, ago=300):
        """The computer slept past the reminder's time: its rule and its file on the Hub say `ago` seconds ago. The rule
        is changed as the clock would have, without a look at the folder."""
        at = int(time.time()) - ago
        self.set_at(rid, at)
        self.only()     # mended after this sync, sent with the next
        self.only()
        return at

    def set_at(self, rid, at):
        """A time's row made to be for `at`; an event's is left."""
        p = os.path.join(self.home, ".local/state/nightdrive/rules.json")
        with open(p) as f:
            rules = json.load(f)
        for r in rules["rules"]:
            if r["row"]["id"] == rid and "on" not in r["row"]:
                r["row"]["at"] = at
        with open(p, "w") as f:
            json.dump(rules, f)

    @contextlib.contextmanager
    def locked(self, name):
        """A lock of the Hub client's held, as by a sync that runs long."""
        with open(os.path.join(self.home, ".local/state/nightdrive/hub", name), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield

    def fire(self, rid):
        self.remind("fire", rid)

    def behind_the_lock(self, rid, meanwhile):
        """The reminder comes with the screen locked, meanwhile() happens, and then the screen is unlocked."""
        script = ("import sys; sys.path[:0] = [%r]; import actions, rules_store\n"
                  "locked = [True]\n"
                  "actions.UNLOCK_POLL = 0\n"
                  "actions.screen_locked = lambda: locked[0]\n"
                  "def wait():\n"
                  "    print('waits', flush=True); sys.stdin.readline(); locked[0] = False; return True\n"
                  "actions.wait_for_unlock = wait\n"
                  "rule = next(r for r in rules_store.read() if r['row']['id'] == %r)\n"
                  "actions.run_job(rule, {'t': rule['on'], 'data': {}})" % (SIGNALS, rid))
        with subprocess.Popen([sys.executable, "-I", "-c", script], env=self.env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as p:
            try:
                if "waits" not in p.stdout.readline():
                    raise AssertionError("it didn't wait for the unlock")
                meanwhile()
                p.stdin.write("\n")
                p.stdin.flush()
                if p.wait(60):
                    raise AssertionError("the runner failed")
            finally:
                p.kill()

    def came(self):
        try:
            with open(os.path.join(self.home, "came")) as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []

    def lists(self):
        got = self.remind("list", "--json")["reminders"]
        return ({r["id"]: r for r in got if r["state"] == "open"}, {r["id"]: r for r in got if r["state"] != "open"})


class Relay:
    def __init__(self):
        self.sent, self.code = [], 201

    def __call__(self, sub, data, key, ttl):
        self.sent.append((sub["endpoint"].rsplit("/", 1)[1], json.loads(data)))
        return self.code


class Case(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)
        self.relay = Relay()
        self.now = time.time()
        self.a = Computer("a", self.hub.url)
        self.addCleanup(self.a.close)
        self.a.turn_on()
        self.host = self.on_hub("push")[0].split("/")[1][:-5]
        self.svc = self.service()

    def service(self, me=SERVICE):
        s = server.Service(self.hub.url, self.hub.mem.server_id, me, self.relay, clock=lambda: self.now, wait=0)
        s.pushes.key = lambda pem: pem
        self.addCleanup(s.hub.close)
        return s

    def on_hub(self, kind):
        return sorted(p for p in self.hub.live("remind") if p.startswith(kind + "/"))

    def answer(self, rid, action, at=None, made=None, message="Tea"):
        """A phone's answer as the app writes it (protocol.md › Push › Through the Hub)."""
        a = {"id": rid, "action": action, "made": made or time.time(), "message": message}
        if at:
            a["at"] = at
        path = "answers/%s/%s.json" % (self.host, rid)
        self.svc.follow()
        self.svc.write(path, a)
        return path

    def rounds(self, n=3):
        for _ in range(n):
            self.svc.round()
