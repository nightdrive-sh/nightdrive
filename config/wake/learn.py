"""`nightdrive wake learn` (#4826): reads, while the machine is on, the card it wakes by and its network, and checks
that a helper can reach it.

The machine runs REMOTE_SCRIPT (sh, ip, nmcli: Fedora has them; nothing is installed or changed there) and parse()
reads its sections. The card is a physical wired one with an IPv4 address: a Wi-Fi card can't be relied on to wake
(not tried), and the one whose NetworkManager connection has wake-on-lan = magic comes first.

A helper is checked without putting the machine to sleep and without a listener there (its firewall would drop the
packet): the helper nudges the machine's address and reads its own ARP table. When the machine's MAC is there, the two
share one network, and a broadcast from the helper reaches the card.
"""
import ipaddress
import json
import shlex

import remote
from packet import norm_mac
from store import WakeError

REMOTE_SCRIPT = r"""LC_ALL=C; export LC_ALL
echo @@addr; ip -j addr show 2>/dev/null; echo
echo @@route; ip -j route show default table main 2>/dev/null; echo
echo @@neigh; ip -j neigh show 2>/dev/null; echo
echo @@links
for d in /sys/class/net/*; do
  n=${d##*/}; w=0; p=0
  [ -d "$d/wireless" ] && w=1
  [ -e "$d/device" ] && p=1
  printf '%s\t%s\t%s\t%s\n' "$n" "$(cat "$d/type" 2>/dev/null)" "$w" "$p"
done
echo @@wol
nmcli -t -f DEVICE,TYPE,CON-UUID device 2>/dev/null | while IFS=: read -r dev type uuid; do
  [ "$type" = ethernet ] && [ -n "$uuid" ] || continue
  printf '%s\t%s\t%s\n' "$dev" "$uuid" "$(nmcli -g 802-3-ethernet.wake-on-lan connection show "$uuid" 2>/dev/null)"
done
echo @@end
"""

# On the helper, with the machine's IP: its MAC from /proc/net/arp ("" when it isn't there). Flags 0x0 is an entry
# still asking, not an answer.
ARP_CODE = """import socket,sys,time
ip=sys.argv[1]
def look():
    try:
        for l in open('/proc/net/arp').read().splitlines()[1:]:
            f=l.split()
            if len(f)>=4 and f[0]==ip and f[2]!='0x0': return f[3].lower()
    except OSError: pass
    return ''
m=look()
if not m:
    try: socket.socket(socket.AF_INET,socket.SOCK_DGRAM).sendto(b'',(ip,9))
    except OSError: pass
    for i in range(10):
        time.sleep(0.2); m=look()
        if m: break
print(m)
"""
ARPHRD_ETHER = "1"


def _sections(out):
    secs, cur = {}, None
    for line in out.splitlines():
        if line.startswith("@@"):
            cur = line[2:].strip()
            secs[cur] = []
        elif cur:
            secs[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in secs.items()}


def _json(text):
    try:
        data = json.loads(text or "[]")
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def parse(out, iface=None):
    """The machine's wake facts from REMOTE_SCRIPT's output: {iface, mac, ip, prefix, broadcast, gateway_mac,
    connection, wol}. wol is NetworkManager's wake-on-lan value ("" when it can't say). WakeError without a card."""
    s = _sections(out)
    if "end" not in s:
        raise WakeError("The machine's answer was cut short: is it a Linux with sh?")
    links = {}
    for line in s.get("links", "").splitlines():
        f = line.split("\t")
        if len(f) == 4:
            links[f[0]] = {"ether": f[1] == ARPHRD_ETHER, "wireless": f[2] == "1", "physical": f[3] == "1"}
    wol = {}
    for line in s.get("wol", "").splitlines():
        f = line.split("\t")
        if len(f) == 3:
            wol[f[0]] = (f[1], f[2].strip())
    routes = [r for r in _json(s.get("route")) if r.get("dev") and r.get("gateway")]
    default_dev = min(routes, key=lambda r: r.get("metric", 0))["dev"] if routes else ""

    cards = []
    for link in _json(s.get("addr")):
        name = link.get("ifname", "")
        info = links.get(name, {})
        addrs = [a for a in link.get("addr_info", []) if a.get("family") == "inet" and a.get("scope") == "global"]
        if not addrs or not link.get("address"):
            continue
        if iface is None and not (info.get("ether") and info.get("physical") and not info.get("wireless")):
            continue
        cards.append((link, addrs[0]))
    if iface is not None:
        cards = [c for c in cards if c[0]["ifname"] == iface]
        if not cards:
            raise WakeError(f"The machine has no card {iface} with an IPv4 address")
    if not cards:
        raise WakeError("The machine has no wired card with an address: Wake-on-LAN needs it on a cable "
                        "(the motherboard's port, plugged in and connected)")
    cards.sort(key=lambda c: ("magic" not in wol.get(c[0]["ifname"], ("", ""))[1], c[0]["ifname"] != default_dev,
                              c[0]["ifname"]))
    link, addr = cards[0]
    name = link["ifname"]
    prefix = int(addr.get("prefixlen", 24))
    bcast = addr.get("broadcast") or str(
        ipaddress.ip_network(f"{addr['local']}/{prefix}", strict=False).broadcast_address)

    # The router's MAC names the network: from this card's default route, else the main one (Wi-Fi on the same LAN)
    gw = next((r["gateway"] for r in routes if r["dev"] == name), None) or (routes and min(
        routes, key=lambda r: r.get("metric", 0))["gateway"])
    gw_mac = next((n["lladdr"].lower() for n in _json(s.get("neigh"))
                   if n.get("dst") == gw and n.get("lladdr")), "") if gw else ""
    conn, value = wol.get(name, ("", ""))
    return {"iface": name, "mac": norm_mac(link["address"]), "ip": addr["local"], "prefix": prefix,
            "broadcast": bcast, "gateway_mac": gw_mac, "connection": conn, "wol": value}


def wol_on(facts):
    return "magic" in facts.get("wol", "")


def fix_command(facts):
    """The command to run on the machine that turns magic-packet wake on for its card's connection."""
    conn, iface = facts.get("connection"), facts["iface"]
    if not conn:
        return f"sudo ethtool -s {shlex.quote(iface)} wol g"
    return (f"sudo nmcli connection modify {shlex.quote(conn)} 802-3-ethernet.wake-on-lan magic"
            f" && sudo nmcli device reapply {shlex.quote(iface)}")


def read(name, iface=None):
    """The machine's facts over ssh (it has to be on)."""
    return parse(remote.run(name, "sh -s", stdin=REMOTE_SCRIPT, what="sh"), iface)


def check_helper(host, facts):
    """None when host sees the machine's card on its own network; else why not."""
    cmd = " ".join(shlex.quote(a) for a in ["python3", "-c", ARP_CODE, facts["ip"]])
    try:
        seen = remote.run(host, cmd, what="python3").strip().lower()
    except remote.RemoteError as e:
        return str(e)
    if seen == facts["mac"]:
        return None
    if seen:
        return f"{host} reaches {facts['ip']} through another card ({seen}), not {facts['mac']}"
    return f"{host} doesn't see {facts['ip']} on its own network, so its broadcast wouldn't reach it"
