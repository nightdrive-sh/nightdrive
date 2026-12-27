"""What a device has in front right now, asked of its open pages before a push (#6092, protocol.md › What is in front):
an answer being read on the phone needs no notification of itself there.

Asked at that moment, not kept from what a page last said: an iPhone suspends a page within seconds of its app leaving
the front, often before it could say it went, and a kept word would then swallow a notification nobody saw. A
suspended, hidden or older page doesn't answer, and no answer in WAIT seconds means that the push goes.

The question goes on the pages' event streams (server.py _events) and the answer comes as POST /api/front. Both are
told apart by the device's Tailscale node (devices.py), which the phone's subscription has too (push.py).

A confirmation card is asked about as it comes (#6112), before the page has drawn it: its question names it ("soon"),
and the page answers once the card is on the screen, or when it has waited long enough (web/front.js).
"""
import itertools

WAIT = 2.5          # seconds for a page's answer, over a phone's network; the push waits for as long
KEYS_MAX = 20       # what one page can have in front, with room
SOON = "card:"      # the keys of what the page is only about to show


class Front:
    """cond is the server's, which every event stream waits on; streams(node): how many that device has open."""

    def __init__(self, cond, streams, wait=WAIT):
        self.cond, self.streams, self.wait = cond, streams, wait
        self.ids = itertools.count(1)
        self.asks = {}      # id → {"keys", "left": node → answers still to come, "shown": nodes}

    def shown(self, nodes, keys):
        """Those of nodes with one of keys in front ("ask:ID", "session:ID", "task:N", "card:ID"). Waits for their pages."""
        with self.cond:
            left = {n: self.streams(n) for n in nodes}
            ask = {"keys": set(keys), "left": {n: k for n, k in left.items() if k > 0}, "shown": set()}
            if not ask["keys"] or not ask["left"]:
                return set()
            n = next(self.ids)
            self.asks[n] = ask
            self.cond.notify_all()
            try:
                self.cond.wait_for(lambda: not ask["left"], timeout=self.wait)
            finally:
                del self.asks[n]
            return ask["shown"]

    def pending(self, node, after):
        """The questions for this device's stream that came after the one it sent last, each as its event has it: {id},
        and soon, the key to wait for (call with cond held)"""
        return [{"id": n, **{"soon": k for k in a["keys"] if k.startswith(SOON)}}
                for n, a in self.asks.items() if n > after and node in a["left"]]

    def answer(self, node, body):
        """POST /api/front {id, front: [keys]} from node. One too late is nobody's: the push has gone."""
        if not isinstance(body, dict) or not isinstance(body.get("id"), int) or not isinstance(body.get("front"), list):
            raise ValueError("The body is {id, front}")
        keys = {k for k in body["front"][:KEYS_MAX] if isinstance(k, str)}
        with self.cond:
            ask = self.asks.get(body["id"])
            if not ask or node not in ask["left"]:
                return
            ask["left"][node] -= 1
            if keys & ask["keys"]:
                ask["shown"].add(node)
            # no other page of the device can change a yes; a no waits for the rest
            if node in ask["shown"] or ask["left"][node] <= 0:
                del ask["left"][node]
            self.cond.notify_all()
