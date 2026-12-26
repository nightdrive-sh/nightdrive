"""What the network says of the user's phone (#6003), for place_near.py's rules: its address on this network from Tailscale,
whether it answers there, and which network this computer is on.

Tailscale knows the phone by its key, so nobody else's device is taken for it, and no list of the network's devices is
made or needed. A phone it reaches straight at an address on this computer's own network (one without a router between)
is on it. The address and its MAC are then remembered: asking there is one ping, and only the phone itself hears it.
The MAC must match, as the router may give the address to another device once the phone has gone. An iPhone's is made up
for each network but stays the same there; if it changes, Tailscale is asked and tells the new one.

Only commands any user may run: tailscale, ip, ping, in English whatever the desktop's language, as their words are read.
"""
import json
import os
import re
import subprocess

PHONES = ("iOS", "android")       # an iPad calls itself iOS too: the user picks
VIA = re.compile(r"^pong from .* via (?:\[([0-9a-fA-F:]+)\]|([\d.]+)):\d+ in ", re.M)


def run(*argv, timeout=30):
    """The command's output, "" when it couldn't run."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _json(*argv):
    try:
        return json.loads(run(*argv))
    except ValueError:
        return None


def phones(status=None):
    """The user's own phones on Tailscale, by the name `tailscale ping` takes: never another person's of the same tailnet."""
    status = _json("tailscale", "status", "--json") if status is None else status
    if not isinstance(status, dict) or status.get("BackendState") != "Running":
        return []
    me = (status.get("Self") or {}).get("UserID")
    names = {(p.get("DNSName") or "").split(".")[0] for p in (status.get("Peer") or {}).values()
             if me and p.get("UserID") == me and p.get("OS") in PHONES}
    return sorted(names - {""})


def link(ip):
    """The interface on whose own network ip is, "" when it is past a router, or None when that can't be told. From the main
    table and not `route get`: with an exit node Tailscale's own table sends even the home network into its tunnel."""
    rows = _json("ip", "-j", *(["-6"] if ":" in ip else []), "route", "show", "table", "main", "match", ip)
    if not isinstance(rows, list):
        return None
    return next((r["dev"] for r in sorted(rows, key=lambda r: r.get("metric", 0)) if r.get("dev") and not r.get("gateway")
                 and not r.get("via") and r.get("dst") != "default" and not r["dev"].startswith("tailscale")), "")


def mac(ip, dev=None):
    """The MAC that answered for ip, or None."""
    for r in _json("ip", "-j", "neigh", "show", ip, *(["dev", dev] if dev else [])) or []:
        if r.get("lladdr") and "FAILED" not in r.get("state", []):
            return r["lladdr"].lower()
    return None


def ping(ip, known):
    """Whether the device of that MAC answers at ip: up to 4 tries, a second apart, done at the first answer."""
    dev = ip and known and link(ip)
    if not dev:
        return False
    out = run("ping", "-n", "-q", "-c", "1", "-w", "4", "-I", dev, ip, timeout=10)
    return bool(re.search(r"\b[1-9]\d* received", out)) and mac(ip, dev) == known


def ask(phone, tries=8):
    """Where Tailscale reaches the phone: ("here", ip, mac), ("elsewhere", None, None), or (None, None, None) when it
    doesn't answer. A phone at home may first answer through a relay, so it is asked until it answers straight."""
    out = run("tailscale", "ping", "--c", str(tries), "--timeout", "3s", phone, timeout=tries * 4 + 5)
    for m in VIA.finditer(out):
        ip = m.group(1) or m.group(2)
        dev = link(ip)
        if dev:
            return "here", ip, mac(ip, dev)
        if dev is None:
            return None, None, None
    return ("elsewhere" if "pong from " in out else None), None, None


def routers():
    """The MACs of the routers this computer goes out by: which network it is on, on a cable too."""
    found = []
    for r in _json("ip", "-j", "route", "show", "default") or []:
        m = r.get("gateway") and mac(r["gateway"], r.get("dev"))
        if m and m not in found:
            found.append(m)
    return found
