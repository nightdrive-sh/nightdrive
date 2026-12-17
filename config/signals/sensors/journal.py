#!/usr/bin/python3 -I
"""The journal on the signal bus (Dashboard #3747 › Luettelo, #3773): nightdrive-signals-journal.service runs it.

  journal.py [--dir DIR]     DIR: the bus's sockets (wire.runtime_dir() unless given)
  journal.py --print         no bus: prints each signal as a JSON line, until Ctrl+C

One `journalctl -f` for four messages, so it wakes only when one comes (system.json has the signals' data):
  systemd-coredump's "dumped core"        app.crashed: your own programs', whether crash reports are on or not (their
                                          notification is crash-report's, a setting of its own); left out as there:
                                          Nightdrive's sandbox and crash-report's HARMLESS; one program at most once
                                          per QUIET_S
  the user manager's job done ("Finished") unit.recovered: a unit in unit-failed's streaks ran well, which ends its
  or a clean stop ("Stopped")            streak (unit_failed.recover). Every timer's run says this, so it is only
                                          a lookup in a small file. A long-running unit says "Started" at every
                                          start, restarts after a failure too: for it only a clean stop counts
  "Failed with result"                    none: a "Stopped" right after it isn't a clean stop (a unit that fails as
                                          it is stopped logs both)

journalctl ending (the journal rotated, a restart) is started again after RETRY_S. Sending never waits (a datagram),
and a bus that isn't running loses the signal, nothing else.
"""
import argparse, json, os, socket, subprocess, sys, time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPTS = os.path.realpath(os.path.join(HERE, "../../hypr/scripts"))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, SCRIPTS)
sys.dont_write_bytecode = True    # crash-report has no .py: loaded by its path, no __pycache__ in the repo
import wire  # noqa: E402
import unit_failed  # noqa: E402

_loader = SourceFileLoader("crash_report", os.path.join(SCRIPTS, "crash-report"))
crash_report = module_from_spec(spec_from_loader("crash_report", _loader))
_loader.exec_module(crash_report)

FINISHED = unit_failed.FINISHED
STOPPED_OK = unit_failed.STOPPED_OK
FAILED = unit_failed.FAILED
FAILED_STOP_S = 5     # a "Stopped" this soon after the unit's "Failed with result" is the same failed stop
COREDUMP = crash_report.COREDUMP_MESSAGE
QUIET_S = 60          # a crash loop: one app.crashed per program in this time
RETRY_S = 5


class Sender:
    def __init__(self, directory):
        self.path = os.path.join(directory, "emit.sock")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        # A broker that is stuck and doesn't read fills its queue: then a send fails (EAGAIN) instead of waiting (#4690)
        self.sock.setblocking(False)

    def __call__(self, topic, data):
        msg = {"t": topic, "kind": "event", "src": "journal", "ts": round(time.time(), 3), "data": data}
        try:
            self.sock.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), self.path)
        except OSError as e:
            print(f"journal: {topic} not sent ({e.strerror or e})", flush=True)


class Journal:
    """handle(entry) for each of journalctl's JSON entries. The crash checks are crash-report's; container() asks
    podman, so it is only called for a crash already counted as one."""

    def __init__(self, send, uid=None, recover=unit_failed.recover, cr=crash_report, clock=time.monotonic):
        self.send, self.recover, self.cr, self.clock = send, recover, cr, clock
        self.uid = str(os.getuid() if uid is None else uid)
        self.last = {}
        self.failed = {}      # unit: its last "Failed with result", journal time

    def handle(self, e):
        mid = e.get("MESSAGE_ID")
        if mid == COREDUMP:
            self.crashed(e)
        elif mid in (FINISHED, STOPPED_OK, FAILED) and e.get("USER_UNIT") and e.get("_UID") == self.uid:
            self.finished(e, clean=mid == STOPPED_OK, failed=mid == FAILED)

    def crashed(self, e):
        name = self.cr.field(e.get("COREDUMP_COMM")) or "?"
        if e.get("COREDUMP_UID") != self.uid or self.cr.harmless(e):
            return
        where = self.cr.container(e)
        if where and where["sandbox"]:
            return
        key, now = (name, where is not None), self.clock()
        if now - self.last.get(key, -QUIET_S) < QUIET_S:
            return
        self.last[key] = now
        self.send("app.crashed", {"name": name, "exe": self.cr.field(e.get("COREDUMP_EXE")),
                                  "signal": self.cr.field(e.get("COREDUMP_SIGNAL_NAME")),
                                  "container": where["name"] if where else ""})

    def finished(self, e, clean=False, failed=False):
        unit = e["USER_UNIT"]
        try:
            ts = int(e.get("__REALTIME_TIMESTAMP")) / 1e6
        except (TypeError, ValueError):
            ts = time.time()
        if failed:
            self.failed[unit] = ts
            return
        if clean and ts - self.failed.get(unit, -FAILED_STOP_S - 1) <= FAILED_STOP_S:
            return            # it failed as it was stopped: no success
        try:
            n = self.recover(unit, ts, clean=clean)
        except OSError as err:
            print(f"journal: {unit}: {err}", flush=True)
            return
        if n:
            self.send("unit.recovered", {"unit": unit, "streak": n})


def follow(journal):
    cmd = ["journalctl", "--all", "-f", "-n", "0", "-o", "json", "MESSAGE_ID=" + COREDUMP, "MESSAGE_ID=" + FINISHED,
           "MESSAGE_ID=" + STOPPED_OK, "MESSAGE_ID=" + FAILED]
    while True:
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
        except OSError as e:
            sys.exit(f"journal: no journalctl: {e}")
        for line in p.stdout:
            try:
                journal.handle(json.loads(line))
            except ValueError:
                continue
        p.wait()
        time.sleep(RETRY_S)


def main():
    ap = argparse.ArgumentParser(description="The journal on the signal bus")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--print", action="store_true")
    args = ap.parse_args()
    if args.print:
        send = lambda t, d: print(json.dumps({"t": t, "data": d}, ensure_ascii=False), flush=True)  # noqa: E731
    else:
        directory = args.dir or wire.runtime_dir()
        send = Sender(directory)
        print(f"journal: following for {directory}", flush=True)
    try:
        follow(Journal(send))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
