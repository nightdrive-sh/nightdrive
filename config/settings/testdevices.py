"""The headphones, printers and other displays Settings' window has in its tests, all made up: stand-ins for the scripts that
reach them, their state in ~/head.json, ~/printers.json, ~/mirror.json and ~/vnc.json. What is asked of them is written
down in ~/devices.asked, so nothing is ever printed, connected or removed."""
import json
import shutil

ASKED = 'echo "$NAME $*" >> "$HOME/devices.asked"\n'
EDIT = 'edit() { jq "$2" "$HOME/$1.json" > "$HOME/$1.new" && mv "$HOME/$1.new" "$HOME/$1.json"; }\n'
# topbar/scripts/eq: the listening mode is there a moment after it is asked for, as headphones report it: once ~/hold is gone
EQ = "#!/bin/bash\nNAME=eq\n" + EDIT + """
[[ $1 == info ]] && { cat "$HOME/head.json"; exit; }
""" + ASKED + """
case $1 in
  set) sleep 0.5; edit head ".preset = \\"$([[ $2 == Off ]] && echo off || echo "$2")\\"" ;;
  anc) (while [[ -e $HOME/hold ]]; do sleep 0.1; done; edit head ".anc = \\"$2\\"") >/dev/null 2>&1 & ;;
  max-volume) edit head ".maxVolume = $2" ;;
  disconnect) echo '{}' > "$HOME/head.json" ;;
esac
"""
BT_MIC = "#!/bin/bash\nNAME=bt-mic\n" + EDIT + """
[[ $1 == list ]] && { echo '[]'; exit; }
[[ $1 == state ]] && { jq -c .states "$HOME/mic.json"; exit; }
""" + ASKED + """
[[ -e $HOME/refuse ]] && exit 1
case $1 in use) edit mic '.states[0].mode = "headset"' ;; release) edit mic '.states[0].mode = "music"' ;; esac
"""
# In the made-up `nightdrive`, which writes what it is asked down itself: the service's state file follows a change
NIGHTDRIVE = """
  "printers "*) s=$HOME/.cache/nightdrive/printers
    [[ -e $HOME/refuse ]] && { jq -n --arg e "$(cat "$HOME/refuse")" '{error: $e}'; echo "nightdrive printers: no" >&2; exit 1; }
    case $2 in
      list) jq .printers "$HOME/printers.json" ;;
      jobs) jq .jobs "$HOME/printers.json" ;;
      default) sleep 0.3; jq --arg n "$3" '.printers |= map(.default = (.name == $n))' "$s.json" > "$s.new"; mv "$s.new" "$s.json"; echo '{"default": "it"}' ;;
      cancel) sleep 0.3; jq --argjson n "$3" '.jobs |= map(select(.id != $n))' "$s.json" > "$s.new"; mv "$s.new" "$s.json"; printf '{\n "canceled": [%s]\n}\n' "$3" ;;
      testpage) echo '{"job": 9, "printer": "it"}' ;;
    esac ;;
"""
CTL = """#!/bin/bash
case $1 in status) jq -c .status "$HOME/mirror.json" ;; devices) jq -c '{devices: .devices}' "$HOME/mirror.json" ;; esac
"""
MIRRORING = "#!/bin/bash\nNAME=mirroring\n" + EDIT + ASKED + """
case $1 in
  connect) edit mirror ".status = {ok: true, state: \\"pin_required\\", device_ip: \\"$2\\"}" ;;
  pin) edit mirror '.status.state = "streaming"' ;;
  stop) edit mirror '.status = {ok: true, state: "idle"}' ;;
esac
"""
VNC = r"""#!/usr/bin/python3 -I
import json, os, sys, time
HOME = os.path.expanduser("~")
args = sys.argv[1:]
with open(HOME + "/vnc.json") as f:
    devices = json.load(f)
named = {d["name"]: d for d in devices}
if args[0] == "list":
    print(json.dumps(devices))
elif args[0] == "network":
    print("Home Wi-Fi")
elif args[0] == "show":
    d = named.get(args[1]) or sys.exit("vnc-display: no device " + args[1])
    print(json.dumps({"name": d["name"], "on": d["on"], "connected": False, "workspace": d["workspace"], "tailscale": "desk", "tailscale_ip": "192.0.2.5",
                      "port": d["port"], "home": None, "home_name": None, "username": d["name"], "password": "made-up-word", "screen_sharing": d["share"]}))
else:
    with open(HOME + "/devices.asked", "a") as f:
        f.write("vnc-display " + " ".join(args) + "\n")
    if os.path.exists(HOME + "/refuse"):
        sys.exit("vnc-display: it is not possible now")
    time.sleep(0.3)
    what, d = args[0], named.get(args[1])
    if what == "add":
        size, _, scale = args[1].partition("@")
        devices.append(
            {**devices[0], "name": args[2], "output": "HEADLESS-" + args[2].upper(), "port": 5900 + len(devices), "workspace": 7,
             "size": size if "x" in size else "2360x1640", "scale": float(scale or 2)})
    elif what in ("on", "off"):
        d["on"] = what == "on"
    elif what == "workspace":
        for o in devices:
            if o["workspace"] == int(args[2]):
                o["workspace"] = d["workspace"]
        d["workspace"] = int(args[2])
    elif what == "size":
        size, _, scale = args[2].partition("@")
        d["size"], d["scale"] = size, float(scale)
    elif what == "rename":
        d["name"], d["output"] = args[2], "HEADLESS-" + args[2].upper()
    elif what == "screen-sharing":
        d["share"] = args[2] == "on"
    elif what == "remove":
        devices.remove(d)
    with open(HOME + "/vnc.new", "w") as f:
        json.dump(devices, f)
    os.replace(HOME + "/vnc.new", HOME + "/vnc.json")
"""
HEAD = {"sink": "bluez_output.AA_BB_CC_00_00_01.1", "name": "Made-up Pods", "default": True, "battery": "", "codec": "AAC", "preset": "Neutral",
        "presets": ["Bass", "Mine", "Neutral"], "tuned": True, "ancModes": ["Transparency", "Noise cancelling"], "anc": "Noise cancelling", "ancControlled": True, "maxVolume": 50,
        "airpods": {"pods": {"left": {"level": 83, "charging": False, "where": "ear"}, "right": {"level": 12, "charging": False, "where": "out"},
                             "case": {"level": 40, "charging": True}}}}
MIC = {"states": [{"card": "bluez_card.AA_BB_CC_00_00_01", "name": "Made-up Pods", "mode": "music"}]}


def printer(name, title, default=False, **more):
    return {"name": name, "dnssd_name": title, "uuid": "u-" + name, "model": "Made up", "info": title, "state": "idle", "reasons": [], "supplies": [], "default": default, **more}


PRINTERS = {"network": {"ssid": "Home Wi-Fi"}, "default": "office", "chosen": {}, "remembered": None, "error": None, "printers": [
    printer("office", "Office Laser", True, supplies=[{"name": "Black", "type": "toner", "color": "#000000", "level": 43, "low": False}]),
    printer("attic", "Attic Ink", state="stopped", reasons=[{"reason": "media-empty", "severity": "error", "text": "Out of paper"}])],
    "jobs": [{"id": 7, "title": "Report.pdf", "printer": "attic", "state": "pending", "created": 1766500000, "pages": 0},
             {"id": 8, "title": "Tickets.pdf", "printer": "office", "state": "printing", "created": 1766500300, "pages": 2}]}
MIRROR = {"status": {"ok": True, "state": "idle"}, "devices": [{"name": "Living Room", "model": "AppleTV14,1", "ip": "192.0.2.30"}, {"name": "Kitchen", "model": "Era 300", "ip": "192.0.2.31"}]}


def device(name, port, workspace, size="2360x1640", scale=2.0):
    return {"name": name, "output": "HEADLESS-" + name.upper(), "size": size, "scale": scale, "place": "beside", "workspace": workspace, "port": port, "on": True,
            "connected": False, "tailscale": "desk", "home": None, "share": False}


DEVICES = [device("ipad", 5900, 9), device("iphone", 5901, 8, "1179x2556", 3.0)]


def put(home, name, data):
    new = home / (name + ".new2")
    new.write_text(json.dumps(data))
    new.replace(home / (name + ".json"))


def script(path, text):
    path.unlink(missing_ok=True)        # may be a link to the checkout's own
    path.write_text(text)
    path.chmod(0o755)


def fill(home, topbar):
    """topbar: the checkout's, its scripts copied: a test that writes over one must not reach the checkout's through a
    link. hypr/scripts is testhome.screens' folder already."""
    scripts = home / ".config/topbar/scripts"
    shutil.copytree(topbar / "scripts", scripts, ignore=shutil.ignore_patterns("__pycache__", "*_test.py"))
    for f in topbar.iterdir():
        if f.name != "scripts":
            (home / ".config/topbar" / f.name).symlink_to(f)
    script(scripts / "eq", EQ)
    script(home / ".config/hypr/scripts/bt-mic", BT_MIC)
    for name, text in (("doubletake-ctl", CTL), ("mirroring", MIRRORING), ("vnc-display", VNC)):
        script(home / ".local/bin" / name, text)
    for name, data in (("head", HEAD), ("mic", MIC), ("printers", PRINTERS), ("mirror", MIRROR), ("vnc", DEVICES)):
        put(home, name, data)
    (home / ".cache/nightdrive").mkdir(parents=True, exist_ok=True)
    put(home / ".cache/nightdrive", "printers", PRINTERS)
