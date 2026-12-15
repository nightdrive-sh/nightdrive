"""A server of one's own (#5197): a place on no network networks.json knows, typed as host or host:port in Find a
channel › Other networks. Kept in the shared settings.json's "servers" (hubconf.py, #5200: with a Hub every computer
knows it, as soju there is on it for all of them), beside the networks Chat knows, so it comes back at the next start;
soju stays on it as on Libera. ⋯ › Remove on its row in Other networks takes it out, and one whose first connection never
came up goes by itself (a mistyped address). Over TLS only, as every network Chat knows (a server without it is refused by
soju's check of its certificate, and told as a network that didn't come up)."""

import re

PORT = 6697                 # IRC over TLS
_HOST = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*$")


def parse(text):
    """host or host:port (an ircs:// in front left out) → (host, port); ValueError with what is wrong."""
    t = text.strip()
    t = re.sub(r"^ircs?://", "", t, flags=re.I).rstrip("/")
    host, _, port = t.partition(":")
    if not host:
        raise ValueError("Type the server's address, as irc.example.org")
    if not _HOST.match(host):
        raise ValueError(f"{host} isn't a server's address: letters, digits, dots and hyphens, as irc.example.org")
    if port:
        if not port.isdigit() or not 0 < int(port) < 65536:
            raise ValueError(f"{port} isn't a port: a number, as 6697")
        return host.lower(), int(port)
    return host.lower(), PORT


def add(known, host, port, tls=True):
    """The network's key for host:port and, when Chat knows no such network yet (networks.json's or one added before),
    the new one to keep (else None). The key is soju's network name and the window's id, so it is the host, with the port when another
    already has the host."""
    for k, v in known.items():
        if v.get("host", "").lower() == host and int(v.get("port", 0)) == port:
            return k, None
    key = host if host not in known else f"{host}-{port}"
    return key, {"name": host, "host": host, "port": port, "tls": tls, "address": "shown",
                 "reserve": {"how": "unknown"}, "own": True}
