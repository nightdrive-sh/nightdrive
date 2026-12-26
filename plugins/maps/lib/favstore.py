"""Where Maps' favourites are kept (favourites.py, #5932): a file a place in ~/.local/share/nightdrive/maps, read and written
whole, so that the Hub carries each on its own (config/hub/lib/maps_rule.py, which uses this too: nothing of Maps' own is
imported here).

A file's name comes from the place itself, its id in OpenStreetMap or its point: the same place saved on two computers is
one favourite. Mode 600: it tells where its owner goes.
"""
import contextlib
import fcntl
import hashlib
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

KEY = re.compile(r"[0-9a-f]{16}")       # a file's name too, so nothing else reaches the disk
GLYPH = re.compile(r"[a-z0-9-]{0,60}")
LOCK = ".lock"          # hidden, which the Hub's scan leaves alone
MAX_NAME, MAX_TEXT = 200, 100000
TEXTS = ("note", "id", "kind", "glyph", "brief", "cc")      # what a place may have as text, "" when it has none
LISTS = ("address", "full")


def root():
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local/share")
    return Path(data) / "nightdrive" / "maps"


@contextlib.contextmanager
def locked():
    """Held from a favourite's read to its write, so an edit and a removal at once don't bring it back."""
    root().mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(root() / LOCK, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def key_of(p):
    """The key of a place: by its id in OpenStreetMap, else by its point to a metre (as Lookup.qml's same())"""
    at = p.get("id") or "%.5f,%.5f" % (round(p["lat"], 5) + 0.0, round(p["lng"], 5) + 0.0)     # + 0.0: no -0.00000
    return hashlib.sha256(at.encode("utf-8")).hexdigest()[:16]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def file(key):
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise ValueError(f"{key!r} isn't a favourite's key. See the keys with: maps favourites --json")
    return root() / f"{key}.json"


def number(v, most):
    try:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) <= most
    except OverflowError:       # an integer too big for a float: JSON has them of any length
        return False


def moment(text):
    """When it was changed; None where that isn't a time with its zone"""
    try:
        t = datetime.fromisoformat(text)
        return t.astimezone(timezone.utc) if t.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        return None


def valid(d):
    """Whether d is a favourite the window can show: a name, a point on the earth, and the rest of the kind it should be"""
    if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not 0 < len(d["name"].strip()) <= MAX_NAME:
        return False
    if not isinstance(d.get("key"), str) or not KEY.fullmatch(d["key"]) or not number(d.get("lat"), 90) or not number(d.get("lng"), 180):
        return False
    if not all(isinstance(d.get(k, ""), str) and len(d.get(k, "")) <= MAX_TEXT for k in TEXTS) or not GLYPH.fullmatch(d.get("glyph", "")):
        return False
    if not all(isinstance(d.get(k, []), list) and all(isinstance(s, str) for s in d.get(k, [])) for k in LISTS):
        return False
    box = d.get("box")
    if box is not None and not (isinstance(box, list) and len(box) == 4 and all(number(v, 360) for v in box)):
        return False
    return number(d.get("zoom", 16), 30) and moment(d.get("created")) is not None and moment(d.get("updated")) is not None


def parse(data, key):
    """The favourite in a file's bytes, or None where they aren't the one of that key (cut off, edited by hand)."""
    try:
        d = json.loads(data.decode("utf-8"))
        dump(d).encode("utf-8")     # half a character ("\ud800") reads as JSON but can't be written again
    except (ValueError, RecursionError):
        return None
    return d if valid(d) and d["key"] == key else None


def read(key):
    try:
        return parse(file(key).read_bytes(), key)
    except OSError:
        return None


def dump(d):
    return json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False) + "\n"     # NaN is no JSON to the window


def write(d):
    put(file(d["key"]), dump(d))


def put(path, text):
    """The whole file or none of it: written beside and moved in place. mkstemp makes it mode 600."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def every():
    """All of them, by name. A file that can't be read is left where it is and out of the list."""
    if not root().is_dir():
        return []
    found = (read(p.stem) for p in root().glob("*.json") if KEY.fullmatch(p.stem))
    return sorted((d for d in found if d), key=lambda d: (d["name"].casefold(), d["key"]))


def merge(base, mine, theirs):
    """One favourite of two computers' edits, the same whichever of them asks: a field only one changed since base has that
    one's, one both changed the later's, but two notes are both kept. base None: they never agreed on one. None when the two
    notes are too long for one."""
    older, newer = sorted((mine, theirs), key=lambda d: (moment(d["updated"]), dump(d)))
    out = {}
    for k in {**older, **newer}:
        if k in older and k in newer and older[k] == newer[k]:
            take = newer
        elif base is None:
            take = newer if k in newer and (k != "note" or newer[k]) else older     # a note only one of them has stays
            take = take if k in take else newer
        else:
            take = older if (k in newer) == (k in base) and newer.get(k) == base.get(k) else newer
        if k == "note" and take is newer and older.get(k) and newer.get(k) and (base is None or older[k] != base.get(k)):
            a, b = older[k], newer[k]
            out[k] = b if a in b else a if b in a else f"{a}\n\n{b}"
            if len(out[k]) > MAX_TEXT:
                return None
        elif k in take:
            out[k] = take[k]
    return {**out, "updated": newer["updated"]}
