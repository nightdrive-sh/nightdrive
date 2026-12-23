"""Made-up data for the window's tests and pictures: a Home Assistant that answers from here, and a service's state.
fill(home) writes the first, told(home's runtime folder) the second."""
import json
import sys
from pathlib import Path

THINGS = [("light.study", "Study light", "Study", True, True, 0.64), ("light.living_room", "Living room", "Living room", False, True, 0),
          ("light.floor_lamp", "Floor lamp", "Living room", True, True, 0.45), ("light.shelf", "Shelf strip", "Study", True, True, 0.8),
          ("switch.fan", "Desk fan", "Study", False, False, 0), ("scene.evening", "Evening", "", False, False, 0),
          ("scene.movie", "Movie", "Living room", False, False, 0), ("script.all_off", "All off", "", False, False, 0),
          ("lock.front", "Front door", "Hall", True, False, 0)]
GIVEN = {"knob5": "ha.dim:light.study", "knob6": "ha.dim:light.living_room", "pad9": "ha.toggle:light.study", "pad10": "ha.toggle:light.living_room",
         "pad11": "ha.toggle:light.floor_lamp", "pad12": "ha.toggle:light.shelf", "pad13": "ha.run:scene.evening", "pad14": "ha.run:scene.movie",
         "pad15": "ha.run:script.all_off"}


def fill(home, given=GIVEN):
    home = Path(home)
    settings = home / ".config/nightdrive/settings/controllers.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"launchkey-mk3." + k: v for k, v in given.items()}))
    (home / ".config/nightdrive/home-assistant").write_text("")
    states = [{"id": i, "name": n, "domain": i.split(".")[0], "state": "on" if on else "off", "on": on, "area": a, "fav": False,
               "detail": "", "dimmable": dim, "bright": b} for i, n, a, on, dim, b in THINGS]
    command = home / ".local/bin/home-assistant"
    command.parent.mkdir(parents=True, exist_ok=True)
    command.unlink(missing_ok=True)
    command.write_text("#!/bin/sh\n[ \"$1\" = states ] && cat <<'EOF'\n%s\nEOF\n" % json.dumps(states))
    command.chmod(0o755)


def devices(home, env):
    """The Launchkey and a small device of the tests' own after it, for what needs two"""
    folder = Path(home) / "devices"
    folder.mkdir()
    launchkey = json.loads((Path(__file__).resolve().parent.parent / "devices/launchkey-mk3.json").read_text())
    small = {**launchkey, "id": "small", "name": "Small one", "signal": "small", "drawn": [], "start": {}, "controls": launchkey["controls"][:8]}
    for d in (launchkey, small):
        (folder / (d["id"] + ".json")).write_text(json.dumps(d))
    env["NIGHTDRIVE_CONTROLLERS_DEVICES"] = str(folder)


def told(runtime, state="held", xbox="absent", **more):
    """The service's state file as service.py writes it"""
    runs = {"pad1": ([164, 92, 255], False, "#501 Mail: search by sender", "working"), "pad2": ([255, 140, 30], True, "Notes: tables", "asking"),
            "pad3": ([0, 255, 0], False, "Deck: gapless", "done")}
    pads = {c: {"rgb": rgb, "pulse": pulse, "name": name, "state": s} for c, (rgb, pulse, name, s) in runs.items()}
    pads.update({"pad9": {"rgb": [255, 196, 107]}, "pad11": {"rgb": [143, 183, 255]}, "pad12": {"rgb": [255, 111, 174]}})
    device = {"id": "launchkey-mk3", "name": "Launchkey MK3", "state": state, "owner": "Studio", "runs": {}}
    if state == "held":
        device.update({"levels": {"knob1": 48, "knob2": 70, "knob3": 60, "knob4": 80, "knob5": 64}, "places": {"mod": 20}, "touched": [0, ""],
                       "pads": pads, **more})
    pad = {"id": "xbox", "name": "Xbox controller", "state": xbox, "owner": "A game", "runs": {},
           **({"levels": {}, "places": {}, "touched": [0, ""], "pads": {}} if xbox == "held" else {})}
    path = Path(runtime) / "nightdrive/controllers.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name("controllers.json.new")
    new.write_text(json.dumps({"devices": [device, pad]}))
    new.replace(path)


if __name__ == "__main__":
    fill(sys.argv[1])
