"""What the user's phone says about places (#5790): what it watches, and that it came to a place or left one. Told by
Companion's server (config/companion/lib/placesapi.py; its protocol.md › Places), or by the Hub's files when the phone
couldn't reach this computer, handed on at its next sync (config/hub/lib/remind_rule.py). `places phone` runs it.

The rules are place_phone.py's, the state place_check.py's, under its lock. A report's signal has the time of the
crossing, not of its coming, so a reminder's "not before" holds for one that came late.

A told crossing the bus didn't take (it starts with the session, and a sync may come before it) isn't done: the state
stays as it was, the Hub's file too, and it is tried at the next sync, or by the phone.

The Hub's file (config/signals/remind_hub.py: the reminders' collection, as their answers) is places/HOST/DEVICE.json,
{device, places: {NAME: {event, made, left?}}}: each place's latest crossing only, written by the phone, taken away here
once done. One there whose crossing came straight too does nothing: its time is no newer (place_phone.report).

Whoever writes in that collection (the Hub, any device that syncs) could write such a file, and an arrival sets off the
user's rules. So each crossing there is signed (mac) with a key this computer gives only to the phone, in GET /api/places;
one that isn't is dropped, and so is one that isn't newer than the last done, whatever became of the phone's list since
(`crossed`): a file kept from before is signed too. Straight from the phone Tailscale has said whose it is, and nothing is signed.
"""
import contextlib, hashlib, hmac, os, re, secrets, sys, time

import place_check
import place_phone
import places

DEVICE = re.compile(r"[A-Za-z0-9_-]{1,64}")      # the install's id, as Companion's push has it (a UUID)
MOST = 100                # places one phone may name
TITLE = 60                # characters of the phone's name


class NoBus(Exception):
    """A crossing to tell, and nobody to tell it to: to be tried again."""


def _device(d):
    if not isinstance(d, str) or not DEVICE.fullmatch(d):
        raise places.PlaceError("device: the phone's id")
    return d


def _when(v):
    return places._number(v) and 0 < v < 1e11


def _known(rows, name):
    place = places.find(rows, name) if isinstance(name, str) else None
    if place is None or not place.get("centre"):
        raise places.PlaceError(f"No place called {str(name)[:places.MAX_NAME]!r} with a circle to watch")
    return place["name"]


def watch(d, now=None, send=None):
    """{device, name, places: [{place, here}]}: what the phone watches from now on, and whether it is there; none: it
    watches no more. → {watching: [names]}. A place that isn't here any more, or has no circle, is left out."""
    now = int(time.time()) if now is None else now
    device, rows, given = _device(d.get("device")), places.load(), d.get("places")
    if not isinstance(given, list) or len(given) > MOST or not all(isinstance(p, dict) for p in given):
        raise places.PlaceError("places: a list of {place, here}")
    found = []
    for p in given:
        place = places.find(rows, p["place"]) if isinstance(p.get("place"), str) else None
        if place is not None and place.get("centre"):
            found.append((place["name"], p.get("here") is True))
    with place_check.locked_state() as state:
        place_phone.watch(state, device, str(d.get("name") or "")[:TITLE], found, now)
        place_check.tell_phone(state, now, send or place_check.to_bus, place_check.bus_started())
    return {"watching": [n for n, _ in found]}


def _newest(state, device, name, made, now):
    """Notes a crossing as done → whether it is newer than the last one. Apart from the phone's own entry, which goes as it
    stops watching; past place_phone.OLD none is told anyway, so none is remembered longer."""
    kept = {k: v for k, v in (state.get("crossed") or {}).items() if now - v <= place_phone.OLD}
    was, kept[f"{device} {name}"] = kept.get(f"{device} {name}", 0), min(made, now)
    kept[f"{device} {name}"] = max(was, kept[f"{device} {name}"])
    state["crossed"] = kept
    return min(made, now) > was


def event(d, now=None, send=None, by_hub=False):
    """{device, place, event: arrive | leave, made, left?}: one crossing. → {place, event, told}: told is false when it
    was known already, or came back too soon to count. by_hub: from the Hub's file, where one done may come again."""
    now = time.time() if now is None else now
    device, what, made = _device(d.get("device")), d.get("event"), d.get("made")
    if what not in ("arrive", "leave"):
        raise places.PlaceError("event: arrive or leave")
    if not _when(made):
        raise places.PlaceError("made: when it happened, in Unix seconds")
    left = d.get("left") if _when(d.get("left")) and d["left"] < made else None
    name = _known(places.load(), d.get("place"))
    send = send or place_check.to_bus
    with place_check.locked_state() as state:
        newest = _newest(state, device, name, made, now)
        told, crossing = (place_phone.report_whole(state, device, name, what, made, now, left)
                          if newest or not by_hub else (False, None))
        if told:
            if send("place." + what, {"place": name, "by": "phone"}, "event", min(made, now)) is False:
                raise NoBus("the signal bus isn't up: not told yet")      # nothing of it is kept: locked_state
        place_check.tell_phone(state, now, send, place_check.bus_started())
    if crossing:            # one from the Hub too: its file goes from there now, maybe before a rule there has had it
        pass_on(name, crossing)
    place_check.log(f"{what} {name} (phone{'' if told else ', not told'})")
    return {"place": name, "event": what, "told": told}


def key_path():
    return os.path.expanduser("~/.local/state/nightdrive/places-phone.key")


def key(make=False):
    """The phone's key, 64 hex digits; None before one was given (make: made now)."""
    try:
        with open(key_path()) as f:
            got = f.read().strip()
        if re.fullmatch(r"[0-9a-f]{64}", got):
            return got
    except (OSError, ValueError):
        pass
    if not make:
        return None
    with place_check.locked_state():        # two requests at once give the same one
        if got := key():
            return got
        got, tmp = secrets.token_hex(32), key_path() + ".tmp"
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(got + "\n")
        os.replace(tmp, key_path())
    return got


def mac(secret, device, place, what, made, left):
    """A crossing's signature (protocol.md › Places): HMAC-SHA256 of its lines, in hex."""
    lines = "\n".join(["nightdrive-place-1", device, place, what, str(made), "" if left is None else str(left)])
    return hmac.new(bytes.fromhex(secret), lines.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()


def signed(r, secret):
    """Whether the phone wrote this crossing of the Hub's file: {device, place, event, made, left?, mac}."""
    made, left, said = r.get("made"), r.get("left"), r.get("mac")
    whole = all(isinstance(v, int) and _when(v) for v in ([made] if left is None else [made, left]))
    return bool(secret) and whole and isinstance(said, str) and isinstance(r.get("event"), str) and hmac.compare_digest(
        said.encode("utf-8", "surrogatepass"), mac(secret, r["device"], r["place"], r["event"], made, left).encode())


def hub_side():
    """config/signals/remind_hub.py: the Hub's folder on this computer."""
    signals = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../signals"))
    if signals not in sys.path:
        sys.path.append(signals)        # last: none of its names hide ours
    import remind_hub
    return remind_hub


def pass_on(name, crossing):
    """One that came here goes on to the Hub, for this computer's rules that run there on the phone's coming and going."""
    try:
        hub_side()
        import rules_hub
        rules_hub.pass_on(name, crossing)
    except Exception as e:      # noqa: BLE001: what is told here must not fail for it
        place_check.log(f"to the Hub: {e!r}")


def from_hub(now=None, send=None):
    """The phones' files the Hub handed on, done in the order they happened, then taken away; what the phone didn't sign
    is dropped. A NoBus leaves the file for the next sync; what was done of it does nothing then. → {events: […]}"""
    hub, done, secret = hub_side(), [], key()
    for device in hub.ids("places"):
        got = hub.phones.read(hub.file("places", device), {}).get("places")
        rows = [dict(v, device=device, place=n) for n, v in got.items() if isinstance(v, dict) and _when(v.get("made"))
                ] if isinstance(got, dict) else []
        for r in sorted(rows, key=lambda r: r["made"]):
            if not signed(r, secret):
                place_check.log("from the Hub: a crossing the phone didn't sign: left out")
                continue
            try:
                done.append(event(r, now, send, by_hub=True))
            except places.PlaceError as e:      # a place removed here since
                place_check.log(f"from the Hub: {e}")
        hub.drop("places", device)
    return {"events": done}


def for_phone():
    """What the phone needs to watch (Companion's GET /api/places): each place and its circle, where this computer's
    file is on the Hub (host, and the Hub's id; null without one), and the key it signs its crossings there with."""
    hub = hub_side()

    def circle(c):          # not its address (centre.address): the phone needs only where it is
        return c and {k: c[k] for k in ("lat", "lon", "radius")}
    return {"host": hub.phones.host(), "hub": hub.hub_id(), "key": key(make=True),
            "places": [{"place": r["name"], "centre": circle(r.get("centre"))} for r in places.load()]}
