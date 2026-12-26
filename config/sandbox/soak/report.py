"""The soak's report, written as it goes: a Mac that hangs or a run cut off leaves all there was until then.

  events.jsonl   everything that was told, a line each, on the disk before the next thing is done
  report.md      the same for people, written anew after every cycle: what broke first and when, what grew, the cycles

In ~/.local/state/nightdrive/soak/<start>/."""
import json
import os
import time
from pathlib import Path

FOLDER = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nightdrive/soak"
WARM = 2                # looks at a program before its size counts: it is still filling its caches
GREW_MB, GREW_PART = 30, 1.4        # both over: a leak worth a look
GREW_FILES = 40
MOST_LOG = 40           # new log lines in report.md; events.jsonl has them all
MOST_CYCLES = 60        # last cycles in its table


def clock(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


class Report:
    def __init__(self, folder, about, now=time.time):
        self.folder, self.about, self.now = Path(folder), about, now
        self.folder.mkdir(parents=True, exist_ok=True)
        self.t0, self.ended, self.doing = now(), "", "starting"
        self.found, self.logs, self.cycles, self.sizes, self.notes = {}, {}, [], {}, []
        self.open = False       # in a cycle now
        self.events = open(self.folder / "events.jsonl", "a", encoding="utf-8")
        self.add("start", about=about)
        self.write()

    def add(self, event, **more):
        line = {"t": round(self.now(), 1), "event": event, "cycle": len(self.cycles), **more}
        self.events.write(json.dumps(line, ensure_ascii=False) + "\n")
        self.events.flush()
        os.fsync(self.events.fileno())      # what hangs the Mac is what it was doing: that has to be on the disk

    # What happens

    def begin(self, kind, n, seconds):
        self.cycles.append({"kind": kind, "n": n, "for": seconds, "t": self.now(), "broke": 0, "took": None})
        self.open = True
        self.doing = f"cycle {len(self.cycles)}: {kind}" + (f", {seconds} s" if seconds else "")
        self.add("cycle", kind=kind, n=n, seconds=seconds)
        self.write()

    def end_cycle(self):
        if self.cycles and self.cycles[-1]["took"] is None:
            self.cycles[-1]["took"] = self.now() - self.cycles[-1]["t"]
        self.doing, self.open = "between cycles", False
        self.write()

    def note(self, text):
        """What isn't a fault: a wait, a new container."""
        self.notes.append((self.now(), text))
        self.add("note", text=text)
        self.write()

    def broke(self, what, text, log=()):
        self.add("found", what=what, text=text, log=list(log))
        at = len(self.cycles)
        one = self.found.setdefault((what, text), {"t": self.now(), "cycles": [], "kinds": [], "times": 0, "log": list(log)})
        one["times"] += 1
        if not self.open:           # as a container starts: no cycle's doing
            return
        if at not in one["cycles"]:
            one["cycles"].append(at)
        if self.cycles:
            self.cycles[-1]["broke"] += 1
            if self.cycles[-1]["kind"] not in one["kinds"]:
                one["kinds"].append(self.cycles[-1]["kind"])

    def log(self, pattern, times, line):
        self.add("log", pattern=pattern, times=times, line=line)
        one = self.logs.setdefault(pattern, {"times": 0, "line": line, "cycle": len(self.cycles)})
        one["times"] += times

    def size(self, sizes):
        self.add("sizes", sizes=sizes)
        for name, (pid, mb, files) in sizes.items():
            # Of one process: a restarted one starts over
            self.sizes.setdefault(name, {}).setdefault(pid, []).append((len(self.cycles), mb, files))

    def end(self, why, whole=False):
        """whole: it went as far as it was asked to."""
        self.ended, self.doing = why, ""
        self.add("end", why=why, whole=whole and any(c["took"] is not None for c in self.cycles), found=len(self.found))
        self.write()

    def close(self):
        self.events.close()

    # What it says

    def grew(self):
        """[text] of the programs that grew, each by its longest-lived process."""
        out = []
        for name, by_pid in sorted(self.sizes.items()):
            looks = max(by_pid.values(), key=len)[WARM:]
            if len(looks) < 2:
                continue
            (a, mb0, f0), (b, mb1, f1) = looks[0], looks[-1]
            if name == "processes":     # not a program: how many run
                if mb1 - mb0 > GREW_FILES:
                    out.append(f"{mb1 - mb0} more processes run: {mb0} → {mb1}, cycles {a}–{b}")
                continue
            if mb1 - mb0 > GREW_MB and mb1 > mb0 * GREW_PART:
                out.append(f"{name}: memory {mb0:.0f} → {mb1:.0f} MB, cycles {a}–{b}")
            if f1 - f0 > GREW_FILES:
                out.append(f"{name}: open files {f0} → {f1}, cycles {a}–{b}")
        return out

    def summary(self):
        done = sum(c["took"] is not None for c in self.cycles)
        bad = sum(c["broke"] > 0 for c in self.cycles)
        return (f"{done} cycles in {(self.now() - self.t0) / 3600:.1f} h, {bad} with something broken, "
                f"{len(self.found)} different findings")

    def broken(self):
        out = []
        for (what, text), f in sorted(self.found.items(), key=lambda kv: kv[1]["t"]):
            cycles = ", ".join(map(str, f["cycles"][:12])) + (" …" if len(f["cycles"]) > 12 else "")
            out.append(f"- **{what}**: {text}  \n  first {clock(f['t'])}, {f['times']} ×, "
                       + (f"cycle {cycles} ({', '.join(f['kinds'])})" if cycles else "outside the cycles, as a container started"))
            if f["log"]:
                out += ["", "  ```", *("  " + line[:300] for line in f["log"]), "  ```", ""]
        return out or ["Nothing."]

    def new_lines(self):
        logs = sorted(self.logs.values(), key=lambda x: x["cycle"])
        out = ["- {} ×, first in cycle {}: `{}`".format(x["times"], x["cycle"], x["line"][:300].replace("`", "'"))
               for x in logs[:MOST_LOG]]
        if len(logs) > MOST_LOG:
            out.append(f"- … {len(logs) - MOST_LOG} more in events.jsonl")
        return out or ["None."]

    def table(self):
        out = ["| # | Began | Kind | Variant | s | Took | |", "|---|---|---|---|---|---|---|"]
        for i, c in list(enumerate(self.cycles, 1))[-MOST_CYCLES:]:
            took = f"{c['took']:.0f} s" if c["took"] is not None else "cut off" if self.ended else "…"
            how = f"**{c['broke']} broke**" if c["broke"] else "ok" if c["took"] is not None else ""
            out.append(f"| {i} | {clock(c['t'])} | {c['kind']} | {c['n']} | {c['for'] or ''} | {took} | {how} |")
        return out

    def text(self):
        state = f"Ended {clock(self.now())}: {self.ended}" if self.ended else "Running"
        out = [f"# Soak {time.strftime('%Y-%m-%d %H:%M', time.localtime(self.t0))}", "", f"**{state}** — {self.summary()}.", ""]
        if self.doing:
            out += [f"At {clock(self.now())}: {self.doing}. If this is said long after that, the run was cut off there.", ""]
        out += [self.about, "", "## What broke", "", *self.broken(), "", "## What grew", ""]
        out += [f"- {g}" for g in self.grew()] or ["Nothing."]
        out += ["", "## New lines in the log", "", "Not there before the first cycle; not a fault by themselves.", "",
                *self.new_lines()]
        if self.notes:
            out += ["", "## Notes", "", *(f"- {clock(t)} {text}" for t, text in self.notes[-MOST_LOG:])]
        return "\n".join([*out, "", "## Cycles", "", *self.table()]) + "\n"

    def write(self):
        tmp = self.folder / "report.md.new"
        tmp.write_text(self.text(), encoding="utf-8")
        os.replace(tmp, self.folder / "report.md")
