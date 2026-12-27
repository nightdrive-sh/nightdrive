"""The notifications asked for on the phone (#6165): the signal phone.notify (config/signals/phone_notify.py), from a
rule's notify with "phone": true, Claude or a command. They go like a reminder, also with someone at the computer, as
they were asked for there; Do not disturb stops them as the rest. No buttons, and nothing stays open.

A rule may fire 10 times a minute for as long as its signal comes (rules_rate.py), which is fine for a card that
replaces itself on the desktop and a flood on a phone. So each rule and follow-up (and the command line) gets at most
MOST in SPAN seconds here, and Claude's sessions together CLAUDES, as one busy one mustn't use up the others'; the last of them says that the rest stay on the computer, where all of them show."""
import collections
import time

import phone_notify     # config/signals, on sys.path by pushwatch

TOPIC = phone_notify.TOPIC
MOST, CLAUDES, SPAN = 10, 30, 3600
LAST = "More of these stay on the computer for a while."


def payload(d):
    """The push's p, or None for one with nothing to say. asked: push.Pusher sends it with someone there too."""
    title = str(d.get("title") or "").strip()
    if not title:
        return None
    return {"title": title, "body": str(d.get("body") or "").strip(),
            "app": "claude" if d.get("by") == "claude" else "desktop", "asked": True}


class Asked:
    def __init__(self, pusher, now=time.monotonic):
        self.pusher, self.now, self.sent = pusher, now, {}

    def handle(self, d):
        """One phone.notify's data → how many relays took it"""
        p = payload(d)
        why = "no title" if not p else self.pusher.why_not(p)
        who = str(d.get("rule") or d.get("by") or "")
        if why:
            print(f"companion: push: {who or TOPIC}: not sent: {why}", flush=True)
            return 0
        most = CLAUDES if who == "claude" else MOST
        now = self.now()
        self.sent = {k: q for k, q in self.sent.items() if q and now - q[-1] < SPAN}
        times = self.sent.setdefault(who, collections.deque())
        while times and now - times[0] >= SPAN:
            times.popleft()
        if len(times) >= most:
            print(f"companion: push: {who or TOPIC}: {most} in an hour already: not sent", flush=True)
            return 0
        times.append(now)
        if len(times) == most:
            # Before the text: a long one is cut at its end (phones.content)
            p["body"] = LAST + ("\n" + p["body"] if p["body"] else "")
        return self.pusher.push(p)
