"""Requests a rule holds or replaces (Dashboard #3747 › Pyynnöt, #3753): the broker's side of request.py.

When a request comes (sleep.request from the Sleep button, `nightdrive power sleep`), the rules it fires decide:
- one with `instead`: the answer is cancel, and the rule's own actions run in place of the default;
- one with a hold action ({"type": "hold", "text": "Phone on the charger"}): the answer is held, the card (Quickshell's
  HoldCard, a stream client that watches with "shows": ["hold"]) shows the text with Continue / Cancel, and its
  choice comes back as {"op": "decide", "id": …, "answer": "go" | "cancel"}. Unanswered in HOLD_MAX, it goes;
- none: go at once, as before rules.
Each step passes the bus: request.held {id, topic, text, labels, seconds} when held, request.decided {id, topic,
answer, by} when it ends (by: card, command, time, rule, gone). The card follows them, so a second screen or a
`signals decide` from a terminal closes it too.

With no card on screen (Quickshell not running) nothing is held: the request goes, and the hold's text comes as a
reminder banner instead, so the user still sees it. The lid and idle sleeps don't ask at all: logind just sleeps, so a
sleep.request hold is remembered at sleep.before and shown as a reminder after waking, once unlocked (the runner waits
for the unlock), unless a sleep.request went just before (the Sleep button: its card was the reminder).
"""
import time

import request

HOLD_MAX = request.HOLD_MAX
ASKED_WITHIN = 30          # s: a sleep.before this soon after a sleep.request that went is that request's sleep
TEXT_MAX = 600             # the card's text, several holds joined


class Held:
    def __init__(self, msg, client, text, labels, until):
        self.msg, self.client, self.text, self.labels, self.until = msg, client, text, labels, until


def hold_texts(fired):
    """(texts, labels) of the hold actions of the rules fired, in rule order."""
    texts, labels = [], []
    for r in fired:
        for a in r["do"]:
            if a.get("type") == "hold":
                texts.append(a["text"])
                labels.append(r.get("label") or r["id"])
    return texts, labels


class Holds:
    def __init__(self, engine, deliver, reply, has_card, log):
        self.engine = engine          # rules_engine.Engine: its index, current, spend and start
        self.deliver = deliver        # the broker's: a signal to the history, the watchers and the rules
        self.reply = reply            # reply(client, obj): one line to a stream client
        self.has_card = has_card      # () → True when a card client watches
        self.log = log
        self.held = {}                # request id → Held
        self.asked = {}               # request topic → time.time() of its last go
        self.after_wake = []          # (rule, text) to remind of once awake: a lid or idle sleep that a rule held

    # --- a request comes -------------------------------------------------------------------------------------------

    def decide(self, msg, fired, client, mono=None):
        """(answer, extra fields) for a request just delivered, fired: the rules it fired (Engine.on_signal)."""
        mono = time.monotonic() if mono is None else mono
        rid, topic = msg["id"], msg["t"]
        instead = next((r for r in fired if r.get("instead")), None)
        if instead is not None:
            self.decided(msg, "cancel", "rule", rule=instead["id"])
            return "cancel", {"by": "rule", "rule": instead["id"], "label": instead.get("label", "")}
        texts, labels = hold_texts(fired)
        if not texts:
            self.went(topic)
            return "go", {}
        text = "\n".join(texts)[:TEXT_MAX]
        if not self.has_card():
            # Nothing to show a card on: no waiting behind an invisible question. The text as a reminder banner
            self.log(f"signals: {topic} {rid}: a rule holds it, but no card is up: go, the text as a reminder")
            self.remind([r for r in fired if hold_texts([r])[0]], "")
            self.went(topic)
            return "go", {"unheld": "no card"}
        self.held[rid] = Held(msg, client, text, labels, mono + HOLD_MAX)
        self.deliver({"t": "request.held", "kind": "event", "src": "signals",
                      "data": {"id": rid, "topic": topic, "text": text, "labels": labels, "seconds": HOLD_MAX,
                               "by": msg["data"].get("by", "")}})
        return "held", {"text": text, "labels": labels, "seconds": HOLD_MAX}

    # --- it ends ---------------------------------------------------------------------------------------------------

    def decide_op(self, rid, answer, by="card"):
        """The card's (or a command's) choice for a held request → None, or why it can't be taken."""
        if answer not in ("go", "cancel"):
            return "answer is go or cancel"
        h = self.held.pop(rid, None) if isinstance(rid, str) else None
        if h is None:
            return f"no held request {rid!r} (it went already, or never was)"
        self.finish(h, answer, by)
        return None

    def finish(self, h, answer, by):
        if answer == "go":
            self.went(h.msg["t"])
        self.reply(h.client, {"answer": answer, "id": h.msg["id"], "by": by})
        self.decided(h.msg, answer, by)

    def decided(self, msg, answer, by, **more):
        self.deliver({"t": "request.decided", "kind": "event", "src": "signals",
                      "data": {"id": msg["id"], "topic": msg["t"], "answer": answer, "by": by, **more}})

    def tick(self, mono=None):
        """A hold unanswered in HOLD_MAX goes: the bus never keeps the computer from what was asked."""
        mono = time.monotonic() if mono is None else mono
        for rid in [k for k, h in self.held.items() if h.until <= mono]:
            self.finish(self.held.pop(rid), "go", "time")

    def gone(self, client):
        """The caller went (killed, or its own HOLD_MAX passed first): its holds end, and the card with them."""
        for rid in [k for k, h in self.held.items() if h.client is client]:
            h = self.held.pop(rid)
            self.decided(h.msg, "go", "gone")

    def went(self, topic):
        self.asked[topic] = time.time()

    def pending(self):
        """The held requests now, for a card that comes up while one waits ({"op": "held"})."""
        return [{"id": k, "topic": h.msg["t"], "text": h.text, "labels": h.labels,
                 "seconds": max(0, round(h.until - time.monotonic()))} for k, h in self.held.items()]

    # --- sleeps nobody asked for -------------------------------------------------------------------------------------

    def on_signal(self, msg):
        """sleep.before and wake, from the logind sensor: the lid's and idle's sleeps get their hold as a reminder."""
        t = msg["t"]
        if t == "sleep.before":
            if time.time() - self.asked.get("sleep.request", 0) < ASKED_WITHIN:
                return          # the Sleep button's own sleep: its card has been seen
            why = msg["data"].get("why") or "other"
            ask = {"v": 1, "t": "sleep.request", "kind": "request", "id": msg["id"], "ts": msg["ts"],
                   "src": "logind", "data": {"by": why}}
            fired = [r for r in self.engine.index.fired(ask, self.engine.current)
                     if r["id"] not in self.engine.spent and hold_texts([r])[0]]
            for r in fired:
                if r.get("once"):
                    self.engine.spend(r)
            self.after_wake = fired
        elif t == "wake" and self.after_wake:
            fired, self.after_wake = self.after_wake, []
            self.remind(fired, "You asked to be reminded before the computer sleeps")

    def remind(self, rules, note):
        """Each rule's hold texts as a reminder banner, through the runner (it waits for the unlock)."""
        for r in rules:
            texts, _ = hold_texts([r])
            do = [{"type": "remind", "text": t, "note": note or r.get("label") or "Before " + r["on"].split(".")[0]}
                  for t in texts]
            self.engine.start({**r, "do": do, "instead": False}, {}, "reminded")
