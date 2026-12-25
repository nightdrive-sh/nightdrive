#!/usr/bin/env python3
"""nightdrive doctor: what is wrong with this desktop, and how to put it right (#5928; docs/commands.md).

  nightdrive doctor            looks everything through; each finding with what to do
  nightdrive doctor --fix      then offers to do the safe ones, asking about each: link.sh again, starting a unit,
                               writing the desktop's list of plugins again
  nightdrive doctor --json     {ok, checks: [{id, name, state, detail}], findings: [{check, level, title, detail,
                               advice, command, fixable}]}

Exits with 1 when something is wrong (an error or a warning), 0 when all is well or there are only notes; --json always
with 0, as its `ok` says it and a caller takes 1 for a failed command.
It changes nothing without --fix, and each check asks what already knows the answer: the service watch, link.sh's own
list, `nightdrive hub status`, `backup status`, `plugins list`, `qs log`.
"""
import argparse
import concurrent.futures
import json
import os
import shlex
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import check_daemons  # noqa: E402
import check_desktop  # noqa: E402
import check_hub  # noqa: E402
import check_links  # noqa: E402
import check_system  # noqa: E402
import check_units  # noqa: E402
from found import LEVELS, Finding, Skip  # noqa: E402

# (id, name, check): a check returns (its findings, what to say when there are none), or raises Skip
CHECKS = [
    ("links", "Links", check_links.check),
    ("units", "Services", check_units.check),
    ("daemons", "Session's programs", check_daemons.check),
    ("path", "Commands' folder", check_desktop.path),
    ("hyprland", "Hyprland", check_desktop.hyprland),
    ("quickshell", "Quickshell", check_desktop.quickshell),
    ("signals", "Signal bus", check_desktop.signals),
    ("plugins", "Apps and plugins", check_system.plugins),
    ("packages", "Packages", check_system.packages),
    ("hub", "Hub", check_hub.hub),
    ("backup", "Backup", check_hub.backup),
    ("disk", "Disk space", check_system.disks),
    ("channel", "Update channel", check_system.channel),
]
MARKS = {"ok": ("✓", "32"), "error": ("✗", "31"), "warning": ("!", "33"), "note": ("·", "36"), "skipped": ("-", "2")}


SETTLE = 2      # seconds after a fix before looking again: a service that fails at once has failed by then


def look(check):
    """One check's {id, name, state, detail, findings}. A check that breaks is a finding, not the end of the others."""
    id_, name, work = check
    try:
        found, fine = work()
    except Skip as e:
        return {"id": id_, "name": name, "state": "skipped", "detail": str(e), "findings": []}
    except Exception as e:      # noqa: BLE001  the doctor's own fault, told rather than hidden
        found, fine = [Finding("warning", "This check itself failed", f"{type(e).__name__}: {e}",
                               "A fault in nightdrive doctor.")], ""
    found.sort(key=lambda f: LEVELS.index(f.level))
    return {"id": id_, "name": name, "state": found[0].level if found else "ok", "detail": "" if found else fine,
            "findings": found}


def look_all(checks=None):
    checks = CHECKS if checks is None else checks
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(checks)) as pool:
        return list(pool.map(look, checks))


def wrong(results):
    return [f for r in results for f in r["findings"] if f.level != "note"]


def as_json(results):
    return {"ok": not wrong(results),
            "checks": [{k: r[k] for k in ("id", "name", "state", "detail")} for r in results],
            "findings": [f.json(r["id"]) for r in results for f in r["findings"]]}


def paint(text, code, colour):
    return f"\033[{code}m{text}\033[0m" if colour else text


def show(results, colour):
    for r in results:
        mark, code = MARKS[r["state"]]
        detail = f"skipped: {r['detail']}" if r["state"] == "skipped" else r["detail"]
        print(f"{paint(mark, code, colour)} {paint(r['name'], '1', colour)}" + (f"  {detail}" if detail else ""))
        for f in r["findings"]:
            mark, code = MARKS[f.level]
            print(f"  {paint(mark, code, colour)} {f.title}")
            for line in f.detail.splitlines():
                print(f"      {line}")
            if f.advice:
                print(f"      {f.advice}")
            if f.command:
                print(f"        {paint(f.command, '36', colour)}")
    n = len(wrong(results))
    notes = sum(f.level == "note" for r in results for f in r["findings"])
    print()
    if n:
        print(f"{n} thing{'s' * (n != 1)} to put right.")
    else:
        print("All is well." + (f" {notes} note{'s' * (notes != 1)} above, nothing broken." if notes else ""))


def fixes(results):
    """The fixes the findings offer, each once: {argv: [findings]}, in the checks' order."""
    out = {}
    for r in results:
        for f in r["findings"]:
            if f.fix:
                out.setdefault(tuple(f.fix), []).append(f)
    return out


def ask(question, usual=True):
    try:
        said = input(question + (" [Y/n] " if usual else " [y/N] ")).strip().lower()
        return said in ("y", "yes") or (usual and not said)
    except EOFError:
        print()
        return False


def fix(results, ask=ask, look=look_all):
    """Offers each fix once and looks again after every one that was run, as one may put right what the next was for
    (link.sh starts failed units too). Returns the last results, and how many were run."""
    offered, done = set(), 0
    while True:
        todo = [(argv, found) for argv, found in fixes(results).items() if argv not in offered]
        if not todo:
            return results, done
        argv, found = todo[0]
        offered.add(argv)
        print("\n" + "; ".join(f.title for f in found))
        note = "; ".join(dict.fromkeys(f.fix_note for f in found if f.fix_note))
        # One with a note touches what may be the user's own: Enter alone isn't a yes to that
        if not ask(f"Run {argv[2] if argv[:2] == ('bash', '-c') else shlex.join(argv)}?" + (f" ({note})" if note else ""), not note):
            continue
        done += 1
        run_fix(argv)
        results = look()


def run_fix(argv):
    try:
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, errors="replace")
    except OSError as e:
        print(f"  failed: {e.strerror}")
        return
    # link.sh says "ok" of every link that was right: only what it changed is news
    for line in p.stdout.splitlines():
        if line.strip() and not line.startswith("ok "):
            print("  " + line)
    if p.returncode:
        print(f"  failed (exit {p.returncode})")
    time.sleep(SETTLE)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nightdrive doctor", description="What is wrong with this desktop, and how to put "
                                 "it right. Exits with 1 when something is wrong (--json: 0, its ok says it).")
    ap.add_argument("--json", action="store_true", help="the result as JSON")
    ap.add_argument("--fix", action="store_true", help="offer to do the safe fixes, asking about each")
    a = ap.parse_args(argv)
    if a.json and a.fix:
        ap.error("--fix asks, so it can't be used with --json")
    if a.fix and not sys.stdin.isatty():
        ap.error("--fix asks before each fix, so it needs a terminal")
    results = look_all()
    if a.json:
        print(json.dumps(as_json(results), indent=1, ensure_ascii=False))
        return 0
    colour = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    show(results, colour)
    offered = fixes(results)
    if a.fix and not offered:
        if wrong(results):
            print("None of it can be fixed from here by itself: see the commands above.")
    elif a.fix:
        results, done = fix(results)
        if done:
            print("\nNow:\n")
            show(results, colour)
    elif offered:
        print("nightdrive doctor --fix offers to do the safe ones.")
    return 1 if wrong(results) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
