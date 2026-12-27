"""HTTP for Maps' services (photon.py, nominatim.py, valhalla.py, services.py): a GET that answers JSON, kept on the disk, and never faster than the
service allows. All are free public services: Nominatim's policy asks for a request a second at most, a name in the
User-Agent and that answers are kept (operations.osmfoundation.org/policies/nominatim), Photon's for fair use, and
valhalla.py tells the third's."""
import fcntl
import gzip
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

UA = "NightdriveMaps/0.1 (+https://nightdrive.sh)"      # the app, never who uses it
TIMEOUT = 10            # seconds
LIMIT = 4 * 1024 * 1024
KEEP = 400              # answers on the disk; past it the oldest quarter goes
keeps = True            # off: what is asked has in it where the user's phone is (cli.py --unkept, `unkept` of suggest.py's and chargeplan.py's), and no answer goes to the disk, nor a part of the map read for it


class Error(Exception):
    """What went wrong, in words for the window."""


class Refused(Error):
    """The service answered, and said no to what was asked: asking again gives the same."""


def folder():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/maps"


def _read(path, age):
    try:
        if time.time() - path.stat().st_mtime < age:
            return json.loads(path.read_text())
    except (OSError, ValueError):
        pass
    return None


def _write(path, data):
    if not keeps:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)      # what was searched for is the user's own
        part = path.with_suffix(f".{os.getpid()}")
        part.write_text(json.dumps(data, ensure_ascii=False))
        part.replace(path)
        kept = sorted(path.parent.glob("*.json"), key=lambda p: p.stat().st_mtime)
        for old in kept[:KEEP // 4] if len(kept) > KEEP else []:
            old.unlink(missing_ok=True)
    except OSError:
        pass            # a full disk costs the cache, not the answer


def _turn(host, gap):
    """Waits until `gap` seconds have gone since the last request to host, whichever process made it."""
    path = folder() / f"{hashlib.sha1(host.encode()).hexdigest()[:12]}.turn"
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(path, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            try:
                left = float(f.read()) + gap - time.time()
            except ValueError:
                left = 0
            if 0 < left <= gap:         # more: the clock was turned back
                time.sleep(left)
            f.seek(0)
            f.truncate()
            f.write(str(time.time()))
    except OSError:
        time.sleep(gap)


def _words(refused, error):
    try:
        return refused(json.loads(error.read(LIMIT))) if refused and 400 <= error.code < 500 else None
    except (OSError, ValueError, AttributeError):
        return None


def raw(url, service="map service"):
    """The bytes at an address, or None where there is nothing; the caller keeps what it makes of them."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=TIMEOUT) as r:
            data = r.read(LIMIT)
            return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Error(f"The {service} is busy. Try again in a moment." if e.code == 429 else f"The {service} returned an error ({e.code}).") from e
    except (OSError, EOFError) as e:
        raise Error(f"Can't connect to the {service}.") from e


def get(base, path, params, age, gap=0, service="search service", timeout=TIMEOUT, refused=None, headers=None):
    """The JSON at base/path?params, from the disk when it is younger than `age` seconds. Without a network an older one
    does too. refused(answer) gives the words for what the service says no to, None for the usual ones. headers: more of them, beside the User-Agent."""
    url = f"{base.rstrip('/')}/{path}?{urlencode(params)}"
    kept = folder() / (hashlib.sha1(url.encode()).hexdigest() + ".json")
    data = _read(kept, age)
    if data is not None:
        return data
    if gap:
        _turn(base, gap)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={**(headers or {}), "User-Agent": UA}), timeout=timeout) as r:
            data = json.loads(r.read(LIMIT))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise Error(f"The {service} is busy. Try again in a moment.") from e
        words = _words(refused, e)
        raise Refused(words) if words else Error(f"The {service} returned an error ({e.code}).") from e
    except (OSError, ValueError) as e:
        old = _read(kept, float("inf"))
        if old is not None:
            return old
        raise Error(f"The {service} sent an unexpected answer." if isinstance(e, ValueError) else f"Can't connect to the {service}.") from e
    _write(kept, data)
    return data
