"""The home and the commands Settings' window has in its tests: made-up plugins and pictures, the checkout's scripts, and
in place of whatever would reach the desk from them (Hyprland, the running wallpaper, sound, systemd) a stand-in."""
import json
import shutil
from pathlib import Path

import testapps
import testbackup
import testdevices
import testnet

ROOT = Path(__file__).resolve().parents[2]
QUIET = "#!/bin/sh\nexit 0\n"
# The qs that runs the window, but for what a setting opens in the desktop's shell, which it writes down
QS = """#!/bin/sh
[ "$1 $2" = "ipc call" ] || exec %s "$@"
echo "$@" >> "$HOME/called"
""" % shutil.which("qs")
# The volumes kept in a file, as wpctl prints them; a change is written down too
WPCTL = """#!/bin/sh
f="$HOME/vol$(echo "$2" | tr -dc A-Z)"
case $1 in
  get-volume) echo "Volume: $(cat "$f" 2>/dev/null || echo 0.40)$(cat "$f.muted" 2>/dev/null)" ;;
  set-volume) echo "$3" > "$f" ;;
  set-mute) if [ -s "$f.muted" ]; then : > "$f.muted"; else echo " [MUTED]" > "$f.muted"; fi ;;
  set-default) echo "$2" > "$HOME/default" ;;
esac
"""


def node(i, kind, name, text):
    return {"id": i, "type": "PipeWire:Interface:Node",
            "info": {"props": {"media.class": "Audio/" + kind, "node.name": name, "node.description": text}}}


DUMP = [node(41, "Sink", "speakers", "MacBook Pro Speakers"), node(42, "Sink", "hdmi", "Studio Display"),
        node(51, "Source", "builtin-mic", "MacBook Pro Microphone"), node(52, "Source", "usb-mic", "USB Microphone"),
        {"id": 1, "type": "PipeWire:Interface:Metadata", "metadata": [
            {"key": "default.audio.sink", "value": {"name": "speakers"}},
            {"key": "default.audio.source", "value": {"name": "builtin-mic"}}]}]

# Three made-up screens, in place of the desk's: what is asked of arrange is written down, and a step moves that screen
SIZES = [(1000, 700), (1100, 700), (1200, 700)]
SCREENS = [{"id": "TEST-%d" % i, "key": "TEST-%d" % i, "name": "Screen %d" % i, "kind": "external", "w": w, "h": h,
            "x": 1500 * i, "y": 0, "on": True, "note": "", "away": False, "main": i == 0} for i, (w, h) in enumerate(SIZES)]
ARRANGE = """#!/usr/bin/python3
import json, sys
state, asked = __file__ + ".json", sys.argv[2:]
with open(state) as f:
    screens = json.load(f)
if asked:
    with open(__file__ + ".asked", "a") as f:
        f.write(" ".join(asked) + "\\n")
if asked[:1] == ["step"]:
    s = next(s for s in screens if s["id"] == asked[1])
    dx, dy = {"left": (-1, 0), "right": (1, 0), "above": (0, -1), "below": (0, 1)}[asked[2]]
    s["x"], s["y"] = s["x"] + dx * 1500, s["y"] + dy * 800
    with open(state, "w") as f:
        json.dump(screens, f)
print(json.dumps({"screens": screens}))
"""
# Their settings, the same for each: scripts/display's json, list and rates. A change is written down
DISPLAY = """#!/usr/bin/python3
import json, sys
names = ["TEST-0", "TEST-1", "TEST-2"]
if sys.argv[1] == "json":
    print(json.dumps([{"name": n, "resolution": "3840x2160", "refresh": 60, "scale": 1.5, "saved_mode": None,
                       "resolutions": ["1920x1080", "3840x2160"]} for n in names]))
elif sys.argv[1] == "list":
    for n in names:
        print(n, "-", 1.5, "1:3840×2160", "1.5:2560×1440", "2:1920×1080", sep="\\t")
elif sys.argv[1] == "rates":
    for n in names:
        print(n, "3840x2160", "auto", 60, 120, sep="\\t")
else:
    with open(__file__ + ".asked", "a") as f:
        f.write(" ".join(sys.argv[1:]) + "\\n")
"""

# The backlights, each kept in a file: brightnessctl -m prints NAME,CLASS,CURRENT,PCT,MAX
BRIGHTNESSCTL = """#!/bin/bash
[[ $1 == -d ]] && f=$HOME/light-kbd || f=$HOME/light-screen
[[ $3 == set ]] && { echo "$4" > "$f"; exit; }
echo "made-up,backlight,$(cat "$f" 2>/dev/null || echo 40),40%,100"
"""
# power-profiles-daemon, its profile in a file
BUSCTL = """#!/bin/bash
f=$HOME/profile
case "$*" in
  *set-property*) echo "${!#}" > "$f" ;;
  *ActiveProfile*) echo "s \\"$(cat "$f" 2>/dev/null || echo balanced)\\"" ;;
  *Profiles*) echo 'aa{sv} 3 "power-saver" "balanced" "performance"' ;;
  *) exit 1 ;;
esac
"""
UPOWER = """#!/bin/sh
printf '    state:               discharging\n    time to empty:       4.5 hours\n    percentage:          71%%\n'
"""
# The units turned on, a file each
SYSTEMCTL = """#!/bin/bash
[[ $1 == --user ]] && shift
u=$HOME/unit-$(basename "${!#}")
case $1 in list-unit-files) echo made-up ;; enable) : > "$u" ;; disable) rm -f "$u" ;; is-enabled) [[ -e $u ]] && echo enabled || { echo disabled; exit 1; } ;; esac
"""
# ~/.local/bin/nightdrive: the channel, Claude Code's tools (a file that says no: it won't) and its accounts
NIGHTDRIVE = """#!/bin/bash
%secho "$*" >> "$HOME/nightdrive.asked"
[[ -e $HOME/slow && $3 != --json ]] && { echo "Working"; sleep 4; echo "Still"; }
case "$1 $2" in
  "channel ") cat "$HOME/channel" 2>/dev/null || echo stable ;;
  "mcp status") printf '{"claude": true, "server": %%s}\n' "$([[ -e $HOME/tools ]] && echo true || echo false)" ;;
  "mcp install") if [[ -e $HOME/refuse ]]; then echo "It was added by hand"; else : > "$HOME/tools"; fi ;;
  "mcp remove") if [[ -e $HOME/refuse ]]; then echo "It was added by hand"; else rm -f "$HOME/tools"; fi ;;
  "claude accounts") exec "$HOME/.config/topbar/scripts/claude-accounts" "${@:3}" ;;%s%s%s
esac
""" % (testbackup.EDIT, testapps.PLUGINS, testbackup.NIGHTDRIVE, testdevices.NIGHTDRIVE)
BATTERY = {"type": "Battery", "capacity": 71, "status": "Discharging", "power_now": 8500000, "temp": 471, "energy_full": 57900000,
           "energy_full_design": 69300000, "cycle_count": 329}

# The computer's name, its pretty one in a file; a file `refuse` turns a new one down as polkit does
HOSTNAMECTL = """#!/bin/bash
f=$HOME/pretty
case "$1" in
  --pretty) cat "$f" 2>/dev/null || echo "Test computer" ;;
  set-hostname) [[ -e $HOME/refuse ]] && { echo "Could not set pretty hostname: Access denied" >&2; exit 1; }
                echo "$*" >> "$HOME/hostnamectl.asked"; echo "$3" > "$f" ;;
esac
"""
# scripts/remote-login: sshd and the network's answer in files; `refuse` holds what a change says as it fails
REMOTE_LOGIN = """#!/bin/bash
s=$HOME/sshd n=$HOME/trusted
[[ $1 != status && -e $HOME/refuse ]] && { cat "$HOME/refuse" >&2; exit 1; }
case $1 in
  status) cat "$s" 2>/dev/null || echo off; printf 'uuid-1\\nHome Wi-Fi\\n%s\\n' "$(cat "$n" 2>/dev/null)"; [[ -e $HOME/nofirewall ]] && echo open; true ;;
  on|off) echo "$1" > "$s" ;;
  allow) [[ $2 == uuid-1 ]] && echo yes > "$n" ;;
  deny) [[ $2 == uuid-1 ]] && echo no > "$n" ;;
esac
"""
# The open windows' classes, from a file (prefs/OpenApps.qml, which offscreen has no windows to ask of)
OPEN_APPS = """import QtQuick
import Quickshell
import Quickshell.Io
Scope {
    id: apps
    property var list: []
    function classes() { return list }
    function appOf(cls) { return { id: cls, name: ({ slack: "Slack", "org.gnome.gedit": "Text Editor" })[cls] || cls, icon: "" } }
    FileView { path: Quickshell.env("HOME") + "/open-apps"; onLoaded: apps.list = text().trim().split("\\n") }
}
"""
STAND_INS = {"config/quickshell/prefs/OpenApps.qml": OPEN_APPS}

# What would open in a terminal, written down
TERMINAL = '#!/bin/sh\necho "$@" >> "$0.asked"\n'

STUBS = {**testnet.STUBS, "qs": QS, "wpctl": WPCTL, "pw-dump": '#!/bin/sh\ncat "$HOME/dump.json"\n',
         "brightnessctl": BRIGHTNESSCTL, "busctl": BUSCTL, "upower": UPOWER, "systemctl": SYSTEMCTL, "hostnamectl": HOSTNAMECTL,
         **{n: '#!/bin/sh\necho %s >> "$HOME/opened"\n' % n for n in ("pavucontrol", "easyeffects")},
         "xdg-open": '#!/bin/sh\necho "$@" >> "$HOME/opened"\n',
         # the file picker: a picture picked in it
         "zenity": '#!/bin/sh\necho "$HOME/new.jpg"\n',
         # previews: the picture itself
         "magick": '#!/bin/sh\nfor last; do :; done\ncp "${1%[*}" "$last"\n',
         **{n: QUIET for n in ("pkill", "hyprctl", "swaybg", "gsettings", "pw-play", "paplay", "nightdrive")}}


def screens(home, there=SCREENS):
    """The stand-ins for the screens' scripts. hypr/scripts is a link to the checkout's in testwin's home: a folder of links
    in its place, so they stay here."""
    scripts = home / ".config/hypr/scripts"
    if scripts.is_symlink():
        scripts.unlink()
        scripts.mkdir()
        for f in (ROOT / "config/hypr/scripts").iterdir():
            if f.name not in ("arrange", "display", "terminal", "remote-login", *testnet.SCRIPTS):
                (scripts / f.name).symlink_to(f)
    (scripts / "arrange.json").write_text(json.dumps(there))
    for name, text in (("arrange", ARRANGE), ("display", DISPLAY), ("terminal", TERMINAL), ("remote-login", REMOTE_LOGIN), *testnet.SCRIPTS.items()):
        (scripts / name).write_text(text)
        (scripts / name).chmod(0o755)


def asked(home, script):
    """What has been asked of arrange or display since the last look."""
    log = home / ".config/hypr/scripts" / (script + ".asked")
    lines = log.read_text().splitlines() if log.exists() else []
    log.unlink(missing_ok=True)
    return lines


def machine(home, env):
    """A laptop's battery, and Claude Code with two accounts."""
    env["NIGHTDRIVE_SYS_CLASS"] = str(home / "sys")
    battery = home / "sys/power_supply/BAT0"
    battery.mkdir(parents=True)
    for name, value in BATTERY.items():
        (battery / name).write_text("%s\n" % value)
    for account in (".claude", ".claude-work"):
        (home / account).mkdir(exist_ok=True)
        (home / account / ".credentials.json").write_text("{}\n")
    local = home / ".local/bin"
    local.mkdir(parents=True, exist_ok=True)
    for name, text in (("nightdrive", NIGHTDRIVE), ("claude", QUIET)):
        (local / name).unlink(missing_ok=True)      # may be a link to the checkout's own
        (local / name).write_text(text)
        (local / name).chmod(0o755)


def fill(home, env):
    screens(home)
    machine(home, env)
    testnet.fill(home)
    testapps.fill(home, env)
    testbackup.fill(home)
    (home / "open-apps").write_text("slack\norg.keepassxc.keepassxc\norg.gnome.gedit\n")
    (home / "dump.json").write_text(json.dumps(DUMP))
    cache = home / ".cache/nightdrive"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "plugins").write_text("deck\nnotes\ncontacts\ntasks\ntailscale\nhome-assistant\nmirroring\nvnc-display\n")
    # Not the user's own choices, which testwin's home has for the look: every setting at its default
    settings = home / ".config/nightdrive/settings"
    shutil.rmtree(settings, ignore_errors=True)
    settings.mkdir(parents=True)
    (home / ".config/locale.conf").write_text("LC_TIME=fi_FI.UTF-8\n")
    testdevices.fill(home, ROOT / "config/topbar")
    (home / ".config/user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/Pictures"\n')
    share = home / ".local/share/nightdrive"
    share.mkdir(parents=True, exist_ok=True)
    if not (share / "sounds").exists():
        (share / "sounds").symlink_to(ROOT / "sounds")
    pictures = home / ".local/share/wallpapers"
    pictures.mkdir(parents=True)
    own = home / "Pictures/Wallpapers"
    own.mkdir(parents=True)
    source = ROOT / "config/quickshell/kit/wordmarks/settings.svg"      # any file: only its name counts here
    for f in (pictures / "nightdrive.jpg", pictures / "dunes.jpg", own / "mine.jpg", home / "new.jpg"):
        shutil.copy(source, f)
