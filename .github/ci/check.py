#!/usr/bin/env python3
"""The repo's CI checks, the same locally and in .github/workflows/ci.yml.

  check.py                    syntax (bash -n, ast.parse), shellcheck, the plugin check and the unit tests
                              (every *_test.py)
  check.py --secrets          gitleaks over the whole history as well
  check.py --no-tests         without the unit tests
  check.py --tests-only       only the unit tests (tests.py says how they run)
  check.py --test FILE…       only these test files, as the whole run has them: the way to run one by hand
  check.py --tests-only --shard 1/3 --limit 600
                              a third of the test files, ended after 600 s naming those still running: CI's jobs
  check.py --tests-only --retry --since "SHA…" --report FILE
                              a failed file gets a second try, and FILE what summary.py shows (tests.py, #6211): CI's too
  check.py --tests-only --opened --report FILE
                              the tests under strace, and FILE says which files each opened (opened.py, #6212)
  check.py --update-baseline  write the shellcheck findings there are now as the baseline

Shellcheck runs at severity warning against a baseline (shellcheck-baseline.txt): the findings that were there when
CI began are counted per file and code, and only more of them fails. Most were deliberate (word splitting of package
lists, glob matches in [[ ]], a literal ~ in a message), and a baseline lets new code meet the full check without
rewriting working scripts. A finding fixed lowers the count: --update-baseline then keeps it from coming back.

The plugin check is `nightdrive plugin check` (config/hypr/scripts/plugin-check): every plugin against the rules in
plugins/README.md, such as a README's list items on one line each, which the launcher cuts at a line break (#3659).
It runs with a throwaway home, as the tests do, so plugins installed outside the repo on a developer's machine are
left out and the result is the same as in CI.

The tests run where none of the user's files and disks are (guard.py, #6177), and guard_try.py sees here that they do.
"""
import argparse
import ast
import collections
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # tests.py beside it, also under python3 -I
import guard  # noqa: E402
import opened  # noqa: E402
import tests  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BASELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shellcheck-baseline.txt")
PLUGIN_CHECK = os.path.join(ROOT, "config/hypr/scripts/plugin-check")
GUARD_TRY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard_try.py")
SHELLS = (b"bash", b"/sh", b" sh")


def tracked_scripts():
    """Shell and Python scripts git tracks, by extension or shebang. Symlinks point at files listed themselves."""
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    sh, py = [], []
    for f in out.decode().split("\0"):
        path = os.path.join(ROOT, f)
        if not f or os.path.islink(path) or not os.path.isfile(path):
            continue
        if f.endswith((".sh", ".bash")):
            sh.append(f)
        elif f.endswith(".py"):
            py.append(f)
        else:
            with open(path, "rb") as fh:
                first = fh.readline(200)
            if first.startswith(b"#!"):
                if b"python" in first:
                    py.append(f)
                elif any(s in first for s in SHELLS):
                    sh.append(f)
    return sh, py


def bash_syntax(files):
    bad = 0
    for f in files:
        r = subprocess.run(["bash", "-n", f], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            print(f"bash -n: {r.stderr.strip()}")
            bad += 1
    return bad


def python_syntax(files):
    bad = 0
    for f in files:
        try:
            with open(os.path.join(ROOT, f), "rb") as fh:
                ast.parse(fh.read(), f)
        except SyntaxError as e:
            print(f"ast.parse: {f}:{e.lineno}: {e.msg}")
            bad += 1
    return bad


def shellcheck(files):
    """Findings as a list of dicts (file, line, code, message); .shellcheckrc at the root sets shell and exclusions."""
    r = subprocess.run(["shellcheck", "--severity=warning", "-f", "json1", *files], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode not in (0, 1):
        sys.exit(f"shellcheck failed: {r.stderr.strip()}")
    return json.loads(r.stdout or '{"comments": []}')["comments"]


def read_baseline():
    counts = collections.Counter()
    if os.path.exists(BASELINE):
        with open(BASELINE) as fh:
            for line in fh:
                if line.strip() and not line.startswith("#"):
                    n, f, code = line.split()
                    counts[(f, code)] = int(n)
    return counts


def write_baseline(found):
    with open(BASELINE, "w") as fh:
        fh.write("# Shellcheck findings CI accepts: count, file, code (.github/ci/check.py --update-baseline).\n")
        for (f, code), n in sorted(found.items()):
            fh.write(f"{n} {f} {code}\n")


def plugin_check():
    """nightdrive plugin check over the repo's plugins: its findings (file:line: …) and warnings, 1 if any finding."""
    with tempfile.TemporaryDirectory(prefix="ci-plugins-") as home:
        try:
            guarded = guard.command(ROOT, home)
        except guard.Refused as e:
            print(f"plugin check: not run: {e}")
            return 1
        r = subprocess.run([*guarded, sys.executable, "-I", PLUGIN_CHECK], cwd=ROOT, env=tests.isolated_env(home),
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
    for line in (r.stdout + r.stderr).splitlines():
        print(f"plugin check: {line}")
    return 1 if r.returncode else 0


def guard_try():
    """The tests' guard on a made-up disk: 1 when a test could reach it. From here, as CI's tests may not mount."""
    return 1 if subprocess.run([sys.executable, "-I", GUARD_TRY], cwd=ROOT, stdin=subprocess.DEVNULL).returncode else 0


def secrets():
    """gitleaks over every commit; .gitleaksignore at the root lists the findings judged harmless."""
    if not shutil.which("gitleaks"):
        sys.exit("gitleaks is not installed (sudo dnf install gitleaks)")
    r = subprocess.run(["gitleaks", "git", "--redact", "--no-banner", "--exit-code", "1", "."], cwd=ROOT)
    return 1 if r.returncode else 0


def shard(text):
    """N/OF as a pair: the share of the test files this run takes."""
    n, of = map(int, text.split("/"))   # argparse says a ValueError as a usage error
    if not 1 <= n <= of:
        raise ValueError(text)
    return n, of


def write_report(path, part, report, ok):
    """What this part of the run found, for the summary of them all (summary.py)."""
    if path:
        with open(path, "w") as fh:
            json.dump({**report, "part": part, "ok": ok}, fh)


def main():
    sys.stdout.reconfigure(line_buffering=True)   # in order with gitleaks' own lines, and kept when a run is cut short
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--secrets", action="store_true", help="also scan the history for secrets with gitleaks")
    ap.add_argument("--update-baseline", action="store_true", help="accept the shellcheck findings there are now")
    ap.add_argument("--no-tests", action="store_true", help="leave out the unit tests")
    ap.add_argument("--tests-only", action="store_true", help="run only the unit tests")
    ap.add_argument("--test", nargs="+", metavar="FILE", help="run only these *_test.py files")
    ap.add_argument("--shard", type=shard, metavar="N/OF", help="only the Nth of OF shares of the test files")
    ap.add_argument("--limit", type=int, metavar="SECONDS", help="end the tests after this long, saying what was running")
    ap.add_argument("--retry", action="store_true", help="a failed test file runs once more by itself")
    ap.add_argument("--since", type=str.split, metavar="SHAS", help="a test changed since the nearest of these commits "
                    "may not need its second try")
    ap.add_argument("--report", metavar="FILE", help="write the findings there as JSON, for summary.py")
    ap.add_argument("--opened", action="store_true", help="write in the report which files each test opened (strace)")
    ap.add_argument("--part", default="", help="this part's name in the report")
    args = ap.parse_args()
    report = {"problems": []}
    how = {"shard": args.shard, "limit": args.limit, "retry": args.retry, "since": args.since, "report": report}
    if args.test:
        only = [os.path.relpath(os.path.abspath(f), ROOT) for f in args.test]
        return 1 if tests.run(ROOT, only=only) else 0
    if args.tests_only:
        trace = opened.Trace(ROOT) if args.opened else None
        bad = tests.run(ROOT, **how, trace=trace)
        if trace:
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
            report.update(opened=trace.found, commit=head)
        write_report(args.report, args.part, report, not bad)
        return 1 if bad else 0
    if not shutil.which("shellcheck"):
        sys.exit("shellcheck is not installed (sudo dnf install ShellCheck)")

    sh, py = tracked_scripts()
    checks = {"syntax": bash_syntax(sh) + python_syntax(py), "shellcheck": 0}

    comments = shellcheck(sh)
    found = collections.Counter((c["file"], f"SC{c['code']}") for c in comments)
    if args.update_baseline:
        write_baseline(found)
        print(f"baseline: {sum(found.values())} findings in {len({f for f, _ in found})} files")
        return 0
    base = read_baseline()
    for key, n in sorted(found.items()):
        if n > base[key]:
            f, code = key
            print(f"shellcheck: {f}: {code} {n} times, baseline {base[key]}:")
            for c in comments:
                if (c["file"], f"SC{c['code']}") == key:
                    print(f"  {f}:{c['line']}: {c['message']}")
            checks["shellcheck"] += 1
    fixed = sum(base[k] - found[k] for k in base if found[k] < base[k])
    if fixed:
        print(f"shellcheck: {fixed} baseline findings are gone: run --update-baseline to keep them out")

    checks["plugin check"] = plugin_check()
    checks["the tests' guard"] = guard_try()
    if args.secrets:
        checks["secrets (gitleaks)"] = secrets()
    report["problems"] += [name for name, n in checks.items() if n]
    bad = sum(checks.values())
    if not args.no_tests:
        bad += tests.run(ROOT, **how)
    write_report(args.report, args.part, report, not bad)
    print(f"{len(sh)} shell and {len(py)} Python scripts: " + ("ok" if not bad else f"{bad} problems"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
