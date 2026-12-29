"""The one part that talks to Apple. It runs in the environment of its own that install.py makes, with icloudpd's library, and is
asked over its stdin and answers on its stdout, a JSON line each (remote.py). iCloud is only read: no request here changes anything.

  apple.py signin SESSION     {"account", "password"}, then {"code"} or {"sms": a phone's id, or null}; the session goes to SESSION
  apple.py serve SESSION      {"op": "open"} the libraries, "page" 100 photos by added date, "count", "get" one file of a photo

An answer is {"ok": …}, {"ask": …} or {"error": {"kind", "text"}}. serve has no password, so it can't sign in: a session that Apple no
longer takes ends it. signin sends the password once a run, whatever comes of it: repeated wrong ones lock an Apple account."""
import base64
import ctypes
import errno
import json
import logging
import os
import signal
import sys
import types
from urllib.parse import urlencode, urlsplit

# icloudpd would save the password in the desktop's keyring by this one. An empty one in its place can't
for name in ("keyring", "keyring.errors"):
    sys.modules[name] = types.ModuleType(name)

import requests  # noqa: E402
from pyicloud_ipd import exceptions as wrong  # noqa: E402
from pyicloud_ipd.base import PyiCloudService  # noqa: E402
from pyicloud_ipd.services.photos import PhotoAlbum  # noqa: E402

LIST, COUNT = "CPLAssetAndMasterByAddedDate", "CPLAssetByAddedDate"        # the newest first with ASCENDING (#6222)
PAGE = 100              # photos: what icloudpd asks for at a time too
CODES = 3               # wrong codes before it gives up: Apple stops taking them soon after
WAIT = 900              # s signin waits for the user, as it holds the lock the timer's fetch needs (cmds.WAIT)
EXPIRED = {"401", "403", "421", "450"}
SLOWER = "iCloud asks to slow down."
MOVIE = ("movie", "mpeg", "video", "avi", "3gpp")


class Told(Exception):
    """What ends a request, in words the user can be shown: none of Apple's own that could have the account in them"""

    def __init__(self, kind, text):
        super().__init__(text)
        self.kind = kind


# ── What Apple says ──

def told(e):
    """An exception as a Told"""
    if isinstance(e, Told):
        return e
    if isinstance(e, wrong.PyiCloud2SARequiredException):
        return Told("signin", "Apple asks to sign in again.")
    if isinstance(e, (wrong.PyiCloudServiceUnavailableException, wrong.PyiCloudConnectionErrorException, requests.RequestException)):
        return Told("network", "iCloud can't be reached.")
    if isinstance(e, wrong.PyiCloudFailedLoginException):
        return Told("signin", "Apple asks to sign in again.")
    code = str(getattr(e, "code", None) or "")
    if isinstance(e, wrong.PyiCloudServiceNotActivatedException):
        return Told("denied", "This account has no iCloud Photos that can be read. Is it on (iPhone: Settings › your name › iCloud › Photos)?")
    if code in EXPIRED:
        return Told("signin", "Apple asks to sign in again.")
    if code == "429":
        return Told("apple", SLOWER)
    if code == "ACCESS_DENIED":
        return Told("denied", "Apple doesn't let the photos be read. Is Access iCloud Data on the Web on (iPhone: Settings › your name › iCloud)? "
                    "With Advanced Data Protection it hasn't been tried. If it has worked before, Apple may only be slowing it down.")
    if isinstance(e, OSError):
        return Told("full" if e.errno in (errno.ENOSPC, errno.EDQUOT) else "failed", os.strerror(e.errno) if e.errno else type(e).__name__)
    return Told("apple", f"iCloud answered with an error ({plain(code) or type(e).__name__}).")


def plain(text):
    return "".join(c for c in str(text) if c.isalnum() or c in "_-")[:40]


def refused(e):
    """Why a sign-in didn't go through"""
    inner = next((a for a in e.args if isinstance(a, wrong.PyiCloudAPIResponseException)), None)
    code = str(inner.code) if inner else ""
    if str(e.args[0] if e.args else "").startswith("Invalid email/password"):
        if code == "403":
            return Told("refused", "Apple doesn't let this account sign in now: it may be locked. Look at iforgot.apple.com before trying again.")
        return Told("password", "The Apple account or its password is wrong.")
    return Told("refused", f"Apple didn't take the sign-in{f' ({plain(code)})' if code else ''}. Try again in an hour: many tries in a row can lock the account.")


# ── The service ──

class Session(PyiCloudService):
    """The saved session, and no way to make another: with no password to give, one that is no longer valid is an error"""

    def __init__(self, account, folder):
        super().__init__("com", account, lambda: None, cookie_directory=folder)
        if self.requires_2fa or self.requires_2sa:
            raise Told("signin", "Apple asks to sign in again.")

    def _validate_token(self):
        # icloudpd takes any error here for a session that has ended, and one of Apple's servers in trouble too: the user would be
        # asked to sign in for nothing
        try:
            return super()._validate_token()
        except wrong.PyiCloudAPIResponseException as e:
            code = str(e.code or "")
            if code == "429" or len(code) == 3 and code.startswith("5"):
                raise Told("apple", f"iCloud answered with an error ({code}). If this goes on, sign in again.") from None
            raise

    def _authenticate_srp(self, password):
        raise Told("signin", "Apple asks to sign in again.")        # never come to: a fetch doesn't sign in


class SignIn(PyiCloudService):
    def __init__(self, account, password, folder):
        self.tried = False
        super().__init__("com", account, lambda: password, cookie_directory=folder)

    def _authenticate_srp(self, password):
        if self.tried:
            raise Told("refused", "Apple didn't take the sign-in.")
        self.tried = True
        # Apple's sign-in page first, as a browser does: without its session signin/init was refused (-900007, icloudpd #1499, #6222)
        h = self._get_auth_headers()
        state = h["X-Apple-OAuth-State"]
        self.session.get(f"{self.AUTH_ENDPOINT}/authorize/signin", params={
            "frame_id": state, "skVersion": "7", "iframeid": state, "client_id": h["X-Apple-Widget-Key"],
            "response_type": h["X-Apple-OAuth-Response-Type"], "redirect_uri": h["X-Apple-OAuth-Redirect-URI"],
            "response_mode": h["X-Apple-OAuth-Response-Mode"], "state": state, "authVersion": "latest"}).raise_for_status()
        super()._authenticate_srp(password)


# ── Signing in ──

def signin(folder, read, say):
    given = read()
    account, password = str(given.get("account") or "").strip(), given.get("password")
    if not account or not password:
        raise Told("password", "An Apple account and its password are needed.")
    try:
        api = SignIn(account, password, folder)
        if api.requires_2sa:
            confirm(api, read, say)
        if api.requires_2sa:
            raise Told("refused", "Apple didn't trust the session, so it wasn't kept. Try again.")
    except wrong.PyiCloudFailedLoginException as e:
        raise refused(e) from None
    with open(os.path.join(folder, "account"), "w", encoding="utf-8") as f:
        f.write(account)
    say({"ok": {"account": account}})


def confirm(api, read, say):
    """The code Apple shows on the user's devices, or sends to a phone"""
    if not api.requires_2fa:
        raise Told("refused", "Apple asks this account for a confirmation that Photos can't give: it needs two-factor authentication and an Apple device.")
    phones = {p.id: p.obfuscated_number for p in api.get_trusted_phone_numbers()}
    if not phones and api.get_security_key_challenge():
        raise Told("refused", "This account signs in with security keys, which Photos can't use.")
    sent, sms, bad = api.trigger_push_notification(), None, 0
    while True:
        say({"ask": {"what": "code", "phones": [{"id": i, "number": n} for i, n in phones.items()], "sent": sent, "sms": sms, "wrong": bad > 0}})
        given = read()
        if "sms" in given:          # null: on the devices after all
            to = given["sms"]
            sent = to in phones and api.send_2fa_code_sms(to) if to is not None else api.trigger_push_notification()
            if sent:                # else a code goes on counting as what was sent before
                sms = to
            continue
        code = "".join(str(given.get("code") or "").split())
        if not (len(code) == 6 and code.isascii() and code.isdigit()):
            sent = True
            bad += 1
        elif api.validate_2fa_code(code) if sms is None else api.validate_2fa_code_sms(sms, code):
            return
        else:
            bad += 1
        if bad >= CODES:
            raise Told("refused", "The code wasn't right.")


# ── Reading the libraries ──

def value(record, name):
    got = record.get("fields", {}).get(name)
    return got.get("value") if isinstance(got, dict) else None


def filename(master):
    got = value(master, "filenameEnc")
    if not isinstance(got, str):
        return ""
    if master["fields"]["filenameEnc"].get("type") != "STRING":
        got = base64.b64decode(got).decode("utf-8", "replace")
    return got


def resources(asset, master):
    """{part: {size, sum, type, url}} of a photo: what was taken, and as it was edited. iCloud's smaller copies aren't among them:
    of a Live Photo that was edited icloudpd gives one of those (resVidMed), and the whole one is resVidCompl (#6222)"""
    def one(record, prefix):
        got = value(record, f"{prefix}Res")
        if isinstance(got, dict) and got.get("downloadURL") and isinstance(got.get("size"), int):
            return {"size": got["size"], "sum": str(got.get("fileChecksum") or ""), "type": str(value(record, f"{prefix}FileType") or ""),
                    "url": got["downloadURL"]}
        return None
    original = one(master, "resOriginal")
    if original and any(w in original["type"] for w in MOVIE):
        out = {"original": original, "edited": one(asset, "resVidFull")}
    else:
        out = {"original": original, "live": one(master, "resOriginalVidCompl"), "raw": one(master, "resOriginalAlt"), "edited": one(asset, "resJPEGFull"),
               "edited_live": one(asset, "resVidCompl") or one(asset, "resVidFull")}
    return {k: v for k, v in out.items() if v}


class Libraries:
    def __init__(self, api):
        self.api, self.photos = api, api.photos
        self.zones = {}         # {name: (its endpoint, its id)}
        self.urls = {}          # {(zone, photo, part): (url, size)} of the last page of each zone: they are good for an hour or so
        self.masters = {}

    def open(self):
        # Not photos.private_libraries: that says there are none when it couldn't ask
        for kind in ("private", "shared"):
            try:
                ids = self.photos._fetch_zone_ids(kind)
            except wrong.PyiCloudAPIResponseException as e:
                if kind == "private" or str(e.code) == "429":
                    raise
                ids = []        # where a library someone else shared with the user is; without one it may not answer at all
            for z in ids:
                if z["zoneName"].startswith(("PrimarySync", "SharedSync-")):
                    self.zones.setdefault(z["zoneName"], (self.photos.get_service_endpoint(kind), z))
        if not self.zones:
            raise Told("denied", "This account has no iCloud Photos library.")
        return {"zones": [{"zone": z, "shared": z.startswith("SharedSync-"), "ready": self.ready(z)} for z in self.zones]}

    def ask(self, zone, path, query):
        endpoint, _ = self.zones[zone]
        return self.api.session.post(f"{endpoint}/{path}?{urlencode(self.photos.params)}", data=json.dumps(query),
                                     headers={"Content-type": "text/plain"}).json()

    def ready(self, zone):
        """Whether iCloud has gone through the library: a new one's list isn't whole before. Asked once, as it may say so for good of one that
        lists well (icloudpd #1387)"""
        try:
            got = self.ask(zone, "records/query", {"query": {"recordType": "CheckIndexingState"}, "zoneID": self.zones[zone][1]})
            return got["records"][0]["fields"]["state"]["value"] == "FINISHED"
        except (wrong.PyiCloudAPIResponseException, KeyError, IndexError, TypeError) as e:
            if told(e).kind == "signin":
                raise
            return False

    def album(self, zone):
        endpoint, id_ = self.zones[zone]
        return PhotoAlbum(self.photos.params, self.api.session, endpoint, "", LIST, COUNT, page_size=PAGE, zone_id=id_)

    def count(self, zone):
        return {"count": len(self.album(zone))}

    def page(self, zone, rank):
        """The photos from the rank'th on, the last added first; none when there are no more"""
        query = self.album(zone)._list_query_gen(rank, LIST)
        query["desiredKeys"] += [f"resVidCompl{x}" for x in ("Width", "Height", "FileType", "Fingerprint", "Res")]
        got = self.ask(zone, "records/query", query)["records"]
        masters = {r["recordName"]: r for r in got if r.get("recordType") == "CPLMaster"}
        before, self.masters[zone] = self.masters.get(zone, {}), masters
        for key in [k for k in self.urls if k[0] == zone]:
            del self.urls[key]
        return {"photos": [self.photo(zone, r, masters, before) for r in got if r.get("recordType") == "CPLAsset"]}

    def photo(self, zone, asset, masters, before):
        ref = (value(asset, "masterRef") or {}).get("recordName")
        master = masters.get(ref) or before.get(ref) or {"fields": {}}      # one that two photos share comes once
        parts = resources(asset, master)
        for part, r in parts.items():
            self.urls[zone, asset["recordName"], part] = r.pop("url"), r["size"]
        return {"id": asset["recordName"], "name": filename(master), "added": value(asset, "addedDate") or 0, "taken": value(asset, "assetDate"),
                "zone_offset": value(asset, "timeZoneOffset"), "hidden": bool(value(asset, "isHidden")), "deleted": bool(value(asset, "isDeleted")),
                "burst": bool(value(asset, "burstId")), "parts": parts}

    def get(self, zone, photo, part, to, say):
        """One file whole to the path to, which mustn't be there"""
        url, size = self.urls[zone, photo, part]
        if urlsplit(url).scheme != "https":
            raise Told("part", "its address in iCloud isn't a safe one")
        try:
            with self.api.session.get(url, stream=True, timeout=60) as r, open(to, "xb", opener=private) as f:
                n = 0
                if r.status_code == 429:        # with an answer in JSON it comes here
                    raise Told("apple", SLOWER)
                if r.status_code != 200:
                    raise Told("part", f"iCloud didn't give it ({r.status_code})")
                for block in r.iter_content(1 << 20):
                    n += len(block)
                    if n > size:
                        break
                    f.write(block)
                    say({"got": n})
                f.flush()
                os.fsync(f.fileno())
        except wrong.PyiCloudAPIResponseException as e:
            if str(e.code) == "429":        # asked to slow down: the next photo would be one request more
                raise told(e) from None
            # an address that has grown old; of the session it says nothing
            raise Told("part", f"iCloud didn't give it ({plain(e.code or '')})") from None
        if n != size:
            raise Told("network", "it didn't come whole")
        return {"bytes": n}


def private(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW, 0o600)


def serve(folder, read, say):
    libraries = None
    while (asked := read()) is not None:
        op = asked.pop("op")
        try:
            if op == "open":
                try:
                    with open(os.path.join(folder, "account"), encoding="utf-8") as f:
                        account = f.read()
                except FileNotFoundError:
                    raise Told("signin", "Not signed in to iCloud.") from None
                libraries = Libraries(Session(account, folder))
                say({"ok": libraries.open()})
            elif op == "get":
                say({"ok": libraries.get(**asked, say=say)})
            else:
                say({"ok": {"page": libraries.page, "count": libraries.count}[op](**asked)})
        except Exception as e:      # whatever the library comes up with: an answer, not a traceback
            fault(e, say)


def fault(e, say):
    e = told(e)
    say({"error": {"kind": e.kind, "text": str(e)}})


def main(what, folder):
    os.umask(0o077)                             # the session's files are the user's alone
    logging.disable(logging.CRITICAL)           # icloudpd's own words, which may have the account in them
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG: it doesn't go on, and write its session, after the one that asked
    # Only answers go to the one that asked: anything a library prints doesn't
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)

    def say(what):
        print(json.dumps(what), file=out, flush=True)

    def read():
        line = sys.stdin.readline()
        return json.loads(line) if line else None

    if what == "serve":
        serve(folder, read, say)
        return
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(WAIT)
    try:
        signin(folder, lambda: read() or sys.exit(1), say)
    except Exception as e:
        fault(e, say)


if __name__ == "__main__":
    main(*sys.argv[1:3])
