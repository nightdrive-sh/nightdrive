#!/usr/bin/env python3
"""The CI run's summary page: one table of what every part found, so that a red run says at a glance which kind it is
(#6211): a test that failed twice, one that is unsteady, no result (cut short, or no report at all), or a check.

  summary.py DIR RESULT     RESULT is what GitHub says of the parts together; DIR has each part's ci-result.json (check.py --report) somewhere under it, as ci.yml downloads them

Written to $GITHUB_STEP_SUMMARY, and without the tests' output to the log, which gh can read and the page it can't."""
import glob
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(HERE, "..", "workflows", "ci.yml")
LONGEST = 8000     # characters of one test's output
ROOM = 900_000     # bytes of the page: GitHub drops one over 1 MiB whole, its table too
ESCAPES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f]")


def expected():
    """The parts ci.yml starts: one that left no report is missing only by this."""
    with open(WORKFLOW) as fh:
        return re.findall(r"- \{ part: ([^,]+), args:", fh.read())


def read(folder):
    """{part: its report}"""
    found = {}
    for path in glob.glob(os.path.join(folder, "**", "ci-result.json"), recursive=True):
        with open(path) as fh:
            report = json.load(fh)
        found[report["part"]] = report
    return found


def rows(reports, parts):
    """(red, kind, what, part, output) for each finding, the red ones first."""
    out = []
    for part in parts:
        r = reports.get(part)
        if r is None:
            out.append((True, "No result", "it left no report: its install failed, or GitHub ended it", part, ""))
            continue
        out += [(True, "Failed twice" if t["tries"] == 2 else "Failed, no second result", t["file"], part, t["output"])
                for t in r.get("failed", [])]
        out += [(t["changed"], "Unsteady, new or changed in this push" if t["changed"] else "Unsteady", t["file"], part,
                 t["output"]) for t in r.get("unsteady", [])]
        out += [(True, "No result", f"{f} was running when its part was cut short", part, "") for f in r.get("cut", [])]
        if r.get("unbegun"):
            out.append((True, "No result", f"{r['unbegun']} files not begun", part, ""))
        out += [(True, "Check", p, part, "") for p in r["problems"]]
        if not r["ok"] and not any(red and where == part for red, _, _, where, _ in out):
            out.append((True, "Check", "it failed without saying why: see its log", part, ""))
    return sorted(out, key=lambda x: not x[0])


def cell(text):
    return html.escape(ESCAPES.sub("", text)).replace("|", "&#124;").replace("\n", " ")


def page(reports, parts, result="success"):
    """The page's table, and the failures' outputs under it."""
    found = rows(reports, parts)
    if result != "success" and not any(red for red, *_ in found):
        # A part that failed after its report, or run again and ended before it had one: never Green over a red run
        found.insert(0, (True, "No result", f"GitHub says of the parts: {result}. Their reports don't tell why: see the jobs", "", ""))
    kinds = {}
    for red, kind, *_ in found:
        if red:
            kinds[kind] = kinds.get(kind, 0) + 1
    unsteady = sum(kind == "Unsteady" for _, kind, *_ in found)
    files = sum(r.get("files", 0) for r in reports.values())
    head = ("Red: " + ", ".join(f"{kind.lower()} {n}" for kind, n in kinds.items()) if kinds
            else f"Green: {files} test files in {len(parts)} parts")
    lines = [f"### {head}" + (f"; unsteady {unsteady}" if unsteady else ""), ""]
    if found:
        lines += ["| | Kind | What | Part |", "|---|---|---|---|"]
        lines += [f"| {'🔴' if red else '🟡'} | {kind} | {cell(what)} | {cell(part)} |" for red, kind, what, part, _ in found]
        lines.append("")
    if any(kind.startswith("Unsteady") for _, kind, *_ in found):
        lines += ["Unsteady: failed, then passed by itself. Make each a bug, and look for the fault in the product first: "
                  "`.github/ci/history.py` tells how often it fails.", ""]
    outputs = []
    for _, kind, what, _, output in found:
        if output:
            text = html.escape(ESCAPES.sub("", output)[-LONGEST:])
            outputs.append(f"<details><summary>{cell(what)}: {kind.lower()}, its first failure</summary>\n\n"
                           f"<pre>{text}</pre>\n\n</details>\n")
    table = "\n".join(lines)
    room, kept = ROOM - len(table.encode()), []
    for o in outputs:
        room -= len(o.encode()) + 1
        if room < 0:
            kept.append("The rest of the outputs are in the parts' logs.")
            break
        kept.append(o)
    return table, "\n".join(kept)


def main():
    table, outputs = page(read(sys.argv[1]), expected(), sys.argv[2])
    print(table)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as fh:
            fh.write(table + "\n" + outputs)


if __name__ == "__main__":
    main()
