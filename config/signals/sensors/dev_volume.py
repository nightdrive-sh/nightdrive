"""Each sound output's volume and mute on the signal bus (Dashboard #3774): devices.py feeds it the sinks it reads
for audio.output (dev_audio.py), so following them costs no process or read of its own.

  audio.volume (state) {sink, percent, default}   key=sink: a sink's volume, the mean of its channels
  audio.muted (state) {sink, on, default}         key=sink: a sink muted or not

Each sink's first value is sent too (a state is how things stand), then only a change. A slider sends many: the
catalogue's coalesce_ms lets the latest pass a few times a second. A sink that goes away (a speaker turned off)
sends nothing; one that comes back is new again. A read with no sinks at all changes nothing (a failed read).
"""


def label(sink):
    """The sink's name as the Sound menu shows it. AirPlay speakers may have none ("(null)"): its node name then."""
    desc = sink.get("description") or ""
    return desc if desc and desc != "(null)" else sink.get("name", "")


def percent(sink):
    """The mean of the channels' value_percent ("77%"), or None when pactl gave none."""
    vals = []
    for ch in (sink.get("volume") or {}).values():
        try:
            vals.append(int(str(ch.get("value_percent", "")).rstrip("%")))
        except (AttributeError, ValueError):
            pass
    return round(sum(vals) / len(vals)) if vals else None


class Volume:
    def __init__(self, send):
        self.send = send
        self.last = {}            # sink name -> (percent, muted)

    def update(self, default, sinks):
        if not sinks:
            # A read that failed (pactl timed out, PipeWire restarting) gives no sinks: forgetting them all would send
            # every one again as new on the next read and set off rules (#4682). Audio.update skips it too.
            return
        seen = set()
        for s in sinks:
            name = s.get("name")
            pct = percent(s)
            if not name or pct is None:
                continue
            seen.add(name)
            muted = bool(s.get("mute"))
            old = self.last.get(name)
            self.last[name] = (pct, muted)
            base = {"sink": label(s), "default": name == default}
            if old is None or old[0] != pct:
                self.send("audio.volume", {**base, "percent": pct}, "state")
            if old is None or old[1] != muted:
                self.send("audio.muted", {**base, "on": muted}, "state")
        for gone in set(self.last) - seen:
            del self.last[gone]
