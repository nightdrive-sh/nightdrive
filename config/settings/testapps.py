"""The apps in Settings' test home (testhome.py): made-up desktop entries, a Firefox profile, Nightdrive's own apps and a Home
Assistant that answers. The system's own apps aren't there, whatever the machine has."""
import json
from pathlib import Path

SHELL = Path(__file__).resolve().parents[1] / "quickshell"

# id: (name, more lines). Hidden one's as fuzzel/sync-apps leaves it
ENTRIES = {
    "alpha": ("Alpha", "MimeType=x-scheme-handler/https;text/html;\nKeywords=surfing;\n"),
    "beta": ("Beta", "MimeType=x-scheme-handler/https;text/html;\n"),
    "org.example.Gamma": ("Gamma", "StartupWMClass=gamma.win\n"),
    "delta": ("Delta", ""),
    "gone": ("Gone", "TryExec=/nowhere/gone\n"),
    "hush": ("Hush", "NoDisplay=true\nX-Nightdrive-Hidden=true\nStartupWMClass=hush.win\n"),
}
# `nightdrive plugins`: a line each, its turning kept in files
PLUGINS = """
  "plugins ") for p in "deck Deck disc-3 1 app" "mail Mail mail 1 app" "chat Chat message-circle 0 app" "tailscale Tailscale globe 1 recommended"; do
                read -r id name icon there group <<< "$p"
                printf '%s\\t%s\\t%s\\tIt\\ton\\tx\\t%s\\t%s\\t-\\t%s\\trepo\\n' "$id" "$name" "$icon" "$there" "$group" "$([[ -e $HOME/off-$id ]] && echo 1 || echo 0)"
              done ;;
  "plugins off") [[ -e $HOME/refuse ]] && { echo "No room on the disk" >&2; exit 1; }; : > "$HOME/off-$3" ;;
  "plugins on") rm -f "$HOME/off-$3" ;;
"""
STATES = [{"id": "light.%d" % i, "name": "Light %d" % i, "domain": "light", "state": "on", "on": True, "area": "", "fav": False, "detail": "on",
           "dimmable": False, "bright": 0} for i in range(3)]
HOME_ASSISTANT = """#!/bin/sh
echo "$1" >> "$HOME/ha.asked"
[ "$1" = states ] && echo '%s'
exit 0
""" % json.dumps(STATES)


def fill(home, env):
    env["XDG_DATA_DIRS"] = str(home / "share")
    apps = home / ".local/share/applications"
    if apps.is_symlink():
        apps.unlink()
    apps.mkdir(parents=True, exist_ok=True)
    for f in apps.iterdir():
        f.unlink()
    for name, (title, more) in ENTRIES.items():
        (apps / (name + ".desktop")).write_text("[Desktop Entry]\nType=Application\nName=%s\nExec=true\n%s" % (title, more))
    shell = home / ".config/quickshell"
    shell.mkdir(parents=True, exist_ok=True)
    for name in ("hidden-apps.sh", "missing-apps.sh"):
        if not (shell / name).exists():
            (shell / name).symlink_to(SHELL / name)
    state = home / ".local/state/nightdrive"
    state.mkdir(parents=True, exist_ok=True)
    (state / "autostart").write_text("delta.desktop\n")
    (home / ".config/mozilla/firefox/x.default-release").mkdir(parents=True, exist_ok=True)
    ha = home / ".local/bin/home-assistant"
    ha.unlink(missing_ok=True)
    ha.write_text(HOME_ASSISTANT)
    ha.chmod(0o755)
