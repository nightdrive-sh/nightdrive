"""Home Assistant's states on Nightdrive's signal bus, only for the entities a rule uses (docs/signals.md, #3775).

`home-assistant signals` (nightdrive-home-assistant-signals.service) runs this. It looks at the rules file every POLL
seconds (watched.py says which entities they name) and, while there are any, keeps one WebSocket to Home Assistant
with a state trigger on exactly those: each change of one passes as the state home_assistant.state, keyed by its
entity. With no rule naming one it holds no connection at all, so a home's thousands of changes an hour never leave
Home Assistant. A rule changed resubscribes within POLL seconds.

An entity a while asks about ("while the door is open") needs a value before its first change, so those get their
value now as the subscription starts, when the bus doesn't already have it (a restart of this doesn't re-send what the
bus knows). An entity only waited on (`on`) doesn't: its value now isn't a change, and a rule on "the doorbell rings"
mustn't fire because the computer logged in.

Through `signals emit`, as the plugins' other senders: with no bus nothing happens. NIGHTDRIVE_SIGNALS names another
command (the tests' own).
"""
import json
import os
import socket
import subprocess
import sys
import time

import client
import presence
import watched
import ws

SRC = "home-assistant"
TOPIC = watched.TOPIC
POLL = 2              # s between looks at the rules file, and the socket's wait
PING = 30             # s between pings; no pong in two of them and the connection is taken for dead
BACKOFF = (5, 15, 60, 300)   # s before trying again after a failed connection, growing
REFUSED_WAIT = 600    # s after Home Assistant refused the token: a new one comes from the installer, not soon
# Told once a session: Home Assistant lets only an admin's token subscribe a trigger, and an ordinary user's token
# does everything else, so without this nobody would know why no rule fires
NOT_ADMIN_TOLD = f"{client.RUNTIME}/nightdrive-ha-signals-not-admin"
NOT_ADMIN = ("Rules on Home Assistant's devices need an admin's token: this one's user isn't an admin, so no rule on "
             "a device fires. Make one as an admin (HA › Profile › Security), then: nightdrive plugins install "
             "home-assistant")


class Refused(Exception):
    pass


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def command():
    return os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")


def not_admin():
    """Home Assistant refused the subscription: said in the journal each time, and as a notification once a session"""
    log("Home Assistant: " + NOT_ADMIN)
    if os.path.exists(NOT_ADMIN_TOLD):
        return
    try:
        open(NOT_ADMIN_TOLD, "w").close()
        subprocess.run([os.environ.get("NIGHTDRIVE_NOTIFY") or "notify-send", "-a", "Home Assistant", "-i",
                        "lucide:house", "Home Assistant's rules don't run", NOT_ADMIN],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def emit(entity, state, old, s):
    """s: its state object from Home Assistant, for the name and whether it tells if anyone is home (presence.py:
    Claude sees those only with Access's presence choice, the catalogue's hide_unless)"""
    attrs = (s or {}).get("attributes") or {}
    data = {"entity": entity, "state": state, "old": old, "name": attrs.get("friendly_name") or entity,
            "presence": presence.tells_presence(entity, attrs)}
    try:
        subprocess.run([command(), "emit", TOPIC, "--state", "--key", entity, "--json",
                        json.dumps(data, ensure_ascii=False), "--src", SRC, "-q"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def bus_states():
    """entity → its state as the bus has it now ({} with no bus)"""
    try:
        out = subprocess.run([command(), "state", TOPIC, "--json"], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, timeout=5).stdout
        return {m.get("key"): (m.get("data") or {}).get("state") for m in json.loads(out).get("signals", [])}
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return {}


class Watcher:
    def __init__(self, rules_path=None):
        self.rules_path = rules_path or watched.rules_path()
        self.mtime = None
        self.want = ([], [])
        self.conn = None
        self.next_id = 1
        self.sub = None           # the subscription's id, and the entities it has
        self.subscribed = None
        self.states_req = None    # get_states asked for these while-entities' values
        self.ask_values = []
        self.pinged = self.ponged = 0

    def load(self):
        """The rules' entities, read again only when the file changed"""
        try:
            m = os.stat(self.rules_path).st_mtime_ns
        except OSError:
            m = 0
        if m != self.mtime:
            self.mtime = m
            self.want = watched.entities(watched.read_rules(self.rules_path))
        return self.want

    def ask(self, msg):
        msg["id"] = self.next_id
        self.next_id += 1
        self.conn.send(msg)
        return msg["id"]

    def connect(self):
        """Home Assistant's address as bin/home-assistant picks it (network.py's rules), and its auth"""
        try:
            c = client.Client()
            base, host = c.pick()
        except SystemExit:   # not set up, or no address may have the token here: client.die said why
            raise OSError("no Home Assistant to connect to")
        conn = ws.Conn.open(base, host)
        conn.settimeout(10)
        try:
            if conn.recv().get("type") != "auth_required":
                raise ws.Closed("not Home Assistant's WebSocket")
            conn.send({"type": "auth", "access_token": c.tok})
            got = conn.recv().get("type")
            if got == "auth_invalid":
                raise Refused("Home Assistant refused the token: make a new one in HA › Profile › Security")
            if got != "auth_ok":
                raise ws.Closed(f"auth: {got}")
        except BaseException:
            conn.close()
            raise
        conn.settimeout(POLL)
        self.conn, self.next_id, self.sub, self.subscribed = conn, 1, None, None
        self.pinged = self.ponged = time.monotonic()
        log(f"connected to {base}")

    def disconnect(self):
        if self.conn:
            self.conn.close()
            log("disconnected")
        self.conn = self.sub = self.subscribed = self.states_req = None

    def subscribe(self, on, during):
        """A state trigger on exactly these entities (to: null: a state's change, not an attribute's), in place of the
        last one; then the while-entities' values the bus lacks"""
        if self.sub:
            self.ask({"type": "unsubscribe_events", "subscription": self.sub})
            self.sub = None
        ids = sorted(set(on) | set(during))
        if ids:
            self.sub = self.ask({"type": "subscribe_trigger",
                                 "trigger": {"platform": "state", "entity_id": ids, "to": None}})
        before = self.subscribed[1] if self.subscribed else []
        self.subscribed = (on, during)
        self.ask_values = [e for e in during if e not in before]
        if self.ask_values:
            self.states_req = self.ask({"type": "get_states"})
        log(f"watching {len(ids)} entities")

    def handle(self, msg):
        kind = msg.get("type")
        if kind == "event" and msg.get("id") == self.sub:
            t = ((msg.get("event") or {}).get("variables") or {}).get("trigger") or {}
            new, old = t.get("to_state"), t.get("from_state")
            if not new or not t.get("entity_id"):
                return   # removed from Home Assistant: nothing to say it is now
            if old and old.get("state") == new.get("state"):
                return
            emit(t["entity_id"], new.get("state", ""), (old or {}).get("state", ""), new)
        elif kind == "result" and msg.get("id") == self.states_req:
            self.states_req = None
            have = bus_states()
            for s in msg.get("result") or ():
                e = s.get("entity_id")
                if e in self.ask_values and have.get(e) != s.get("state"):
                    emit(e, s.get("state", ""), have.get(e) or "", s)
        elif kind == "result" and msg.get("id") == self.sub and not msg.get("success", True) \
                and (msg.get("error") or {}).get("code") == "unauthorized":
            not_admin()   # subscribe_trigger is an admin's (Home Assistant's websocket_api: require_admin)
        elif kind == "result" and not msg.get("success", True):
            log(f"Home Assistant: {(msg.get('error') or {}).get('message', 'a request failed')}")
        elif kind == "pong":
            self.ponged = time.monotonic()

    def pump(self):
        """What came in POLL seconds, and a ping when it is time"""
        try:
            self.handle(self.conn.recv())
        except socket.timeout:
            pass
        now = time.monotonic()
        if now - self.ponged > 2 * PING:
            raise ws.Closed("no pong from Home Assistant")
        if now - self.pinged >= PING:
            self.ask({"type": "ping"})
            self.pinged = now

    def run(self):
        failures = 0
        while True:
            on, during = self.load()
            if not on and not during:
                self.disconnect()
                time.sleep(POLL)
                continue
            try:
                if not self.conn:
                    self.connect()
                if self.subscribed != (on, during):
                    self.subscribe(on, during)
                self.pump()
                failures = 0
            except Refused as e:
                log(str(e))
                client.forget_token()   # HA_TOKEN_CMD's answer: the 1Password item may have a new one by now
                self.disconnect()
                time.sleep(REFUSED_WAIT)
            except (OSError, ws.Closed, ValueError) as e:
                log(f"Home Assistant: {e}")
                self.disconnect()
                client.forget_choice()   # the address chosen may be the one that stopped answering
                time.sleep(BACKOFF[min(failures, len(BACKOFF) - 1)])
                failures += 1


def main():
    try:
        Watcher().run()
    except KeyboardInterrupt:
        pass
