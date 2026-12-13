"""`nighthome watch ID…`: the lights and the other things the window shows, live, a JSON line each on stdout (#5064).

One WebSocket to Home Assistant (the plugin's lib/ws.py, its address and token as client.py picks them) with
subscribe_entities on exactly those entities, so a home's other changes never leave Home Assistant, and an ordinary
user's token is enough (subscribe_trigger, the signals' way, wants an admin's). Home Assistant sends each light's whole
state first, then only what changed; this keeps the whole and prints a light again when what the window shows of it
changed:

  {"type": "light", "id", "name", "state", "on", "bright", "dimmable", "group", "members", "warm",
   "warmth", "coloured", "rgb"}                          a light (ha.light)
  {"type": "thing", "id", "domain", "name", "state", …}  anything else (things.thing)
  {"type": "status", "online": true}                     connected, the first states printed
  {"type": "status", "online": false, "error": "…"}      lost or not reached; tried again after BACKOFF
  {"type": "gone", "id"}                                 Home Assistant has no such entity (removed, renamed)

A group's lights are followed too, in a room or not: the window works the group's brightness out from theirs
(app/Groups.js), as Home Assistant's own for a Hue group can be just the last light's changed (#5066).

The window starts it again with the new ids when its rooms change, and stops it with the window.
"""
import json
import socket
import sys
import time

import blocks
import client
import ha
import things
import ws

PING = 30              # s between pings; a pong missing for two of them and the connection is taken for dead
WAIT = 5               # s the socket waits for a message before looking at the time
BACKOFF = (2, 5, 15, 30, 60)   # s before trying again after a lost connection, growing


def out(msg):
    print(json.dumps(msg, ensure_ascii=False), flush=True)


def connect():
    """The plugin's address and token, authenticated; Unreachable or ws.Closed when that fails"""
    c = ha.connect()
    base, host = c.pick()
    conn = ws.Conn.open(base, host)
    conn.settimeout(10)
    try:
        if conn.recv().get("type") != "auth_required":
            raise ws.Closed("not Home Assistant's WebSocket")
        conn.send({"type": "auth", "access_token": c.tok})
        got = conn.recv().get("type")
        if got == "auth_invalid":
            # A token from HA_TOKEN_CMD is read again next time (a new one in the same 1Password item), as the
            # plugin's own client does it: not sooner than TOKEN_RETRY, so a revoked one doesn't run the command each try
            if c.cfg.get("HA_TOKEN_CMD") and not c.cfg.get("HA_TOKEN") and client.token_age() >= client.TOKEN_RETRY:
                client.forget_token()
            raise ha.Unreachable("Home Assistant refused the token: make a new one in HA › Profile › Security")
        if got != "auth_ok":
            raise ws.Closed(f"auth: {got}")
    except BaseException:
        conn.close()
        raise
    conn.settimeout(WAIT)
    return conn


class States:
    """Each entity's state as Home Assistant's compressed messages build it: "a" adds whole ones, "c" changes ("+" sets,
    "-" removes attributes), "r" removes"""

    def __init__(self):
        self.states, self.shown = {}, {}

    def apply(self, event):
        changed = []
        for eid, s in (event.get("a") or {}).items():
            self.states[eid] = {"s": s.get("s", ""), "a": dict(s.get("a") or {})}
            changed.append(eid)
        for eid, d in (event.get("c") or {}).items():
            s = self.states.setdefault(eid, {"s": "", "a": {}})
            plus, minus = d.get("+") or {}, d.get("-") or {}
            if "s" in plus:
                s["s"] = plus["s"]
            s["a"].update(plus.get("a") or {})
            for k in minus.get("a") or []:
                s["a"].pop(k, None)
            changed.append(eid)
        msgs = []
        for eid in event.get("r") or []:
            self.states.pop(eid, None)
            self.shown.pop(eid, None)
            msgs.append({"type": "gone", "id": eid})
        for eid in changed:
            light = eid.startswith("light.")
            now = (ha.light if light else things.thing)(eid, self.states[eid]["s"], self.states[eid]["a"])
            if self.shown.get(eid) != now:     # an effect or a timestamp changed: nothing the window shows
                self.shown[eid] = now
                msgs.append({"type": "light" if light else "thing", **now})
        return msgs

    def members(self):
        """The lights of the groups among them"""
        return {m for li in self.shown.values() for m in li.get("members", []) if blocks.ENTITY.match(m)}


def session(ids):
    """One connection, until it is lost: raises what ended it"""
    conn = connect()
    try:
        conn.send({"id": 1, "type": "subscribe_entities", "entity_ids": ids})
        states, first, next_id = States(), True, 2
        subs, followed = {1}, set(ids)     # the subscriptions' message ids, and the lights in them
        pinged = ponged = time.monotonic()
        while True:
            try:
                msg = conn.recv()
            except socket.timeout:
                msg = None
            now = time.monotonic()
            if msg and msg.get("type") == "pong":
                ponged = now
            elif msg and msg.get("type") == "result" and msg.get("id") == 1 and not msg.get("success"):
                raise ws.Closed("Home Assistant refused to follow your things: "
                                + str((msg.get("error") or {}).get("message", "")))
            elif msg and msg.get("type") == "event" and msg.get("id") in subs:
                event = msg.get("event") or {}
                for m in states.apply(event):
                    out(m)
                if first:
                    first = False
                    # An id Home Assistant didn't send at all is none of its (renamed or removed there)
                    for eid in ids:
                        if eid not in states.states:
                            out({"type": "gone", "id": eid})
                    out({"type": "status", "online": True})
                more = sorted(states.members() - followed)
                if more:
                    conn.send({"id": next_id, "type": "subscribe_entities", "entity_ids": more})
                    subs.add(next_id)
                    followed.update(more)
                    next_id += 1
            if now - ponged > 2 * PING + WAIT:
                raise ws.Closed("Home Assistant stopped answering")
            if now - pinged >= PING:
                conn.send({"id": next_id, "type": "ping"})
                next_id, pinged = next_id + 1, now
    finally:
        conn.close()


def main(ids):
    ids = [i for i in ids if blocks.ENTITY.match(i)]     # one that can't be an id would have them all refused
    if not ids:
        out({"type": "status", "online": True})
        while True:            # nothing to follow: stay, so the window doesn't take an exit for a failure
            time.sleep(3600)
    tries = 0
    while True:
        started = time.monotonic()
        try:
            session(ids)
        except (ha.Unreachable, ws.Closed, OSError, ValueError) as e:
            out({"type": "status", "online": False, "error": str(e) or e.__class__.__name__})
            client.forget_choice()     # the address that answered may be gone (left home): looked for again next time
        # A connection that lasted a while starts the backoff again: Wi-Fi changed, not Home Assistant down
        tries = 0 if time.monotonic() - started > 60 else tries + 1
        time.sleep(BACKOFF[min(tries, len(BACKOFF) - 1)])


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, BrokenPipeError):
        pass
