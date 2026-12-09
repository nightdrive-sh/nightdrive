"""An error in a log as a signal: log.error (../signals.json) from the sources the user picked (`a` in the window).

  alert.py add SOURCE | remove SOURCE   pick a source, or let it go (logs.json's "alerts"), and start, restart or stop
                                        the service to match
  alert.py list [--json]                the picked ones
  alert.py resume                       the service started again when any is picked (logs install: uninstall
                                        stopped it and kept the picks)
  alert.py run                          the service (nightdrive-logs-alert.service): follows each picked source from
                                        now on and sends log.error for every row at error or worse

Each source is followed by the command Logs follows it with (journalctl -f, tail -F and a glob's newer file once
there is one, ENGINE logs -f, the same over
ssh), from now on only, and started again RETRY seconds after it ends (a container stopped, a file not there yet, ssh
down), longer while it keeps ending. A source sends at most one signal a GAP: the first error at once, and what comes in the minute after as one
signal once it is over, its count saying how many (the latest one's message). The message is masked
(config/mcp/mask.py) and cut, as what reaches the bus is read by rules and by Claude. Signals can't be picked: a rule's
error would send a signal that fires a rule.

The signal goes through `signals emit --or-notify`: with no bus, the catalogue's notification shows anyway.
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import containers   # noqa: E402
import entry        # noqa: E402
import filelog      # noqa: E402
import journal      # noqa: E402
import remote       # noqa: E402
import signals_src  # noqa: E402
import sources      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
MASK = os.path.join(ROOT, "config", "mcp", "mask.py")
UNIT = "nightdrive-logs-alert.service"
UNIT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "systemd", UNIT)
TOPIC = "log.error"
GAP = 60.0           # s: a source's signals at most this often
RETRY = 30.0         # s before a source's command that ended is started again
RETRY_MAX = 300.0    # … and at most, while it keeps ending (Backoff)
MESSAGE_MAX = 300    # characters of a message in the signal
ANSI = entry.ANSI


def fail(msg, code=1):
    print(f"logs alert: {msg}", file=sys.stderr)
    sys.exit(code)


# --- Which sources

def check(source):
    """A source that may be picked, as kept; ValueError when it can't"""
    kind = sources.kind_of(source)
    if kind == "signals":
        raise ValueError("signals can't send log.error: a rule's error would fire a rule again")
    if kind == "ssh":
        return remote.canonical(source)
    if kind == "file":
        return "file:" + sources.tidy(source[len("file:"):])
    if kind in containers.ENGINES:
        containers.split(source)
    return source


def picked(items=None):
    out = []
    for s in sources.load("alerts") if items is None else items:
        try:
            out.append(check(s))
        except ValueError:
            continue
    return out


def add(source):
    """→ (its kept form, whether it was new)"""
    kept = check(source)

    def change(items):
        have = picked(items)
        return (None, (kept, False)) if kept in have else (have + [kept], (kept, True))
    return sources.edit("alerts", change)


def remove(source):
    try:
        kept = check(source)
    except ValueError:
        kept = source

    def change(items):
        have = picked(items)
        return ([s for s in have if s != kept], True) if kept in have else (None, False)
    return sources.edit("alerts", change)


def resume(run=subprocess.run):
    """After logs install: the service again for the picks kept through an uninstall, else nothing (a Logs never
    picked from has no service to stop). → whether it runs"""
    return service(run) if picked() else False


def service(run=subprocess.run):
    """The service as the picks want it: (re)started while any is picked, else stopped. Enabled by its path, as
    plugins/README.md › Services says, so a plugin not linked yet still has it"""
    def ctl(*args):
        try:
            return run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=30).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False
    if picked():
        return ctl("enable", UNIT_FILE) and ctl("restart", UNIT)
    return ctl("disable", "--now", UNIT)


# --- Following

def title_of(source):
    kind = source.split(":", 1)[0]
    if kind == "ssh":
        return remote.title_of(source)
    if kind == "file":
        return sources.title_of(os.path.expanduser(source[len("file:"):]))
    if kind == "journal":
        system, unit = journal.scope(source)
        return unit or ("System" if system else "Your units")
    return source.split(":", 1)[1]


def command(source):
    """(argv, parser, merge) that follows a source from now on (a file: filelog.follow, in watch)"""
    kind = source.split(":", 1)[0]
    # The journal unfiltered: journalctl -p 0..3 would leave out a traceback, at info until folded (journal.cuts).
    # Limiter.offer lets only errors through; every line is parsed, which a desktop's journal keeps up with.
    if kind == "journal":
        return journal.argv(source, 0, follow=True), journal.Parser(source), False
    if kind in containers.ENGINES:
        return containers.argv(source, 0, follow=True), containers.Parser(source), True
    _, inner = remote.split(source)
    if inner.startswith("journal:"):
        return remote.journal_argv(source, 0, follow=True), journal.Parser(source), False
    marker = remote.new_marker()
    return remote.file_argv(source, 0, marker), remote.FollowParser(source, 0, lambda e: True, marker), False


def mask_function():
    spec = importlib.util.spec_from_file_location("nightdrive_mask", MASK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.mask


def emit(data, run=subprocess.run):
    """log.error to the bus, or its notification when there is none"""
    argv = [signals_src.SIGNALS, "emit", TOPIC, "--json", json.dumps(data, ensure_ascii=False), "--key",
            data["source"], "--src", "logs", "--or-notify", "-q"]
    try:
        run(argv, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass


class Limiter:
    """At most one signal per source a GAP: offer(e) sends the first at once and keeps what follows; tick() sends
    what was kept once its source's GAP is over"""

    def __init__(self, send, mask=lambda t: t, clock=time.monotonic):
        self.send, self.mask, self.clock = send, mask, clock
        self.last, self.held, self.lock = {}, {}, threading.Lock()

    def data(self, e, count):
        message = self.mask(ANSI.sub("", e.get("message") or "").strip())
        if len(message) > MESSAGE_MAX:
            message = message[:MESSAGE_MAX] + " …"
        out = {"source": e["source"], "title": title_of(e["source"]), "level": e["level"], "message": message,
               "time": e.get("time") or "", "count": count}
        if e.get("unit"):
            out["unit"] = e["unit"]
        return out

    def offer(self, e):
        if entry.RANK.get(e.get("level"), 0) < entry.RANK["error"]:
            return
        src, now = e["source"], self.clock()
        with self.lock:
            if now - self.last.get(src, -GAP) >= GAP and src not in self.held:
                self.last[src] = now
                out = self.data(e, 1)
            else:
                count = self.held.get(src, (None, 0))[1] + 1
                self.held[src] = (e, count)
                return
        self.send(out)

    def tick(self):
        now, due = self.clock(), []
        with self.lock:
            for src, (e, count) in list(self.held.items()):
                if now - self.last.get(src, -GAP) >= GAP:
                    del self.held[src]
                    self.last[src] = now
                    due.append(self.data(e, count))
        for d in due:
            self.send(d)


class Backoff:
    """A source that keeps ending (a container stopped, a server down, a file not there yet): started again after
    RETRY, then twice as long each time up to RETRY_MAX, and its line in the journal only when it says something new,
    not every RETRY seconds for as long as it is down (#4805). A run that lasted starts it over."""

    def __init__(self, source):
        self.source, self.delay, self.said = source, RETRY, None

    def ended(self, text, began):
        if time.monotonic() - began > RETRY_MAX:
            self.delay, self.said = RETRY, None
        if text != self.said:
            print(f"{self.source}: {text}", file=sys.stderr, flush=True)
            self.said = text
        delay = self.delay
        self.delay = min(self.delay * 2, RETRY_MAX)
        return delay


def watch(source, limiter, stop):
    """Follows one source until stop is set, again (Backoff) when its command ends"""
    backoff = Backoff(source)
    while not stop.is_set():
        began = time.monotonic()
        if source.startswith("file:"):
            # a glob moves on to its newer file (a daily log's); none there yet: looked for again later
            text = None
            try:
                code = filelog.follow(source[len("file:"):], source, limiter.offer, stop=stop)
            except OSError as e:
                text = str(e)
            else:
                if code is not None:
                    text = f"tail ended ({code})"
                elif not stop.is_set():
                    text = "no such file yet"
            stop.wait(backoff.ended(text, began) if text else RETRY)
            continue
        argv, parser, merge = command(source)
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT if merge else subprocess.DEVNULL)
        except OSError as e:
            text = str(e)
        else:
            try:
                entry.follow(proc.stdout, parser, limiter.offer)
            finally:
                proc.terminate()
            text = f"{argv[0]} ended ({proc.wait()})"
        stop.wait(backoff.ended(text, began))


def run_service():
    chosen = picked()
    if not chosen:
        print("No source picked: nothing to follow (logs alert add SOURCE).", file=sys.stderr)
        return
    limiter, stop = Limiter(emit, mask_function()), threading.Event()
    for s in chosen:
        threading.Thread(target=watch, args=(s, limiter, stop), daemon=True, name=s).start()
    print(f"Following for errors: {', '.join(chosen)}", file=sys.stderr, flush=True)
    try:
        while True:
            time.sleep(1)
            limiter.tick()
    except KeyboardInterrupt:
        stop.set()


def main(argv=None):
    p = argparse.ArgumentParser(prog="logs alert")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("add", "remove"):
        sub.add_parser(name).add_argument("source")
    sub.add_parser("list").add_argument("--json", action="store_true")
    sub.add_parser("run")
    sub.add_parser("resume")
    a = p.parse_args(argv)
    if a.cmd == "run":
        return run_service()
    if a.cmd == "resume":
        if not picked():
            return
        if not resume():
            fail(f"the alerts picked aren't followed: the service didn't start (systemctl --user status {UNIT})")
        print(f"Following again for {TOPIC}: {', '.join(picked())}")
        return
    if a.cmd == "list":
        rows = [{"id": s, "title": title_of(s)} for s in picked()]
        print(json.dumps({"alerts": rows}, ensure_ascii=False, indent=2) if a.json
              else "\n".join(f"{r['id']}  ({r['title']})" for r in rows) or "No source sends log.error.")
        return
    if a.cmd == "add":
        try:
            kept, new = add(a.source)
        except ValueError as e:
            fail(str(e), 2)
        started = service()
        print(f"{kept}: its errors send {TOPIC}" + ("" if new else " (already)")
              + ("" if started else ". The service didn't start: systemctl --user status " + UNIT))
        return
    try:
        gone = remove(a.source)
    except ValueError as e:
        fail(str(e))
    if not gone:
        fail(f"{a.source}: not picked (logs alert list)")
    service()
    print(f"{a.source}: no longer sends {TOPIC}")


if __name__ == "__main__":
    main()
