"""Ends a heavy turn's program that has stopped using the GPU while others wait for its turn (#6368).

On 30.12.2026 a game that had been refused one of the GPU's queues (gpu_queues.py) waited for a picture for ever, and kept
everyone else waiting for more than ten minutes: a turn has no longest time, as a game may well be played for an hour.

What is looked at is the time on the GPU that the driver tells of each client (drm-engine-* in /proc/PID/fdinfo), of the
command and all it started. Cold Start's hidden_shot.sh has Hyprland start its game, so a game or browser started since by
someone else in a folder of the command's is looked at too, but never ended here: the script does that at its own end.
Not judged, so never ended:
  - where the driver doesn't tell it (asahi)
  - a program that hasn't had the GPU open yet: it may be building, or do its work in a container, which isn't below it
"""
import os
import re
import signal
import threading
import time

import gpu_history
import gpu_who

STUCK = 300         # s without any time on the GPU
LOOK = 15           # s between looks
END = 10            # s from SIGTERM to SIGKILL


def engines(text):
    """(client, ns on the GPU) of a /proc/PID/fdinfo/FD, or None: not the GPU's, or its driver doesn't tell."""
    client = re.search(r"^drm-client-id:\s*(\d+)", text, re.M)
    times = re.findall(r"^drm-engine-\S+:\s*(\d+) ns", text, re.M)
    return (client[1], sum(map(int, times))) if client and times else None


def used(pid):
    """{client: ns on the GPU} of the GPU files pid has open."""
    out = {}
    try:
        fds = os.listdir(f"/proc/{pid}/fdinfo")
    except OSError:
        return out      # gone
    for fd in fds:
        try:
            with open(f"/proc/{pid}/fdinfo/{fd}", encoding="utf-8") as f:
                found = engines(f.read())
        except OSError:
            continue
        if found:
            out[found[0]] = found[1]
    return out


def clients():
    """Those that are open now, whoever has them. A game started by Hyprland is given one of Hyprland's: not its own."""
    return {c for d in os.listdir("/proc") if d.isdigit() for c in used(d)}


def below(pids):
    """Those of pids that live and all they have started."""
    children = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            children.setdefault(gpu_who.parent(d), []).append(int(d))
    out, look = set(), list(pids)
    while look:
        if (pid := look.pop()) not in out:
            out.add(pid)
            look += children.get(pid, [])
    return out


def runs(pid):
    """(its program's name, the folder it runs in), "" for what can't be told."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            name = os.path.basename(f.read().split(b"\0")[0]).decode(errors="replace")
        return name, os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return "", ""


class Watch:
    """Looks at pid in a thread until over(). held_up(): whether anyone waits for its turn; heavy: a pattern for the names
    of games and browsers; others: clients() before pid began."""

    def __init__(self, pid, held_up, heavy, others, say):
        self.held_up, self.heavy, self.say, self.why = held_up, heavy, say, ""
        self.others, self.start = others, gpu_who.began(pid)
        self.known = {pid: gpu_who.began(pid)}      # {pid: when it began}: one whose parent has gone is still its
        self.times, self.moved = {}, time.monotonic()       # monotonic stands still while the Mac sleeps
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.watch, name="stuck", daemon=True)
        self.thread.start()

    def over(self):
        """Its program has ended: why this ended it, or "". Returns once all it had started has ended too, if so."""
        self.done.set()
        self.thread.join()
        return self.why

    def living(self):
        """The pids, those started since the last look too."""
        mine = [p for p, t in self.known.items() if t and gpu_who.began(p) == t]
        self.known = {p: t for p in below(mine) if (t := gpu_who.began(p))}
        return list(self.known)

    def beside(self):
        """The games and browsers begun since in a folder of its own, by another program."""
        folders = {runs(p)[1] for p in self.known} - {""}
        out = []
        for d in os.listdir("/proc"):
            if d.isdigit() and int(d) not in self.known and gpu_who.began(d) >= self.start > 0:
                name, folder = runs(d)
                if folder in folders and self.heavy.fullmatch(name):
                    out.append(int(d))
        return out

    def look(self):
        """Whether it is stuck: it has had the GPU open, and its time there hasn't grown for STUCK s."""
        now = {}
        for pid in self.living() + self.beside():
            now.update((c, ns) for c, ns in used(pid).items() if c not in self.others)
        if any(ns > self.times.get(client, 0) for client, ns in now.items()) or not (self.times or now):
            self.moved = time.monotonic()
        self.times.update(now)
        return time.monotonic() - self.moved >= STUCK

    def watch(self):
        # The turn's own signals are for the main thread's handlers and signal_from
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
        while not self.done.wait(LOOK):
            if self.look() and self.held_up() and not self.done.is_set():
                self.why = f"no time on the GPU in {gpu_history.span(time.monotonic() - self.moved)} while others waited for it"
                self.say(f"nightdrive gpu: stopped as stuck: {self.why}")
                self.end()
                return

    def end(self):
        """All of it, as a script's end leaves its game running: asked first, then killed."""
        beside = {p: gpu_who.began(p) for p in self.beside()}
        self.send(signal.SIGTERM)
        until = time.monotonic() + END
        while self.living() and time.monotonic() < until:
            time.sleep(0.1)
        # One the kernel won't let go of keeps its turn: the GPU isn't to be trusted with the next one then
        while self.living():
            self.send(signal.SIGKILL)
            time.sleep(0.1)
        until = time.monotonic() + END
        while left := [p for p, t in beside.items() if t and gpu_who.began(p) == t]:
            if time.monotonic() >= until:
                self.say(f"nightdrive gpu: still running: {'; '.join(map(gpu_who.words, left))}")
                return
            time.sleep(0.1)

    def send(self, sig):
        for pid in self.living():
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
