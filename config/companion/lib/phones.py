"""The phones to notify, and how one is sent to from another machine than the computer it subscribed on: what Companion's
own push (push.py) shares with the Hub's services, Chat's notifier (plugins/chat/hub/notifier.py, #5164) and the
reminders' (config/hub/rules, #5733).

A computer puts its Companion push key and its phones' subscriptions in the shared folder of each app whose service on
the Hub notifies while the computer is off (share: push/<host>.json, 0600, synced by the Hub client). The relay binds
an address to the key it was made for (protocol.md › Push), so the service signs with that computer's own key. Pushes
sends from there; content is the plaintext, the same whoever sends it.

Standard library alone, but python3-cryptography to send (webpush.py): the Hub's machine has a copy of these two files.
"""
import json
import os
import re
import socket

BODY, TITLE = 300, 120                     # characters: the relay takes ~2800 bytes encrypted (APNs' 4 KB as base64)
TTL = 4 * 3600                             # seconds a relay keeps one for a phone that is off: later it's old news
REMIND_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")      # remind_open.ID
HOST = re.compile(r"[A-Za-z0-9_-]{1,64}")           # host()'s form: a folder's or a file's name in a shared folder


def read(path, default):
    """The JSON at path, or default when it isn't there, can't be read or is of another type."""
    try:
        with open(path) as f:
            got = json.load(f)
    except (OSError, ValueError, RecursionError):       # RecursionError: nested too deep, by whoever syncs the folder
        return default
    return got if isinstance(got, type(default)) else default


def write(path, data):
    """data as JSON written whole to path, the user's alone; False when the file said the same already."""
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    try:
        with open(path) as f:
            if f.read() == text:
                return False
    except (OSError, ValueError):
        pass
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    # Hidden: the Hub client's scan and its watch leave it out
    tmp = os.path.join(os.path.dirname(path), f".{os.path.basename(path)}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", errors="replace") as f:     # a lone surrogate mustn't stop the write
        f.write(text)
    os.replace(tmp, path)
    return True


def host():
    """This computer's name in a shared folder: its host name and its machine id's start, as two default installs are
    both "fedora" and would write over each other's files."""
    name = re.sub(r"[^A-Za-z0-9_-]", "", socket.gethostname().split(".")[0])[:40] or "computer"
    try:
        with open("/etc/machine-id") as f:
            mid = re.sub(r"[^0-9a-f]", "", f.read())[:8]
    except OSError:
        mid = ""
    return f"{name}-{mid}" if mid else name


def companion_push(state=None):
    """This computer's Companion key (PEM text) and subscriptions, or None when it has neither (no Companion)."""
    state = state or os.path.expanduser("~/.local/state/nightdrive")
    try:
        with open(os.path.join(state, "companion-vapid.pem")) as f:
            key = f.read()
    except (OSError, ValueError):
        return None
    subs = read(os.path.join(state, "companion-push.json"), {})
    # node says which of this computer's pages are the phone's (front.py): of no use elsewhere
    subs = {d: {k: v for k, v in s.items() if k != "node"} if isinstance(s, dict) else s for d, s in subs.items()}
    return {"key": key, "subs": subs} if subs else None


def share(folder, state=None):
    """folder/push/<host>.json brought up to date: written only when it changed, so a sync isn't started for nothing;
    gone when this computer has no phone left (the Hub's copy goes with the sync, and its service stops notifying it).
    → whether it changed."""
    p = companion_push(state)
    path = os.path.join(folder, "push", host() + ".json")
    if p:
        return write(path, p)
    try:
        os.unlink(path)
        return True
    except FileNotFoundError:
        return False


def content(p):
    """The plaintext (protocol.md › Push): {title, body, app, task?, open?, remind?, host?}, cut to what the relay
    carries"""
    out = {"title": str(p.get("title") or "Nightdrive")[:TITLE], "body": str(p.get("body") or "")[:BODY],
           "app": p["app"]}
    if isinstance(p.get("task"), int) and p["task"] > 0:
        out["task"] = p["task"]
    if isinstance(p.get("open"), str) and p["open"]:
        out["open"] = p["open"]
    if p["app"] == "remind" and isinstance(p.get("remind"), str) and REMIND_ID.fullmatch(p["remind"]):
        out["remind"] = p["remind"]     # the reminder's id, for the notification's Done and Later (#4498)
        if isinstance(p.get("host"), str) and HOST.fullmatch(p["host"]):
            out["host"] = p["host"]     # whose it is on the Hub, for an answer with that computer off (#5733)
    return json.dumps(out, ensure_ascii=False).encode()


def reminder(rid, text, of=""):
    """A reminder as content's p, from its computer and from the Hub alike. of: its computer's host(), given when the
    Hub takes an answer to it (config/signals/remind_hub.py)."""
    return {"title": "Reminder", "body": text, "app": "remind", "remind": rid, **({"host": of} if of else {})}


class Pushes:
    """Sends from the shared files. files: the push files by host, {host: {"key", "subs"}}, asked for at each use."""

    def __init__(self, files, send=None, ttl=TTL, who="push"):
        self.files, self.send, self.ttl, self.who = files, send, ttl, who
        self.gone = set()       # addresses the relay said are gone: the computer drops its own when the phone tells it
        self._keys = {}

    def devices(self, of=None):
        """{device: (subscription, key PEM)}: of one computer, or of all of them, where a phone subscribed through two
        has its newest subscription (so it gets one notification)."""
        out = {}
        for h, got in sorted(self.files().items()):
            key, subs = got.get("key"), got.get("subs")
            if (of is not None and h != of) or not isinstance(key, str) or not isinstance(subs, dict):
                continue
            for device, s in subs.items():
                if not isinstance(s, dict) or s.get("endpoint") in self.gone:
                    continue
                if device not in out or str(s.get("at", "")) > str(out[device][0].get("at", "")):
                    out[device] = (s, key)
        return out

    def key(self, pem):
        if pem not in self._keys:
            from cryptography.hazmat.primitives import serialization
            self._keys[pem] = serialization.load_pem_private_key(pem.encode(), None)
        return self._keys[pem]

    def push(self, data, of=None):
        """data (the plaintext's bytes) to every device → those whose relay took it."""
        send, took = self.send, []
        if send is None:
            import webpush          # python3-cryptography: without it nothing goes (the setups say so)
            send = webpush.send
        for device, (sub, pem) in self.devices(of).items():
            try:
                code = send(sub, data, self.key(pem), self.ttl)
            except Exception as e:      # noqa: BLE001: one bad key or address mustn't stop the rest
                print(f"{self.who}: {device}: {e}", flush=True)
                continue
            if code in (404, 410):
                self.gone.add(sub.get("endpoint"))
            elif 200 <= code < 300:
                took.append(device)
            else:
                print(f"{self.who}: the relay answered {code}", flush=True)
        return took


def in_folder(folder):
    """Pushes' files from a shared folder on this disk (the Hub's data folder, which Chat's notifier reads)."""
    out = {}
    try:
        names = sorted(os.listdir(os.path.join(folder, "push")))
    except OSError:
        return out
    for n in names:
        if n.endswith(".json"):
            out[n[:-5]] = read(os.path.join(folder, "push", n), {})
    return out
