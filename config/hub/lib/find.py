"""Finding a Hub in this person's tailnet (#4331), for `nightdrive hub join` without an address and `hub find`.

Every machine Tailscale knows (`tailscale status --json`: Self and each online Peer, by its MagicDNS name) is asked
for the Hub's Info at https://NAME:8470/v1/info, all at once and with a short timeout, so a tailnet of a dozen
machines takes about as long as its slowest answer. 8470 is install-server.sh's port; a Hub on another port isn't
found and is joined by its address.

Anything that answers there with a server id passes for a Hub, and the Hub gets every app's data, so who owns the
machine matters (#4348): each one found carries its Tailscale owner, and only this person's own machines (theirs, not
tagged, not shared in from another tailnet) are offered by `join` without an address, with No as the default. The
others are listed with their owner and joined only by their address. Two machines answering with the same id are
both listed: one echoing a real Hub's id must not hide it.
"""
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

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


def owner(st, m, me=False):
    """{"owner", "mine", "tagged"} for a machine of the status: its owner's login, and whether it is this person's own
    (this machine, or one of their login's that isn't tagged; a tagged machine belongs to the tailnet, not a person, and
    one shared in from another tailnet has its sharer's login)."""
    users = st.get("User") or {}
    tags = m.get("Tags") or []
    login = (users.get(str(m.get("UserID"))) or {}).get("LoginName") or ""
    if tags:
        login = "tagged " + ", ".join(tags)
    mine = me or (not tags and m.get("UserID") is not None and m.get("UserID") == (st.get("Self") or {}).get("UserID"))
    return {"owner": login or "unknown", "mine": bool(mine), "tagged": bool(tags)}


def machines(st):
    """[(name, host, owner)]: this machine and every online peer with a MagicDNS name, this one first."""
    out = []
    peers = list((st.get("Peer") or {}).values())
    for i, m in enumerate([st.get("Self") or {}] + peers):
        name = (m.get("DNSName") or "").rstrip(".")
        if name and m.get("Online", True) is not False and name not in (o[0] for o in out):
            # The MagicDNS label, not HostName: that is the machine's own name, which may differ from its address's
            out.append((name, name.split(".")[0], owner(st, m, me=i == 0)))
    return out


def owner_of(url):
    """The owner (as owner()) of the tailnet machine a Hub's URL points at, or None when Tailscale doesn't know it (not
    in the tailnet, Tailscale not there)."""
    test = os.environ.get("NIGHTDRIVE_HUB_FIND_URLS")
    by_url = {v.rstrip("/"): k for k, v in json.loads(test).items()} if test else {}
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    try:
        ms = machines(tailscale_status())
    except (NotReady, OSError, subprocess.SubprocessError):
        return None
    for name, short, own in ms:
        if by_url.get(url.rstrip("/")) == name or host in (name.lower(), short.lower()):
            return dict(own, host=short)
    return None


def describe(own):
    """"owned by you (me@example.com)" or "owned by bob@example.com, not you"."""
    if own["mine"]:
        return "owned by you (%s)" % own["owner"]
    return "owned by %s, not you" % own["owner"]


def url_for(name):
    # NIGHTDRIVE_HUB_FIND_URLS: the tests' {name: url}, their Hubs serving plain HTTP on 127.0.0.1
    test = os.environ.get("NIGHTDRIVE_HUB_FIND_URLS")
    if test:
        return json.loads(test).get(name, "http://127.0.0.1:9")
    return "https://%s:%d" % (name, PORT)


def probe(name, host, own):
    """{"url", "name", "host", "server", "owner", "mine", "tagged"} when a Hub answers on that machine, else None."""
    url = url_for(name)
    hub = hubclient.Client(url, timeout=TIMEOUT)
    try:
        info = hub.info()
        server = info["server"]
    except (hubclient.Offline, hubclient.HubError, hubclient.ServerChanged, OSError, KeyError, TypeError, ValueError):
        return None
    finally:
        hub.close()
    return dict(own, url=url, name=name, host=host, server=server)


def find():
    """Every Hub in the tailnet, in the order of `machines` (this one first). Two with the same id are both kept, each
    with "same_as": the hosts of the others. Raises NotReady."""
    ms = machines(tailscale_status())
    if not ms:
        return []
    with ThreadPoolExecutor(max_workers=min(WORKERS, len(ms))) as pool:
        found = [h for h in pool.map(lambda m: probe(*m), ms) if h]
    for h in found:
        same = [o["host"] for o in found if o is not h and o["server"] == h["server"]]
        if same:
            h["same_as"] = same
    return found


def line(h):
    """A Hub as the lists show it: its host, address and owner, and the others answering with its id."""
    out = "%s (%s), %s" % (h["host"], h["url"], describe(h))
    if h.get("same_as"):
        out += "; the same id as " + ", ".join(h["same_as"])
    return out


def choose(hubs):
    """Asks which Hub to join: "Join the Hub on X?" for one (No by default), a numbered list for more. Its URL, or
    None."""
    if len(hubs) == 1:
        answer = input("Join the Hub on %s? [y/N] " % line(hubs[0])).strip().lower()
        return hubs[0]["url"] if answer in ("y", "yes") else None
    print("Hubs in your tailnet:")
    for i, h in enumerate(hubs, 1):
        print("  %d  %s" % (i, line(h)))
    answer = input("Which one, 1–%d (Enter: none)? " % len(hubs)).strip()
    if answer.isdigit() and 1 <= int(answer) <= len(hubs):
        return hubs[int(answer) - 1]["url"]
    return None


NONE_FOUND = "No Hub in your tailnet: nightdrive hub setup"
NONE_YOURS = "No Hub of yours in your tailnet: nightdrive hub setup"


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
        print("%s  %s  %s%s" % (h["url"], h["host"], describe(h),
                                "  (the same id as %s)" % ", ".join(h["same_as"]) if h.get("same_as") else ""))
    return 0


def pick():
    """For `join` without an address: the URL to join, or None after saying why (nothing found, nothing chosen)."""
    try:
        hubs = find()
    except NotReady as e:
        print(e, file=sys.stderr)
        return None
    mine = [h for h in hubs if h["mine"]]
    others = [h for h in hubs if not h["mine"]]
    if others:
        # Anyone's machine can answer as a Hub: one that isn't this person's is joined only by its address, on purpose
        print("Not yours, so not offered (join one only if you trust it: nightdrive hub join URL):", file=sys.stderr)
        for h in others:
            print("  " + line(h), file=sys.stderr)
    if not mine:
        print(NONE_FOUND if not hubs else NONE_YOURS, file=sys.stderr)
        return None
    try:
        url = choose(mine)
    except EOFError:
        url = None
    if url is None:
        print("Nothing joined.")
    return url
