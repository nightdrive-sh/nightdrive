"""A computer's own soju moved to the Hub's (#5164), once, without asking: its networks, nicknames, the reserved
names' SASL logins, the channels and the read markers.

Two ways in:
- `hub setup … chat on` from a computer with a soju of its own, while the Hub's soju has nothing yet, copies the
  database whole (../hub/install.py): the history comes too. It leaves the `moved` mark itself.
- Every other computer with a soju of its own: chatd, at its first connection with hub.json there, moves it here over
  IRC. A network the Hub has already (another computer moved it first) only gets the channels and markers it lacks.
  This computer's history isn't moved: soju takes no history from a client. It stays in the old soju.db, which is kept.

The SASL login: soju keeps it but never tells a client, so it comes from names.json, Chat's copy of the passwords it
made (#5158). The network is made disabled, given the login, then enabled, so its first connection logs in.
"""

import json
import os
import time

import ircclient
from soju_service import Soju

MARK = "moved"             # in the local soju's folder: written once moved, with where to
WAIT = float(os.environ.get("CHAT_MOVE_WAIT") or 120)     # a network's first connection on the Hub (EFnet took 46 s)


def needed(home):
    d = os.path.join(home, "soju")
    return os.path.exists(os.path.join(d, "soju.db")) and not os.path.exists(os.path.join(d, MARK))


def mark(home, where):
    d = os.path.join(home, "soju")
    os.makedirs(d, mode=0o700, exist_ok=True)
    with open(os.path.join(d, MARK), "w") as f:
        f.write(f"{where}\n{time.strftime('%Y-%m-%dT%H:%M:%S')}\n")


def serv(conn, text):
    """A BouncerServ command on conn; its answer, or IRCError when it says no."""
    conn.send(f"PRIVMSG BouncerServ :{text}")
    m = conn.until(lambda m: m.command in ("PRIVMSG", "NOTICE") and m.nick.lower() == "bouncerserv")[-1]
    answer = m.params[-1]
    if answer.lower().startswith(("error", "unknown", "usage")) or "failed" in answer.lower():
        raise ircclient.IRCError(f"soju: {answer}")
    return answer


def read_local(soju_addr, user, password):
    """[{attrs, channels: {name: marker}, people: {nick: marker}}] of the soju on this computer."""
    b = ircclient.Bouncer(soju_addr, user, password)
    try:
        nets = b.networks()
    finally:
        b.close()
    out = []
    for n in nets:
        s = ircclient.Session(soju_addr, user, password, n["id"], nick=n.get("nickname"))
        try:
            chans = dict(s.joined)
            people = {}
            for t in s.people():
                try:
                    people[t["target"]] = s.read_marker(t["target"])
                except (ircclient.IRCError, ValueError):
                    people[t["target"]] = ""
        finally:
            s.close()
        out.append({"attrs": n, "channels": chans, "people": people})
    return out


class Partly(Exception):
    """Some networks moved, these didn't: {name: why}."""


def _wait_up(b, name):
    end = time.monotonic() + WAIT
    while time.monotonic() < end:
        n = next((n for n in b.networks() if n.get("name") == name), None)
        if n and n.get("state") == "connected":
            return n
        time.sleep(0.5)
    raise ircclient.IRCError(f"{name} didn't connect on the Hub")


def put(hub_addr, user, password, nets, secrets, failed):
    """nets (read_local's) into the Hub's soju. Returns the networks' names moved; failed gets {name: why}."""
    b = ircclient.Bouncer(hub_addr, user, password)
    moved = []
    try:
        have = {n.get("name"): n for n in b.networks()}
        for net in nets:
            name = net["attrs"].get("name") or net["attrs"].get("host")
            try:
                _put_one(b, hub_addr, user, password, net, name, name in have, secrets)
                moved.append(name)
            except (OSError, ircclient.IRCError) as e:
                # One network the Hub can't reach (a server only this computer sees) mustn't hold the others
                failed[name] = str(e)
    finally:
        b.close()
    return moved


def _put_one(b, hub_addr, user, password, net, name, there, secrets):
    a = net["attrs"]
    if not there:
        scheme = "ircs" if a.get("tls", "1") != "0" else "irc+insecure"
        cmd = f"network create -addr {scheme}://{a['host']}:{a.get('port') or 6697} -name {name} -enabled false"
        if a.get("nickname"):
            cmd += f" -nick {a['nickname']}"
        serv(b, cmd)
        login = secrets.get(name)
        if login and login.get("account") and login.get("password"):
            serv(b, f"sasl set-plain -network {name} {login['account']} {login['password']}")
        serv(b, f"network update {name} -enabled true")
    target = _wait_up(b, name)
    s = ircclient.Session(hub_addr, user, password, target["id"], nick=target.get("nickname"))
    try:
        for ch, marker in net["channels"].items():
            try:
                s.join(ch)
            except ircclient.IRCError:
                continue        # gone, or not for us any more: the rest still moves
            if marker:
                s.mark_read(ch, marker)
        for nick, marker in net["people"].items():
            if marker:
                s.mark_read(nick, marker)       # soju keeps a marker for one with no history there yet too
    finally:
        s.close()


def move(home, hub_addr, user, password, tell=print):
    """The soju on this computer into the Hub's, then stopped and marked moved. Returns the networks moved."""
    soju = Soju(home)
    why = soju.missing()
    if why:
        # Nothing read, nothing marked: tried again once soju is here (its database is kept)
        raise RuntimeError(f"its soju can't start here to be read ({why})")
    failed = {}
    try:
        local_user, local_pw = soju.ensure()
        nets = read_local(soju.addr, local_user, local_pw)
        try:
            with open(os.path.join(home, "names.json")) as f:
                secrets = json.load(f)
        except (OSError, ValueError):
            secrets = {}
        if nets:
            tell(f"Moving your channels to the Hub ({len(nets)} network{'s' if len(nets) > 1 else ''})…")
        moved = put(hub_addr, user, password, nets, secrets, failed)
    finally:
        # Never left running beside the Hub's: two bouncers on one network with one name and login collide
        soju.stop()
    mark(home, hub_addr)
    if failed:
        raise Partly(failed)
    return moved
