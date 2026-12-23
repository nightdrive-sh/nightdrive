"""Claude's tools for Controllers (../mcp.json, #5758): what the controllers' knobs, pads and buttons do, and giving one an
action in the user's own words ("the first knob dims the study"). Undo puts back exactly what was in the settings.

  claude.py list [DEVICE]                  the devices, their controls and the actions there are
  claude.py set DEVICE CONTROL ACTION      an action's id, "none" or "default" (the one it came with)
  claude.py restore DEVICE CONTROL WAS     set's undo: its answer's "was"
  claude.py asks DEVICE CONTROL ACTION     "yes" when set asks the user on the card first (mcp.json's asks_if)
  claude.py card DEVICE CONTROL ACTION     the card's rows, or why it can't be

What is Home Assistant's asks on the card every time, as Claude's own Home Assistant tools do (home-assistant asks): a control
with a script would otherwise be the way around the question. So does "default" where it makes a button Enter again.

Home Assistant's row in Access holds here too: No there, and Claude gives no control anything of it. A scene or a script that
would open a lock (home-assistant set … --check tells), or anything named as a door's, is refused even with its choice
Unlock and open on: that one lets Claude open a door on the card, once, and a pad would do it whenever it is bumped.
"""
import json
import os
import subprocess
import sys

import cli
import layouts
import levels
import mapping
import window

HOME_LIB = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../home-assistant/lib"))
ACCESS = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/mcp/access.py"))
THEIRS = "That is the user's to pick, in Controllers' window; don't try it another way."


def states():
    """{device: "connected", "Studio has it" …}, and whether the service runs"""
    got = json.loads(cli.status(True))
    if not got["running"]:
        return {}, False
    return {d["id"]: cli.WORDS[d["state"]].format(**d) for d in got["devices"]}, True


def does(action, name=""):
    """An action in words: "Dim a light: Study light\""""
    if not action:
        return "nothing"
    kind, target = mapping.split(action)
    a = mapping.ACTIONS[kind]
    said = a["name"] if a["group"].lower() in a["name"].lower() else f"{a['group']}: {a['name']}"
    return f"{said} ({name or target})" if target else said


def access(right):
    """Home Assistant's right in Access: allow, ask or no ("" when it can't be read)"""
    r = subprocess.run([sys.executable, "-I", ACCESS, "value", "home-assistant", right], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return r.stdout.strip()


def listing(wanted=""):
    devices = [d for d in layouts.load() if wanted in ("", d.id)]
    if not devices:
        raise cli.Wrong(f"no controller {wanted}: {', '.join(d.id for d in layouts.load())}")
    state, running = states()
    out, private = [], None
    for d in devices:
        now = mapping.actions(d)
        for cid, action in now.items():
            kind, target = mapping.split(action)
            if target and (private := access("read") not in ("allow", "ask") if private is None else private):
                now[cid] = kind         # which of their things it is, is what the No keeps from Claude
        out.append({"id": d.id, "name": d.name, "state": state.get(d.id, "") or "not known", "controls": [
            {"id": c["id"], "name": c["name"], "for": c["for"], **({"light": True} if c.get("light") else {}),
             **({"signal_only": True} if c.get("springs") else {}), "action": now.get(c["id"], "none"),
             "signal": layouts.topic(d, c["id"])} for c in d.controls.values()]})
    actions = [{"id": k, "for": a["for"], "does": does(k), **({"target": list(a["target"])} if "target" in a else {}),
                **({"needs_light": True} if a.get("lit") else {})} for k, a in mapping.ACTIONS.items()]
    return {"service_running": running, "devices": out, "actions": actions}


def checked(entity):
    """home-assistant's own check of what Claude would do to it: the card's facts, or its refusal"""
    state = "run" if entity.split(".")[0] in mapping.ACTIONS["ha.run"]["target"] else "on"
    try:
        r = subprocess.run([levels.Light.command, "set", entity, state, "--check"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        facts = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        raise cli.Wrong(f"Home Assistant couldn't be asked about {entity}: {e}") from e
    if not isinstance(facts, dict):
        raise cli.Wrong((r.stderr.strip().splitlines() or [f"Home Assistant said nothing of {entity}"])[-1].removeprefix("home-assistant: "))
    return facts


def as_claude():
    """Home Assistant as Access has it for Claude: refused where it is No, and home-assistant asked with the area's choices (none
    that can't be read is on), Unlock and open never"""
    for right in ("read", "modify"):
        if access(right) not in ("allow", "ask"):
            raise cli.Wrong("The user's Access (Settings › Claude › Access) says No to Home Assistant, so Claude gives no control anything of it. " + THEIRS)
    try:
        options = json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS_FROM") or "{}").get("home-assistant")
    except (ValueError, AttributeError):
        options = None
    options = {**options, "unlock": False} if isinstance(options, dict) else {}
    os.environ.update(NIGHTDRIVE_MCP="1", NIGHTDRIVE_MCP_OPTIONS=json.dumps(options))


def named_as_a_door(entity, name):
    """By Home Assistant's own words for it. Its --check looks at a switch's and a script's own name, and at what a scene sets;
    here a scene's own name counts too ("Open the garage"), whatever its members are called. A light or a fan opens nothing"""
    if not entity.startswith("scene."):
        return False
    if HOME_LIB not in sys.path:
        sys.path.append(HOME_LIB)       # last, so that this folder's own modules stay the ones found
    import opens
    return opens.opening(entity, {"friendly_name": name})


def thing(action):
    """The name of what a Home Assistant action is for, "" for another action. Raises when it can't be: a wrong id would leave a
    control that does nothing, with no one told"""
    kind, entity = mapping.split(action)
    if not entity:
        return ""
    as_claude()
    got = window.things()
    if got["home"]:
        raise cli.Wrong("Home Assistant isn't set up here" if got["home"] == "none" else f"Home Assistant didn't answer ({got['home']}): nothing was changed")
    found = next((t for t in got["things"] if t["id"] == entity), None)
    if not found:
        raise cli.Wrong(f"Home Assistant has no {entity} that a control can have")
    if kind == "ha.dim" and not found["dim"]:
        raise cli.Wrong(f"{entity} can't be dimmed, only turned on and off (ha.toggle, on a pad or a button)")
    if kind != "ha.dim" and (checked(entity).get("Note") or named_as_a_door(entity, found["name"])):
        raise cli.Wrong(f"{entity} looks like a door's, a gate's or a lock's by its name or by what it uses, and a bumped control shouldn't open one. {THEIRS}")
    return found["name"]


def wanted_of(device, cid, action):
    """What set would do, checked: (the device, the control, the value for the settings, the thing's name)"""
    device = cli.device_of([device, cid], 1)[0]
    control = cli.control_of(device, cid)
    value = {"none": "", "default": None}.get(action, action)
    if value and (why := mapping.problem(control, value)):
        raise cli.Wrong(why)
    if value == "key.enter":    # Claude's card takes Enter as its Allow: no control becomes one unknown to whoever presses it
        raise cli.Wrong(f"Claude makes no control an Enter, as Enter also answers its own questions. {THEIRS}")
    return device, control, value, thing(value) if value else ""


def asks(device, cid, action):
    if mapping.split(action)[0].startswith("ha."):
        return "yes"
    if action != "default":
        return "no"
    d = cli.device_of([device, cid], 1)[0]      # one there isn't is refused, as set does
    return "yes" if d.start.get(cid) == "key.enter" != mapping.actions(d).get(cid) else "no"


def card(device, cid, action):
    device, control, value, name = wanted_of(device, cid, action)
    now = value if value is not None else device.start.get(cid, "")
    return {"Control": f"{device.name}, {control['name']}", "Does": does(now, name)}


def put(device, cid, action):
    device, control, value, name = wanted_of(device, cid, action)
    key = f"{device.id}.{cid}"
    was = None

    def change(values):     # read under the settings' lock, so Undo has what this replaced
        nonlocal was
        was = values.get(key)
        return {key: value}
    mapping.ndsettings.update(mapping.AREA, change)
    now = mapping.actions(device).get(cid, "")
    state, running = states()
    # device_id, control_id: undo's, as the names are the notification's
    return {"device": device.name, "control": control["name"], "device_id": device.id, "control_id": cid, "action": now or "none", "does": does(now, name),
            "state": state.get(device.id, "not known") if running else "Controllers' service isn't running: nothing happens until it is",
            "signal": layouts.topic(device, cid), "was": "default" if was is None else was or "none"}


def restore(device, cid, was):
    device = cli.device_of([device, cid], 1)[0]
    cli.control_of(device, cid)
    mapping.put(device, cid, {"none": "", "default": None}.get(was, was))    # one this version doesn't know goes back too
    return {"control": cid, "action": was}


def main(argv):
    cmd, *args = argv or [""]
    todo = {"list": (listing, (0, 1)), "set": (put, (3, 3)), "restore": (restore, (3, 3)),
            "asks": (asks, (3, 3)), "card": (card, (3, 3))}.get(cmd)
    if not todo or not todo[1][0] <= len(args) <= todo[1][1]:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        got = todo[0](*args)
        print(got if isinstance(got, str) else json.dumps(got, ensure_ascii=False))
        return 0
    except cli.Wrong as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
