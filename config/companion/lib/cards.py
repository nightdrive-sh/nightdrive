"""Nightdrive's confirmation cards on the phone while you are away (#3184, #4398): what Claude asks before it sends, switches
a device or installs (config/mcp/confirm.py, docs/claude.md › The card), and what Access set to Ask. At the computer the
card is the screen's alone, as before; away (presence.py: locked, idle, or as you said) with a page open or the app's
notifications on, Companion takes it too, and the screen's card stays only while it isn't locked. The first answer
counts, from either; no answer in its time (AWAY_TIMEOUT, which confirm.py gives both) refuses.

How it comes and goes:
- confirm.py offers the card on this server's socket in the runtime folder (only this user's processes, SO_PEERCRED),
  and asks it for the answer (config/mcp/phone.py). The socket has no request that allows, nor one that answers: only
  offer, answer (what the phone said, once) and withdraw.
- The phone's Allow comes as POST /api/cards/ID/allow (deny, rest: Allow all where the card offers it), which only
  tailscaled reaches, from this user's own login (access.py, server.py). The page shows the card whole first: GET
  /api/cards/ID (web/card.js), its Allow only once a long one has been scrolled to its end, as on the screen.
- The state's `cards` lists those waiting, without their text (a mail's): the page asks for the one it shows.
"""
import json
import os
import re
import socketserver
import threading
import time

import access

SOCKET = os.path.join(access.RUNTIME, "nightdrive", "companion-card.sock")
AWAY_TIMEOUT = 300       # seconds a card waits on the phone (confirm.py's TIMEOUT is the screen's 60)
GRACE = 3                # seconds past its time a card is kept, so confirm.py reads "timeout" rather than "gone"
CARD_MAX = 1024 * 1024   # bytes of a card's JSON: longer ones are the screen's (Claude's texts are at most 100 000)
ID = re.compile(r"[0-9a-f]{16}")
ANSWERS = ("allow", "deny", "rest")


class Cards:
    """The cards waiting for the phone. away() → presence.look(); reachable(): a phone can see one now; wake(): the
    state is looked at again; notify(payload, front=, still=): a push (push.Pusher.push), which goes only while nobody
    is at the computer, and not to a device whose page shows the card (#6112)."""

    def __init__(self, away, reachable, wake=lambda: None, notify=None, clock=time.time):
        self.away, self.reachable, self.wake, self.notify, self.clock = away, reachable, wake, notify, clock
        self.cards = {}      # id → {"card", "until", "answer"}
        self.lock = threading.Lock()

    def _expire(self):
        now = self.clock()
        for cid, c in list(self.cards.items()):
            if c["answer"] is None and now > c["until"]:
                c["answer"] = "timeout"
            if now > c["until"] + 60:         # answered or timed out, and never asked for again
                del self.cards[cid]

    def offer(self, card):
        """{id, desk} when the phone takes it, else {skip: true}"""
        if not isinstance(card, dict) or not ID.fullmatch(str(card.get("id", ""))) or not isinstance(card.get("fields"), list):
            return {"skip": True}
        if len(json.dumps(card)) > CARD_MAX:
            return {"skip": True}
        look = self.away()
        if not look.get("away") or not self.reachable():
            return {"skip": True}
        timeout = card.get("timeout") if isinstance(card.get("timeout"), int) else AWAY_TIMEOUT
        with self.lock:
            self._expire()
            self.cards[card["id"]] = {"card": card, "until": self.clock() + timeout + GRACE, "answer": None}
        self.wake()
        if self.notify:
            # in a thread of its own: the pages are asked first whether they show it, for up to front.WAIT, and confirm.py
            # waits for this answer only 2 s (phone.py), then takes it that there is no phone
            threading.Thread(target=self._tell, args=(card,), daemon=True).start()
        return {"id": card["id"], "desk": look.get("why") != "locked"}

    def _tell(self, card):
        """The card's push. The tool's title only, as a permission's notification names the tool and never its command:
        the phone's lock screen shows it."""
        try:
            self.notify({"title": "Claude asks", "body": f"{str(card.get('title') or 'A tool')[:80]}: Allow or Deny",
                         "app": "claude", "open": "card"},
                        front=["card:" + card["id"]], still=lambda: self._waits(card["id"]))
        except Exception as e:     # the card is on the page either way
            print("companion: card push:", e, flush=True)

    def _waits(self, cid):
        """Whether it still asks: answered or withdrawn while the pages were asked, it needs no notification"""
        with self.lock:
            self._expire()
            return cid in self.cards and self.cards[cid]["answer"] is None

    def answer(self, cid):
        """What the phone said, once; pending while it hasn't; gone for a card it doesn't have"""
        with self.lock:
            self._expire()
            c = self.cards.get(cid)
            if not c:
                return "gone"
            if c["answer"] is None:
                return "pending"
            del self.cards[cid]
            return c["answer"]

    def withdraw(self, cid):
        with self.lock:
            self.cards.pop(cid, None)
        self.wake()

    def decide(self, cid, what):
        """The phone's answer (POST /api/cards/ID/WHAT)"""
        with self.lock:
            self._expire()
            c = self.cards.get(cid)
            if not c or c["answer"] is not None:
                raise LookupError("It no longer asks")
            if what == "rest" and not c["card"].get("rest"):
                raise ValueError("This card has no Allow all")
            c["answer"] = what
        self.wake()

    def state(self):
        """Those waiting, for the state: no text, only what the page needs to know one is there"""
        with self.lock:
            self._expire()
            return [{"id": cid, "title": c["card"].get("title", ""), "source": c["card"].get("source", ""),
                     "until": int((c["until"] - GRACE) * 1000)}
                    for cid, c in self.cards.items() if c["answer"] is None]

    def card(self, cid):
        with self.lock:
            self._expire()
            c = self.cards.get(cid)
            if not c or c["answer"] is not None:
                raise LookupError("It no longer asks")
            return dict(c["card"], until=int((c["until"] - GRACE) * 1000))

    # The server's two doors (server.py)
    def get(self, parts):
        try:
            if len(parts) == 1:
                return 200, self.card(parts[0])
        except LookupError as e:
            return 404, {"error": str(e)}
        return 404, {"error": "Not found"}

    def post(self, parts, body):
        if len(parts) != 2 or parts[1] not in ANSWERS:
            return 404, {"error": "No such request"}
        try:
            self.decide(parts[0], parts[1])
        except LookupError as e:
            return 409, {"error": str(e)}
        except ValueError as e:
            return 400, {"error": str(e)}
        return 200, {"ok": True}


class Demo(Cards):
    """The demo's: away whenever it is asked (ask_demo.py offers one for a request about a mail)"""

    def __init__(self, wake=lambda: None):
        super().__init__(away=lambda: {"away": True, "why": "set"}, reachable=lambda: True, wake=wake)


def answer(cards, req):
    """One request on the socket: offer, answer or withdraw. Nothing else, and nothing that allows."""
    op = req.get("op") if isinstance(req, dict) else None
    if op == "offer":
        return cards.offer(req.get("card"))
    cid = req.get("id") if isinstance(req, dict) else None
    if not isinstance(cid, str) or not ID.fullmatch(cid):
        return {"error": "No such card"}
    if op == "answer":
        return {"answer": cards.answer(cid)}
    if op == "withdraw":
        cards.withdraw(cid)
        return {}
    return {"error": "No such request"}


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline(CARD_MAX + 4096)
        try:
            req = json.loads(line)
        except ValueError:
            req = None
        self.wfile.write((json.dumps(answer(self.server.cards, req)) + "\n").encode())


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def verify_request(self, request, client_address):
        return access.peer_uid(request) == os.getuid()


def serve(cards, path=SOCKET):
    """Listens in a thread of its own, for the server's lifetime"""
    try:
        os.unlink(path)       # a server that died leaves it behind
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    old = os.umask(0o177)
    try:
        srv = _Server(path, _Handler)
    finally:
        os.umask(old)
    srv.cards = cards
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
