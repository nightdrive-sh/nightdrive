"""nightdrive bench's numbers (#5925): a run's medians and spread, kept so that the next run says what changed.

~/.local/state/nightdrive/bench.json, this machine's own (another machine's times say nothing of this one's):
{"runs": [{"when", "machine", "commit", "load", "desk", "results": {"notes": {"warm": {"median", "min", "max", "n"}}}}]},
oldest first. desk: the items measured on the desktop itself (--desk), not in a sandbox.
"""
import fcntl
import json
import os
import statistics

KEEP = 100      # runs


def path(env=os.environ):
    base = env.get("XDG_STATE_HOME") or os.path.join(env["HOME"], ".local/state")
    return os.path.join(base, "nightdrive", "bench.json")


def summary(times):
    return {"median": round(statistics.median(times), 1), "min": round(min(times), 1), "max": round(max(times), 1),
            "n": len(times)}


def load(file):
    """The runs kept, none when there is no file. One that can't be read is an error, not an empty past to write over."""
    try:
        with open(file) as f:
            return json.load(f)["runs"]
    except FileNotFoundError:
        return []


def save(file, run):
    """run after those there now: another bench may have saved its own in the minutes this one took."""
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        part = f"{file}.{os.getpid()}"
        with open(part, "w") as f:
            json.dump({"runs": [*load(file), run][-KEEP:]}, f, indent=1)
            f.write("\n")
        os.replace(part, file)


def last(runs, item, kind, desk):
    """The item's numbers in the newest run that has them, measured in the same place (sandbox or desk)."""
    for run in reversed(runs):
        got = run["results"].get(item, {}).get(kind)
        if got and (item in run["desk"]) == desk:
            return got
    return None


def rows(run, runs):
    """The table's rows, slowest first: {"item", "kind", "median", …, "before", "change" (ms), "noise"}. noise: the
    change is within what the two runs' own starts differed by."""
    out = []
    for item, kinds in run["results"].items():
        for kind, now in kinds.items():
            row = {"item": item, "kind": kind, **now}
            before = last(runs, item, kind, item in run["desk"])
            if before:
                row["before"] = before["median"]
                row["change"] = round(now["median"] - before["median"], 1)
                row["noise"] = before["min"] <= now["median"] <= before["max"] or now["min"] <= before["median"] <= now["max"]
            out.append(row)
    return sorted(out, key=lambda r: -r["median"])


def table(rows_):
    lines = [f"{'ITEM':<20} {'KIND':<5} {'MEDIAN':>8}  {'SPREAD':<13} CHANGE"]
    for r in rows_:
        change = "new"
        if "change" in r:
            percent = 100 * r["change"] / r["before"]
            change = f"{r['change']:+.0f} ms ({percent:+.0f}%)" + (", within the spread" if r["noise"] else "")
        lines.append(f"{r['item']:<20} {r['kind']:<5} {r['median']:>5.0f} ms  {r['min']:.0f}–{r['max']:.0f}".ljust(51) + change)
    return "\n".join(lines)
