"""The battery and mains power on the signal bus, from UPower (Dashboard #3758): devices.py feeds it.

  battery.low {percent, level}   level low at WARN_AT %, critical at LAST_AT %, each once per discharge (as
                                 BatteryWatch.qml warns): REARM_S without draining, or rising past REARM_AT %, arms
                                 them again. Draining with a too weak charger in counts too (#5864): a Mac may say
                                 Charging all the while
  battery.full {percent}         charging done: UPower's fully-charged, or pending-charge at the charge limit (a Mac
                                 holds the battery at its end threshold, 80 %, and never says fully charged)
  battery.level (state)          the charge, each whole percent it moves, and whether it charges (#3774): sent at the
    {percent, charging}          start too, as a state is how things stand; the catalogue lets it pass once a minute
  power.ac (state) {on}          on mains or not: UPower's OnBattery, after it has held SETTLE_S (a Mac's power
                                 controller flaps for a moment as the plug goes in) and once at the start

A computer without a battery sends only power.ac, always on.
"""
import time

WARN_AT = 10        # % : battery.low, level low (BatteryWatch.qml's warnAt)
LAST_AT = 5         # % : level critical (its lastAt)
REARM_AT = 12       # % : above it a later drop warns again, without a margin it flaps around 10 %
REARM_S = 120       # s without draining that arm them too (its rearmMs): a Mac flips Charging and Discharging as the
                    # plug goes in, and a too weak charger is known as such only after half a minute
SETTLE_S = 1.0      # s OnBattery must hold before power.ac changes

# UPower's Device.State
CHARGING, DISCHARGING, EMPTY, FULL, PENDING_CHARGE = 1, 2, 3, 4, 5


class Power:
    """send(topic, data, kind) sends; now() is the clock (monotonic)."""

    def __init__(self, send, now=None):
        self.send = send
        self.now = now or time.monotonic
        self.ac = None            # the power.ac last sent
        self.ac_pending = None    # (value, since) not settled yet
        self.warned = 0           # the battery.low level given this discharge: 0, WARN_AT or LAST_AT
        self.rest = None          # since when it hasn't drained, None while it does
        self.full_sent = False
        self.level = None         # the battery.level last sent: (percent, charging)

    # --- mains ---------------------------------------------------------------------------------------------------------

    def on_battery(self, value, first=False):
        """UPower's OnBattery. The first value is sent at once; a change only once it has held SETTLE_S (tick)."""
        on = not value
        if first:
            self.ac, self.ac_pending = on, None
            self.send("power.ac", {"on": on}, "state")
        elif on == self.ac:
            self.ac_pending = None
        elif self.ac_pending is None or self.ac_pending[0] != on:
            self.ac_pending = (on, self.now())

    def due(self):
        return self.ac_pending[1] + SETTLE_S if self.ac_pending else None

    def tick(self):
        if self.ac_pending and self.now() >= self.ac_pending[1] + SETTLE_S:
            self.ac = self.ac_pending[0]
            self.ac_pending = None
            self.send("power.ac", {"on": self.ac}, "state")

    # --- the battery ---------------------------------------------------------------------------------------------------

    def battery(self, percent, state, end_threshold=0, first=False, weak=False):
        """The laptop battery's Percentage, State and ChargeEndThreshold (0 when it has none), and whether it drains
        with a too weak charger in, whatever its State says (dev_charger.py). At the start nothing
        is told, only noted: a computer started at 8 % warns through BatteryWatch, and a rule shouldn't fire on login."""
        pct = round(percent)
        draining = weak or state in (DISCHARGING, EMPTY)
        full = not draining and (state == FULL or (state == PENDING_CHARGE and 0 < end_threshold <= pct))
        if pct > REARM_AT or (self.rest is not None and self.now() - self.rest >= REARM_S):
            self.warned = 0
        if not draining:
            self.rest = self.now() if self.rest is None else self.rest
        else:
            self.rest = None
            self.full_sent = False
        charging = state == CHARGING
        if (pct, charging) != self.level:
            self.level = (pct, charging)
            self.send("battery.level", {"percent": pct, "charging": charging}, "state")
        level = LAST_AT if pct <= LAST_AT else WARN_AT if pct <= WARN_AT else 0
        if first:
            self.warned = level     # charging too: its charger may prove too weak in half a minute
            self.full_sent = full
            return
        if draining and level and (self.warned == 0 or level < self.warned):
            self.warned = level
            self.send("battery.low", {"percent": pct, "level": "critical" if level == LAST_AT else "low"})
        if full and not self.full_sent:
            self.full_sent = True
            self.send("battery.full", {"percent": pct})
