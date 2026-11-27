"""The bus's memory: the last signals, and the latest value of every state topic (Dashboard #3747 › Väylä).

Only in memory, never on disk: what passes the bus (who mailed, what was downloaded) is private, and a restart of the
broker or a logout clears it. A new watcher or Claude asks it what happened lately (`recent`) and how things stand
(`state`: power.ac, dnd, place.current) without waiting for the next change.
"""
import collections

RING = 1000        # signals kept; at the flood limit (broker.py) that is still the last minute of the busiest topic


class History:
    def __init__(self, size=RING):
        self.ring = collections.deque(maxlen=size)
        self.retained = {}   # topic → its latest state signal

    def add(self, msg):
        """Every signal goes in the ring; a state one is also the topic's current value."""
        self.ring.append(msg)
        if msg.get("kind") == "state":
            self.retained[msg["t"]] = msg

    def recent(self, n, match=None):
        """The last n signals that match (all with no matcher), oldest first, as a log reads."""
        if n <= 0:
            return []
        out = []
        for msg in reversed(self.ring):
            if match is None or match(msg["t"]):
                out.append(msg)
                if len(out) >= n:
                    break
        out.reverse()
        return out

    def state(self, match=None):
        """The current value of each state topic that matches, by topic."""
        return [m for t, m in sorted(self.retained.items()) if match is None or match(t)]
