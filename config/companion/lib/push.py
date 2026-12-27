"""Companion's notifications on the phone (#4361, plan and contract in #2894's note; protocol.md › Push).

The iPhone app registers with its relay (notify.nightdrive.sh, bound to this computer's VAPID key, which it reads from
GET /api/push) and subscribes here: POST /api/push/subscribe {endpoint, p256dh, auth, device, name}, one subscription
per device (the same device again replaces its own), DELETE {device} to drop it. They are kept in
~/.local/state/nightdrive/companion-push.json, 0600: an address and its keys let anyone who has them notify the phone.

What goes there is pushwatch.py's: only Nightdrive's own (Tasks, Claude, Remind, Forge, a stopped desktop), never another app's (Mail, the
browser: the phone has its own apps for those), Tasks', Claude's and Forge's only while nobody is at the computer (away(): the
screen locked, or no input for a minute, as Ferry's idle), Remind's, the desktop's (ALWAYS) and one asked for on the phone
(askedpush.py: p's `asked`) always, none in Do not disturb. A relay's 404 or 410 drops the subscription.
"""
import json
import os
import re
import threading
import time

import phones
import presence
import webpush
from phones import content  # the plaintext, as the Hub's services send it too

APPS = ("tasks", "claude", "remind", "forge", "desktop")  # the plaintext's `app`: whose notifications may go to the phone at all
ALWAYS = ("remind", "desktop")                 # these go also with someone at the computer: a reminder is for you, wherever
                                               # you are, and the phone may be all you have with you (#4497). A stopped
                                               # desktop can't show it, nor say whether anyone is there (#5968)
IDLE_AFTER = 60                            # seconds without input before the computer counts as idle (Ferry's)
DEVICE = re.compile(r"[A-Za-z0-9-]{1,64}")  # the app's install id (a UUID)
NAME_MAX = 40
KEY_MAX = 200                               # characters of p256dh and auth as base64url (88 and 22 when right)


def store_path():
    """Resolved at each use, so a test's HOME counts"""
    return os.path.expanduser("~/.local/state/nightdrive/companion-push.json")


class Store:
    """The subscriptions, {device: {endpoint, p256dh, auth, name, at, node?}}"""

    def __init__(self, path=None):
        self.path = path
        self.lock = threading.Lock()

    def _path(self):
        return self.path or store_path()

    def read(self):
        try:
            with open(self._path()) as f:
                subs = json.load(f)
        except (OSError, ValueError):
            return {}
        return subs if isinstance(subs, dict) else {}

    def _write(self, subs):
        path = self._path()
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(subs, f, indent=1)
        os.replace(tmp, path)

    def change(self, fn):
        with self.lock:
            subs = self.read()
            fn(subs)
            self._write(subs)
        if self.path is None:
            chat_share()
            remind_share()

    def subscribe(self, body, node=""):
        """POST /api/push/subscribe: a ValueError says what's wrong with it. node: the device's Tailscale node, by which
        its open pages are known (front.py)"""
        if not isinstance(body, dict):
            raise ValueError("The body is {endpoint, p256dh, auth, device, name}")
        device = body.get("device")
        if not isinstance(device, str) or not DEVICE.fullmatch(device):
            raise ValueError("No device")
        endpoint = body.get("endpoint")
        if not webpush.allowed(endpoint):
            raise ValueError("Not the relay's address")
        keys = {}
        for k, size in (("p256dh", 65), ("auth", 16)):
            v = body.get(k)
            try:
                raw = webpush.unb64u(v) if isinstance(v, str) and len(v) <= KEY_MAX else b""
            except ValueError:
                raw = b""
            if len(raw) != size or (k == "p256dh" and raw[0] != 4):
                raise ValueError(f"{k} isn't a key")
            keys[k] = v
        name = body.get("name") if isinstance(body.get("name"), str) else ""
        entry = {"endpoint": endpoint, **keys, "name": name.strip()[:NAME_MAX], "at": int(time.time())}
        if node:
            entry["node"] = node
        self.change(lambda subs: subs.__setitem__(device, entry))

    def unsubscribe(self, body):
        """DELETE /api/push/subscribe: fine also when there was none"""
        device = body.get("device") if isinstance(body, dict) else None
        if not isinstance(device, str) or not DEVICE.fullmatch(device):
            raise ValueError("No device")
        self.change(lambda subs: subs.pop(device, None))

    def drop(self, endpoints):
        """The relay said these are gone (404, 410)"""
        self.change(lambda subs: [subs.pop(d) for d in [d for d, s in subs.items() if s.get("endpoint") in endpoints]])


def api(store, method, body, node=""):
    """GET /api/push and POST / DELETE /api/push/subscribe → (status, answer). store None: no push here (the demo)"""
    if store is None or not webpush.available():     # the demo's, or no python3-cryptography
        return 404, {"error": "This computer has no push (python3-cryptography)"}
    if method == "GET":
        return 200, {"vapid": webpush.b64u(webpush.point(webpush.vapid_key(create=True)))}
    try:
        store.subscribe(body, node) if method == "POST" else store.unsubscribe(body)
    except ValueError as e:
        return 400, {"error": str(e)}
    return 200, {"ok": True}


def away():
    """Nobody at the computer: the screen locked, or no input for IDLE_AFTER seconds (logind's idle hint, as Ferry
    and presence.py read it). A desktop that doesn't say counts as someone there: nothing goes."""
    if presence._locked():
        return True
    s = presence._idle()
    return s is not None and s >= IDLE_AFTER


class Pusher:
    """Sends one notification to every subscribed device, when it may go. away and dnd are callables (the tests' own)."""

    def __init__(self, store, away=away, dnd=lambda: False, send=webpush.send, key=webpush.vapid_key,
                 shown=None):
        self.store, self.away, self.dnd, self.send, self.key = store, away, dnd, send, key
        self.shown = shown or (lambda nodes, keys: set())       # front.Front's: those with one of keys in front

    def why_not(self, p):
        """Why p doesn't go now, or "" when it does"""
        if not isinstance(p, dict) or p.get("app") not in APPS:
            return "not Nightdrive's own"
        if self.dnd():
            return "do not disturb"
        if p["app"] not in ALWAYS and not p.get("asked") and not self.away():
            return "someone is at the computer"
        return ""

    def push(self, p, took_by=None, front=(), still=None):
        """→ how many relays took it; 0 when it didn't go (why_not), with no key or no subscription. p's `skip`: devices
        told already (another computer pushed it, #4981); took_by, a list, gets the devices it reached; front: what shows it
        on a page, and a device with one of those in front gets none (#6092); still(): whether there is still something
        to tell once the pages have been asked, as that takes a while"""
        if self.why_not(p):
            return 0
        subs = self.store.read()
        key = self.key() if subs else None
        if not key:
            return 0
        data, gone, took, skip = content(p), [], 0, set(p.get("skip") or ())
        nodes = {s["node"] for device, s in subs.items() if device not in skip and s.get("node")} if front else ()
        reading = self.shown(nodes, front) if nodes else ()
        if still and not still():
            return 0
        for device, s in subs.items():
            if device in skip or s.get("node") in reading:
                continue
            code = self.send(s, data, key, phones.TTL)
            if code in (404, 410):
                gone.append(s.get("endpoint"))
            elif 200 <= code < 300:
                took += 1
                if took_by is not None:
                    took_by.append(device)
            else:
                print(f"companion: push: the relay answered {code}", flush=True)
        if gone:
            self.store.drop(set(gone))
        return took


def chat_share():
    """The phones as they are now, to the Hub's Chat, which notifies them while this computer is off (#5164): only
    where Chat's shared folder is (Chat on a computer joined to a Hub); its failure is no subscription's."""
    import sys
    backend = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../plugins/chat/backend")
    try:
        sys.path.insert(0, backend)
        import hubconf
        if os.path.isdir(hubconf.folder()):
            hubconf.share_push()
    except Exception as e:      # noqa: BLE001
        print(f"companion: push: Chat's copy: {e}", flush=True)
    finally:
        if backend in sys.path:
            sys.path.remove(backend)


def remind_share():
    """The same to the Hub's reminders (config/signals/remind_hub.py, #5733), where they are on."""
    import sys
    signals = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../signals")
    try:
        sys.path.append(signals)        # last: none of its names hide ours
        import remind_hub
        remind_hub.share_phones()
    except Exception as e:      # noqa: BLE001
        print(f"companion: push: the reminders' copy: {e}", flush=True)
    finally:
        sys.path.remove(signals)
