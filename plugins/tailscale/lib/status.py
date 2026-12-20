#!/usr/bin/env python3
"""Tailscale's state for Claude's tailscale_status (mcp.json): tailscale status --json, cut to what answers "is my
phone on Tailscale": this computer's state and each device's name, address, online and when it was last seen.

Devices are named as the top bar menu names them (TailscaleMenu.qml): by their MagicDNS name, the one the admin console
shows, not the OS hostname, which stays old after a rename. Other people's devices on a shared tailnet carry their
owner's name, as the menu groups them."""
import argparse
import json
import subprocess
import sys

TIMEOUT = 15
NEVER = "0001-01-01T00:00:00Z"       # Go's zero time: a device never seen, or one online now


class Trouble(Exception):
    pass


def read():
    try:
        r = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        raise Trouble("Tailscale isn't installed: install the Tailscale plugin (Launcher › Plugins).")
    except subprocess.TimeoutExpired:
        raise Trouble(f"tailscaled didn't answer in {TIMEOUT} s.")
    try:
        return json.loads(r.stdout)
    except ValueError:
        said = (r.stderr or r.stdout).strip().splitlines()
        raise Trouble(f"tailscale status failed: {said[-1] if said else 'no answer'} (is tailscaled running?)")


def name(p):
    return (p.get("DNSName") or "").split(".")[0] or p.get("HostName") or ""


def device(p, owner=None):
    online = bool(p.get("Online"))
    d = {"name": name(p), "dns": (p.get("DNSName") or "").rstrip(".") or None,
         "ip": (p.get("TailscaleIPs") or [None])[0], "os": p.get("OS") or None, "online": online}
    seen = p.get("LastSeen")
    if not online and seen and seen != NEVER:
        d["last_seen"] = seen
    if online and p.get("Active"):
        # A direct connection has an address of its own; else traffic goes through Tailscale's relay (DERP)
        d["connection"] = "direct" if p.get("CurAddr") else f"relay {p.get('Relay') or ''}".strip()
    if p.get("ExitNode"):
        d["exit_node"] = True
    if owner:
        d["owner"] = owner
    return d


def summary(raw, match=None):
    state = raw.get("BackendState") or "Unknown"
    me = raw.get("Self") or {}
    users = raw.get("User") or {}
    devices = []
    for p in (raw.get("Peer") or {}).values():
        owner = None
        if me.get("UserID") and p.get("UserID") and p.get("UserID") != me.get("UserID"):
            u = users.get(str(p["UserID"])) or {}
            owner = u.get("DisplayName") or u.get("LoginName") or "Another user"
        devices.append(device(p, owner))
    devices.sort(key=lambda d: (not d["online"], bool(d.get("owner")), d["name"].lower()))
    if match:
        m = match.lower()
        devices = [d for d in devices if m in d["name"].lower() or m in (d["dns"] or "").lower()]
    out = {"state": state, "connected": state == "Running", "needs_login": state == "NeedsLogin",
           "this_computer": {"name": name(me), "ip": (me.get("TailscaleIPs") or [None])[0],
                             "key_expiry": me.get("KeyExpiry")} if me else None,
           "tailnet": (raw.get("CurrentTailnet") or {}).get("Name"),
           "health": raw.get("Health") or [],
           "exit_node": next((d["name"] for d in devices if d.get("exit_node")), None),
           "online": sum(d["online"] for d in devices), "devices": devices}
    out["line"] = line(out, match)
    return out


def line(s, match):
    if s["needs_login"]:
        return "Tailscale isn't logged in: Log in in its top bar menu."
    if not s["connected"]:
        return f"Tailscale is off on this computer ({s['state']})."
    if match and not s["devices"]:
        return f"No device on the tailnet matches {match}."
    return f"Tailscale is on: {s['online']} of {len(s['devices'])} devices online."


def main(argv=None):
    p = argparse.ArgumentParser(prog="tailscale-status", description=__doc__.splitlines()[0])
    p.add_argument("--name", help="only the devices whose name has this in it")
    a = p.parse_args(argv)
    try:
        raw = read()
    except Trouble as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(summary(raw, a.name), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
