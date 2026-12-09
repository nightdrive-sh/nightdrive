"""What keeps a broken or eager source from slowing the desktop (Dashboard #3747 › Väylä, #3767): the broker's limits.

- Flood: an event topic passes at most FLOOD_RATE a second (a burst of as many); the rest is dropped and told in the
  journal once in FLOOD_LOG s. An event dropped is one of many alike.
- Coalesce: a state is never dropped, as its last value is what matters (where focus ended, where a slider stopped).
  A state whose catalogue entry has coalesce_ms passes its first value at once and then, while it keeps changing,
  only its latest once a period, per (topic, key). One without coalesce_ms passes as it comes until it floods, and is
  then coalesced in the same way at FLOOD_RATE instead of dropped.
"""
import sys

FLOOD_RATE = 20          # signals a second per topic
FLOOD_LOG = 10           # s between the journal's lines about one topic's drops


def log(text):
    print(text, file=sys.stderr, flush=True)


class Flood:
    """A token bucket per topic: FLOOD_RATE a second, as many at once."""

    def __init__(self, rate=FLOOD_RATE):
        self.rate = rate
        self.buckets = {}      # topic → [tokens, last refill]
        self.dropped = {}      # topic → [count since the last log line, when that line was]

    def take(self, topic, now):
        """A token if one is there, without telling anyone about a refusal: True or False."""
        b = self.buckets.get(topic)
        if b is None:
            if len(self.buckets) > 10000:     # topics come and go (user.*): forget them rather than grow
                self.buckets.clear()
            b = self.buckets[topic] = [self.rate, now]
        b[0] = min(self.rate, b[0] + (now - b[1]) * self.rate)
        b[1] = now
        if b[0] >= 1:
            b[0] -= 1
            return True
        return False

    def allow(self, topic, now):
        """take(), and a dropped signal counted and told in the journal now and then."""
        if self.take(topic, now):
            return True
        d = self.dropped.setdefault(topic, [0, 0.0])
        d[0] += 1
        if now - d[1] >= FLOOD_LOG:
            log(f"flood: {topic}: {d[0]} dropped (over {self.rate}/s)")
            d[0], d[1] = 0, now
        return False


class Coalesce:
    """State signals held back to one per period per (topic, key): offer() says whether one passes now; the ones held
    come out of due() when their period ends, the latest of each. The broker's loop sleeps until next()."""

    def __init__(self, flood):
        self.flood = flood
        self.last = {}         # (t, key) → when its last value passed (monotonic)
        self.held = {}         # (t, key) → [the latest value held, when it may pass]

    def offer(self, msg, period, now):
        """True: pass msg now. False: it is held (replacing an older one held), and due() gives it later."""
        k = (msg["t"], msg.get("key", ""))
        h = self.held.get(k)
        if h is not None:          # a period is running: this one replaces what waits
            h[0] = msg
            return False
        if period <= 0:
            if self.flood.take(msg["t"], now):
                self.last[k] = now
                return True
            period = 1.0 / self.flood.rate        # a flood of a state: coalesced, not dropped
        last = self.last.get(k)
        if last is None or now - last >= period:
            self.last[k] = now
            if len(self.last) > 10000:
                self.last = {k: now}
            return True
        self.held[k] = [msg, last + period]
        return False

    def next(self):
        """When the next held value is due (monotonic), or None."""
        return min((h[1] for h in self.held.values()), default=None)

    def drain(self):
        """Every value held, whatever its time: the bus stopping keeps them (broker.close, #4690)."""
        out = [h[0] for h in sorted(self.held.values(), key=lambda h: h[1])]
        self.held.clear()
        return out

    def due(self, now):
        """The held values whose period has ended, oldest due first; they count as passed now."""
        out = []
        for k, (msg, at) in list(self.held.items()):
            if at <= now:
                del self.held[k]
                self.last[k] = now
                out.append((at, msg))
        out.sort(key=lambda x: x[0])
        return [m for _, m in out]
