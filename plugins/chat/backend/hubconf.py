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

import os
import sys

# Last on the path: Chat's own modules come before Companion's of the same name
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/companion/lib"))
import phones  # noqa: E402

PORT = 6697           # the Hub's soju on the tailnet: tailscale serve's TLS in front of soju's plain loopback port


def folder():
    return os.environ.get("CHAT_HUB_DIR") or os.path.join(
        os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nightdrive", "chat-hub")


def _read(name, default, base=None):
    return phones.read(os.path.join(base or folder(), name), default)


def write(name, data, base=None):
    """name (a path in the folder) written whole, the user's alone; False when it was the same already."""
    return phones.write(os.path.join(base or folder(), name), data)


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


# This computer's push file and its name are Companion's to know (config/companion/lib/phones.py), as the Hub's reminders
# use them too
host = phones.host
companion_push = phones.companion_push


def share_push(state=None, base=None):
    """push/<host>.json brought up to date (phones.share). Called by Chat when it connects and by Companion whenever a
    phone subscribes or goes (config/companion/lib/push.py)."""
    return phones.share(base or folder(), state)
