"""What the window (../app) asks of the command, as JSON: the devices with their drawings and each control's action, and the
things in Home Assistant an action can have. What moves by itself (a turning knob, a run's state) the service tells
in its state file (service.py)."""
import json
import os
import subprocess

import layouts
import levels
import mapping

CONFIG = os.path.expanduser("~/.config/nightdrive/home-assistant")
DOMAINS = {d for a in mapping.ACTIONS.values() for d in a.get("target", ())}
DRAWN = ("id", "name", "type", "for", "group", "x", "y", "w", "h", "print", "light", "springs", "side", "ly", "tint")


def devices(found=None):
    """action: what the control does now ("" for nothing), start: what it came with, own: the user has picked for it; kept: what
    they picked when this version can't do it (a newer one's), for undo to put back as it was"""
    values = mapping.ndsettings.read(mapping.AREA)
    out = []
    for d in found or layouts.load():
        now = mapping.actions(d, values)
        def kept(c):
            v = values.get(f"{d.id}.{c['id']}")
            return {"kept": v} if isinstance(v, str) and v and c["id"] not in now else {}
        controls = [{**{k: c[k] for k in DRAWN if k in c}, "signal": layouts.topic(d, c["id"]), "action": now.get(c["id"], ""),
                     "start": d.start.get(c["id"], ""), "own": f"{d.id}.{c['id']}" in values, **kept(c)} for c in d.controls.values()]
        out.append({"id": d.id, "name": d.name, "icon": d.data["icon"], "owner": d.owner["name"], "w": d.data["w"], "h": d.data["h"],
                    "drawn": d.data.get("drawn", []), "controls": controls, **{k: d.data[k] for k in ("half", "core") if k in d.data}})
    return {"devices": out, "actions": [{"id": k, **a} for k, a in mapping.ACTIONS.items()]}


def things():
    """home: "" when Home Assistant answered, "none" when it isn't set up, else why it didn't. things: what an action's
    target can be; a light that can't be dimmed is one to turn on and off only"""
    if not os.path.exists(CONFIG):
        return {"home": "none", "things": []}
    try:
        r = subprocess.run([levels.Light.command, "states"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        got = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        return {"home": f"Home Assistant: {e}", "things": []}
    if not isinstance(got, list):
        why = (r.stderr.strip().splitlines() or ["no answer"])[-1]
        return {"home": why.removeprefix("home-assistant: "), "things": []}
    out = [{"id": t["id"], "name": t.get("name") or t["id"], "domain": t["domain"], "area": t.get("area") or "", "on": bool(t.get("on")),
            "dim": bool(t.get("dimmable")), "bright": round((t.get("bright") or 0) * 100), "fav": bool(t.get("fav"))}
           for t in got if t.get("domain") in DOMAINS]
    return {"home": "", "things": sorted(out, key=lambda t: (not t["fav"], t["name"].casefold(), t["id"]))}
