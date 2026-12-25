"""Home Assistant from the Hub's machine (#5735): what a rule there may do (rules_hub_check.ALLOWED) and the states of
the entities the rules name. The only holder of its token; home.py runs it.

- The address: https, or plain http to a tailnet address that is really reached through Tailscale (the plugin's
  network.py; pinned to the address checked) or to this machine itself. Anything else would carry the token as plain
  text over a network nobody vouched for.
- The states come by subscribe_entities, which Home Assistant gives to any user for the entities named, so the token's
  user needn't be an admin (the desktop's watcher asks for a trigger, which does). Nothing else leaves Home Assistant.
- An action is sent once. What didn't get out at all (no route, refused) is tried again within seconds and then given
  up: a light mustn't come on hours late. One sent without an answer is never sent again.
"""
import http.client
import socket
import time
import urllib.error
import urllib.parse

import api
import network
import opens
import presence
import rules_hub_check as check
import ws

AGAIN = (3, 10)           # s before a request that didn't get out is tried again, then no more
CONNECT = 10              # s for the WebSocket's connection and its auth
POLL = 1                  # s poll waits for a message: also how late a clock rule may be
PING = 30                 # s between pings; no pong in two of them and the connection is taken for dead
GONE = ("unavailable", "unknown")


class Failed(Exception):
    """Why an action wasn't done, for the phone."""


class Unreached(Failed):
    """Home Assistant didn't answer."""


class Refused(Failed):
    """It doesn't take the token."""


def allowed(url):
    """Whether the token may ever go to this address: said by the setup too. A tailnet name counts by its route when
    it is used (route)."""
    p = urllib.parse.urlsplit(url)
    return p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.query and not p.fragment


def route(url):
    """(url to send to, Host header or None), or None when the token may not go there now."""
    p = urllib.parse.urlsplit(url)
    if p.scheme == "http" and p.hostname in ("127.0.0.1", "::1", "localhost"):
        return url, None
    return network.route(url, None)       # None: no network here is a home network, so plain http only by the tailnet


class Home:
    def __init__(self, url, token, sleep=time.sleep):
        self.url, self.token, self.sleep = url.rstrip("/"), token, sleep
        self.conn, self.sub, self.wants, self.next_id = None, None, [], 1
        self.pinged = self.ponged = self.heard = 0       # heard: its last message, up to PING s before a loss is noticed
        self.known = False      # whether the entities' states came on this connection

    # Requests

    def to(self):
        r = route(self.url)
        if r is None:
            raise Unreached("Home Assistant's address %s isn't on the tailnet from the Hub now" % self.url)
        return r

    def call(self, method, path, body=None):
        """The answer; opens.py calls it too."""
        for wait in (*AGAIN, None):
            try:
                base, host = self.to()
                return api.request(base, self.token, method, path, body, host=host)
            except urllib.error.HTTPError as e:
                e.close()
                if e.code == 401:
                    raise Refused("Home Assistant doesn't take the Hub's token, or its user may not do this") from None
                if e.code == 404:
                    raise Failed("Home Assistant has no such thing") from None
                raise Failed("Home Assistant answered HTTP %d" % e.code) from None
            except urllib.error.URLError as e:      # before it was sent: refused, no route, no name, no connection
                why = Unreached("Home Assistant doesn't answer the Hub (%s)" % e.reason)
            except Unreached as e:
                why = e
            except (OSError, http.client.HTTPException, ValueError) as e:
                if method == "POST":
                    raise Failed("Sent to Home Assistant, but it didn't answer: it may still have been done") from None
                why = Unreached("Home Assistant doesn't answer the Hub (%s)" % (str(e) or type(e).__name__))
            if wait is None:
                raise why
            self.sleep(wait)

    def state(self, eid):
        try:
            s = self.call("GET", "/api/states/" + eid)
        except (Refused, Unreached):
            raise
        except Failed as e:
            raise Failed("%s: %s" % (eid, e)) from None
        if not isinstance(s, dict) or not isinstance(s.get("attributes", {}), dict):
            raise Failed("%s: not a state of Home Assistant's" % eid)
        return s

    def act(self, a):
        """One tool action of a rule, or Failed. Its limits are asked again here, by the device as it is now."""
        bad = check.tool_problem(a)
        if bad:
            raise Failed(bad)
        eid = a["args"]["entity"]
        domain, state = eid.partition(".")[0], a["args"].get("state")
        now = self.state(eid)
        attrs = now.get("attributes") or {}
        name = attrs.get("friendly_name") if isinstance(attrs.get("friendly_name"), str) else eid
        if now.get("state") == "unavailable":
            raise Failed("%s is unavailable in Home Assistant" % name)
        if presence.presence(domain, eid, attrs):
            raise Failed("%s says whether anyone is home: a rule in the Hub doesn't set it" % name)
        if domain == "scene":
            sets = attrs.get("entity_id")
            if not isinstance(sets, list) or not sets:      # some integrations' scenes
                raise Failed("Home Assistant doesn't tell what %s sets, so a rule in the Hub doesn't run it" % name)
            hits = opens.opens_in(self, now)
            if hits:
                raise Failed("%s sets %s: a rule in the Hub opens and unlocks nothing" % (name, ", ".join(sorted(hits))))
        data = {"entity_id": eid}
        if a["tool"] == check.BRIGHTNESS:
            service, data["brightness_pct"] = "turn_on", a["args"]["brightness"]
        else:
            service = check.ALLOWED[(domain, state)]
        self.call("POST", "/api/services/%s/%s" % (domain, service), data)

    # States

    def connect(self):
        base, host = self.to()
        try:
            conn = ws.Conn.open(base, host, timeout=CONNECT)
        except (OSError, ws.Closed) as e:
            raise Unreached("Home Assistant doesn't answer the Hub (%s)" % e) from None
        try:
            conn.settimeout(CONNECT)
            if conn.recv().get("type") != "auth_required":
                raise Unreached("What answers at Home Assistant's address isn't it")
            conn.send({"type": "auth", "access_token": self.token})
            got = conn.recv().get("type")
            if got == "auth_invalid":
                raise Refused("Home Assistant doesn't take the Hub's token")
            if got != "auth_ok":
                raise Unreached("Home Assistant's sign-in answered %s" % got)
        except (OSError, ws.Closed, ValueError, AttributeError) as e:
            conn.close()
            raise Unreached("Home Assistant doesn't answer the Hub (%s)" % e) from None
        except Failed:
            conn.close()
            raise
        conn.settimeout(POLL)
        self.conn, self.sub, self.wants, self.next_id, self.known = conn, None, [], 1, False
        self.pinged = self.ponged = self.heard = time.monotonic()

    def close(self):
        if self.conn:
            self.conn.close()
        self.conn, self.sub, self.wants, self.known = None, None, [], False

    def ask(self, msg):
        msg = dict(msg, id=self.next_id)
        self.next_id += 1
        self.conn.send(msg)
        return msg["id"]

    def poll(self, wants):
        """What came within POLL s for the entities wanted: [(entity, state, name, since)], name and since None when not
        told. Every entity's state comes first after each subscription. Unreached: the connection is gone."""
        try:
            if wants != self.wants:
                if self.sub:
                    self.ask({"type": "unsubscribe_events", "subscription": self.sub})
                self.sub, self.wants = self.ask({"type": "subscribe_entities", "entity_ids": wants}), wants
            try:
                got = self.conn.recv()
                self.heard = time.monotonic()
                out = self.took(got)
            except socket.timeout:
                out = []
            now = time.monotonic()
            if now - self.ponged > 2 * PING:
                raise ws.Closed("no pong")
            if now - self.pinged >= PING:
                self.ask({"type": "ping"})
                self.pinged = now
            return out
        except (OSError, ws.Closed, ValueError) as e:
            self.close()
            raise Unreached("Home Assistant doesn't answer the Hub (%s)" % e) from None

    def took(self, msg):
        if not isinstance(msg, dict):
            return []
        if msg.get("type") == "pong":
            self.ponged = time.monotonic()
        if msg.get("id") != self.sub:
            return []
        if msg.get("type") == "result" and not msg.get("success", True):
            error = msg.get("error") or {}
            self.close()
            raise Refused("Home Assistant doesn't give the Hub its devices' states: %s" % error.get("message", "?"))
        event = msg.get("event") if msg.get("type") == "event" else None
        if not isinstance(event, dict):
            return []
        # a: the entities as they are, whole; c: what changed of one, in +. s its state, a its attributes, lc since when
        rows = list((event.get("a") or {}).items()) + [(e, (d or {}).get("+") or {})
                                                       for e, d in (event.get("c") or {}).items()]
        self.known = self.known or "a" in event        # also when Home Assistant has none of them
        out = []
        for eid, d in rows:
            if eid in self.wants and isinstance(d.get("s"), str):
                name = (d.get("a") or {}).get("friendly_name")
                out.append((eid, d["s"], name if isinstance(name, str) else None, d.get("lc")))
        return out
