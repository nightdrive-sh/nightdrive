#!/usr/bin/env python3
"""A web address a session on another computer asks to open in the browser here (#4644): open_address over the bridge
of remote_calls.py, which names the session's host in NIGHTDRIVE_REMOTE_HOST. `nightdrive windows site|card|open`
(config/hypr/scripts/windows) asks this file then, so the card, the once per site and Access are open_address's own.

Whose address it is decides what happens:
- **One this computer reaches** (a public site, a server on the network) opens as it is, http and https only.
- **localhost, 127.0.0.1, [::1], 0.0.0.0, NAME.localhost** is the host's own, never this computer's: its port is
  brought here over ssh (remote_forward.py) and the browser opens that. What the user allows is `localhost:3000 on
  HOST`, which is no other host's and not this computer's `localhost:3000`.
- **A file** isn't copied here: the answer says to serve its folder on the host and open that address.

A browser reads many spellings as localhost (127.1, 0x7f000001, a full-width l, http:/localhost), so a host that isn't
plain is refused rather than guessed at; and a name that means this computer (localtest.me, a line in /etc/hosts) is
found by looking it up, only once the user has allowed it, as a look-up already tells the name to others.

The forwarded page is opened as http://HOST.localhost:PORT, which browsers take to this computer by themselves: the
address bar says whose page it is, and it neither gets nor sets the cookies of servers on localhost here. A plain
http://localhost:PORT in the page works too while the port is the same as there.
"""

import ipaddress
import re
import socket
from collections import namedtuple

ENV = "NIGHTDRIVE_REMOTE_HOST"
PORTS = {"http": 80, "https": 443}
PLAIN = re.compile(r"(?i)((?:[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?\.)*[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?|\[[0-9a-f:.]+\])"
                   r"(?::(\d{1,5}))?")
LOCAL_NAMES = ("localhost", "localhost.localdomain", "localhost4", "localhost6")
SERVE = ("Serve its folder there on 127.0.0.1, in the background (`python3 -m http.server --bind 127.0.0.1 8000`), and "
         "open http://localhost:8000/ with the page's name after it.")

# name: the host in the address, lower case; own: it is the session's host's localhost; rest: the path and what follows
Address = namedtuple("Address", "scheme name port rest own")


def ip_of(name):
    """The IP a browser reads in a host's name, None for a name: 127.1 and 0x7f000001 are 127.0.0.1 to it, as to
    inet_aton"""
    try:
        if name.startswith("["):
            ip = ipaddress.IPv6Address(name[1:-1])
            return ip.ipv4_mapped or ip
        return ipaddress.IPv4Address(socket.inet_aton(name))
    except (OSError, ValueError):
        return None


def loops(ip):
    """Whether it leads to the computer itself: 0.0.0.0/8 and :: do too, on Linux"""
    return ip.is_loopback or ip.is_unspecified or (ip.version == 4 and int(ip) >> 24 == 0)


def label(host):
    """The host as a name under .localhost: jari@web.example → web-example"""
    return re.sub(r"[^a-z0-9]+", "-", host.rpartition("@")[2].lower()).strip("-")[:63].strip("-") or "remote"


def parse(url, host):
    """The address as a browser reads it, or ValueError with what the session should do instead"""
    scheme, sep, rest = url.partition("://")
    scheme = scheme.lower()
    if url.lower().startswith("mailto:"):
        raise ValueError("A session on another computer opens http and https addresses only: mail_draft makes a draft.")
    if scheme == "file" or url.startswith(("/", "~", "./", "../")):
        raise ValueError(f"That is a file on {host}, which the browser on the user's computer can't read. {SERVE}")
    if not sep or scheme not in PORTS:
        raise ValueError("A session on another computer opens http:// and https:// addresses only. A page that is a "
                         f"file on {host}: {SERVE[0].lower()}{SERVE[1:]}")
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    m = PLAIN.fullmatch(authority)
    if not m or any(c <= " " or c in "\x7f\\" for c in url):
        raise ValueError("Give the address with a plain host, as http://name:port/path: no user@, %, spaces, "
                         "backslashes or letters outside ASCII in the host (an international name as xn--…).")
    name, port = m.group(1).lower(), int(m.group(2) or PORTS[scheme])
    if not 0 < port < 65536:
        raise ValueError(f"There is no port {port}.")
    ip = ip_of(name)
    if name.startswith("[") and ip is None:
        raise ValueError(f"{name} isn't an IPv6 address.")
    own = name in LOCAL_NAMES or name.endswith(".localhost") or bool(ip and loops(ip))
    if own and ip and ip.is_loopback and str(ip) not in ("127.0.0.1", "::1"):
        raise ValueError(f"Only localhost, 127.0.0.1 and [::1] of {host} can be opened, not {ip}: serve it there.")
    return Address(scheme, name, port, rest[len(authority):], own)


def site(url, host, site_here):
    """open_address's asks_if for the session: `site_here` (windows.site) says whether the address may be asked about
    once; for the host's own the key has the host in it"""
    a = parse(url, host)
    if not a.own:
        return site_here(url)
    said = site_here(f"{a.scheme}://localhost:{a.port}{a.rest}")
    return f"first localhost:{a.port} on {host}" if said.startswith("first ") else said


def card(url, host):
    """What the card says above the address: whose session asks, and whose localhost it is"""
    a = parse(url, host)
    rows = {"Asked by": f"A session on {host}"}
    if a.own:
        rows["Opens"] = f"Port {a.port} of {host}, brought here over ssh, until it has been unused for an hour"
    return rows


def here(url, host):
    """(the address the browser opens here, what to tell the session), the host's port forwarded first when it is
    its own; ValueError when it can't be"""
    a = parse(url, host)
    if a.own:
        import remote_forward
        port = remote_forward.open_port(host, a.port)
        # A server may serve by NAME.localhost, so that stays; the rest get the host's name
        name = a.name if a.name.endswith(".localhost") else f"{label(host)}.localhost"
        return f"{a.scheme}://{name}:{port}{a.rest}", (
            f"The user's browser shows {host}'s localhost:{a.port} at {name}:{port}, while the server there runs and "
            "until an hour has passed unused. Give this tool the address you have there, not that one. A server that "
            "refuses the name needs .localhost among its allowed hosts.")
    try:
        found = {i[4][0] for i in socket.getaddrinfo(a.name.strip("[]"), a.port, type=socket.SOCK_STREAM)}
    except socket.gaierror as e:
        if e.errno == socket.EAI_NONAME:
            raise ValueError(f"The user's computer doesn't find {a.name}. If {host} serves it, open it by its "
                             "localhost address.") from None
        found = set()       # no network just now: the browser says so itself
    for ip in found:
        ip = ipaddress.ip_address(ip.partition("%")[0])
        if loops(getattr(ip, "ipv4_mapped", None) or ip):
            raise ValueError(f"On the user's computer {a.name} is that computer itself, not {host}: open it by its "
                             f"localhost address (http://localhost:{a.port}).")
    return url, ""
