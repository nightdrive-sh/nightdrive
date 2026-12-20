"""A binary sensor's on and off in words, by its device class (bin/home-assistant's states, lib/recorded.py's history):
"off" for a door means it's closed."""

BINARY = {"door": ("open", "closed"), "window": ("open", "closed"), "opening": ("open", "closed"),
          "garage_door": ("open", "closed"), "motion": ("detected", "clear"), "occupancy": ("detected", "clear"),
          "presence": ("home", "away"), "moisture": ("wet", "dry"), "lock": ("unlocked", "locked"),
          "battery": ("low", "normal"), "smoke": ("smoke", "clear"), "problem": ("problem", "ok")}


def said(domain, attrs, state):
    """The state as the user would say it: a door's on is open; any other as it is"""
    cls = (attrs or {}).get("device_class")
    if domain == "binary_sensor" and cls in BINARY and state in ("on", "off"):
        return BINARY[cls][state == "off"]
    return state
