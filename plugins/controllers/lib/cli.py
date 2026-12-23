"""controllers: what the buttons, knobs and pads of your controllers do (README.md).

  controllers                              open the window, or bring it forward (open CONTROL: with that one picked)
  controllers status [--json]              each controller: connected, and who has it
  controllers list [DEVICE] [--json]       the controls, their actions and signals
  controllers actions [--json]             the actions there are
  controllers set [DEVICE] CONTROL ACTION  gives a control an action (knob6 ha.dim:light.study), "none" for none
  controllers reset [DEVICE] CONTROL       the action it came with
  controllers enable, disable              the service on or off
  controllers serve                        the service itself (nightdrive-controllers.service)
  controllers install, uninstall           Controllers among your apps with its service on, or out of them (your actions stay)
  controllers restart, quit, log           the window: after a change to it; close it; its log

  The window's own, JSON: drawing (the devices, their controls and actions), levels (this computer's volumes and
  brightness now), things (what Home Assistant has for an action); restore DEVICE CONTROL ACTION puts back an action
  this version doesn't know
"""
import json
import os
import subprocess
import sys

import layouts
import levels
import mapping
import window

UNIT = "nightdrive-controllers.service"
WORDS = {"absent": "not connected", "waiting": "connected", "unread": "can't be read here (controllers needs MIDI for a Launchkey, python3-evdev for an Xbox controller)", "held": "in use here", "owner": "{owner} has it"}


class Wrong(Exception):
    pass


def device_of(args, rest):
    """The device named first, or the one that has the control; rest: how many arguments come after it"""
    devices = {d.id: d for d in layouts.load()}
    if len(args) > rest:
        name, args = args[0], args[1:]
        if name not in devices:
            raise Wrong(f"no controller {name}: {', '.join(devices)}")
        return devices[name], args
    having = [d for d in devices.values() if args[0] in d.controls]
    if len(having) > 1:
        raise Wrong(f"{args[0]} is on {' and '.join(d.id for d in having)}: name the one before it")
    if not having:
        raise Wrong(f"no controller has {args[0]} (controllers list)")
    return having[0], args


def control_of(device, cid):
    if cid not in device.controls:
        raise Wrong(f"{device.name} has no {cid}: {', '.join(device.controls)}")
    return device.controls[cid]


def status(as_json):
    import service
    try:
        with open(service.state_path() or "", encoding="utf-8") as f:
            got = json.load(f)
        got["running"] = True
    except (OSError, ValueError):
        got = {"running": False, "devices": []}
    if as_json:
        return json.dumps(got, ensure_ascii=False)
    if not got["running"]:
        return "The service isn't running: controllers enable"
    return "\n".join(f"{d['name']}: {WORDS[d['state']].format(**d)}" for d in got["devices"])


def listings(args, as_json):
    """The device named, or every one"""
    found = [d for d in layouts.load() if not args or d.id == args[0]]
    if not found:
        raise Wrong(f"no controller {args[0]}: {', '.join(d.id for d in layouts.load())}")
    if args:
        return listing(found[0], as_json)
    if as_json:
        return json.dumps({"devices": [json.loads(listing(d, True)) for d in found]}, ensure_ascii=False)
    return "\n\n".join(f"{d.name} ({d.id})\n{listing(d, False)}" for d in found)


def listing(device, as_json):
    now = mapping.actions(device)
    rows = [{"id": c["id"], "name": c["name"], "for": c["for"], "action": now.get(c["id"], ""),
             "signal": layouts.topic(device, c["id"])} for c in device.controls.values()]
    if as_json:
        return json.dumps({"device": device.id, "name": device.name, "controls": rows}, ensure_ascii=False)
    return "\n".join(f"{r['id']:<9} {r['action'] or '-':<28} {r['signal']}" for r in rows)


def actions(as_json):
    if as_json:
        return json.dumps({"actions": [{"id": k, **v} for k, v in mapping.ACTIONS.items()]}, ensure_ascii=False)
    return "\n".join(f"{k + (':ENTITY' if 'target' in a else ''):<22} {a['for']:<6} {a['group']}: {a['name']}"
                     for k, a in mapping.ACTIONS.items())


def put(args):
    device, (cid, action) = device_of(args, 2)
    control = control_of(device, cid)
    action = "" if action == "none" else action
    why = action and mapping.problem(control, action)
    if why:
        raise Wrong(why)
    mapping.put(device, cid, action)
    return f"{control['name']}: {action or 'no action'}"


def restore(args):
    device, (cid, action) = device_of(args, 2)
    control = control_of(device, cid)
    mapping.put(device, cid, action)
    return f"{control['name']}: {action}"


def reset(args):
    device, (cid,) = device_of(args, 1)
    control = control_of(device, cid)
    mapping.put(device, cid, None)
    return f"{control['name']}: {mapping.actions(device).get(cid) or 'no action'}"


def switch(on):
    """The unit by its path in this folder, as plugins/README.md has it (disable takes a linked unit's link away)"""
    unit = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "systemd", UNIT)
    return subprocess.run(["systemctl", "--user", *(["enable", "--now", unit] if on else ["disable", "--now", UNIT])]).returncode


def main(argv):
    as_json = "--json" in argv
    cmd, *args = [a for a in argv if a != "--json"] or ["status"]
    want = {"status": (0, 0), "list": (0, 1), "actions": (0, 0), "set": (2, 3), "reset": (1, 2), "restore": (3, 3), "enable": (0, 0),
            "disable": (0, 0), "serve": (0, 0), "drawing": (0, 0), "levels": (0, 0), "things": (0, 0)}.get(cmd)
    if not want or not want[0] <= len(args) <= want[1]:
        asked = cmd in ("help", "-h", "--help")
        print(__doc__.strip(), file=sys.stdout if asked else sys.stderr)
        return 0 if asked else 2
    try:
        if cmd == "serve":
            import service
            return service.main()
        if cmd in ("enable", "disable"):
            return switch(cmd == "enable")
        if cmd in ("drawing", "levels", "things"):
            print(json.dumps({"drawing": window.devices, "levels": levels.now, "things": window.things}[cmd](), ensure_ascii=False))
            return 0
        print({"status": lambda: status(as_json), "list": lambda: listings(args, as_json),
               "actions": lambda: actions(as_json), "set": lambda: put(args), "restore": lambda: restore(args), "reset": lambda: reset(args)}[cmd]())
        return 0
    except Wrong as e:
        print(f"controllers: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
