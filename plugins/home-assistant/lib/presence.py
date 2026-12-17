"""What tells whether anyone is home (#1866, #1880): Claude gets it only with Access › Home Assistant › Presence.

bin/home-assistant leaves such entities out of Claude's lists and calls; state_signals.py marks their signals
`presence: true`, which the catalogue's hide_unless keeps from Claude without the choice (#3775).
"""
import re

# Binary sensors of these classes, and the sensors of Home Assistant's phone app that say where a phone is (its street
# address, its distance from home, the Wi-Fi it's on, whether its owner walks or drives), by the ids the app gives them
PRESENCE = {"presence", "occupancy", "motion"}
WHEREABOUTS = re.compile(r"_(geocoded_location|distance|ssid|bssid|activity|direction_of_travel)(_\d+)?$")
# …and those that say it by their name, without a class: a template binary_sensor.jari_home, "Someone home" (#1866).
# A word of the id or the name; a sensor's "home" is a place's (sensor.home_temperature), so not counted there
PRESENCE_WORDS = {"presence", "occupancy", "occupied", "motion", "away", "location", "whereabouts", "someone",
                  "anyone", "nobody", "läsnä", "läsnäolo", "kotona", "poissa", "liike", "paikalla", "sijainti"}


def words_of(eid, attrs):
    name = attrs.get("friendly_name") if isinstance(attrs.get("friendly_name"), str) else ""
    return set(re.split(r"[\W_]+", f"{eid.partition('.')[2]} {name}".lower())) - {""}


def presence(domain, eid, attrs):
    """Whether this says if anyone is home. An input_boolean too: input_boolean.someone_home, away_mode, kotona (#1880),
    which the user's automations keep and Claude could otherwise list"""
    words = words_of(eid, attrs)
    if domain in ("binary_sensor", "input_boolean"):
        return attrs.get("device_class") in PRESENCE or bool(words & (PRESENCE_WORDS | {"home"}))
    return domain == "sensor" and (bool(WHEREABOUTS.search(eid)) or bool(words & PRESENCE_WORDS))


# Whose state is where a person or a phone is, whatever its name: never Claude's without the choice
WHERE = ("person", "device_tracker")


def tells_presence(eid, attrs):
    """presence() for any entity, a person's and a phone tracker's too (the signals' check)"""
    domain = eid.partition(".")[0]
    return domain in WHERE or presence(domain, eid, attrs or {})
