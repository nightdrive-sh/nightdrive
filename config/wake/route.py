"""Where this computer is, for `nightdrive wake` (#4826): on the woken machine's network or not, and whether the
machine answers yet.

A network is known by its default gateway's MAC, as Home Assistant's plugin knows home (plugins/home-assistant/lib/
network.py, whose default_route and gateway_mac this follows; the core doesn't import a plugin): the same router at
home over Wi-Fi or a cable, another anywhere else. A machine learned without one falls back to its subnet.
"""
import ipaddress
import json
import os
import socket
import subprocess
import time

GATEWAY_ENV = "NIGHTDRIVE_WAKE_GATEWAY"   # this computer's gateway MAC ("" none) in place of ip's (the tests)
ADDRS_ENV = "NIGHTDRIVE_WAKE_ADDRS"       # its IPv4 addresses, space-separated, in place of ip's (the tests)
ARP_WAIT = 0.3                            # s for the gateway's MAC to show after a nudge


def _ip_json(*args):
    try:
        out = subprocess.run(["ip", "-j", *args], capture_output=True, text=True, timeout=3).stdout
        data = json.loads(out or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _default_route():
    """(dev, gateway) of the main table's default route with the lowest metric, or None. Tailscale's routes are in a
    table of their own, so an exit node doesn't hide the network."""
    routes = [r for r in _ip_json("route", "show", "default", "table", "main") if r.get("dev") and r.get("gateway")]
    if not routes:
        return None
    r = min(routes, key=lambda r: r.get("metric", 0))
    return r["dev"], r["gateway"]


def _neigh_mac(dev, gw):
    for n in _ip_json("neigh", "show", gw, "dev", dev):
        if n.get("lladdr") and not {"FAILED", "INCOMPLETE"} & set(n.get("state", [])):
            return n["lladdr"].lower()
    return ""


def gateway_mac():
    """This computer's default gateway's MAC now, "" without one."""
    if GATEWAY_ENV in os.environ:
        return os.environ[GATEWAY_ENV].lower()
    route = _default_route()
    if not route:
        return ""
    dev, gw = route
    mac = _neigh_mac(dev, gw)
    if not mac:
        # Aged out of the table: one datagram makes the kernel ask for it
        try:
            with socket.socket(socket.AF_INET6 if ":" in gw else socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.sendto(b"", (gw, 9))
        except OSError:
            return ""
        time.sleep(ARP_WAIT)
        mac = _neigh_mac(dev, gw)
    return mac


def local_addrs():
    if ADDRS_ENV in os.environ:
        return os.environ[ADDRS_ENV].split()
    return [a["local"] for link in _ip_json("-4", "addr", "show") for a in link.get("addr_info", [])
            if a.get("scope") == "global" and a.get("local")]


def is_home(machine):
    """True when this computer is on machine's network, so a broadcast from here reaches it."""
    want = (machine.get("gateway_mac") or "").lower()
    if want:
        return gateway_mac() == want
    try:
        net = ipaddress.ip_network(f"{machine['ip']}/{machine['prefix']}", strict=False)
    except (KeyError, ValueError):
        return False
    return any(ipaddress.ip_address(a) in net for a in local_addrs() if a)


def answers(targets, timeout=1.5):
    """True when any of targets, (host, port), takes a TCP connection: its ssh is up, so it is awake."""
    for host, port in targets:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def wait(targets, limit, clock=time.monotonic, sleep=time.sleep):
    """Seconds until targets answer, or None after limit seconds."""
    start = clock()
    while True:
        if answers(targets, timeout=2):
            return round(clock() - start)
        if clock() - start >= limit:
            return None
        sleep(1)
