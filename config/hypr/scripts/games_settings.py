"""A Steam game's settings from Games (#6044): its Proton version, FPS cap, MangoHud and launch options.

They are Steam's own settings, so Steam's window shows the same: launch options in the user's localconfig.vdf (the cap
and MangoHud are words in them, games_options.py), a forced Proton in config.vdf (CompatToolMapping). Steam writes both
files over while it runs, so a change made then waits here (state_file) with the value it was made over, and goes in once
Steam has quit: by gamepad-home, which looks every now and then, by the next look at a game's settings, or as the game is
started (before_launch), which restarts Steam for it. A value changed in Steam meanwhile is the user's newer choice: it
stays, and the one that waited is dropped, with a word, as soon as Steam's file shows it.
  games settings GAME [--json]                    what they are, and what can be chosen here
  games settings GAME KEY=VALUE … [--json]        proton=NAME|default, fps=N|off, mangohud=on|off, options=TEXT
                                                  (from=TEXT: only if the options are still these)
  games settings GAME reset [--json]              all as Steam has them by itself
  games settings GAME restore tool=… options=… set_tool=… set_options=…
                                                  Claude's undo: what is still as it was set goes back to tool, options"""

import contextlib
import fcntl
import json
import os
import platform
import shutil
import subprocess
import sys
import time

import games_check_steam as steamlog
import games_library
import games_options
import steam_config
import steam_tools

APPS = ["UserLocalConfigStore", "Software", "Valve", "Steam", "apps"]
CAPS = (30, 40, 60, 90, 120, 144)
HIGHEST = 1000
QUITS = 90              # s for Steam to quit in: under FEX it takes its time
MANGOHUD_HINT = "sudo dnf install mangohud"
WORDS = {"options": "launch options", "tool": "Proton version"}


class Refused(Exception):
    """What to tell the user."""


def state_file():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(games_library.HOME, ".local/state")
    return os.path.join(base, "nightdrive", "games-settings.json")


@contextlib.contextmanager
def lock():
    """One change at a time: Games, Claude, a start and gamepad-home may all be at it."""
    os.makedirs(os.path.dirname(state_file()), exist_ok=True)
    with open(state_file() + ".lock", "w", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def waiting():
    """The changes that wait for Steam to quit: [{"kind": options|tool, "user", "appid", "name", "was", "to"}]."""
    try:
        with open(state_file(), encoding="utf-8") as f:
            found = json.load(f)["waiting"]
        return [w for w in found if {"kind", "user", "appid", "name", "was", "to"} <= set(w)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def keep(changes):
    path = state_file()
    if not changes:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        return
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"waiting": changes}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def file_of(root, kind, user):
    return os.path.join(root, "config", "config.vdf") if kind == "tool" \
        else os.path.join(root, "userdata", user, "config", "localconfig.vdf")


def place(kind, appid):
    return [*steam_tools.MAPPING, appid, "name"] if kind == "tool" else [*APPS, appid, "LaunchOptions"]


def value_in(tree, kind, appid):
    found = steam_config.get(tree, place(kind, appid))
    return steam_config.unescape(found) if isinstance(found, str) else ""


def in_steam(root, kind, user, appid):
    return value_in(games_library.read_vdf(file_of(root, kind, user)), kind, appid)


def edits(tree, change):
    """The change as steam_config.edited() takes it."""
    at = place(change["kind"], change["appid"])
    if change["kind"] == "options":
        return [(at, change["to"] or None)]
    if not change["to"]:
        return [(at[:-1], None)]
    # As Steam writes one the user has forced
    config = [] if steam_config.get(tree, [*at[:-1], "config"]) is not None else [([*at[:-1], "config"], "")]
    return [(at, change["to"]), *config, ([*at[:-1], "priority"], "250")]


def changed(changes, lost=None):
    """changes as steam_config.write() takes them: a function of the file's text. One that Steam's own newer value has
    overtaken goes to lost."""
    def change(text):
        tree, todo = games_library.parse_vdf(text), []
        for c in changes:
            now = value_in(tree, c["kind"], c["appid"])
            if now not in (c["was"], c["to"]):
                if lost is not None:
                    lost.append(c)
            elif now != c["to"]:
                todo += edits(tree, c)
        return steam_config.edited(text, todo)
    return change


def settle(root):
    """Lets go of what waits in vain: Steam's file has a value of its own by now, or the account has gone from here."""
    for c in waiting():
        try:
            with open(file_of(root, c["kind"], c["user"]), encoding="utf-8", errors="surrogateescape", newline="") as f:
                text = f.read()
            now = value_in(games_library.parse_vdf(text), c["kind"], c["appid"])
        except FileNotFoundError:
            if c["kind"] == "tool" or os.path.isdir(os.path.join(root, "userdata", c["user"])):
                continue        # only for now: the account is still here
            why = "Steam's settings for that account are no longer on this computer"
        except OSError:
            continue
        else:
            if now == c["was"] or not steam_config.whole(text):
                continue
            why = "" if now == c["to"] else "It was changed in Steam after you changed it in Games"
        keep([w for w in waiting() if w != c])
        if why:
            notify(f"{c['name']}: Steam's {WORDS[c['kind']]} kept", why)


def apply(root=None, runs=steamlog.steam_runs):
    """Puts what waits into Steam's files, unless Steam runs. What can't be written goes on waiting, and what the others
    wait for isn't held up by it: returns why, a line for each such file. The caller has the lock."""
    root = root or games_library.steam_root()
    if not waiting() or not root:
        return []
    settle(root)
    errors = []
    if runs():
        return errors
    for path in dict.fromkeys(file_of(root, c["kind"], c["user"]) for c in waiting()):
        mine, lost = [c for c in waiting() if file_of(root, c["kind"], c["user"]) == path], []
        try:
            steam_config.write(path, changed(mine, lost), runs)
        except steam_config.Busy:
            continue
        except steam_config.Unknown as e:
            errors.append(f"Steam's settings aren't as they used to be ({e})")
        except OSError as e:
            errors.append(f"Couldn't write Steam's settings: {e.strerror or e}")
        else:
            keep([c for c in waiting() if c not in mine or c in lost])      # lost: settle() tells of it at the next look
    return errors


def notify(title, body):
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "Games", "-i", "gamepad-2", "-t", "10000", title, body],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


told = []       # what gamepad-home's log has already


def look():
    """For gamepad-home: what waits goes in once Steam has quit."""
    if not os.path.exists(state_file()):
        return
    with lock():
        errors = apply()
    if errors != told:
        told[:] = errors
        for e in errors:
            print(f"games: {e}", file=sys.stderr, flush=True)


class Game:
    """One game's settings as they are, or will be once what waits is in."""

    def __init__(self, game, root=None):
        self.game, self.appid = game, game["id"].split(":", 1)[1]
        self.root = root or games_library.steam_root()
        users = games_library.steam_users(self.root) if self.root else []
        if not users:
            raise Refused("Log in to Steam first")
        if len(users) > 1:
            raise Refused("Steam has several users and none logged in last: log in to Steam first")
        self.folder, self.user = users[0], os.path.basename(users[0])
        self.apps = games_library.steam_apps(self.root)
        self.problem = ""       # what to say of a change that was made all the same
        self.read()

    def read(self):
        self.wait = {c["kind"]: c for c in waiting() if c["appid"] == self.appid and c["user"] in ("", self.user)}
        self.steam = {k: in_steam(self.root, k, self.user, self.appid) for k in WORDS}
        self.now = {k: self.wait[k]["to"] if k in self.wait else v for k, v in self.steam.items()}

    def windows(self, tool=None):
        return steam_tools.windows(self.appid, self.now["tool"] if tool is None else tool, self.apps, self.folder)

    @staticmethod
    def mangohud():
        """yes, missing (it could be installed), or no: on an ARM Mac the game is an x86 one under FEX, and Fedora's MangoHud isn't."""
        if platform.machine() == "aarch64":
            return "no"
        return "yes" if shutil.which("mangohud") else "missing"

    def shown(self):
        words, tool, hud = games_options.read(self.now["options"]), self.now["tool"], self.mangohud()
        protons = [{"id": "", "label": "Steam's choice"}, *steam_tools.choices(self.root, self.apps)]
        value = steam_tools.resolve(tool, self.apps)
        for one in dict.fromkeys((self.steam["tool"], tool)):       # set in Steam, or since removed: shown as it is
            if steam_tools.resolve(one, self.apps) not in [p["id"] for p in protons]:
                name = steam_tools.label(one, self.root, self.apps)
                protons.append({"id": steam_tools.resolve(one, self.apps),
                                "label": name if not self.windows(one) else name + " (not installed)"})
        caps = sorted({*CAPS, words["fps"]} - {0})
        return {
            "id": self.game["id"], "name": self.game["name"], "waiting": bool(self.wait), "steam_runs": steamlog.steam_runs(),
            "default": not self.now["options"] and not tool,
            "proton": {"value": value, "choices": protons, "linux": steam_tools.made_for_linux(self.appid, self.apps)},
            "fps": {"value": words["fps"], "choices": [0, *caps], "available": self.windows() or hud == "yes"},
            "mangohud": {"value": words["mangohud"], "available": hud, "install": MANGOHUD_HINT if hud == "missing" else ""},
            "options": self.now["options"], "tool": tool}      # both as Steam has them: what an undo puts back

    def change(self, wants):
        """The new values of {"tool", "options"} for what is asked. Refused when it can't be had here."""
        new = dict(self.now)
        if "from" in wants and wants["from"] != self.now["options"]:
            raise Refused("The launch options were changed in Steam meanwhile: they are shown as they are now")
        if "options" in wants:
            new["options"] = wants["options"].strip()
        if "proton" in wants:
            new["tool"] = self.tool(wants["proton"])
        words, was = games_options.read(new["options"]), self.windows()
        fps, hud = wants.get("fps", words["fps"]), wants.get("mangohud", words["mangohud"])
        windows, have = self.windows(new["tool"]), self.mangohud()
        missing = f"MangoHud isn't installed: {MANGOHUD_HINT}" if have == "missing" else "MangoHud doesn't work on this computer"
        if hud and "mangohud" in wants and have != "yes":
            raise Refused(missing)
        if fps and "fps" in wants and not windows and have != "yes":
            raise Refused(f"A Linux game's FPS cap needs MangoHud. {missing}")
        # A cap goes by another way once the game runs on something else
        asked = "fps" in wants or "mangohud" in wants
        if asked or (fps and windows != was and (windows or have == "yes")):
            try:
                line = new["options"]
                if windows != was:
                    line = games_options.write(line, 0, words["mangohud"], was)
                new["options"] = games_options.write(line, fps, hud, windows)
            except ValueError as e:
                if asked:
                    raise Refused(str(e)[:1].upper() + str(e)[1:]) from e
                # A new Proton alone doesn't fail for it, but the cap may not be heard any more
                self.problem = "The FPS cap was left as it was written: with this Proton it may not work"
        return new

    def restored(self, wants):
        """What an undo puts back: each of the two its change set, unless something else has changed it since."""
        new = dict(self.now)
        for kind in WORDS:
            if wants["set_" + kind] == wants[kind]:
                continue
            if self.now[kind] != wants["set_" + kind]:
                raise Refused(f"{self.game['name']}'s {WORDS[kind]} have been changed since: left as they are")
            new[kind] = wants[kind]
        return new

    def tool(self, name):
        if name.lower() in ("", "default"):
            return ""
        for p in steam_tools.choices(self.root, self.apps):
            if name.lower() in (p["id"].lower(), p["label"].lower()) or steam_tools.resolve(name, self.apps) == p["id"]:
                return p["id"]
        for one in (self.now["tool"], self.steam["tool"]):      # one that isn't among the installed
            if one and name in (one, steam_tools.resolve(one, self.apps)):
                return one
        raise Refused(f"No such Proton installed: {name}")

    def set(self, new):
        """Keeps the new values, and puts them into Steam's files if it doesn't run. Refused, with nothing changed, when
        one of the files isn't as known."""
        others = [c for c in waiting() if not (c["appid"] == self.appid and c["user"] in ("", self.user))]
        mine = []
        for kind, value in new.items():
            was = self.wait[kind]["was"] if kind in self.wait else self.steam[kind]
            if value != was:
                mine.append({"kind": kind, "user": "" if kind == "tool" else self.user, "appid": self.appid,
                             "name": self.game["name"], "was": was, "to": value})
        for c in mine:      # tried on both files before either is written
            try:
                with open(file_of(self.root, c["kind"], c["user"]), encoding="utf-8", errors="surrogateescape", newline="") as f:
                    changed([c])(f.read())
            except steam_config.Unknown as e:
                raise Refused(f"Steam's settings aren't as they used to be ({e}): nothing was changed") from e
            except OSError as e:
                raise Refused(f"Couldn't read Steam's settings: {e.strerror or e}") from e
        keep(others + mine)
        return apply(self.root)


def quit_steam(steam, sleep=time.sleep):
    """Whether Steam quit in QUITS seconds."""
    until = time.monotonic() + QUITS
    with contextlib.suppress(subprocess.TimeoutExpired):
        subprocess.run([steam, "-shutdown"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=QUITS, check=False)
    while steamlog.steam_runs():
        if time.monotonic() > until:
            return False
        sleep(0.5)
    return True


def waits(game):
    appid = game["id"].split(":", 1)[1]
    return [c for c in waiting() if c["appid"] == appid]


def before_launch(game):
    """What waits for this game goes in before it starts. True when Steam has to be restarted for it: restart_and()
    then starts the game, apart from the one who asked, as Steam may take a minute to quit."""
    if not waits(game):
        return False
    if steamlog.steam_runs():
        if not steamlog.running(games_library.steam_root()):
            return True
        notify(f"{game['name']}'s new settings wait", "Another game is running: they are used once Steam has been restarted")
        return False
    with lock():
        errors = apply()
        if errors and waits(game):      # Steam's files have changed their ways: the game still starts, as it did before
            keep([c for c in waiting() if c not in waits(game)])
            notify(f"{game['name']} starts with the settings from before", errors[0])
    return False


def restart_and(game, steam, start):
    """Quits Steam, puts in what waits, and start()s the game, which brings Steam back. One at a time: a second press
    of Play meanwhile does nothing, and another game says why it doesn't start."""
    os.makedirs(os.path.dirname(state_file()), exist_ok=True)
    with open(state_file() + ".restart", "a+", encoding="utf-8") as f:
        f.seek(0)
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if f.read() != game["id"]:
                notify(f"{game['name']} wasn't started", "Steam is just restarting for another game: start it once Steam is back")
            return
        f.truncate(0)
        f.write(game["id"])
        f.flush()
        notify(f"Restarting Steam for {game['name']}", "Its new settings need it")
        if not quit_steam(steam):
            notify(f"{game['name']} wasn't started", "Steam didn't quit, and the new settings need it to. Quit Steam and try again")
            return
        before_launch(game)
        start()


def wanted(args):
    """KEY=VALUE … as change() takes them."""
    if args == ["reset"]:
        return {"proton": "", "options": ""}
    if args[:1] == ["restore"]:         # Steam's own values as they were read, whatever is in them
        out = dict(a.split("=", 1) for a in args[1:] if "=" in a)
        if set(out) != {*WORDS, *("set_" + k for k in WORDS)}:
            raise Refused("restore takes tool=, options=, set_tool= and set_options=")
        return out
    out = {}
    for a in args:
        key, eq, value = a.partition("=")
        if key == "fps" and value.lower() in ("off", "0"):
            out[key] = 0
        elif key == "fps" and value.isdecimal() and 10 <= int(value) <= HIGHEST:
            out[key] = int(value)
        elif key == "mangohud" and value in ("on", "off"):
            out[key] = value == "on"
        elif key == "from" and eq or key in ("proton", "options") and eq and value.isprintable():
            out[key] = value
        else:
            raise Refused(f"Not understood: {a} (proton=NAME|default, fps={10}-{HIGHEST}|off, mangohud=on|off, options=TEXT, reset)")
    return out


def words(s):
    """For a terminal."""
    hud = {"yes": "", "missing": f"  (not installed: {s['mangohud']['install']})", "no": "  (not on this computer)"}
    label = next(p["label"] for p in s["proton"]["choices"] if p["id"] == s["proton"]["value"])
    lines = [s["name"], f"  proton    {label}", f"  fps       {s['fps']['value'] or 'no cap'}",
             f"  mangohud  {'on' if s['mangohud']['value'] else 'off'}{hud[s['mangohud']['available']]}",
             f"  options   {s['options'] or 'none'}"]
    if s["waiting"] and s["steam_runs"]:
        lines.append("  These are used once Steam has been restarted: starting the game does it")
    if s.get("problem"):
        lines.append("  " + s["problem"])
    return "\n".join(lines)


def main(args, as_json, games):
    if not args:
        return 2
    try:
        game = next((g for g in games if args[0].casefold() in (g["id"].casefold(), g["name"].casefold())), None)
        if not game or game["source"] != "steam" or game["state"] == "library":
            raise Refused(f"No Steam game installed: {args[0]} (games list shows them)")
        want = wanted(args[1:])
        with lock():
            apply()         # why it can't is said when something is changed; what is there can still be seen
            one = Game(game)
            if want:
                errors = one.set(one.restored(want) if "set_tool" in want else one.change(want))
                one.read()
                if errors and one.wait:
                    one.problem = f"{errors[0]}. It is tried again later"
            shown = one.shown() | ({"problem": one.problem} if one.problem else {})
            if want:        # for Claude's undo: what this left
                shown |= {"set_" + kind: one.now[kind] for kind in WORDS}
    except Refused as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(shown, ensure_ascii=False) if as_json else words(shown))
    return 0
