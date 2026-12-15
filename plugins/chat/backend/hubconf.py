"""Chat's files that every computer shares through the Hub (#5164): the Hub's collection `chat`.

The folder (~/.local/share/nightdrive/chat-hub, or $CHAT_HUB_DIR) is synced by the Hub client (config/hub/lib/
chat_rule.py) once it exists, and read on the Hub's machine straight from the Hub's data folder by the notifier
(../hub/notifier.py), which needs no Hub client of its own. Every file is written 0600: they hold passwords and keys.

- hub.json: the Hub's soju ({host, port, user, password}), written by `nightdrive hub setup … chat on`. With it Chat
  connects there instead of to a soju on this computer, on every computer that syncs with the Hub.
- settings.json: what the user chose for every computer ({muted: ["network/#channel"]}: no notifications from those).
- about.json: one's short description, the realname on every network ({about: "…"}, #5220). A file of its own for the
  same reason as servers.json: a mute on one computer and a description on another at once both stay (#5222).
- servers.json: the servers of one's own added in Find a channel › Other networks ({key: {name, host, port, tls, …}},
  #5200): soju on the Hub is on them for every computer, so every computer's Chat knows them by name too. A file of
  its own, not in settings.json: the Hub keeps one whole file of two changed at once, and a mute mustn't cost a server.
- push/<host>.json: this computer's Companion push key and its phones' subscriptions ({key: PEM, subs: {device:
  {endpoint, p256dh, auth, name, at}}}), so the Hub can notify the phone while the computer is off. The relay binds an
  address to the key it was made for (protocol.md › Push), so the Hub signs with this computer's own key.
"""

import json
import os
import re
import socket

PORT = 6697           # the Hub's soju on the tailnet: tailscale serve's TLS in front of soju's plain loopback port


def folder():
    return os.environ.get("CHAT_HUB_DIR") or os.path.join(
        os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nightdrive", "chat-hub")


def _read(name, default, base=None):
    try:
        with open(os.path.join(base or folder(), name)) as f:
            got = json.load(f)
    except (OSError, ValueError):
        return default
    return got if isinstance(got, type(default)) else default


def write(name, data, base=None):
    """name (a path in the folder) written whole, the user's alone; False when it was the same already."""
    path = os.path.join(base or folder(), name)
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    try:
        with open(path) as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)
    return True


def hub(base=None):
    """The Hub's soju, or None without one (Chat uses its own soju on this computer then)."""
    h = _read("hub.json", {}, base)
    if all(isinstance(h.get(k), str) and h[k] for k in ("host", "user", "password")):
        return {**h, "port": int(h.get("port") or PORT)}
    return None


def addr(h):
    """ircclient's address of the Hub's soju: TLS, as the password and the chat cross the tailnet."""
    return f"tls:{h['host']}:{h['port']}"


def muted(base=None):
    return {m.lower() for m in _read("settings.json", {}, base).get("muted", []) if isinstance(m, str)}


def set_muted(key, on, base=None):
    """key: network/target. Returns the muted set as it is now."""
    s = _read("settings.json", {}, base)
    now = {m for m in s.get("muted", []) if isinstance(m, str) and m.lower() != key.lower()}
    if on:
        now.add(key.lower())
    s["muted"] = sorted(now)
    write("settings.json", s, base)
    return set(s["muted"])


def about(base=None):
    """One's own short description (realname.py): "" cleared, None never chosen (a computer new to it leaves the
    networks' as they are, where a clear goes to them all)."""
    got = _read("about.json", {}, base).get("about")
    if got is None:     # one chosen before #5222, still in settings.json until it is changed
        got = _read("settings.json", {}, base).get("about")
    return got if isinstance(got, str) else None


def set_about(text, base=None):
    # "" kept too: cleared, not never chosen. settings.json's old one is left there: rewriting that file here could
    # cost a mute made at once on another computer, and about.json's comes first.
    write("about.json", {"about": text}, base)


def servers(base=None):
    """One's own servers (servers.py), key → the network as networks.json has one; a broken entry left out."""
    got = _read("servers.json", {}, base)
    return {k: {**v, "own": True} for k, v in got.items() if isinstance(k, str) and isinstance(v, dict)
            and isinstance(v.get("host"), str) and isinstance(v.get("port"), int)}


def set_servers(changes, base=None):
    """changes: key → the network, or None to take it out. Read anew first: another computer may have added one."""
    now = _read("servers.json", {}, base)
    for k, v in changes.items():
        if v is None:
            now.pop(k, None)
        else:
            now[k] = {**v, "own": True}
    write("servers.json", now, base)
    return servers(base)


def host():
    """This computer's push file's name: its host name and its machine id's start, as two default installs are both
    "fedora" and would write over each other's file."""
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
        with open(os.path.join(state, "companion-push.json")) as f:
            subs = json.load(f)
    except (OSError, ValueError):
        return None
    return {"key": key, "subs": subs} if isinstance(subs, dict) and subs else None


def share_push(state=None, base=None):
    """push/<host>.json brought up to date: written only when it changed, so a sync isn't started for nothing; gone
    when this computer has no phone left (the Hub's copy goes with the sync, and the Hub stops notifying it). Called
    by Chat when it connects and by Companion whenever a phone subscribes or goes (config/companion/lib/push.py)."""
    p = companion_push(state)
    path = os.path.join(base or folder(), "push", host() + ".json")
    if not p:
        try:
            os.unlink(path)
            return True
        except FileNotFoundError:
            return False
    return write(os.path.join("push", host() + ".json"), p, base)
