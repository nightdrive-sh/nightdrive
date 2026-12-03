"""Where each session's transcript is: {session id: path} across Claude Code's accounts' projects folders (#4381).

`list --json` asks for the transcript of every task with a session (~460), and a glob of projects/*/<sid>.jsonl for
each one walked all ~440 project folders: ~200k lstat calls, most of a list's time, and more after a boot with the
dentry cache cold. One scandir of each projects folder instead finds every .jsonl (~4300) in a few milliseconds.

The index is built once per process and reused. A miss (a session that has said nothing yet, or one newer than the
index) or a hit whose file is gone (a project folder renamed) rebuilds it, but only when it is older than FRESH, so a
short command never builds it twice and a long-lived caller (the app's server) still sees new sessions."""

import os
import time

FRESH = 2.0     # seconds an index is trusted for a miss before it is built again

_index = {}
_built = None   # (the config folders it was built for, monotonic time)


def build(confs):
    """{sid: path} of every <conf>/projects/*/<sid>.jsonl; the first config folder that has a session wins, as the
    glob in config_dirs' order did"""
    index = {}
    for conf in confs:
        try:
            projects = os.scandir(os.path.join(conf, "projects"))
        except OSError:
            continue
        with projects:
            for proj in projects:
                try:
                    if not proj.is_dir():
                        continue
                    entries = os.scandir(proj.path)
                except OSError:
                    continue
                with entries:
                    for e in entries:
                        if e.name.endswith(".jsonl"):
                            index.setdefault(e.name[:-6], e.path)
    return index


def _rebuild(confs):
    global _index, _built
    _index, _built = build(confs), (confs, time.monotonic())


def find(sid, confs):
    """The session's transcript in these config folders, or "" when there is none"""
    confs = tuple(confs)
    if _built is None or _built[0] != confs:     # first use, or another home (a test's)
        _rebuild(confs)
    path = _index.get(sid)
    if path and os.path.isfile(path):
        return path
    if time.monotonic() - _built[1] < FRESH:
        return ""
    _rebuild(confs)
    path = _index.get(sid)
    return path if path and os.path.isfile(path) else ""
