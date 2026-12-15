"""A person's short description (#5220): IRC's realname (gecos), what /whois shows under a name.

One's own is a line the user writes once for every network (hubconf's settings.json, so every computer has the same),
sent as the realname: soju keeps it per network and passes it on with SETNAME where the network has it (else soju
connects to that network again to give it). Empty is the nick, as Chat sent before.

Others' come from WHO (asked once per channel or person a connection, when the window shows them), extended-join and
SETNAME, and are shown only when they say something: a realname that is just the nick or the ident (most clients'
default), or a client's placeholder, is hidden.
"""

import re

import hubconf
import ircclient

MAX = 50                # Libera's REALLEN; longer is cut by most networks anyway
# Clients' defaults that tell nothing (HexChat's "realname", a bot framework's "Unknown")
PLACEHOLDERS = {"realname", "real name", "unknown", "user", "username", "nobody", "none", "name", "irc", "anonymous"}
_FORMAT = re.compile(r"\x03(\d{1,2}(,\d{1,2})?)?|[\x02\x0f\x11\x16\x1d\x1e\x1f]")   # mIRC colours and styles


def _key(text):
    """Letters and digits only, lower case: "Aurora_", "~aurora" and "aurora" are one."""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def shown(nick, user, real):
    """What the window shows of someone's realname, or "" when it says nothing beyond their name."""
    real = " ".join(_FORMAT.sub("", real or "").split())
    key = _key(real)
    if not key or real.lower() in PLACEHOLDERS:
        return ""
    if key in (_key(nick), _key(user or "")):
        return ""
    return real


def clean(text):
    """One's own as typed: one line, its spaces collapsed, at most MAX characters."""
    return " ".join(_FORMAT.sub("", str(text or "")).split())[:MAX].strip()


def who_reply(params):
    """A WHO reply's line (352: me channel user host server nick flags :hops realname) → (nick, user, realname)."""
    if len(params) < 8:
        return None
    hops_real = params[-1].split(" ", 1)
    return params[5], params[2], hops_real[1] if len(hops_real) > 1 else ""


# -- the lines (network.Tracked's) and the commands (network.Network's), here to keep network.py small

def tell(sess, got):
    """nick -> realname shown (None: unknown again, they left or the name is someone else's now): kept, and told to
    the window when it changes what it has."""
    new = {n: r for n, r in got.items() if sess.realnames.get(n.lower()) != r}
    if new:
        for n, r in new.items():
            if r is None:
                sess.realnames.pop(n.lower(), None)
            else:
                sess.realnames[n.lower()] = r
        sess.net.emit("realnames", names=new)


def track(sess, m):
    """A line about realnames read on a network's Session: True when it was one."""
    net, c, p = sess.net, m.command, m.params
    if c == "SETNAME" and p:
        if m.nick == sess.nick:
            # soju's on connecting, the echo of one's own, and soju's again after it reconnected to the network:
            # soju 0.11 registers with the realname it had in memory before the SETNAME (backend README), so one
            # that differs is given once more after this line (Network.run)
            net.realname = p[0]
            net.recheck = True
        tell(sess, {m.nick: shown(m.nick, m.user, p[0])})      # one's own row in Users too
    elif c == "352":
        got = who_reply(p)
        if got:
            sess._who_in[got[0]] = shown(*got)
    elif c == "315" and sess._who_in:
        tell(sess, sess._who_in)
        sess._who_in = {}
    elif c == "FAIL" and p[:1] == ["SETNAME"]:
        net.emit("failed", why=f"{net.info.get('name', net.key)} didn't take your description: {p[-1]}")
    else:
        return False
    return True


def who(net, target):
    """Realnames of a channel's people or one person, asked once a connection: the window asks when it shows them
    (the people panel, a name's card), not at every join, so a burst of channels isn't a burst of WHOs. What changes
    later comes by itself (extended-join, SETNAME, NICK, QUIT)."""
    ircclient.check_target(target)
    sess, low = net.sess, target.lower()
    if low in sess.who_asked or not sess.ischannel(target) and low in sess.realnames:
        return
    sess.who_asked.add(low)
    sess.send(f"WHO {target}")


def describe(net, again=False):
    """One's realname on a network made the description chosen (hubconf, every network's): SETNAME, which soju keeps
    for the network and passes on where the network has it, else it connects there again to give it. Cleared is the
    nick; never chosen (a computer new to it, hubconf's None) leaves soju's as it is. again: soju told another than the
    chosen one (track's SETNAME), given once more, not again for a network that answers with it cut (REALLEN)."""
    chosen = hubconf.about()
    wanted = "" if chosen is None else chosen or net.d.nick
    if again:
        if wanted == net.realname:
            net.resent = ""
            return
        if wanted == net.resent:
            return
        net.resent = wanted
    if wanted and wanted != net.realname:
        net.realname = wanted
        net.sess.send(f"SETNAME :{wanted}")


def choose(d, text):
    """One's description changed in the window (chatd's about): kept for every computer, and given to every network."""
    text = clean(text)
    try:
        hubconf.set_about(text)
    except OSError as e:        # the shared folder unwritable: said, and chatd goes on
        d.emit("failed", why=f"Couldn't save your description: {e}")
        return
    d.emit("about", text=text)
    for net in list(d.nets.values()):
        net.do(net.describe)        # one still connecting gets it in its burst as well
