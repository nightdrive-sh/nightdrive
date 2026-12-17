"""What a block does when it is used (#5068): `nighthome do ENTITY ACTION [VALUE] [--yes [--trust]]`.

Every action says the state it wants (unlock, not toggle), so one sent on a state a moment old does no more than was
asked. What opens or unlocks asks first (guard.py): without --yes the question comes back as JSON, {"ask": {…}}, with
exit 5 and nothing done; the window shows it and sends the action again with --yes. --trust with it says not to ask
about this script again, taken only for one whose question offered it.
"""
import json
import re

import blocks
import guard
import ha
from layout import Refused

# domain → action → its service; one that takes a VALUE has (service, the call's key for it)
ONOFF = {"on": "turn_on", "off": "turn_off"}
ACTIONS = {
    "light": {"colour": ("turn_on", "rgb_color"), "warmth": ("turn_on", "color_temp_kelvin")},
    "switch": ONOFF, "input_boolean": ONOFF, "fan": ONOFF,
    "scene": {"run": "turn_on"}, "script": {"run": "turn_on"}, "button": {"run": "press"}, "input_button": {"run": "press"},
    "number": {"set": ("set_value", "value")}, "input_number": {"set": ("set_value", "value")},
    "climate": {"set": ("set_temperature", "temperature")},
    "cover": {"open": "open_cover", "close": "close_cover", "stop": "stop_cover"},
    "lock": {"lock": "lock", "unlock": "unlock"},
}
RGB = re.compile(r"^#?([0-9a-fA-F]{6})$")
KELVIN = (1000, 12000)


def value_of(action, text):
    if action == "colour":
        m = RGB.match(text)
        if not m:
            raise Refused(f"a colour is RRGGBB, not {text}")
        return [int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)]
    try:
        n = float(text)
    except ValueError:
        n = float("nan")
    if not abs(n) < 1e9:       # nan too
        raise Refused(f"not a number: {text}")
    if action == "warmth":
        return round(max(KELVIN[0], min(KELVIN[1], n)))
    return n


def do(c, eid, action, value=None, yes=False, trust=False):
    """Does it and gives None, or gives the question to answer first"""
    if not blocks.ENTITY.match(eid):
        raise Refused(f"not a Home Assistant id: {eid}")
    choices = ACTIONS.get(eid.split(".", 1)[0])
    if not choices or action not in choices:
        raise Refused(f"{eid}: " + (f"{', '.join(choices)}, not {action}" if choices else "nothing to do with it"))
    service = choices[action]
    takes = isinstance(service, tuple)
    if takes != (value is not None):
        raise Refused(f"{action} takes " + ("a value" if takes else "no value"))
    body = {"entity_id": eid}
    if takes:
        service, key = service
        body[key] = value_of(action, value)
    domain = eid.split(".", 1)[0]
    if domain not in ("light", "climate"):       # nothing of theirs opens: no state read before them
        now = ha.call(c, "GET", "/api/states/" + eid)
        ask = guard.asks(c, eid, action, now if isinstance(now, dict) else {})
        if ask and not yes:
            return ask
        if ask and trust:
            if not ask["trustable"]:
                raise Refused(f"{eid} isn't a script that can't be read: it keeps asking")
            guard.set_trusted(eid, True)
    ha.call(c, "POST", f"/api/services/{domain}/{service}", body)
    return None


def main(args):
    flags = [a for a in args if a.startswith("--")]
    rest = [a for a in args if not a.startswith("--")]
    if len(rest) not in (2, 3) or set(flags) - {"--yes", "--trust"}:
        raise Refused("do ENTITY ACTION [VALUE] [--yes [--trust]]")
    ask = do(ha.connect(), rest[0], rest[1], rest[2] if len(rest) == 3 else None, "--yes" in flags, "--trust" in flags)
    if ask:
        print(json.dumps({"ask": ask}, ensure_ascii=False))
        return 5
    return 0
