"""The region's part of ndsettings.py's migration (#6184). Unlike the other areas' files from before, its file stays:
LC_TIME in ~/.config/locale.conf is what other programs, Hyprland and the kit's Regional.qml read. The setting is
region.json ({"region": "fi"}); hypr/scripts/region writes locale.conf from it (`region set`, and `region apply` after
a sync).

So what tells a choice made in locale.conf from one written there from the setting is SEEN: the LC_TIME last taken from
it or written to it here. Another one there now is the user's own (a region chosen before this, by the stable
channel's code since, or by hand) and is taken into the setting, once.
"""
import collections
import contextlib
import importlib.machinery
import importlib.util
import os

SCRIPT = os.path.join(os.path.dirname(os.path.realpath(__file__)), "region")
SEEN = ".local/state/nightdrive/region-seen"      # under HOME, this machine's own
# locale.conf's LC_TIME, its region's id (None: no region has that locale), whether it is the first look here, the file
Found = collections.namedtuple("Found", "locale region first conf")


def _script():
    """hypr/scripts/region, the one reader of locale.conf and regions.json. Loaded anew each time: it takes HOME as it
    is loaded, and the tests change that."""
    loader = importlib.machinery.SourceFileLoader("nightdrive_region", SCRIPT)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def _seen_path():
    return os.path.join(os.path.expanduser("~"), SEEN)


def mark(locale):
    """locale.conf's LC_TIME is accounted for: taken into the setting, or written from it."""
    p = _seen_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.tmp{os.getpid()}"
    with open(tmp, "w") as f:
        f.write(locale + "\n")
    os.replace(tmp, p)


def unseen():
    """What locale.conf has that isn't accounted for: a Found, or None. At this machine's first look also when it has
    no LC_TIME."""
    seen = None
    with contextlib.suppress(OSError, ValueError):
        with open(_seen_path()) as f:
            seen = f.read().strip()
    try:
        region = _script()
        locale = region.conf_time()
        if locale == seen or not locale and seen is not None:
            return None
        table = region.regions()
        rid = region.region_of(locale, table)
    except (OSError, ValueError, KeyError):
        return None     # a file that can't be read: the other areas move all the same, this one the next time
    # region_of answers FALLBACK for a locale none of them has (de_AT): that isn't a choice of ISO
    known = table[rid]["locale"].split(".")[0] == locale.split(".")[0]
    return Found(locale, rid if known else None, seen is None, region.CONF)


def put(rid):
    """locale.conf written from the setting. False when there is nothing to write: no region, or a newer Nightdrive's."""
    region = _script()
    table = region.regions()
    if rid not in table:
        return False
    if region.conf_time().split(".")[0] == table[rid]["locale"].split(".")[0]:
        return False
    region.use(table[rid]["locale"], mark)
    return True
