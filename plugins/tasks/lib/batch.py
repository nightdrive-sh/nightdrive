#!/usr/bin/env python3
"""Many of cli.py's changes in one process (#4940): `cli.py batch --json` with a JSON list of their arguments on stdin,
[["edit", "--due=2026-12-12", ID], ["done", ID], ["restore", UNDO], …], answers {"results": [each one's answer, or
{"error": why}]}.

The window's marked tasks (w, Ctrl+D, d, b on many, and their Undo) ran one cli.py each, one after another, and each
read and parsed every task (~370 ms with ~1600 of them): 30 tasks took ~11 s with nothing on screen. Here Python starts once, and
store.load parses a file once (store.parsed). Each change is still its own, under its own lock, with its own undo, so
one that fails leaves the others done, as before. Only the changes the window makes on many tasks: no --stdin (stdin is
the list), and nothing that starts a run or lands one.
"""

import contextlib
import io
import json
import sys

import store

VERBS = ("edit", "done", "undone", "trash", "snooze", "restore", "seen")     # seen: Seen on many (#4941)


def run(parser, items):
    """Each item's answer in order; parser: cli.py's, made once"""
    p = parser()
    out = []
    for argv in items:
        if not (isinstance(argv, list) and argv and all(isinstance(x, str) for x in argv)) or argv[0] not in VERBS:
            out.append({"error": f"Not a change batch takes: {argv!r} ({', '.join(VERBS)})."})
            continue
        if any(x == "--stdin" or x.startswith("--note-file") for x in argv):
            out.append({"error": "A change in a batch can't read stdin."})
            continue
        argv = [argv[0], "--json"] + [x for x in argv[1:] if x != "--json"]
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                a = p.parse_args(argv)
            out.append(a.fn(a))
        except (ValueError, store.NotFound) as e:
            out.append({"error": str(e)})
        except SystemExit:      # argparse's: its message went to stderr
            out.append({"error": (err.getvalue().strip().splitlines() or ["That wasn't a change batch takes."])[-1]})
        except Exception as e:      # noqa: BLE001 (a folder not writable, a broken undo file): this one fails, the
            # rest still go, and those done before keep their undo in the answer, as with a cli.py each
            out.append({"error": f"{type(e).__name__}: {e}"})
    return out


def add_commands(command, parser):
    def cmd_batch(a):
        try:
            items = json.load(sys.stdin)
        except ValueError:
            raise ValueError("The batch wasn't readable JSON.") from None
        if not isinstance(items, list):
            raise ValueError("A batch is a list of changes.")
        return {"results": run(parser, items)}
    command("batch", cmd_batch)
