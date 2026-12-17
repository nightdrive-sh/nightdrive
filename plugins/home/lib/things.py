"""What the window shows of an entity that isn't a light (#5068): its state by domain, from what Home Assistant sends
(watch.py). A light's is ha.light's.

  every one   {id, domain, name, state, ok}             ok: false while it is unavailable
  careful     true: its name says a door, a gate or a lock, so a press may ask first (guard.py decides when it comes:
              the window only waits for the answer before it shows the switch turned)
  switch, input_boolean, fan     on
  number, input_number           value, min, max, step, unit
  climate                        current, target, min, max, step, doing ("heating"); target null with a range or off
  sensor                         value (a number, or null), unit, kind (its device class); one that counts up also
                                 counts (its state_class: total, total_increasing) and reset (its last_reset, ms, or null)
  binary_sensor                  on, kind, word ("Open")
  cover                          position (0–100 or null), kind; state says open, closed, opening, closing
  lock                           state alone: locked, unlocked, locking, unlocking, jammed
  alarm_control_panel            state alone: disarmed, armed_home, armed_away, …, arming, pending, triggered (a chip's)
"""
import datetime

import opens

# A binary sensor's on and off in words, by its device class
BINARY = {"door": ("Open", "Closed"), "window": ("Open", "Closed"), "opening": ("Open", "Closed"),
          "garage_door": ("Open", "Closed"), "motion": ("Motion", "Clear"), "occupancy": ("Occupied", "Clear"),
          "presence": ("Home", "Away"), "moisture": ("Wet", "Dry"), "lock": ("Unlocked", "Locked"),
          "battery": ("Low", "Normal"), "smoke": ("Smoke", "Clear"), "gas": ("Gas", "Clear"),
          "carbon_monoxide": ("Detected", "Clear"), "problem": ("Problem", "OK"), "connectivity": ("Connected", "Offline"),
          "running": ("Running", "Stopped"), "plug": ("Plugged in", "Unplugged"), "light": ("Light", "Dark"),
          "tamper": ("Tampered", "OK"), "vibration": ("Vibration", "Still"), "cold": ("Cold", "Normal"),
          "heat": ("Hot", "Normal"), "safety": ("Unsafe", "Safe"), "sound": ("Sound", "Quiet")}
AWAY = ("unavailable",)
COUNTS = ("total", "total_increasing")      # the state classes Home Assistant keeps sums of: kWh, m³, litres


def number(v):
    """A number Home Assistant gives as one or as text, else None (unknown, "nan")"""
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n == n and abs(n) != float("inf") else None


def or_else(v, other):
    n = number(v)
    return other if n is None else n


def text(v):
    return v if isinstance(v, str) else ""


def counts(attrs):
    """The state_class of a sensor that counts up, else \"\""""
    kind = attrs.get("state_class")
    return kind if isinstance(kind, str) and kind in COUNTS else ""


def moment(v):
    """A time Home Assistant gives as text, in ms, or None"""
    try:
        return round(datetime.datetime.fromisoformat(v).timestamp() * 1000)
    except (TypeError, ValueError, OverflowError):
        return None


def thing(eid, state, attrs):
    domain = eid.split(".", 1)[0]
    out = {"id": eid, "domain": domain, "name": text(attrs.get("friendly_name")) or eid, "state": state,
           "ok": state not in AWAY, "careful": opens.opening(eid, attrs)}
    kind = text(attrs.get("device_class"))
    if domain in ("switch", "input_boolean", "fan"):
        out["on"] = state == "on"
    elif domain in ("number", "input_number"):
        low, high = or_else(attrs.get("min"), 0.0), or_else(attrs.get("max"), 100.0)
        step = or_else(attrs.get("step"), 1.0)
        out.update(value=number(state), min=low, max=high, step=step if step > 0 else 1.0,
                   unit=text(attrs.get("unit_of_measurement")))
    elif domain == "climate":
        step = or_else(attrs.get("target_temp_step"), 0.5)
        out.update(current=number(attrs.get("current_temperature")),
                   target=number(attrs.get("temperature")) if state != "off" else None,
                   min=or_else(attrs.get("min_temp"), 7.0), max=or_else(attrs.get("max_temp"), 35.0),
                   step=step if step > 0 else 0.5, doing=text(attrs.get("hvac_action")))
    elif domain == "sensor":
        out.update(value=number(state), unit=text(attrs.get("unit_of_measurement")), kind=kind)
        if counts(attrs):
            out.update(counts=counts(attrs), reset=moment(attrs.get("last_reset")))
    elif domain == "binary_sensor":
        words = BINARY.get(kind, ("On", "Off"))
        out.update(on=state == "on", kind=kind, word=words[0] if state == "on" else words[1] if state == "off" else "")
    elif domain == "cover":
        out.update(position=number(attrs.get("current_position")), kind=kind)
    return out
