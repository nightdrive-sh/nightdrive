"""Maps' settings (the window's ⌘,) for the terminal: the shared settings' area maps (ndsettings.py, docs/sync.md), the way of
travel and the units. The window reads the same (app/Units.qml, shell.qml)."""
import json
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "config/hypr/scripts"
MODES = ("car", "bike", "foot")
PLUGS, POWERS = ("", "ccs", "type2", "chademo"), (0, 50, 150)      # as app/Prefs.qml has them
IMPERIAL = ("us", "uk")         # the regions whose roads are in miles, as app/Units.qml has them


def _read():
    sys.path.append(str(SCRIPTS))
    try:
        import ndsettings
        return ndsettings.read("maps")
    except Exception:           # a setting that can't be read is one not set: the route matters more
        return {}


def mode():
    """The way of travel a route begins with; the window may have it follow the one used last, which here is the car"""
    m = _read().get("mode")
    return m if m in MODES else "car"


def car():
    """The user's electric car with the charge it starts with and the winter's extra (car.py), or None"""
    import car as cars
    return cars.read(_read())


def locate():
    """Whether GeoClue may be asked where this computer is (here.py): None until the user has said"""
    may = _read().get("locate")
    return may if isinstance(may, bool) else None


def imperial():
    """Miles and feet: as chosen, else by Settings › Region"""
    units = _read().get("units")
    if units in ("km", "miles"):
        return units == "miles"
    try:
        loader = SourceFileLoader("nightdrive_region", str(SCRIPTS / "region"))
        sys.dont_write_bytecode = True          # no region.pyc beside the script
        region = module_from_spec(spec_from_loader("nightdrive_region", loader))
        loader.exec_module(region)
        return region.current(region.regions()) in IMPERIAL
    except Exception:
        return False


def shown():
    """What Companion's Maps shows by too (config/companion/lib/mapsview.py): which charging points, the car's plug, miles, and the way of
    travel a route begins with, "" for the one used last"""
    now, own = _read(), car()
    plug, power = now.get("chargerPlug"), now.get("chargerPower")
    return {"power": power if power in POWERS and not isinstance(power, bool) else 0, "plug": plug if plug in PLUGS else "",
            "car": own["plug"] if own else "", "imperial": imperial(), "mode": now.get("mode") if now.get("mode") in MODES else ""}


if __name__ == "__main__":
    print(json.dumps(shown()))
