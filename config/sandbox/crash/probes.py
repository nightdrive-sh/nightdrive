"""What each service holds or does, looked at before the kill and after it: running again isn't enough, a sensor that is
up but deaf looks the same to systemd.

A probe has prepare() (what the service needs to run here, before it starts), before() (its state, or a first try that
it works), down() (right after the kill: work that comes while it is away) and after(), tried again until it returns ""
(all as before) or the time is up, and then its text is the finding. `says` is what the report tells of a good one."""
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import bus

HOME = Path.home()
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent"))
STATE = HOME / ".local/state/nightdrive"
HUB_FILES = Path("/tmp/crash-hub-files")      # hubserver.py: what the test's Hub has
COREDUMP = "fc2e22bc6ee647b6b90729ab34a250b1"  # systemd-coredump's MESSAGE_ID
POKE_S = 2          # s between tries: a sensor just started may not listen yet


def run(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=30, **kw)


class Probe:
    says = ""

    def prepare(self): pass
    def before(self): pass
    def down(self): pass
    def after(self): return ""


class Poke(Probe):
    """A sensor: something is done that it watches, and its signal has to come. Only signals from after the restart
    count, as the bus itself remembers the earlier ones."""

    def __init__(self, topics, act, says):
        self.topics, self.act, self.says = topics, act, says
        self.since, self.poked, self.n = 0, 0, 0

    def before(self):
        self.since = self.poked = 0

    def after(self):
        now = time.time()
        self.since = self.since or now
        if now - self.poked >= POKE_S:
            self.poked, self.n = now, self.n + 1
            self.act(self.n)
        return "" if bus.came(self.topics, self.since) else f"runs, but sends no {' or '.join(self.topics)}"


def poke_download(n):
    d = HOME / "Downloads"
    d.mkdir(exist_ok=True)
    (d / f"crash-{time.time():.0f}-{n}.txt").write_text("x")


def poke_window(n):
    run("hyprctl", "dispatch", f"hl.dsp.focus({{ workspace = {8 + n % 2} }})")


def poke_mute(_):
    run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle")


def poke_mic(n):
    if n == 1:      # a microphone to record from: the container has none
        run("pactl", "load-module", "module-null-sink", "media.class=Audio/Source/Virtual", "sink_name=crashmic")
    subprocess.Popen(["timeout", "1", "pw-record", "--target", "crashmic", "/tmp/crash.wav"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def poke_lock(n):
    # The session by its id: this program isn't in it, and logind's user/self and session/auto are the caller's
    sid = run("loginctl", "show-user", str(os.getuid()), "-P", "Display").stdout.strip()
    path = run("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager",
               "GetSession", "s", sid).stdout.split('"')
    if len(path) > 1:
        run("busctl", "call", "org.freedesktop.login1", path[1], "org.freedesktop.login1.Session", "SetLockedHint", "b",
            "true" if n % 2 else "false")


def poke_crash(n):
    # Only the journal's record of one: a real core dump would go to the host's systemd-coredump. A name of its own
    # each time, as the sensor tells of the same program once in a while
    fields = [f"MESSAGE_ID={COREDUMP}", "MESSAGE=a crash made up by sandbox crash", f"COREDUMP_UID={os.getuid()}",
              f"COREDUMP_COMM=crashtest{time.time():.0f}{n}", "COREDUMP_EXE=/usr/bin/crashtest",
              "COREDUMP_SIGNAL_NAME=SIGSEGV"]
    run("logger", "--journald", input="\n".join(fields) + "\n")


class Broker(Probe):
    """The bus: its states from its file, its listeners (the bar, the sensors, Companion) connected again."""
    says = "states kept, listeners back"

    def before(self):
        bus.ask("emit", msg={"t": "user.crashtest", "kind": "state", "data": {"value": "kept"}})
        first = bus.clients()
        time.sleep(1.5)                       # it saves at most once a second (states_file.SAVE_S)
        # Those there at both looks: a command that asked something and went isn't a listener
        self.states, self.clients = bus.states(), bus.clients() & first

    def after(self):
        now = bus.states()
        lost = [f"{t}{f' [{k}]' if k else ''}" for t, k in self.states if (t, k) not in now]
        if lost:
            return "states lost: " + ", ".join(lost)
        if now.get(("user.crashtest", "")) != {"value": "kept"}:
            return "a state came back with another value"
        lost = self.clients - bus.clients()
        return f"didn't connect again: {', '.join(sorted(lost.elements()))}" if lost else ""


class Http(Probe):
    """A server that has to give the same answer as before."""

    def __init__(self, url, pick, says):
        self.url, self.pick, self.says = url, pick, says

    def get(self):
        ctx = ssl._create_unverified_context() if self.url.startswith("https") else None
        try:
            with urllib.request.urlopen(self.url, timeout=3, context=ctx) as r:
                return self.pick(r.read())
        except ConnectionResetError:
            return "refused"         # Companion hangs up on whoever isn't tailscaled: it is there, and says so
        except OSError as e:
            return f"no answer: {e}"

    def before(self):
        self.was = self.get()

    def after(self):
        now = self.get()
        if str(now).startswith("no answer"):
            return f"{self.url} gives {now}"
        return "" if now == self.was else f"{self.url} answers otherwise than before"


class LogsAlert(Probe):
    says = "an error in a picked log still tells"
    log = HOME / "crash-test.log"

    def prepare(self):
        self.log.write_text("start\n")
        run("logs", "alert", "add", f"file:{self.log}")

    def before(self):
        self.since = 0

    def after(self):
        self.since = self.since or time.time()
        with open(self.log, "a") as f:
            f.write("ERROR crash test\n")
        return "" if bus.came(["log.error"], self.since) else "runs, but sends no log.error"


class HubLive(Probe):
    """The Hub client against a Hub in memory: a task added while it is down is the queue that has to be sent."""
    says = "a task added meanwhile reached the Hub"
    names = ("Before the crash", "During the crash")

    @staticmethod
    def serve():
        HUB_FILES.unlink(missing_ok=True)
        subprocess.Popen([sys.executable, "-I", str(Path(__file__).with_name("hubserver.py"))])

    def prepare(self):
        self.serve()
        for _ in range(50):
            if HUB_FILES.exists():
                break
            time.sleep(0.1)
        r = run("nightdrive", "hub", "join", "--no-timer", json.loads(HUB_FILES.read_text())["url"])
        self.joined = r.returncode == 0 or r.stdout + r.stderr

    @staticmethod
    def write(name):
        run("tasks", "add", name)

    @staticmethod
    def there(name):
        return any(name in text for text in json.loads(HUB_FILES.read_text())["files"].values())

    def before(self):
        self.write(self.names[0])

    def down(self):
        self.write(self.names[1])

    def after(self):
        if self.joined is not True:
            return f"didn't join the test's Hub: {self.joined}"
        missing = [n for n in self.names if not self.there(n)]
        return f"not on the Hub: {', '.join(missing)}" if missing else ""


class File(Probe):
    """A state file the service writes: written again after the restart, or left as it was, and always whole JSON."""

    def __init__(self, path, says, again=False):
        self.path, self.says, self.again = path, says, again

    def read(self):
        got = json.loads(self.path.read_text())
        return {k: v for k, v in got.items() if k != "updated"} if isinstance(got, dict) else got

    def before(self):
        self.was = self.read() if self.path.exists() else None

    def down(self):
        self.killed = time.time()

    def after(self):
        try:
            now = self.read()
        except (OSError, ValueError) as e:
            return f"{self.path.name}: {e}"
        if self.again and self.path.stat().st_mtime < self.killed:
            return f"{self.path.name} isn't written after the restart"
        return "" if self.again or now == self.was else f"{self.path.name} changed"


class Snippets(File):
    def prepare(self):
        run(str(HOME / ".config/hypr/scripts/snippets"), "set", ";crash", "kept")


class HomeAssistant(Probe):
    """No Home Assistant here: with no rule that names an entity the service only waits, which is what most have."""

    def prepare(self):
        f = HOME / ".config/nightdrive/home-assistant"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('HA_URLS="http://127.0.0.1:9"\nHA_TOKEN=none\n')


class One(Probe):
    """A supervisor of its own (desktop-shell, idle): what it runs is there again, once, with the old one gone."""

    def __init__(self, comm):
        self.comm, self.says = comm, f"one {comm} again"

    def pids(self):
        return set(run("pgrep", "-x", self.comm).stdout.split())

    def before(self):
        self.was = self.pids()

    def after(self):
        now = self.pids()
        return "" if len(now) == 1 and not now & self.was else f"{len(now)} {self.comm} run, {len(now & self.was)} of them the old one"


def session_probes():
    """For the session's programs (session.supervised)."""
    return {"nightdrive-daemon-desktop-shell.service": One("qs"), "nightdrive-daemon-idle.service": One("hypridle")}


def probes():
    s = "nightdrive-signals"
    return {
        f"{s}.service": Broker(),
        f"{s}-devices.service": Poke(["audio.muted"], poke_mute, "a mute still tells"),
        f"{s}-downloads.service": Poke(["download.done"], poke_download, "a download still tells"),
        f"{s}-hyprland.service": Poke(["workspace.changed"], poke_window, "a workspace change still tells"),
        f"{s}-journal.service": Poke(["app.crashed"], poke_crash, "a crash still tells"),
        f"{s}-logind.service": Poke(["lock", "unlock"], poke_lock, "a lock still tells"),
        f"{s}-pipewire.service": Poke(["mic.in_use"], poke_mic, "a recording still tells"),
        "nightdrive-companion.service": Http("http://127.0.0.1:8747/", len, "answers on its port as before"),
        "nightdrive-localsend.service": Http("https://127.0.0.1:53317/api/localsend/v2/info",
                                             lambda b: json.loads(b).get("fingerprint"), "the same certificate"),
        "nightdrive-logs-alert.service": LogsAlert(),
        "nightdrive-hub-live.service": HubLive(),
        "nightdrive-chat-watch.service": File(STATE / "chat/unseen.json", "unseen kept"),
        "nightdrive-controllers.service": File(RUNTIME / "nightdrive/controllers.json", "its state written again", True),
        "nightdrive-snippets.service": Snippets(HOME / ".config/nightdrive/snippets.json", "the snippets kept"),
        "nightdrive-home-assistant-signals.service": HomeAssistant(),
    }
