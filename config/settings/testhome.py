"""The home and the commands Settings' window has in its tests: made-up plugins and pictures, the checkout's scripts, and
in place of whatever would reach the desk from them (Hyprland, the running wallpaper, sound, systemd) a stand-in."""
import json
import shutil
from pathlib import Path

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

STUBS = {"qs": QS, "wpctl": WPCTL, "pw-dump": '#!/bin/sh\ncat "$HOME/dump.json"\n',
         # the file picker: a picture picked in it
         "zenity": '#!/bin/sh\necho "$HOME/new.jpg"\n',
         # previews: the picture itself
         "magick": '#!/bin/sh\nfor last; do :; done\ncp "${1%[*}" "$last"\n',
         **{n: QUIET for n in ("pkill", "hyprctl", "swaybg", "gsettings", "pw-play", "paplay", "pavucontrol", "nightdrive")}}


def fill(home, env):
    (home / "dump.json").write_text(json.dumps(DUMP))
    cache = home / ".cache/nightdrive"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "plugins").write_text("deck\nnotes\ncontacts\n")
    # Not the user's own choices, which testwin's home has for the look: every setting at its default
    settings = home / ".config/nightdrive/settings"
    shutil.rmtree(settings, ignore_errors=True)
    settings.mkdir(parents=True)
    (home / ".config/locale.conf").write_text("LC_TIME=fi_FI.UTF-8\n")
    (home / ".config/topbar").symlink_to(ROOT / "config/topbar")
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
