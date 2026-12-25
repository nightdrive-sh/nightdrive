"""How often a rule may fire: the bus's rules (rules_engine.py) and the Hub's (config/hub/rules/runner.py) alike."""
RULE_BURST = 10
RULE_PER_MIN = 10


class Rate:
    """A token bucket per rule: RULE_BURST at once, RULE_PER_MIN a minute after."""

    def __init__(self):
        self.buckets = {}

    def take(self, rid, now):
        b = self.buckets.setdefault(rid, [RULE_BURST, now])
        b[0] = min(RULE_BURST, b[0] + (now - b[1]) * RULE_PER_MIN / 60)
        b[1] = now
        if b[0] >= 1:
            b[0] -= 1
            return True
        return False
