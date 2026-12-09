"""The bus's memory: the last signals, and the latest value of every state topic (Dashboard #3747 › Väylä).

Only in memory, never on disk: what passes the bus (who mailed, what was downloaded) is private, and a logout clears
it. A restart of the broker clears the ring; the states it keeps in the runtime dir, which is memory too (states_file.py). A new watcher or Claude asks it what happened lately (`recent`) and how things stand
(`state`: power.ac, dnd, place.current) without waiting for the next change.
"""
import collections

RING = 1000        # signals kept; at the flood limit (broker.py) that is still the last minute of the busiest topic


class History:
    def __init__(self, size=RING):
        self.ring = collections.deque(maxlen=size)
        self.retained = {}   # (topic, key or "") → its latest state signal: a display's, a sink's own (#3767)

    def add(self, msg):
        """Every signal goes in the ring; a state one is also the current value of its topic and key."""
        self.ring.append(msg)
        if msg.get("kind") == "state":
            k = (msg["t"], msg.get("key", ""))
            prev = self.retained.get(k)
            # The same value again (a sensor's start) keeps the one it repeats: its ts is when the value began, which a
            # for count resumes from after the bus's restart (#4687)
            if prev is None or prev.get("data") != msg.get("data"):
                self.retained[k] = msg

    def current(self, topic, key=""):
        """One state's latest signal, or None: what a rule's while condition reads (rules_match.py)."""
        return self.retained.get((topic, key))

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
        """The current value of each state topic (and key) that matches, by topic and key."""
        return [m for (t, _), m in sorted(self.retained.items()) if match is None or match(t)]
