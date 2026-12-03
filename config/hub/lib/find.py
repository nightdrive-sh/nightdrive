"""Finding a Hub in this person's tailnet (#4331), for `nightdrive hub join` without an address and `hub find`.

Every machine Tailscale knows (`tailscale status --json`: Self and each online Peer, by its MagicDNS name) is asked
for the Hub's Info at https://NAME:8470/v1/info, all at once and with a short timeout, so a tailnet of a dozen
machines takes about as long as its slowest answer. 8470 is install-server.sh's port; a Hub on another port isn't
found and is joined by its address.
"""
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402

PORT = 8470
TIMEOUT = 4         # seconds per machine: a Hub answers at once, a machine without one refuses or doesn't answer
WORKERS = 16


class NotReady(Exception):
    """Tailscale isn't there to ask: its message says what to do."""


def tailscale_status():
    """`tailscale status --json` as a dict. Raises NotReady when Tailscale isn't installed, running or logged in."""
    if not shutil.which("tailscale"):
        raise NotReady("Tailscale isn't installed, so there's no tailnet to look in: nightdrive hub setup")
    r = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=15)
    try:
        st = json.loads(r.stdout)
    except ValueError:
        st = None
    if not isinstance(st, dict):
        raise NotReady("Tailscale's service isn't running: sudo systemctl enable --now tailscaled")
    if st.get("BackendState") != "Running":
        raise NotReady("Tailscale isn't logged in here: sudo tailscale up")
    return st


def machines(st):
    """[(name, host)]: this machine and every online peer with a MagicDNS name, this one first."""
    out = []
    peers = list((st.get("Peer") or {}).values())
    for m in [st.get("Self") or {}] + peers:
        name = (m.get("DNSName") or "").rstrip(".")
        if name and m.get("Online", True) is not False and name not in (n for n, _ in out):
            # The MagicDNS label, not HostName: that is the machine's own name, which may differ from its address's
            out.append((name, name.split(".")[0]))
    return out


def url_for(name):
    # NIGHTDRIVE_HUB_FIND_URLS: the tests' {name: url}, their Hubs serving plain HTTP on 127.0.0.1
    test = os.environ.get("NIGHTDRIVE_HUB_FIND_URLS")
    if test:
        return json.loads(test).get(name, "http://127.0.0.1:9")
    return "https://%s:%d" % (name, PORT)


def probe(name, host):
    """{"url", "name", "host", "server"} when a Hub answers on that machine, else None."""
    url = url_for(name)
    hub = hubclient.Client(url, timeout=TIMEOUT)
    try:
        info = hub.info()
        server = info["server"]
    except (hubclient.Offline, hubclient.HubError, hubclient.ServerChanged, OSError, KeyError, TypeError, ValueError):
        return None
    finally:
        hub.close()
    return {"url": url, "name": name, "host": host, "server": server}


def find():
    """The Hubs in the tailnet, in the order of `machines` (this one first), one per Hub. Raises NotReady."""
    ms = machines(tailscale_status())
    if not ms:
        return []
    with ThreadPoolExecutor(max_workers=min(WORKERS, len(ms))) as pool:
        found = [h for h in pool.map(lambda m: probe(*m), ms) if h]
    seen, out = set(), []
    for h in found:
        if h["server"] not in seen:        # the same Hub under two names counts once
            seen.add(h["server"])
            out.append(h)
    return out


def choose(hubs):
    """Asks which Hub to join: "Join the Hub on X?" for one, a numbered list for more. Its URL, or None."""
    if len(hubs) == 1:
        h = hubs[0]
        answer = input("Join the Hub on %s (%s)? [Y/n] " % (h["host"], h["url"])).strip().lower()
        return h["url"] if answer in ("", "y", "yes") else None
    print("Hubs in your tailnet:")
    for i, h in enumerate(hubs, 1):
        print("  %d  %s (%s)" % (i, h["host"], h["url"]))
    answer = input("Which one, 1–%d? " % len(hubs)).strip()
    if answer.isdigit() and 1 <= int(answer) <= len(hubs):
        return hubs[int(answer) - 1]["url"]
    return None


NONE_FOUND = "No Hub in your tailnet: nightdrive hub setup"


def cmd_find(a):
    try:
        hubs = find()
    except NotReady as e:
        print(e, file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(hubs, indent=1))
        return 0
    if not hubs:
        print(NONE_FOUND)
        return 1
    for h in hubs:
        print("%s  %s" % (h["url"], h["host"]))
    return 0


def pick():
    """For `join` without an address: the URL to join, or None after saying why (nothing found, nothing chosen)."""
    try:
        hubs = find()
    except NotReady as e:
        print(e, file=sys.stderr)
        return None
    if not hubs:
        print(NONE_FOUND, file=sys.stderr)
        return None
    try:
        url = choose(hubs)
    except EOFError:
        url = None
    if url is None:
        print("Nothing joined.")
    return url
