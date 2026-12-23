#!/usr/bin/env python3
"""Settings' pages and their rows (docs/settings.md): the one place the window, its search and `settings --json` read them.

  pages.py              the pages and their rows, as text
  pages.py --json       the same as JSON: {"pages": [{id, name, glyph, words, rows: [{id, name, glyph, words, section, …}]}]}
  pages.py find NAME    "PAGE ROW" of a page or a row by its id (ROW is empty for a page); exit 1 when there is none

A page is pages/<id>.json: its name, icon, search words and rows in sections, a row's `note` a quiet line under its name.
What a row shows and changes is its page's (../<Name>Page.qml, by the row's id). A row that opens elsewhere names what
opens it: `level` is the launcher's level, not moved here yet, `run` a command ("~/" is the home folder). `needs` leaves
a row out where the machine has none of what it lists; a new kind of it is a function in NEEDS.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
PAGES = Path(__file__).resolve().parent.parent / "pages"
CONFIG = PAGES.parent.parent            # the checkout's config/
POWER = Path(os.environ.get("POWER_SUPPLY_SYSFS", "/sys/class/power_supply"))
# The sidebar's order: the look and the hardware first, what is set once last
ORDER = ("appearance", "displays", "sound", "network", "bluetooth", "behaviour", "apps", "claude", "backup", "region", "system")


def answer(command):
    """What one of the desktop's own scripts says as JSON, or None: a script that fails leaves only its row out."""
    try:
        return json.loads(subprocess.run(command, capture_output=True, text=True, timeout=3).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def plugin(name):
    try:        # the list the launcher's Plugins.qml reads
        return name in (HOME / ".cache/nightdrive/plugins").read_text().split()
    except OSError:
        return False


def battery(_):
    def read(f):
        try:
            return f.read_text().strip()
        except OSError:
            return ""
    try:        # one of the machine's own, not a mouse's
        return any(read(d / "type") == "Battery" and read(d / "scope") != "Device" for d in POWER.iterdir())
    except OSError:
        return False


def backlight(name):       # screen, kbd: the script fails without one
    return answer([CONFIG / "hypr/scripts/brightness", name]) is not None


def low_power(_):
    return (answer([CONFIG / "hypr/scripts/low-power", "status", "--json"]) or {}).get("available") is True


def game_mode(_):
    return (answer([CONFIG / "hypr/scripts/game-mode", "status", "--json"]) or {}).get("available") is True


def says(*command):
    """The first word one of the desktop's own scripts prints, "" when it can't run."""
    try:
        return (subprocess.run(command, capture_output=True, text=True, timeout=3).stdout.split() or [""])[0]
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ssh_server(_):
    return says(CONFIG / "hypr/scripts/remote-login", "status") in ("on", "off")


def firefox(_):     # started once: its settings are in its profile
    return says(CONFIG / "hypr/scripts/firefox-prefs", "status") not in ("", "none")


def fumon(_):       # uwsm's failed unit monitor, in its versions up to 0.26
    return says(CONFIG / "hypr/scripts/fumon", "status") in ("on", "off")


def trial(name):    # what is being tried on this machine only (ThemeLevels.qml's trials, docs/make-it-yours.md)
    try:
        lines = (HOME / ".config/quickshell/local/trials").read_text().splitlines()
    except OSError:
        return False
    return name in [line.partition("#")[0].strip() for line in lines]


def claude_accounts(_):
    return len(answer([CONFIG / "topbar/scripts/claude-accounts", "--all", "--json"]) or []) > 1


NEEDS = {"plugin": plugin, "trial": trial, "battery": battery, "firefox": firefox, "fumon": fumon, "ssh-server": ssh_server,
         "game-mode": game_mode, "low-power": low_power, "backlight": backlight, "claude-accounts": claude_accounts}


def met(needs):
    return not needs or any(NEEDS[n.partition(":")[0]](n.partition(":")[2]) for n in needs)


def load():
    """The pages in the sidebar's order, each row with its section's name and only where the machine has what it needs."""
    out = []
    for name in ORDER:
        page = json.loads((PAGES / (name + ".json")).read_text())
        rows = []
        for section in page.pop("sections"):
            for row in section["rows"]:
                if not met(row.pop("needs", None)):
                    continue
                if "run" in row:
                    row["run"] = [str(HOME) + a[1:] if a.startswith("~/") else a for a in row["run"]]
                rows.append({**row, "section": section["name"]})
        out.append({"id": name, **page, "rows": rows})
    return out


def find(pages, name):
    """(page, row) by the id of either, a page before a row."""
    name = name.lower()
    for page in pages:
        if page["id"] == name:
            return page["id"], ""
    return next(((p["id"], r["id"]) for p in pages for r in p["rows"] if r["id"] == name), None)


def main(args):
    pages = load()
    if args[:1] == ["find"] and len(args) == 2:
        found = find(pages, args[1])
        if not found:
            return 1
        print(*found)
    elif args == ["--json"]:
        print(json.dumps({"pages": pages}, ensure_ascii=False))
    elif not args:
        for page in pages:
            print("%-12s %s" % (page["id"], page["name"]))
            for row in page["rows"]:
                print("  %-28s %s" % (row["id"], " › ".join(filter(None, (row["section"], row["name"])))))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
