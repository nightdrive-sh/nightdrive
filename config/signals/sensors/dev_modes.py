"""Game mode and Low power on the signal bus, from power-profiles-daemon (Dashboard #3759): devices.py feeds it.

  gamemode (state) {on}    ppd's ActiveProfile is performance (hypr/scripts/game-mode)
  lowpower (state) {on}    ppd's ActiveProfile is power-saver (hypr/scripts/low-power)

Both from the profile itself, not from the scripts that switch it: Settings, `powerprofilesctl` or tuned-adm change it
too, and the charger turning Low power off (BatteryWatch.qml) is told the same way. Each is sent once at the start
and then only when it changes: a rule "when Game mode turns off" must not fire as the profile goes from balanced to
power-saver. A profile ppd doesn't map (TuneD set by hand: "unknown") is neither.
"""

MODES = (("gamemode", "performance"), ("lowpower", "power-saver"))


class Modes:
    """send(topic, data, kind) sends."""

    def __init__(self, send):
        self.send = send
        self.sent = {}            # topic → the on last sent

    def profile(self, name):
        """ppd's ActiveProfile, at the start and on each PropertiesChanged."""
        for topic, profile in MODES:
            on = name == profile
            if self.sent.get(topic) != on:
                self.sent[topic] = on
                self.send(topic, {"on": on}, "state")
