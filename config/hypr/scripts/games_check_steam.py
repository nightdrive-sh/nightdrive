"""What Steam itself says of a game it starts, for `games check` (games_check.py, #5924).

On an ARM Mac Steam and its games run in a VM (muvm, under FEX), so the game's processes aren't in this machine's /proc.
Steam's own logs tell the same on every machine:
- gameprocess_log.txt: each process of a game as it starts and ends, with its exit code, and "Remove ID from running
  list" once the game is over
- console_log.txt: the steps of a start (LaunchApp …): the command line, which names the Proton used, a dialog that waits
  for the user (a licence, a cloud conflict), and an error
- console-linux.txt: what the game and Proton print
Each is read only from where it ended when the check began (Tail), so an older run's lines never count.

Paths come in as arguments so the tests can give their own."""

import os
import re

import games_library

LOGS = {"process": "gameprocess_log.txt", "console": "console_log.txt", "output": "console-linux.txt"}
# In every start's output, whatever comes of the game: they would push the lines that matter out of the last ones
NOISE = re.compile(r"gameoverlayrenderer\.so|pressure-vessel-wrap|pv-locale-gen|pv-adverb|setlocale|"
                   r"(Adding|Removing) process \d+|uninstalled manifest|Background update loop|Manifest download|"
                   r"Downloading manifest|Download skipped|Nothing to do|Game Recording|ATTENTION: default value of option|skipping destruction")
STAMP = re.compile(r"^(\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\]\s*)+")
# Steps that say they wait for the user but go on by themselves, however long they take. ShowInterstitials isn't one: it
# goes on at once in most games, and stays where Steam has something to say first (a game that wants a controller)
PASSING = {"CreatingProcess", "ProcessingShaderCache"}
ASKED = {"ShowInterstitials": "a notice before the game, such as that it needs a controller", "ShowEula": "its licence"}
ANTICHEAT = ((re.compile(r"easyanticheat|^eac(_|$)", re.I), "Easy Anti-Cheat"), (re.compile(r"battleye", re.I), "BattlEye"))
ANTICHEAT_DEPTH = 3     # folders deep in the game's own: they sit beside its program


class Tail:
    """The lines a log gets after now. A log Steam starts over (it rotates them) is read from its beginning."""

    def __init__(self, path):
        self.path, self.rest = path, b""
        try:
            st = os.stat(path)
            self.at, self.inode = st.st_size, st.st_ino
        except OSError:
            self.at, self.inode = 0, None

    def lines(self):
        try:
            with open(self.path, "rb") as f:
                st = os.fstat(f.fileno())
                if st.st_size < self.at or (self.inode is not None and st.st_ino != self.inode):
                    self.at, self.rest = 0, b""
                self.inode = st.st_ino
                f.seek(self.at)
                new = f.read()
        except OSError:
            return []
        self.at += len(new)
        *whole, self.rest = (self.rest + new).split(b"\n")   # a line half written waits for its end
        return [w.decode("utf-8", "replace").rstrip("\r") for w in whole]


class Run:
    """One start of a game as Steam's logs tell it; read() takes in what they got since."""

    def __init__(self, root, appid):
        self.appid = appid
        self.tails = {k: Tail(os.path.join(root, "logs", name)) for k, name in LOGS.items()}
        self.pids, self.codes = set(), []       # the game's processes now; the exit codes of the ended ones
        self.started = self.ended = False
        self.heard = False                      # Steam took up the start at all
        self.command = ""                       # the command line Steam started it with
        self.asks = self.error = ""             # the step that waits for the user; Steam's own error
        self.step = ""                          # the step it is at, for a start that never gets further
        self.output = []

    def read(self):
        for line in self.tails["process"].lines():
            self.process(STAMP.sub("", line))
        for line in self.tails["console"].lines():
            self.console(STAMP.sub("", line))
        for line in self.tails["output"].lines():
            line = STAMP.sub("", line).strip()
            if line and not NOISE.search(line):
                self.output.append(line)
        del self.output[:-400]
        return self

    def process(self, line):
        m = re.match(r"AppID (\d+) adding PID (\d+)", line)
        if m and m[1] == self.appid:
            self.started, self.ended = True, False
            self.pids.add(int(m[2]))
            return
        m = re.match(r"AppID (\d+) no longer tracking PID (\d+), exit code (-?\d+)", line)
        if m and m[1] == self.appid:
            self.pids.discard(int(m[2]))
            self.codes.append(int(m[3]))
            return
        m = re.match(r"Remove (\d+) from running list", line)
        if m and m[1] == self.appid and self.started:
            self.ended = True
            self.pids.clear()

    def console(self, line):
        m = re.match(r"Game process added ?: AppID (\d+) (.*)", line)
        if m and m[1] == self.appid:
            self.command = m[2]
            return
        m = re.match(r"GameAction \[AppID (\d+), ActionID \d+\] : LaunchApp (.*)", line)
        if not m or m[1] != self.appid:
            return
        self.heard = True
        step = re.match(r"waiting for user response to (\w+)", m[2])
        now = re.match(r"changed task to (\w+)", m[2])
        self.step = now[1] if now else self.step
        if step:
            self.asks = "" if step[1] in PASSING else step[1]
        elif m[2].startswith(("continues", "changed task")):
            self.asks = ""
        elif re.search(r"fail|error", m[2], re.I):
            self.error = m[2][:200]

    def exit_code(self):
        """The game's own exit code: the last one Steam knows. -1 is a process Steam didn't start itself, so it can't say."""
        known = [c for c in self.codes if c != -1]
        return known[-1] if known else None


def steam_runs(proc="/proc"):
    """Whether Steam runs: its own program on a PC, the VM started for it on an ARM Mac."""
    for pid in filter(str.isdigit, os.listdir(proc)):
        try:
            with open(os.path.join(proc, pid, "cmdline"), "rb") as f:
                args = f.read().split(b"\0")
        except OSError:
            continue
        name = os.path.basename(args[0])
        if name == b"steam" or (name == b"muvm" and any(b"bin_steam.sh" in a for a in args)):
            return True
    return False


def running(root):
    """The appids of the games running now, by Steam's log: they aren't in this machine's /proc on an ARM Mac. Only for
    a Steam that runs, as one that crashed never logs a game's end; the next one to start begins with none."""
    apps = set()
    try:
        with open(os.path.join(root, "logs", LOGS["process"]), encoding="utf-8", errors="replace") as f:
            for line in f:
                line = STAMP.sub("", line)
                if line.startswith("Client version"):
                    apps.clear()
                elif m := re.match(r"AppID (\d+) adding PID", line):
                    apps.add(m[1])
                elif m := re.match(r"Remove (\d+) from running list", line):
                    apps.discard(m[1])
    except OSError:
        pass
    return apps


def install_dir(appid, root):
    for lib in games_library.steam_libraries(root):
        state = games_library.read_vdf(os.path.join(lib, f"appmanifest_{appid}.acf")).get("AppState", {})
        if state.get("installdir"):
            return os.path.join(lib, "common", state["installdir"])
    return ""


def proton(command):
    """The Proton in a start's command line, with its version, or "" for a native game: Steam runs
    '<library>/common/Proton - Experimental'/proton, or a compatibilitytools.d one (GE-Proton)."""
    m = re.search(r"(/[^'\"]*?/(?:common|compatibilitytools\.d)/([^/'\"]+))['\"]?/proton\b", command)
    if not m:
        return ""
    try:
        with open(os.path.join(m[1], "version"), encoding="utf-8") as f:
            version = f.read().split()[-1]     # "<time> experimental-11.0-20261221-x86_64"
    except (OSError, IndexError):
        version = ""
    return f"{m[2]} ({version})" if version and version not in m[2] else m[2]


def anticheat(folder):
    """The anti-cheat a game ships with, by its folders' and files' names, or ""."""
    if not folder:
        return ""
    base = folder.rstrip("/").count("/")
    for at, dirs, files in os.walk(folder):
        for name in dirs + files:
            for pattern, what in ANTICHEAT:
                if pattern.search(name):
                    return what
        if at.count("/") - base >= ANTICHEAT_DEPTH - 1:
            dirs.clear()
    return ""
