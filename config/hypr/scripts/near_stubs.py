"""tailscale, ip and ping for the tests of the phone on the network (place_near_test.py, places_mcp_test.py, #6003): made up,
in a folder of the test's own home that comes first in PATH. Until write() they answer nothing, and no
real one is ever asked.

near.json in the home says how the phone is: {"via": "192.168.7.20" | "DERP(hel)" | null, "mac", "answers": true | false}."""
import json
import os
import stat

MAC, ROUTER = "da:00:00:00:00:01", "60:00:00:00:00:01"

STUB = r'''#!/usr/bin/python3 -I
import json, os, sys
home, name, args = os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.basename(__file__), sys.argv[1:]
try:
    now = json.load(open(home + "/near.json"))
except OSError:
    now = None
with open(home + "/near.asked", "a") as f:
    f.write(" ".join([name, *args]) + "\n")
if now is None:
    sys.exit(1)
peer = lambda n, user, system: {"DNSName": n + ".example.ts.net.", "UserID": user, "OS": system}
if name == "tailscale" and args[0] == "status":
    print(json.dumps({"BackendState": "Running", "Self": {"UserID": 1}, "Peer": {
        "a": peer("iphone", 1, "iOS"), "b": peer("sams-iphone", 2, "iOS"), "c": peer("server", 1, "linux"), "d": peer("ipad", 1, "iOS")}}))
elif name == "tailscale":
    if not now["via"]:
        sys.exit("no reply")
    print("pong from iphone (100.64.0.3) via DERP(hel) in 98ms")
    if not now["via"].startswith("DERP"):
        print("pong from iphone (100.64.0.3) via %s:41641 in 5ms" % now["via"])
elif name == "ping":
    print("1 packets transmitted, " + ("1" if now["answers"] else "0") + " received" if os.environ.get("LC_ALL") == "C" else "1 otettu vastaan")
elif "route" in args and "get" in args:         # an exit node's: everything into the tunnel
    print(json.dumps([{"dst": args[-1], "dev": "tailscale0"}]))
elif "route" in args and "match" in args:
    near = [{"dst": "192.168.7.0/24", "dev": "wl0", "metric": 600}] if args[-1].startswith("192.168.7.") else []
    print(json.dumps([{"dst": "default", "gateway": "192.168.7.1", "dev": "wl0", "metric": 600}, *near]))
elif "route" in args:
    print(json.dumps([{"dst": "default", "gateway": "192.168.7.1", "dev": "wl0"}]))
elif "neigh" in args:
    print(json.dumps([{"dst": args[3], "dev": "wl0", "lladdr": "%s" if args[3] == "192.168.7.1" else now["mac"], "state": ["REACHABLE"]}]))
'''


def path(home):
    """PATH with the stubs first; tailscale is always the stub's."""
    d = os.path.join(home, "stubs")
    if not os.path.isdir(d):
        os.makedirs(d)
        for name in ("tailscale", "ip", "ping"):
            p = os.path.join(d, name)
            with open(p, "w") as f:
                f.write(STUB.replace('"%s" if', f'"{ROUTER}" if'))
            os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
    return d + ":" + os.environ.get("PATH", "/usr/bin:/bin")


def write(home, via="192.168.7.20", mac=MAC, answers=True):
    with open(os.path.join(home, "near.json"), "w") as f:
        json.dump({"via": via, "mac": mac, "answers": answers}, f)
