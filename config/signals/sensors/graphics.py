#!/usr/bin/python3 -I
"""The graphics have stopped (#5968): nightdrive-signals-graphics.service runs it, on a Mac (Asahi's or Aurora's driver) only.

  graphics.py [--dir DIR]     DIR: the bus's sockets (wire.runtime_dir() unless given)
  graphics.py --print         no bus: prints the signal as a JSON line, until Ctrl+C

On 25.12.2026 the GPU stopped at night and the user found a dark screen in the morning (#5958). Two signs are needed:
  1. the kernel's "Job timed out on the DRM scheduler", or Aurora's word for it (gpu_log.py). Until it comes this only waits for it
  2. Hyprland, still running, leaves `hyprctl version` unanswered for ANSWER_S, MISSES times in a row, MISS_PAUSE_S
     apart. A heavy load alone makes it that slow now and then, so neither one miss nor misses without sign 1 count.
     That is also why there is no slow check of its own for a hang the kernel says nothing of: it couldn't be told
     from load, and the advice, a restart, loses work.
Then the state graphics.stuck goes on, and Companion pushes it to the phone, once (companion/lib/stuckpush.py): the
screen is dark, so a notification wouldn't be seen. Nothing is restarted: programs still run, and their work would be lost.

Beside that it writes who was on the GPU at each timeout, one the GPU recovers from too, in the log of its turns
(gpu_timeout.py, #5983; `nightdrive gpu log`).

Hyprland may stop only a while after the kernel's line, so it is looked at for WATCH_S after the last one. The hang is
over once it has answered OVER times in a row, or no Hyprland runs as often; a file in the bus's folder (memory, gone with a restart of the computer)
keeps that it was told, so a restart of this service doesn't tell it again.
"""
import argparse, json, os, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.realpath(os.path.join(HERE, "../../hypr/scripts")))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import gpu_log  # noqa: E402
import gpu_timeout  # noqa: E402
import session_env  # noqa: E402
import wire  # noqa: E402
from sender import Sender  # noqa: E402

ANSWER_S = 5          # s Hyprland has to answer
MISSES = 3            # misses in a row that make it stuck
MISS_PAUSE_S = 10     # s from a miss to the next look
PAUSE_S = 60          # s between looks while it answers, or once told
WATCH_S = 600         # s it is looked at after the kernel's last line
OVER = 5              # answers in a row that end a hang: a half-dead GPU lets one through now and then
RETRY_S = 5           # s before a journalctl that ended is started again
TOLD = "graphics-told"


def hyprland_answers(environ=None):
    """True or False, or None when no Hyprland runs (logged out, crashed): that isn't a stuck one."""
    env = dict(os.environ if environ is None else environ)
    env.update(session_env.missing(env))
    base = os.path.join(env.get("XDG_RUNTIME_DIR") or "/nonexistent", "hypr")
    if not session_env.display(base, env.get(session_env.SIGNATURE)):
        return None
    try:
        # hyprctl gives up by itself after about as long, with an error: that is a miss too
        return subprocess.run(["hyprctl", "version"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=ANSWER_S).returncode == 0
    except subprocess.TimeoutExpired:
        return False
    except OSError:
        return None       # no hyprctl: nothing can be said


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


class Graphics:
    """timed_out(line) for each of the kernel's lines, look() after it for as long as it gives the seconds to the next.
    send(topic, data, kind) → whether the bus took it; told: the file that keeps the hang there is, as it was sent."""

    def __init__(self, send, told, answers=hyprland_answers, clock=time.monotonic, stamp=stamp):
        self.send, self.told, self.answers, self.clock, self.stamp = send, told, answers, clock, stamp
        self.until, self.line = 0, ""
        self.misses = self.answered = 0

    def timed_out(self, line):
        self.line = line.strip()
        self.until = self.clock() + WATCH_S

    def hang(self):
        """The hang there is, as its state's data, or None."""
        try:
            with open(self.told) as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):       # cut short: a hang all the same
            return {"on": True, "since": "", "line": ""}

    def look(self):
        """One look at Hyprland → seconds until the next, or None when there is nothing more to watch."""
        hang = self.hang()
        if self.answers() is not False:
            self.misses = 0
            self.answered += 1
            # The file goes once the bus has the end: until then the next look says it again
            if hang and self.answered >= OVER and self.send("graphics.stuck", {"on": False, "since": "", "line": ""}, "state"):
                os.unlink(self.told)
                hang = None
            return PAUSE_S if hang or self.clock() < self.until else None
        self.answered = 0
        self.misses += 1
        if not hang:
            if self.misses < MISSES:
                return MISS_PAUSE_S
            hang = {"on": True, "since": self.stamp(), "line": self.line}
            with open(self.told, "w") as f:
                json.dump(hang, f)
            print("graphics: stopped, and Hyprland doesn't answer", flush=True)
        # The same at each look, as the bus may have been away or lost it: Companion knows a hang by its since
        self.send("graphics.stuck", hang, "state")
        return PAUSE_S


class Lines:
    """The kernel's lines, read in a thread of their own: the last one, and an event that one came."""

    def __init__(self, cmd):
        self.cmd, self.last, self.came = cmd, "", threading.Event()

    def start(self):
        threading.Thread(target=self.read, name="kernel-log", daemon=True).start()

    def read(self):
        while True:
            try:
                p = subprocess.Popen(self.cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, errors="replace")
            except OSError as e:
                print(f"graphics: no journalctl: {e}", flush=True)
                os._exit(1)       # systemd starts the service again; sys.exit would end this thread alone
            for line in p.stdout:
                self.last = line
                self.came.set()
            p.wait()
            time.sleep(RETRY_S)


def follow(graphics, lines, sleep=time.sleep):
    """Waits for a line, then looks until there is nothing to watch; never returns. A hang told before this service
    started again is looked at right away: once over, the next one must be told."""
    while True:
        if not os.path.exists(graphics.told):
            lines.came.wait()
        pause = 0
        while pause is not None:
            sleep(pause)
            if lines.came.is_set():
                lines.came.clear()
                graphics.timed_out(lines.last)
            pause = graphics.look()


def main():
    ap = argparse.ArgumentParser(description="A stopped GPU on the signal bus")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--print", action="store_true")
    args = ap.parse_args()
    directory = args.dir or wire.runtime_dir()
    told = os.path.join(directory, TOLD)
    if args.print:
        told += "-print"      # a look by hand mustn't keep the service quiet
        send = lambda t, d, kind: print(json.dumps({"t": t, "data": d}, ensure_ascii=False), flush=True) or True  # noqa: E731
    else:
        send = Sender(directory, "graphics")
        print(f"graphics: following the kernel's log for {directory}", flush=True)
    lines = Lines(gpu_log.follow(WATCH_S))
    lines.start()
    if not args.print:
        gpu_timeout.watch()
    try:
        follow(Graphics(send, told), lines)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
