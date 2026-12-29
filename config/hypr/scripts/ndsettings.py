#!/usr/bin/python3 -I
"""Nightdrive's shared settings (#3358, docs/sync.md): one home, ~/.config/nightdrive/settings/, a JSON file per area
(theme.json, bar.json, app-keys.json …), and one way to read and write them, which `nightdrive sync` carries as it is.

- A file is written the same way every time (keys sorted, two-space indent, a newline at the end), so a change is one
  readable line in sync's history. QML writes the same text (quickshell/NdSettings.qml's canonical()).
- A change is read-modify-write under a lock and lands with a rename, so a reader (Quickshell's FileView, Hyprland's
  Lua) never sees half a file and two of these writers never lose each other's key. QML can't take the lock: it reads
  the file again just before its write, which leaves a window of a few milliseconds (NdSettings.qml).
- This machine's own values (#3360): machines/<machine>/<area>.json, synced with the rest but read only here, wins
  over the shared file key by key (top-level keys; null there: not set on this machine). A write goes to it for a
  key it has, else to the shared file; `override` and `share` make and take back one. <machine> is sync's name for
  this machine, or its hostname before it joined (sync join renames the folder when it takes another name).
- An area's files from before (ndsettings_legacy.py) are moved in the first time the area is read, and by `nightdrive
  update` (`migrate`). Repeatable: a key the new file already has wins, unless the old file is newer than it (the
  code before this wrote it since: the stable channel until the release that brings this), and the old file goes.
  The region's locale.conf stays, as other programs read it (ndsettings_region.py).
- A key that isn't set reads as missing: each program keeps its own defaults and checks the values it reads.

Imported by the scripts beside it (theme; sys.path gets this folder) and config/mcp/status.py; the shell scripts, Lua
and QML run it as a command:

  ndsettings.py path [AREA] [--here]     the folder, an area's file, or this machine's own file of it
  ndsettings.py file NAME                a file in the folder that isn't an area (themes, claude/write.txt): its path,
                                         moved in from where it was before
  ndsettings.py get AREA [KEY]           the area as JSON ({} when empty), or a key's value (a string as it is, else
                                         JSON; nothing and exit 1 when it isn't set)
  ndsettings.py get --shared AREA        the shared values as JSON, without this machine's own
  ndsettings.py set AREA KEY=VALUE…      VALUE as JSON when it is that (80, true, ["a"]), else a string; KEY= unsets
  ndsettings.py override [--no-apply] AREA KEY[=VALUE]…
                                         KEY's value on this machine only (without =VALUE: the one it has now; KEY=:
                                         not set here), then applies the area (as a sync would)
  ndsettings.py share [--no-apply] AREA KEY…
                                         back to the shared value, then applies the area
  ndsettings.py overrides [--json]       this machine's own values
  ndsettings.py machine                  this machine's name (its folder in machines/)
  ndsettings.py migrate [AREA…]          moves the files from before into the folder (all areas without one); prints
                                         each it moved
"""
import contextlib
import copy
import fcntl
import json
import os
import re
import shutil
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # -I leaves the script's folder out
import ndsettings_legacy as legacy  # noqa: E402
import ndsettings_region as nd_region  # noqa: E402

AREA_RE = re.compile(r"^[a-z][a-z0-9-]*$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")     # a machine's name, as sync takes it
PLUGIN_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")               # a plugin's id, as plugin-install.sh takes it
KEEP = object()     # override(): the value the key has now


class SettingsError(Exception):
    """A request that can't be done (an unknown area name, a value that isn't an object), said for the user."""


def home():
    # Read at each call, not at import: the tests point HOME elsewhere
    return os.path.expanduser("~")


def folder():
    return os.path.join(home(), ".config/nightdrive/settings")


def path(area):
    if not AREA_RE.match(area or ""):
        raise SettingsError(f"not an area's name: {area!r}")
    return os.path.join(folder(), f"{area}.json")


def host_name():
    """The hostname as a machine's name: what sync join takes by default (hub's apps.host())."""
    h = os.environ.get("NIGHTDRIVE_HOST") or socket.gethostname().split(".")[0]
    h = re.sub(r"[^A-Za-z0-9_-]", "-", h).strip("-_")[:32]
    return h if NAME_RE.match(h) else "this-machine"


def machine():
    """This machine's name: sync's (hub/lib/settings_rule.machine()), else the hostname."""
    state = os.environ.get("XDG_STATE_HOME") or os.path.join(home(), ".local/state")
    try:
        with open(os.path.join(state, "nightdrive/sync/machine")) as f:
            name = f.read().strip()
    except OSError:
        name = ""
    return name if NAME_RE.match(name) else host_name()


def here_path(area):
    path(area)      # the name's check
    return os.path.join(folder(), "machines", machine(), f"{area}.json")


def dumps(values):
    """The text a file holds: the same for the same values, whoever writes it."""
    return json.dumps(values, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


@contextlib.contextmanager
def _locked():
    # Outside the folder, which is a git repository that syncs: the lock is this machine's own
    lock = os.path.join(home(), ".local/state/nightdrive/settings.lock")
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    with open(lock, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _load(p):
    try:
        with open(p) as f:
            v = json.load(f)
    except (OSError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def _write(p, values):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.tmp{os.getpid()}"
    with open(tmp, "w") as f:
        f.write(dumps(values))
    os.replace(tmp, p)


def merged(shared, here):
    """The values this machine uses: here's keys over shared's, a null there taking the key away."""
    out = dict(shared)
    for k, v in here.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


def _old(area):
    """(file, convert) of the area's files from before, each under ~/.local/state, and under XDG_STATE_HOME too when
    that is set elsewhere (app-keys honoured it)."""
    xdg = os.environ.get("XDG_STATE_HOME")
    out = []
    for f, convert in legacy.LEGACY.get(area, []):
        out.append((os.path.join(home(), f), convert))
        if xdg and f.startswith(legacy.STATE + "/") and os.path.join(home(), legacy.STATE) != os.path.normpath(xdg):
            out.append((os.path.join(xdg, f[len(legacy.STATE) + 1:]), convert))
    return out


def _old_values(file, convert):
    """The keys of a file from before ({} when it is broken: its readers took it as unset too)."""
    try:
        with open(file) as f:
            v = convert(f.read())
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    return v if isinstance(v, dict) else {}


def _seeded():
    # This machine's own state: once its markers are in, they are only the setting's state (never read again here)
    return os.path.join(home(), legacy.PLUGINS_OFF + ".moved")


def _plugins_seed():
    """The plugins turned off here before #3360 (the marker folder), once. Whatever the shared file says: another
    machine's sync may have brought one before this machine's first read."""
    d = os.path.join(home(), legacy.PLUGINS_OFF)
    try:
        return {n: "off" for n in sorted(os.listdir(d)) if PLUGIN_RE.match(n)}
    except OSError:
        return {}


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0


def _migrate_region():
    """The region chosen in locale.conf into the setting (ndsettings_region.py); the file stays. The other way only at
    this machine's first look: a setting another machine's sync brought before this code was here to apply it."""
    found = nd_region.unseen()
    if not found:
        return []
    shared, here = _load(path("region")), _load(here_path("region"))
    now = merged(shared, here).get("region")
    own = "region" in here
    # The latest choice wins, as for the other areas; after the first look an LC_TIME not seen is always it
    late = found.locale and (not found.first or not now
                             or _mtime(found.conf) > _mtime(here_path("region") if own else path("region")))
    take = late and found.region and found.region != now
    if take:
        if own:     # update()'s rule: a key this machine has its own value of stays its own
            _write(here_path("region"), dict(here, region=found.region))
        else:
            _write(path("region"), dict(shared, region=found.region))
    if late or not nd_region.put(now):
        nd_region.mark(found.locale)      # only once the setting holds it
    return [found.conf] if take else []


def _migrate(area):
    """Moves an area's files from before into its file; the caller holds the lock. Returns the files moved."""
    if area == "region":
        return _migrate_region()
    if area == "plugins":
        if os.path.exists(_seeded()):
            return []
        seed = _plugins_seed()
        if seed:
            # This machine's own: off was per machine, and joining sync mustn't turn another machine's plugins off.
            # A value this machine has already wins
            _write(here_path(area), dict(seed, **_load(here_path(area))))
        os.makedirs(os.path.dirname(_seeded()), exist_ok=True)
        with open(_seeded(), "w"):
            pass
        return [os.path.join(home(), legacy.PLUGINS_OFF)] if seed else []
    old = [(file, convert) for file, convert in _old(area) if os.path.lexists(file)]
    if not old:
        return []
    values = _load(path(area))
    try:
        since = os.path.getmtime(path(area))
    except OSError:
        since = None
    for file, convert in old:
        # Written after the area's file: by the code before this one (a switch to the stable channel and back), so
        # it is the user's latest choice
        newer = since is not None and os.path.getmtime(file) > since
        found = _old_values(file, convert)
        if since is not None and found == legacy.SEEDED.get(area):
            continue        # the older code's own default, written as its list had moved away: nobody's choice
        for k, v in found.items():
            if newer or k not in values:
                values[k] = v
    _write(path(area), values)
    # Only once the new file holds them: a failed write above leaves the old files where they were
    for file, _ in old:
        os.remove(file)
    return [file for file, _ in old]


def _move(src, dst):
    """One file from before to its place in the folder: the folder's wins unless the old one is newer."""
    if os.path.exists(dst) and os.path.getmtime(src) <= os.path.getmtime(dst):
        os.remove(src)
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)
    return True


def _move_files(only=None):
    """MOVES: the files and folders that move whole (your themes, Claude's instructions). Returns the old paths moved."""
    moved = []
    for old, new in legacy.MOVES:
        if only and new != only:
            continue
        src, dst = os.path.join(home(), old), os.path.join(folder(), new)
        if os.path.isdir(src) and not os.path.islink(src):
            for name in sorted(os.listdir(src)):
                if os.path.isfile(os.path.join(src, name)) and _move(os.path.join(src, name), os.path.join(dst, name)):
                    moved.append(os.path.join(src, name))
            with contextlib.suppress(OSError):
                os.rmdir(src)
        elif os.path.isfile(src) and _move(src, dst):
            moved.append(src)
    return moved


def migrate(areas=None):
    """Moves the files from before of the areas given (default: all, and the files moved whole) into the folder, which
    it makes too (QML's FileView can't). Returns the files moved."""
    os.makedirs(folder(), exist_ok=True)
    moved = []
    with _locked():
        for area in areas or list(legacy.LEGACY) + ["plugins", "region"]:
            moved += _migrate(area)
        if not areas:
            moved += _move_files()
    return moved


def file(name):
    """A file in the folder that isn't an area's (themes, claude/write.txt), moved in first when it is still where it
    was."""
    if name not in {new for _, new in legacy.MOVES}:
        raise SettingsError(f"not a settings file: {name!r}")
    if os.path.lexists(os.path.join(home(), dict((n, o) for o, n in legacy.MOVES)[name])):
        os.makedirs(folder(), exist_ok=True)
        with _locked():
            _move_files(name)
    return os.path.join(folder(), name)


def _pending(area):
    if area == "region":
        return nd_region.unseen() is not None
    if area == "plugins":
        return not os.path.exists(_seeded())
    return any(os.path.lexists(f) for f, _ in _old(area))


def read(area):
    """The area's values on this machine as a dict ({} when it has none yet or its file is broken)."""
    if _pending(area):
        migrate([area])
    return merged(_load(path(area)), _load(here_path(area)))


def read_shared(area):
    """The area's shared values, without this machine's own."""
    if _pending(area):
        migrate([area])
    return _load(path(area))


def get(area, key, default=None):
    return read(area).get(key, default)


def update(area, changes):
    """Sets the keys of changes, None unsetting one; the other keys stay as they are, a newer Nightdrive's among them.
    A key this machine has its own value of is written there, the rest to the shared file. changes may be a function
    of the values now that returns them, for a change that depends on what is there (theme set's one key of the look),
    read under the same lock. Written only when something changed. Returns the values now."""
    with _locked():
        _migrate(area)
        shared, here = _load(path(area)), _load(here_path(area))
        values = merged(shared, here)
        if callable(changes):
            changes = changes(copy.deepcopy(values))   # a copy: values must stay as read, to tell a change
        s2, h2 = dict(shared), dict(here)
        for k, v in changes.items():
            if k in here:
                h2[k] = v           # None: not set on this machine
            elif v is None:
                s2.pop(k, None)
            else:
                s2[k] = v
        if s2 != shared or not os.path.exists(path(area)):
            _write(path(area), s2)
        if h2 != here:
            _write(here_path(area), h2)
    return merged(s2, h2)


def override(area, changes):
    """This machine's own values of the keys: {key: value, None (not set here) or KEEP (the value it has now)}."""
    with _locked():
        _migrate(area)
        shared, here = _load(path(area)), _load(here_path(area))
        now = merged(shared, here)
        h2 = dict(here)
        for k, v in changes.items():
            h2[k] = now.get(k) if v is KEEP else v
        if h2 != here or not os.path.exists(here_path(area)):
            _write(here_path(area), h2)
    return merged(shared, h2)


def share(area, keys):
    """The keys back to the shared values on this machine. Returns those it had its own values of."""
    with _locked():
        here = _load(here_path(area))
        gone = [k for k in keys if k in here]
        for k in gone:
            del here[k]
        if gone and here:
            _write(here_path(area), here)
        elif gone:
            os.remove(here_path(area))
    return gone


def overrides():
    """{area: {key: value}} of this machine's own values."""
    d = os.path.dirname(here_path("x"))
    out = {}
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if name.endswith(".json") and AREA_RE.match(name[:-5]):
            v = _load(os.path.join(d, name))
            if v:
                out[name[:-5]] = v
    return out


def _parse(value):
    try:
        return json.loads(value)
    except ValueError:
        return value


def _show(v):
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


def _apply(area):
    """What a change of the area does on this machine (theme apply, hyprctl reload …), as a sync's would."""
    import ndsettings_apply
    out = []
    ndsettings_apply.run([f"{area}.json"], out)
    for line in out:
        print(line, file=sys.stderr)


def main(args):
    apply = "--no-apply" not in args[1:2]       # a caller that applies the change itself (nightdrive plugins off --here)
    if args[:1] in (["override"], ["share"]) and not apply:
        args = args[:1] + args[2:]
    if args[:1] == ["path"] and len(args) <= 3:
        rest = [a for a in args[1:] if a != "--here"]
        if len(rest) > 1 or ("--here" in args and not rest):
            raise SettingsError("path [AREA] [--here]")
        print((here_path if "--here" in args else path)(rest[0]) if rest else folder())
    elif args[:1] == ["file"] and len(args) == 2:
        print(file(args[1]))
    elif args[:1] == ["machine"] and len(args) == 1:
        print(machine())
    elif args[:2] == ["get", "--shared"] and len(args) == 3:
        print(dumps(read_shared(args[2])), end="")
    elif args[:1] == ["get"] and len(args) in (2, 3):
        values = read(args[1])
        if len(args) == 2:
            print(dumps(values), end="")
        elif args[2] in values:
            print(_show(values[args[2]]))
        else:
            return 1
    elif args[:1] in (["set"], ["override"]) and len(args) >= 3:
        changes = {}
        for a in args[2:]:
            k, eq, v = a.partition("=")
            if not k or (not eq and args[0] == "set"):
                raise SettingsError(f"KEY=VALUE, not {a!r}")
            changes[k] = KEEP if not eq else _parse(v) if v else None
        if args[0] == "set":
            update(args[1], changes)
        else:
            values = override(args[1], changes)
            for k in changes:
                print(f"{args[1]} › {k}: {_show(values[k]) if k in values else '(not set)'} on {machine()} only")
            if apply:
                _apply(args[1])
    elif args[:1] == ["share"] and len(args) >= 3:
        gone = share(args[1], args[2:])
        values = read(args[1])
        for k in args[2:]:
            now = _show(values[k]) if k in values else "(not set)"
            print(f"{args[1]} › {k}: shared again, {now}" if k in gone else f"{args[1]} › {k}: shared already")
        if gone and apply:
            _apply(args[1])
    elif args[:1] == ["overrides"] and len(args) <= 2:
        o = overrides()
        if args[1:] == ["--json"]:
            print(json.dumps({"machine": machine(), "overrides": o}, ensure_ascii=False))
        elif not o:
            print(f"{machine()} has no values of its own: every setting is the shared one.")
        else:
            for area, values in o.items():
                for k, v in sorted(values.items()):
                    print(f"{area} › {k}: {'(not set)' if v is None else _show(v)}")
    elif args[:1] == ["migrate"]:
        for f in migrate(args[1:] or None):
            # The region's locale.conf and the plugins' markers stay where they are
            print(f"{'read' if os.path.lexists(f) else 'moved'} {f.replace(home(), '~', 1)}")
    else:
        print(__doc__.split("\n\n")[-1], file=sys.stderr, end="")
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SettingsError as e:
        sys.exit(f"ndsettings: {e}")
