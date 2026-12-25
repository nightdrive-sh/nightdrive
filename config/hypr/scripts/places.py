"""Places (Dashboard #3275): a name the user gives to one or more Wi-Fi networks (work = "OfficeWiFi"), for reminders and
scheduled commands that wait for arriving at or leaving one. This file holds the places and the Wi-Fi now; the
`places` command beside it is its CLI, and the detection of arriving and leaving builds on it (#3277).

- The file is ~/.config/nightdrive/places.json, {"places": [{"name": "work", "wifi": ["OfficeWiFi"]}]}: the user's own,
  never in the repo, mode 600. It is read as it is and written back keeping what this code doesn't know (a later
  "wired" key, another top-level key), so a newer Nightdrive's fields survive an older one's write.
- A place is known by its SSID, not by NetworkManager's connection uuid: an SSID stays the same over a reinstall and
  on every computer. A spoofed SSID would only fire a reminder in the wrong place, and nothing secret goes with it.
- centre {lat, lon, radius (m)}: the circle in which the user's phone counts as being there (#5790). The phone watches it
  itself and says only that it came or went (place_phone.py), so the centre is the only position kept here. Set from
  the phone, with `places centre`, or by its address in Maps (#5988), which then stays with it as centre.address: as
  private as the centre, and gone with it once the circle moves. A place may have one with no Wi-Fi.
- Names are free text compared without case ("Work" is work), and two places can't share one. One SSID may be in two
  places (eduroam at the office and at the campus, a chain café's network): each place is its own question, "am I
  there?", and both are true there. `add` says which others have it, so a slip is seen.

Imported by `places` and the scripts beside it (sys.path gets this folder, as remind does with timers.py).
"""
import contextlib, fcntl, json, math, os, re, subprocess

KEY = "places"
MAX_NAME = 40             # a word or two: it is said in a sentence ("when I arrive at work") and shown in lists
MAX_SSID = 32             # 802.11's limit, in bytes
MAX_ADDRESS = 200
RADIUS = 150              # m around a centre, unless another is given: a house and its street, a geofence's own error
RADII = (50, 5000)        # m: under it a phone's position isn't sure enough, over it "there" means little
WIFI_ENV = "NIGHTDRIVE_PLACES_WIFI"   # the Wi-Fi now, one SSID a line, in place of nmcli's (the tests, the sandbox)


class PlaceError(Exception):
    """A request that can't be done, said for the user (the command prints it, Claude reads it)."""


def path():
    # Read at each call, not at import: the tests point HOME elsewhere
    return os.path.expanduser("~/.config/nightdrive/places.json")


def _number(v):
    try:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    except OverflowError:       # an integer too big for a float: JSON has them of any length
        return False


def is_centre(c):
    return (isinstance(c, dict) and all(_number(c.get(k)) for k in ("lat", "lon", "radius"))
            and -90 <= c["lat"] <= 90 and -180 <= c["lon"] <= 180 and RADII[0] <= c["radius"] <= RADII[1])


def _clean(rows):
    """The file's rows that are places: a name and a list of SSIDs. Others are dropped, as a hand-edit's slip would
    otherwise stop every command."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and isinstance(r.get("name"), str) and r["name"].strip():
            wifi = r.get("wifi")
            r = dict(r, wifi=[s for s in wifi if isinstance(s, str) and s] if isinstance(wifi, list) else [])
            if "centre" in r and not is_centre(r["centre"]):
                del r["centre"]
            out.append(r)
    return out


def _read_file():
    try:
        with open(path()) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load():
    """The places as a list of {name, wifi, …}; empty when there is no file or it is broken."""
    return _clean(_read_file().get(KEY))


@contextlib.contextmanager
def editing():
    """The places as a list to change in place, under a lock (a command and Claude's tool may land together); written
    back atomically, mode 600, only if it changed. The file's other keys are kept as they were."""
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _read_file()
        rows = _clean(data.get(KEY))
        before = json.dumps(rows)
        yield rows
        if json.dumps(rows) != before:
            data[KEY] = rows
            tmp = p + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.write("\n")
            os.replace(tmp, p)


def same(a, b):
    return a.strip().casefold() == b.strip().casefold()


def find(rows, name):
    """The place called name (any case), or None."""
    return next((r for r in rows if same(r["name"], name)), None)


def check_name(name):
    """name, trimmed, if it can be a place's: else PlaceError. Not starting with - so it never reads as an option."""
    name = (name or "").strip()
    if not name:
        raise PlaceError("A location needs a name, such as work or home.")
    if len(name) > MAX_NAME:
        raise PlaceError(f"A location's name is at most {MAX_NAME} characters.")
    if name.startswith("-") or re.search(r"[\x00-\x1f\x7f]", name):
        raise PlaceError(f"{name!r} can't be a location's name: no control characters, and not starting with -.")
    return name


def check_ssid(ssid):
    if not ssid or len(ssid.encode()) > MAX_SSID or re.search(r"[\x00-\x1f\x7f]", ssid):
        raise PlaceError(f"{ssid!r} isn't a Wi-Fi network's name (SSID: 1–{MAX_SSID} bytes, no control characters).")
    return ssid


def _nmcli_fields(line):
    """nmcli -t's line split on its unescaped colons, with \\: and \\\\ undone (an SSID may hold a colon)."""
    fields, cur, i = [], "", 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur += line[i + 1]
            i += 2
            continue
        if c == ":":
            fields.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    return fields + [cur]


def current_wifi():
    """The SSIDs this computer is connected to now (usually one; none without Wi-Fi). From nmcli's cached scan, no
    rescan: the active network is always in it. WIFI_ENV, when set, is used instead."""
    if WIFI_ENV in os.environ:
        return [s for s in os.environ[WIFI_ENV].splitlines() if s]
    try:
        p = subprocess.run(["nmcli", "-t", "-f", "ACTIVE,SSID", "device", "wifi", "list", "--rescan", "no"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in p.stdout.splitlines():
        f = _nmcli_fields(line)
        if len(f) >= 2 and f[0] == "yes" and f[1] and f[1] not in found:
            found.append(f[1])
    return found


def here(rows, wifi):
    """The places whose networks include one of wifi (the SSIDs now): every one, as one SSID may be in two."""
    return [r for r in rows if set(r["wifi"]) & set(wifi)]


def view(r, wifi, watched=()):
    """A place for the commands' --json and Claude. watched: the names a phone of the user's watches (place_phone).
    Its centre isn't here, as a position is told only where it is asked for (`places list` without --for-claude)."""
    return {"name": r["name"], "wifi": list(r["wifi"]), "here": bool(set(r["wifi"]) & set(wifi)),
            "phone": r["name"] in watched}


def set_centre(rows, name, lat, lon, radius=None, address=None):
    """The circle of the place called name, making the place if there is none; without a radius it keeps the one it
    has, and without an address the one it has where the centre stays. → (place, created)"""
    name = check_name(name)
    place = find(rows, name)
    old = (place or {}).get("centre") or {}
    if radius is None:
        radius = old.get("radius", RADIUS)
    centre = {"lat": lat, "lon": lon, "radius": radius}
    if not is_centre(centre):
        raise PlaceError(f"A centre is a latitude (-90–90), a longitude (-180–180) and a radius of {RADII[0]}–{RADII[1]} m.")
    centre = {"lat": round(lat, 6), "lon": round(lon, 6), "radius": round(radius)}     # 6 decimals: 10 cm
    if address is None and (old.get("lat"), old.get("lon")) == (centre["lat"], centre["lon"]):
        address = address_of(old)
    address = " ".join((address or "").split())[:MAX_ADDRESS]
    if address:
        centre["address"] = address
    created = place is None
    if created:
        place = {"name": name, "wifi": []}
        rows.append(place)
    place["centre"] = centre
    return place, created


def address_of(centre):
    """The address a centre was given by, "" for one set from the phone or by its coordinates"""
    a = (centre or {}).get("address")
    return a if isinstance(a, str) else ""


def clear_centre(rows, name):
    """Takes the circle off a place; the place stays. → the place"""
    place = find(rows, name)
    if place is None:
        raise PlaceError(unknown(rows, name))
    place.pop("centre", None)
    return place


def add(rows, name, ssids):
    """Adds the SSIDs to the place called name, creating it if there is none. → (place, added, created, shared):
    added the SSIDs it didn't have, shared {ssid: [other places that have it]}."""
    name = check_name(name)
    ssids = [check_ssid(s) for s in ssids]
    if not ssids:
        raise PlaceError("No Wi-Fi network to add: this computer isn't on Wi-Fi now. Name the network (SSID).")
    place = find(rows, name)
    created = place is None
    if created:
        place = {"name": name, "wifi": []}
        rows.append(place)
    added = [s for s in dict.fromkeys(ssids) if s not in place["wifi"]]
    place["wifi"] += added
    shared = {s: [r["name"] for r in rows if r is not place and s in r["wifi"]] for s in added}
    return place, added, created, {s: v for s, v in shared.items() if v}


def remove(rows, name):
    """Takes the place called name away. → the place as it was."""
    place = find(rows, name)
    if place is None:
        raise PlaceError(unknown(rows, name))
    rows.remove(place)
    return place


def forget(rows, name, ssid):
    """Takes one network off a place; the place stays, even with none left (it can be given one again). → the place."""
    place = find(rows, name)
    if place is None:
        raise PlaceError(unknown(rows, name))
    if ssid not in place["wifi"]:
        raise PlaceError(f"{place['name']} has no network {ssid!r}: it has {', '.join(place['wifi']) or 'none'}.")
    place["wifi"].remove(ssid)
    return place


def put(rows, name, previous):
    """Sets the place called name back to previous (a place's dict as `snapshot` gave it), or takes it away when
    previous is None: the undo of Claude's add and remove, which restores exactly what was there."""
    place = find(rows, name)
    if previous is None:
        if place is not None:
            rows.remove(place)
        return None
    if not isinstance(previous, dict):
        raise PlaceError("put takes a location as JSON, or null.")
    new = _clean([dict(previous, name=check_name(previous.get("name", name)))])
    if not new:
        raise PlaceError("put takes a location as JSON, or null.")
    if place is None:
        rows.append(new[0])
    else:
        rows[rows.index(place)] = new[0]
    return new[0]


def snapshot(rows, name):
    """{name, previous}: the place's name as stored (or as given, when there is none) and the place as a JSON string,
    "null" for none. What Claude's add and remove keep first, for their undo."""
    place = find(rows, name)
    return {"name": place["name"] if place else name.strip(),
            "previous": json.dumps(place, ensure_ascii=False) if place else "null"}


def unknown(rows, name):
    names = ", ".join(r["name"] for r in rows)
    return (f"No location called {name!r}. " + (f"The locations: {names}. " if names else "There are no locations yet. ")
            + "Add one with: nightdrive places add NAME [SSID…]")
