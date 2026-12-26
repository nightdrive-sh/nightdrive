"""Steam's notices before a game starts, for one who has only a controller in hand (#5940; gamepad-home asks here).

Steam holds the start of a game made for a controller at "Grab a controller and kick back!" until OK is clicked, a
controller in the hand or not. Its own "Don't show this on future games" ends that for every game: a value in the user's
localconfig.vdf (WebStorage), which skip_recommended() sets. Steam reads the file as it starts and writes it over as it
quits, so it is changed only while Steam doesn't run. Steam's other notices (a game that can't do without a controller
and sees none, a PlayStation controller without Steam Input) say what the player needs to know: those stay, and Waiting
tells of one, so the controller can answer it where Steam doesn't hear the controller itself. A licence or a conflict of saves isn't among them: those are read first."""

import json
import os
import re
import subprocess
import sys
import time

import games_check_steam as steamlog
import games_library
from games_big_picture import NAME as BIG_PICTURE
from testwin_shot import locked

KEY = "Deck_ConfiguratorInterstitials"
CHECKBOX = KEY + "Checkbox_GamepadRecommended"          # "1": never again
# Steam takes the checkbox only with a list of games beside it, and a version seen
OTHERS = {KEY + "VersionSeen_GamepadRecommended": "1", "Deck_ConfiguratorInterstitialApps_GamepadRecommended": "[]"}
NOTICE = "ShowInterstitials"
PASSES = 1.5            # s: a start that has nothing to say goes through this step at once, one that waits this long shows it
GIVEN_UP = 600          # s after which a notice nobody answered is no longer looked for
STEP = re.compile(r"GameAction \[AppID (\d+), ActionID (\d+)\] : LaunchApp (.*)")


def with_choice(text):
    """localconfig.vdf's text with the notice turned off, the same text when it is already; None when the file isn't as known."""
    was = games_library.parse_vdf(text)
    store = was.get("UserLocalConfigStore", {})
    web = store.get("WebStorage") if isinstance(store, dict) else None
    if not isinstance(web, dict):
        return None         # Steam hasn't been used here yet
    if web.get(CHECKBOX) == "1":
        return text
    want = {CHECKBOX: "1", **{k: v for k, v in OTHERS.items() if k not in web}}
    block = re.search(r'^\t"WebStorage"\r?\n\t\{(\r?\n)', text, re.M)
    if not block:
        return None
    new = text
    if CHECKBOX in web:
        new = re.sub(rf'^(\t\t"{CHECKBOX}"\t\t)"[^"\n]*"', r'\1"1"', new, count=1, flags=re.M)
        del want[CHECKBOX]
    lines = "".join(f'\t\t"{k}"\t\t"{v}"{block[1]}' for k, v in want.items())
    new = new[:block.end()] + lines + new[block.end():]
    # Read back: everything else must be as it was
    web.update({CHECKBOX: "1"}, **want)
    return new if games_library.parse_vdf(new) == was else None


def skip_recommended(runs=steamlog.steam_runs, root=None):
    """Turns "Grab a controller" off for the user of Steam. True once it is off; False to be asked again: Steam runs,
    isn't here or hasn't been logged in to yet, or its file couldn't be read or written."""
    root = games_library.steam_root() if root is None else root
    folders = games_library.steam_users(root) if root else []
    done = bool(folders)
    for folder in folders:
        path = os.path.realpath(os.path.join(folder, "config", "localconfig.vdf"))
        try:
            with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                stat, text = os.fstat(f.fileno()), f.read()
            new = with_choice(text)
            if new is None or new == text:
                done = done and new is not None
                continue
            if runs():
                return False
            tmp = f"{path}.{os.getpid()}.tmp"
            try:
                with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
                    os.fchmod(f.fileno(), stat.st_mode & 0o777)
                    f.write(new)
                    f.flush()
                    os.fsync(f.fileno())
                now = os.stat(path)
                if (now.st_mtime_ns, now.st_size) != (stat.st_mtime_ns, stat.st_size) or runs():
                    return False            # Steam has just been there
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        except OSError as e:
            if not isinstance(e, FileNotFoundError):
                print(f"games: Steam's settings: {e}", file=sys.stderr, flush=True)
            done = False
    return done


class Waiting:
    """Whether Steam waits at a notice before a game, by its log, from when this was made on."""

    def __init__(self, root=None, clock=time.monotonic):
        self.root, self.clock = root, clock
        self.tail, self.at = None, None         # at: the start that waits (appid, action), and since when
        self.follow()

    def follow(self):
        root = self.root or games_library.steam_root()
        if root:
            self.tail = steamlog.Tail(os.path.join(root, "logs", steamlog.LOGS["console"]))

    def read(self):
        """The appid of the game a notice holds, or "". """
        if not self.tail:
            self.follow()           # Steam came after this did
            return ""
        for line in self.tail.lines():
            line = steamlog.STAMP.sub("", line)
            m = STEP.match(line)
            if not m:
                if line.startswith("Client version"):
                    self.at = None              # Steam started again: the notice went with the one before
                continue
            start = (m[1], m[2])
            if m[3].startswith("waiting for user response to " + NOTICE):
                self.at = (start, self.clock())
            elif self.at and self.at[0] == start:
                self.at = None
        if self.at and self.clock() - self.at[1] > GIVEN_UP:
            self.at = None
        return self.at[0][0] if self.at and self.clock() - self.at[1] >= PASSES else ""


def hyprctl(*args):
    try:
        return subprocess.run(["hyprctl", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def window(clients):
    """The address of the notice's window, "" when the player is in another one: then the button is that one's. A notice is
    always a small window of its own, so Steam's largest isn't it, unless it is the only one (Steam in the tray)."""
    ours = [c for c in clients if (c.get("class") or "").lower() == "steam" and c.get("mapped", True)]
    front = next((c for c in ours if c.get("focusHistoryID") == 0), None)
    if not front or BIG_PICTURE.search(front.get("title") or ""):
        return ""

    def area(c):
        w, h = c.get("size") or (0, 0)
        return w * h
    return "" if len(ours) > 1 and area(front) == max(map(area, ours)) else front["address"]


def answer(yes, ask=hyprctl, locked=locked):
    """OK (Return) or Cancel (Escape) to the notice. False when it isn't in front, or the screen is locked."""
    if locked():
        return False
    try:
        clients = json.loads(ask("-j", "clients"))
    except ValueError:
        return False
    at = window(clients) if isinstance(clients, list) else ""
    if not re.fullmatch(r"0x[0-9a-f]+", at):
        return False
    ask("dispatch", f'hl.dsp.send_shortcut({{ mods = "", key = "{"Return" if yes else "Escape"}", window = "address:{at}" }})')
    return True
