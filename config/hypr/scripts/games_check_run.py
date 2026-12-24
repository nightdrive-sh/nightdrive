"""Runs games for `games check` (games_check.py, #5924): each is started through Steam as the user would, watched until
its window has drawn for a while, and closed again. One at a time, never beside a game that runs already, and not on a
locked screen, where windows don't draw.

Whether it draws is told from pictures of its window's own buffer (grim -T, as `windows shot`): a few small ones,
compared. Nothing needs installing in the game for that, and it works for a game in the VM of an ARM Mac too, whose
frames can't be counted from outside.

A game is closed as its window's close button does; one that doesn't go (it asks, or hangs) has its own processes ended,
those whose environment says Steam started them for this game."""

import datetime
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time

import games_check
import games_check_steam as steamlog
import games_library
import games_running

HERE = os.path.dirname(os.path.realpath(__file__))
ARM = os.uname().machine == "aarch64"
POLL = 1
START_WAIT = 300        # Steam itself may have to start first, and compile shaders
ASK_WAIT = 30           # a step waiting this long for the user is a dialog, not one passing by
WINDOW_WAIT = 300 if ARM else 150       # Proton makes a new game's prefix first; under FEX all of it is slower
RESTART_WAIT = 15       # a game may end to be started again by Steam, or by its own launcher
WATCH = 20              # seconds a window is watched…
WATCH_STILL = 75        # …and one that hasn't moved, this long: a load screen
PICTURE_EVERY = 2
CLOSE_WAIT = 15
EDGE = 320              # px, the longer side of the compared pictures
DIFFERENT = 12          # of 255: less is a dither or a compression's noise
MOVED = 0.002           # of the pixels, to call a picture another
STEAM_CLASSES = {"steam", "steamwebhelper"}
ERROR_TITLES = ("program error", "fatal error", "unity crash", "crash report", "unhandled exception")


class Stop(Exception):
    """The check can't go on: said to the user as it is."""


class Desk:
    """What a check does to this machine. The tests give their own, with a clock of its own."""

    def __init__(self):
        self.inhibitor = None

    now = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)
    clients = staticmethod(games_running.hypr_clients)

    def start(self, appid):
        steam = shutil.which("steam")
        if not steam:
            raise Stop("Steam isn't installed")
        subprocess.Popen([steam, f"steam://rungameid/{appid}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    def picture(self, client, scale, out="-", kind="ppm"):
        """The window's own picture, or b"" (it went, or the screen is off)."""
        if not client.get("stableId"):
            return b""
        try:
            p = subprocess.run(["grim", "-T", str(client["stableId"]), "-s", f"{scale:.4f}", "-t", kind, out],
                               capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return b""
        return p.stdout if p.returncode == 0 else b""

    def close(self, client):
        subprocess.run(["hyprctl", "dispatch", f'hl.dsp.window.close({{ window = "address:{client["address"]}" }})'],
                       capture_output=True, timeout=10)

    def kill(self, pids, appid, sig):
        """Ends the game's processes: in Steam's VM on an ARM Mac, where their numbers are. A number is only trusted
        when its environment names the game, as it may be another process's by now."""
        script = ('for p in ' + " ".join(str(int(p)) for p in pids) + f'; do tr "\\0" "\\n" < /proc/$p/environ '
                  f'2>/dev/null | grep -qx "SteamAppId={int(appid)}" && kill -{sig} $p; done; true')
        argv = ["/bin/sh", "-c", script]
        if ARM and shutil.which("muvm"):
            argv = ["muvm", "--", *argv]
        subprocess.run(argv, input=b"", capture_output=True, timeout=30)

    def locked(self):
        p = subprocess.run(["bash", "-c", '. "$1/locks.sh"; locks_up; pgrep -u "$UID" -x hyprlock', "_", HERE],
                           capture_output=True, timeout=10)
        return bool(p.stdout.strip())

    def stay_awake(self):
        """The screen would go off, and lock, in the middle of a long check with nobody at the keys."""
        if shutil.which("systemd-inhibit"):
            self.inhibitor = subprocess.Popen(
                ["systemd-inhibit", "--what=idle:sleep", "--who=Games", "--why=Checking games", "sleep", "infinity"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def rest(self):
        if self.inhibitor:
            try:
                os.killpg(self.inhibitor.pid, signal.SIGTERM)
            except OSError:
                pass


def pixels(ppm):
    """A binary PPM's bytes, three a pixel; b"" when it isn't one."""
    parts = ppm.split(None, 4) if ppm.startswith(b"P6") else []
    if len(parts) < 4:
        return b""
    head = ppm.index(parts[3], ppm.index(parts[2], ppm.index(parts[1], 2) + len(parts[1])) + len(parts[2]))
    return ppm[head + len(parts[3]) + 1:]


def flat(px):
    """Whether the picture is one colour: black, or a window that never drew."""
    n = len(px) // 3
    odd = sum(1 for i in range(0, n * 3, 3) if max(abs(px[i + k] - px[k]) for k in range(3)) > DIFFERENT)
    return odd <= n * MOVED


def moved(a, b):
    """Whether two pictures of a window differ by more than noise; another size is another picture."""
    if len(a) != len(b):
        return True
    n = len(a) // 3
    return sum(1 for i in range(0, n * 3, 3) if max(abs(a[i + k] - b[i + k]) for k in range(3)) > DIFFERENT) > n * MOVED


def is_steams(client):
    return {client.get("class", "").lower(), client.get("initialClass", "").lower()} & STEAM_CLASSES


def in_vm(client):
    """A window of a program in Steam's VM: Hyprland sees muvm as its process, whatever the game."""
    try:
        with open(f"/proc/{int(client.get('pid', 0))}/comm", encoding="utf-8") as f:
            return client.get("xwayland", False) and f.read().startswith("muvm")
    except (OSError, ValueError):
        return False


def game_window(game, clients, before):
    """The game's window: its own by class or process, else a new one from Steam's VM that isn't Steam's (a native game
    there: neither its class nor its process says whose it is). The largest, as a splash or a tool window may be beside."""
    new = [c for c in clients if c["address"] not in before and not is_steams(c)]
    own = [c for c in new if games_running.window_of(game, [c])] or [c for c in new if in_vm(c)]
    return max(own, key=lambda c: c["size"][0] * c["size"][1], default=None)


class Check:
    """One game's run, from its start to its end."""

    def __init__(self, game, desk, root):
        self.game, self.desk = game, desk
        self.appid = game["id"].split(":", 1)[1]
        self.run = steamlog.Run(root, self.appid)
        self.folder = steamlog.install_dir(self.appid, root)
        self.before = {c["address"] for c in desk.clients()}
        self.window, self.crash_title = None, ""
        self.pictures = self.changes = 0
        self.drew = False
        self.last = b""
        self.began = desk.now()
        self.window_after = None

    def look(self):
        """Takes in the logs and the windows as they are now."""
        self.run.read()
        self.window = game_window(self.game, self.desk.clients(), self.before)
        if self.window and any(t in self.window.get("title", "").lower() for t in ERROR_TITLES):
            self.crash_title = self.window["title"]

    def tick(self):
        self.desk.sleep(POLL)
        self.look()

    def wait_start(self):
        """Until Steam has started it. (reason, detail) when it doesn't."""
        asked = None
        while not self.run.started:
            self.tick()
            t = self.desk.now()
            if self.run.error:
                return "no-start", self.run.error
            asked = (asked or t) if self.run.asks else None
            if asked and t - asked >= ASK_WAIT:
                return "no-start", f"Steam waits for an answer: {self.run.asks}"
            if t - self.began >= START_WAIT:
                if not self.run.heard:
                    raise Stop("Steam didn't answer: open it and log in, then check again")
                return "no-start", f"nothing ran in {START_WAIT} s"
        return None

    def gone(self):
        """Whether it ended by itself, and nothing started it again within RESTART_WAIT."""
        if not self.run.ended:
            return False
        end = self.desk.now() + RESTART_WAIT
        while self.run.ended and self.desk.now() < end:
            self.tick()
        return self.run.ended

    def ended(self):
        code = self.run.exit_code()
        if self.crash_title:
            return "crash", self.crash_title
        # 128 + a signal, or a program's own error
        return ("crash", f"exit code {code}") if code else ("exit", "")

    def wait_window(self):
        start = self.desk.now()
        while not self.window:
            self.tick()
            if not self.window and self.gone():
                return self.ended()
            if self.desk.now() - start >= WINDOW_WAIT and not self.window:
                return "no-window", f"in {WINDOW_WAIT} s"
        self.window_after = round(self.desk.now() - self.began)
        return None

    def shoot(self):
        px = pixels(self.desk.picture(self.window, min(1, EDGE / max(*self.window["size"], 1))))
        if not px:
            return
        self.pictures += 1
        self.drew = self.drew or not flat(px)
        if self.last and moved(self.last, px):
            self.changes += 1
        self.last = px

    def watch(self):
        """Until it has been seen moving for WATCH seconds, or still for WATCH_STILL."""
        start = shot = self.desk.now()
        while True:
            self.tick()
            t = self.desk.now()
            if self.crash_title:
                return "crash", self.crash_title
            if not self.window and self.gone():
                return self.ended()
            if self.window and t - shot >= PICTURE_EVERY:
                shot = t
                self.shoot()
            # Two changes: one is a window's first picture coming in
            moving = self.drew and self.changes >= 2 and self.window
            if t - start >= (WATCH if moving else WATCH_STILL):
                break
        if not self.window:
            return "no-window", "its window went, and it still ran"
        return None if self.drew or not self.pictures else ("blank", "")

    def close(self):
        """Closes it, and waits until Steam knows it ended, so the next one doesn't start beside it."""
        self.look()
        if self.run.started and not self.run.ended:
            if self.window:
                self.desk.close(self.window)
                self.wait_end()
            for sig in ("TERM", "KILL"):
                if self.run.ended:
                    break
                self.desk.kill(sorted(self.run.pids), self.appid, sig)
                self.wait_end()
            if not self.run.ended:
                raise Stop(f"{self.game['name']} doesn't close: close it, then check the rest")

    def wait_end(self):
        end = self.desk.now() + CLOSE_WAIT
        while not self.run.ended and self.desk.now() < end:
            self.tick()

    def result(self):
        """Runs it and says how it went; the game is closed whatever happens (^C too)."""
        try:
            self.desk.start(self.appid)
            failed = self.wait_start() or self.wait_window() or self.watch()
            moving = not failed and self.changes >= 2
            seen = self.window
            if seen:
                path = games_check.picture_file(self.game["id"])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                self.desk.picture(seen, min(1, 2 * EDGE / max(*seen["size"], 1)), path, "png")
            output = list(self.run.output)      # before the closing's own lines
        finally:
            self.close()
        reason, detail = failed or ("", "")
        proton = steamlog.proton(self.run.command)
        r = {"id": self.game["id"], "name": self.game["name"],
             "result": "fails" if failed else "plays" if moving else "opens", "reason": reason, "detail": detail,
             "checked": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "runs_on": proton, "emulator": emulator(), "anticheat": steamlog.anticheat(self.folder),
             "exit_code": self.run.exit_code() if failed else None, "window_after": self.window_after,
             "window": {"class": seen["class"], "title": seen["title"], "size": seen["size"]} if seen else None,
             "pictures": self.pictures, "changes": self.changes, "log": output[-15:]}
        r["cause"] = games_check.cause(r, output, self.run.asks)
        return r


def emulator():
    """FEX and its VM with their versions on an ARM Mac, "" elsewhere."""
    if not ARM:
        return ""
    found = []
    for name, package in (("FEX", "fex-emu"), ("muvm", "muvm")):
        try:
            p = subprocess.run(["rpm", "-q", "--qf", "%{VERSION}", package], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        if p.returncode == 0:
            found.append(f"{name} {p.stdout.strip()}")
    return ", ".join(found)


def ready(desk, games):
    if not shutil.which("grim") or not shutil.which("hyprctl"):
        raise Stop("A check needs Nightdrive's desktop (hyprctl and grim)")
    if desk.locked():
        raise Stop("The screen is locked: unlock it, then check")
    playing = games_library.steam_game_running() or next((g["name"] for g in games_running.mark_running(
        games_library.all_games()) if g["running"]), "")
    if playing:
        raise Stop("A game is running: quit it first")


def run(games, as_json, desk=None):
    desk = desk or Desk()
    root = games_library.steam_root()
    os.makedirs(games_check.state_dir(), exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))    # so the game is closed then too
    done, stopped = [], ""
    with open(os.path.join(games_check.state_dir(), "games-check.lock"), "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("Another check is running", file=sys.stderr)
            return 1
        try:
            ready(desk, games)
            desk.stay_awake()
            for i, g in enumerate(games, 1):
                if desk.locked():
                    raise Stop("The screen was locked: unlock it, then check the rest")
                print(f"{i}/{len(games)} {g['name']}…", file=sys.stderr, flush=True)
                r = Check(g, desk, root).result()
                games_check.save(r)
                done.append(r)
                print(f"    {games_check.words(r)}", file=sys.stderr, flush=True)
        except Stop as e:
            stopped = str(e)
            print(stopped, file=sys.stderr)
        except KeyboardInterrupt:
            stopped = "Stopped"
            print("Stopped; the game was closed", file=sys.stderr)
        finally:
            desk.rest()
    if as_json:
        print(json.dumps({"results": done, **({"stopped": stopped} if stopped else {})}, ensure_ascii=False))
    return 1 if stopped else 0
