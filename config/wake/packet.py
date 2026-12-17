"""Wake-on-LAN's magic packet (#4826): six 0xff bytes and the card's MAC sixteen times, as a UDP broadcast on the
machine's network. Sent from here when this computer is on that network, else by a helper there over ssh: any Linux
that is always on with python3 (Home Assistant, a NAS), which needs nothing installed for it.

The helper runs HELPER_CODE, fixed here, with the MAC and the address as its arguments, each checked first and quoted:
nothing the user or a file says becomes code on the helper.
"""
import ipaddress
import os
import re
import shlex
import socket
import time

PORT_ENV = "NIGHTDRIVE_WAKE_PORT"   # the tests' own port on 127.0.0.1; the network's is DISCARD
DISCARD = 9                         # the port WoL is sent to by custom: the card matches the payload, not the port
REPEAT = 3                          # UDP may drop one; a card wakes on the first that arrives
GAP = 0.1                           # s between them
MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")

HELPER_CODE = """import socket,sys,time
p=b'\\xff'*6+bytes.fromhex(sys.argv[1].replace(':',''))*16
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
for i in range(int(sys.argv[4])):
    s.sendto(p,(sys.argv[2],int(sys.argv[3])))
    time.sleep(0.1)
print('sent')
"""


class PacketError(Exception):
    pass


def norm_mac(mac):
    """mac as aa:bb:cc:dd:ee:ff, from that or with - or none between; else PacketError."""
    s = re.sub(r"[-:.]", "", (mac or "").strip().lower())
    if not re.fullmatch(r"[0-9a-f]{12}", s):
        raise PacketError(f"{mac!r} isn't a MAC address")
    out = ":".join(s[i:i + 2] for i in range(0, 12, 2))
    if out in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff"):
        raise PacketError(f"{mac!r} isn't a card's MAC address")
    return out


def check_addr(addr):
    """An IPv4 address to send to (a network's broadcast), as text; else PacketError."""
    try:
        return str(ipaddress.IPv4Address((addr or "").strip()))
    except ValueError:
        raise PacketError(f"{addr!r} isn't an IPv4 address") from None


def port():
    try:
        return int(os.environ.get(PORT_ENV, DISCARD))
    except ValueError:
        return DISCARD


def magic(mac):
    return b"\xff" * 6 + bytes.fromhex(norm_mac(mac).replace(":", "")) * 16


def send(mac, addr):
    """Sends the packet from this computer, REPEAT times. OSError when the network won't take it."""
    data, addr = magic(mac), check_addr(addr)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for i in range(REPEAT):
            if i:
                time.sleep(GAP)
            s.sendto(data, (addr, port()))


def helper_command(mac, addr):
    """The command line the helper runs (one string, as ssh hands it to the remote shell)."""
    args = ["python3", "-c", HELPER_CODE, norm_mac(mac), check_addr(addr), str(port()), str(REPEAT)]
    return " ".join(shlex.quote(a) for a in args)
