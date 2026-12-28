"""The networks, Bluetooth devices and tailnet Settings' window has in its tests, all made up: stand-ins for nmcli,
bluetoothctl, tailscale and what goes with them, their state in ~/net, ~/bt.json and ~/tail.json. What changes something is
written down in ~/net.asked, so nothing of the machine's own is ever read, joined, paired or forgotten."""
import json

# ~/net.json: radio, active, saved { SSID: password }, air [[SSID, signal, security]]. A password that isn't `right` fails
# as NetworkManager says it, and leaves the profile; `slow` makes a join take its seconds
NMCLI = r"""#!/usr/bin/python3 -I
import json, os, sys, time
HOME = os.path.expanduser("~")
FILE = HOME + "/net.json"
args = sys.argv[1:]
with open(FILE) as f:
    net = json.load(f)
def save(what):
    with open(FILE + ".new", "w") as f:
        json.dump(net, f)
    os.replace(FILE + ".new", FILE)
    with open(HOME + "/net.asked", "a") as f:
        f.write(what + "\n")
def die(why):
    sys.exit("Error: " + why)
def esc(s):
    return s.replace("\\", "\\\\").replace(":", "\\:")
def uuid(ssid):
    return "u-" + ssid.encode().hex()
def join(ssid, password):
    time.sleep(net.get("slow", 0))
    sec = next((a[2] for a in net["air"] if a[0] == ssid), None)
    if sec is None:
        die("No network with SSID '%s' found." % ssid)
    net["saved"][ssid] = password
    if sec and password != net["right"]:
        save("refused %s [%s]" % (ssid, password))
        die("Connection activation failed: Secrets were required, but not provided.")
    net["active"] = ssid
    save("joined %s [%s]" % (ssid, password))
fields = args[args.index("-f") + 1].split(",") if "-f" in args else args[args.index("-g") + 1].split(",") if "-g" in args else []
said = " ".join(args)
named = {uuid(s): s for s in net["saved"]}.get(args[args.index("uuid") + 1]) if "uuid" in args else None
if "radio wifi" in said:
    if args[-1] in ("on", "off"):
        net["radio"], net["active"] = args[-1] == "on", net["active"] if args[-1] == "on" else ""
        save("radio " + args[-1])
    else:
        print("enabled" if net["radio"] else "disabled")
elif "device wifi list" in said:
    for ssid, signal, sec in net["air"] if net["radio"] else []:
        on = ssid == net["active"]
        row = {"IN-USE": "*" if on else " ", "ACTIVE": "yes" if on else "no", "SSID": esc(ssid), "SIGNAL": str(signal), "SECURITY": sec}
        print(":".join(row[f] for f in fields))
elif "device wifi connect" in said:
    join(args[-1], sys.stdin.readline().rstrip("\n") if "--ask" in args else "")
elif "device wifi" in said:
    pass
elif "device show" in said:
    print("192.0.2.1 | 192.0.2.2")
elif args[-1] == "device":
    print("wlan0:wifi:" + ("connected" if net["active"] else "disconnected"))
elif "connection show uuid" in said:
    print(named)
elif "connection show" in said:
    for s in net["saved"]:
        if "--active" not in args or s == net["active"]:
            print(":".join({"UUID": uuid(s), "TYPE": "802-11-wireless", "TIMESTAMP": "1"}[f] for f in fields))
elif "connection up" in said:
    join(named, net["saved"][named])
elif "connection down" in said:
    net["active"] = ""
    save("left " + named)
elif "connection delete" in said:
    del net["saved"][named]
    net["active"] = "" if net["active"] == named else net["active"]
    save("forgot " + named)
else:
    die("not made up: " + said)
"""
IW = """#!/bin/sh
printf 'Connected to 02:00:00:00:00:01 (on wlan0)\\n\\tfreq: 5220.0\\n\\tsignal: -48 dBm\\n\\trx bitrate: 1200.9 MBit/s 80MHz HE-MCS 11\\n'
"""
IP = """#!/bin/sh
case "$*" in
  *addr*) echo "2: wlan0    inet 192.0.2.20/24 brd 192.0.2.255 scope global wlan0" ;;
  *route*) echo "default via 192.0.2.1 proto dhcp" ;;
esac
"""
# ~/bt.json: on, devices { address: { name, icon, connected, paired, bonded, battery, named } }, found: what a scan finds
BLUETOOTHCTL = r"""#!/usr/bin/python3 -I
import json, os, sys, time
HOME = os.path.expanduser("~")
FILE = HOME + "/bt.json"
args = sys.argv[1:]
def load():
    with open(FILE) as f:
        return json.load(f)
def save(bt, what):
    with open(FILE + ".new", "w") as f:
        json.dump(bt, f)
    os.replace(FILE + ".new", FILE)
    with open(HOME + "/net.asked", "a") as f:
        f.write(what + "\n")
bt = load()
yes = lambda v: "yes" if v else "no"
if args[0] == "show":
    print("Controller 02:00:00:00:00:01 (public)\n\tPowered: " + yes(bt["on"]))
elif args[0] == "power":
    if args[1] == "on" and (bt.get("soft") or bt.get("hard")):
        sys.exit("Failed to set power: org.bluez.Error.Blocked")
    bt["on"] = args[1] == "on"
    save(bt, "power " + args[1])
elif args[0] == "devices":
    for mac, d in bt["devices"].items():
        print("Device", mac, d["name"])
elif args[0] == "info":
    d = bt["devices"].get(args[1]) or sys.exit(1)
    print("\tIcon: %s\n\tPaired: %s\n\tBonded: %s\n\tConnected: %s" % (d["icon"], yes(d["paired"]), yes(d.get("bonded", d["paired"])), yes(d["connected"])))
    if d.get("named", True):
        print("\tName: " + d["name"])
    if d.get("battery"):
        print("\tBattery Percentage: 0x01 (%d)" % d["battery"])
elif args[0] in ("connect", "disconnect"):
    d = bt["devices"][args[1]]
    if args[0] == "connect" and d.get("away"):
        print("Attempting to connect")
        sys.exit("Failed to connect: org.bluez.Error.Failed br-connection-page-timeout")
    d["connected"] = args[0] == "connect"
    save(bt, args[0] + " " + args[1])
elif "scan" in args:
    bt["devices"].update(bt["found"])
    save(bt, "scan")
    time.sleep(bt.get("scan", 2))
else:
    sys.exit("not made up: " + " ".join(args))
"""
# ~/bt.json's soft and hard: the radio's blocks
RFKILL = r"""#!/usr/bin/python3 -I
import json, os, sys
FILE = os.path.expanduser("~/bt.json")
with open(FILE) as f:
    bt = json.load(f)
if sys.argv[1] == "list":
    print("0: hci0: Bluetooth\n\tSoft blocked: %s\n\tHard blocked: %s" % tuple("yes" if bt.get(k) else "no" for k in ("soft", "hard")))
elif sys.argv[1:] == ["unblock", "bluetooth"]:
    bt["soft"] = False
    with open(FILE + ".new", "w") as f:
        json.dump(bt, f)
    os.replace(FILE + ".new", FILE)
else:
    sys.exit("not made up: " + " ".join(sys.argv[1:]))
"""
BT_PAIR = r"""#!/usr/bin/python3 -I
import json, os, sys
FILE = os.path.expanduser("~/bt.json")
with open(FILE) as f:
    bt = json.load(f)
bt["devices"][sys.argv[1]].update(paired=True, bonded=True, connected=True)
with open(FILE + ".new", "w") as f:
    json.dump(bt, f)
os.replace(FILE + ".new", FILE)
with open(os.path.expanduser("~/net.asked"), "a") as f:
    f.write("pair " + " ".join(sys.argv[1:]) + "\n")
"""
# ~/tail.json: `tailscale status --json`; up and down change its state, or fail while ~/refuse is there
TAILSCALE = r"""#!/usr/bin/python3 -I
import json, os, sys
FILE = os.path.expanduser("~/tail.json")
with open(FILE) as f:
    status = json.load(f)
if sys.argv[1] == "status":
    print(json.dumps(status))
    sys.exit()
if sys.argv[1] == "ping":
    sys.exit("no reply")
if os.path.exists(os.path.expanduser("~/refuse")):
    sys.exit("Access denied: checkprefs access denied")
status["BackendState"] = "Running" if sys.argv[1] == "up" else "Stopped"
with open(FILE + ".new", "w") as f:
    json.dump(status, f)
os.replace(FILE + ".new", FILE)
with open(os.path.expanduser("~/net.asked"), "a") as f:
    f.write("tailscale " + sys.argv[1] + "\n")
"""
SAYS = '#!/bin/sh\necho "$(basename "$0") $*" >> "$HOME/net.asked"\n'
STUBS = {"nmcli": NMCLI, "iw": IW, "ip": IP, "ping": "#!/bin/sh\necho 'rtt min/avg/max/mdev = 2.1/2.4/2.9/0.2 ms'\n",
         "curl": "#!/bin/sh\necho 203.0.113.7\n", "bluetoothctl": BLUETOOTHCTL, "rfkill": RFKILL, "tailscale": TAILSCALE,
         "wl-copy": '#!/bin/sh\ncat > "$HOME/copied"\n', "pkexec": SAYS, "notify-send": SAYS, "nm-connection-editor": SAYS, "blueman-manager": SAYS}
# In hypr/scripts. A file ~/stuck: the chip no longer answers, until it is reset
SCRIPTS = {"bt-pair": BT_PAIR, "bt-agent": SAYS, "battery-steps": "#!/bin/sh\n", "wifi-reset": """#!/bin/bash
case $1 in
  check) printf '{"stuck": %s}\\n' "$([[ -e $HOME/stuck ]] && echo true || echo false)" ;;
  reset) rm -f "$HOME/stuck"; echo reset >> "$HOME/net.asked" ;;
esac
"""}

NET = {"radio": True, "active": "Home", "right": "open sesame", "saved": {"Home": "open sesame", "Office": "open sesame"},
       "air": [["Home", 82, "WPA2"], ["Office", 60, "WPA3"], ["Neighbour", 44, "WPA2"], ["Cafe: Guest", 30, ""]]}


def device(name, icon, connected=False, paired=True, **more):
    return {"name": name, "icon": icon, "connected": connected, "paired": paired, **more}


BT = {"on": True, "devices": {
    "02:00:00:00:00:11": device("MX Keys", "input-keyboard", True),
    "02:00:00:00:00:12": device("Headphones", "audio-headphones", True, battery=80),
    "02:00:00:00:00:13": device("Speaker", "audio-card", away=True),
    "02:00:00:00:00:14": device("Xbox Controller", "input-gaming", True, bonded=False),
    "02:00:00:00:00:15": device("02-00-00-00-00-15", "", paired=False, named=False)},
    "found": {"02:00:00:00:00:16": device("New Mouse", "input-mouse", paired=False)}}


def machine(name, ip, online=True, user=1, system="linux"):
    return {"DNSName": name + ".example.ts.net.", "HostName": name, "TailscaleIPs": ["100.64.0.%d" % ip], "Online": online, "OS": system, "UserID": user}


TAIL = {"BackendState": "Running", "Self": machine("laptop", 1), "User": {"2": {"DisplayName": "Sam"}},
        "Peer": {"a": machine("server", 2), "b": machine("phone", 3, system="iOS"), "c": machine("attic", 4, False), "d": machine("sams-pc", 5, user=2)}}
PLACES = {"places": [{"name": "Work", "wifi": ["Office"]}, {"name": "Gym", "wifi": ["Gym 5G"]}]}


def fill(home):
    for name, data in (("net", NET), ("bt", BT), ("tail", TAIL)):
        (home / (name + ".json")).write_text(json.dumps(data))
    places = home / ".config/nightdrive/places.json"
    places.parent.mkdir(parents=True, exist_ok=True)
    places.write_text(json.dumps(PLACES))
    # The Tailscale plugin's menu, which its login is beside
    plugin = home / "plugins/tailscale"
    plugin.mkdir(parents=True)
    (plugin / "login").write_text('#!/bin/sh\necho login >> "$HOME/net.asked"\n')
    (plugin / "login").chmod(0o755)
    parts = home / ".local/state/nightdrive/plugins.d/bar.json"
    parts.parent.mkdir(parents=True, exist_ok=True)
    parts.unlink(missing_ok=True)
    parts.write_text(json.dumps({"menus": {"tailscale": str(plugin / "TailscaleMenu.qml")}}))
