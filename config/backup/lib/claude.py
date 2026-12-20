"""`nightdrive backup claude …`: Claude's backup_run, backup_versions and backup_restore (#5545,
config/mcp/tools/backup.json). The same backup as `run`, `versions` and `fetch`, with the limits every file tool of
Claude's keeps (config/hypr/scripts/files_rules.py) and one JSON answer each, as a tool gives:

    backup claude run [--wait SECONDS] [--check]
        starts a backup unless one runs (`run --background`), and waits for it up to SECONDS (0: not at all);
        {started, done, backed_up, ...backup status}: backed_up, a backup went through meanwhile (one already
        running counts; a check or prune alone doesn't, and a backup starts after it). --check: the card's lines
    backup claude versions PATH
        {path, versions: [{snapshot, time, kind, size, items, modified, current}] newest first, at most VERSIONS_MAX,
         more, snapshots, unread, left_out}
    backup claude fetch SNAPSHOT PATH [--check]
        one file back beside the present one, never over it: {made, what, in, snapshot, time, size}. Undo trashes `made`

The paths: in home, not hidden and in the folders Claude may use, where they lie (a link counts where it leads), and a
file need not be there now: a deleted one has versions too. A version comes back into the file's own folder, which
must be there and in none of the places Claude doesn't write into (Mail, Notes, Projects, a git repository). Only a
file, not a folder: a folder may be big and fill the disk, and Files' Previous versions brings one back.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "hypr", "scripts"))
import conf  # noqa: E402
import files_rules  # noqa: E402
import running  # noqa: E402
import trees  # noqa: E402
import versions  # noqa: E402

WAIT_MAX = 270      # seconds: the tool's timeout is 300, and Claude Code waits on the call
START_SECONDS = 20  # a run that hasn't shown up by then didn't start (another restic held the lock)
POLL = 2
VERSIONS_MAX = 50   # the newest; a file changed daily for years would only fill Claude's context


def answer(obj):
    print(json.dumps(obj, ensure_ascii=False))


def looked_at(arg, below=True):
    """The path a backup_versions or backup_restore names, by files_rules' limits; it may be gone now. Dies with the
    reason otherwise. Its folder is resolved, its own name kept: a link's versions are the link's. below=False: one of
    Claude's folders itself may be named too (its versions, not a file brought back over it)."""
    p = Path(arg).expanduser()
    p = p if p.is_absolute() else files_rules.HOME / p
    where = p.parent.resolve() / p.name
    folders = files_rules.claude_folders()
    # As files_rules.checked: Claude's folders first, so a refusal doesn't tell what is outside them
    if folders is not None and not files_rules.within(where, folders, below=below):
        files_rules.refuse_outside(arg, folders)
    if p.name in ("", ".", "..") or not files_rules.inside_home(where):
        files_rules.die(f"{arg}: only files in your home folder, and none hidden (settings, keys, the trash).")
    if os.path.lexists(where) and folders is not None and not files_rules.within(where.resolve(), folders):
        files_rules.refuse_outside(arg, folders)
    return str(where)


# --- run --------------------------------------------------------------------------------------------------------

def cmd_run(a, cli):
    import overview     # here: it imports cli, which imports this file
    cfg = cli.need_cfg()
    if a.check:
        st = overview.status()
        answer({"Back up now": cfg["repository"], "Last backup": st.get("last_ok") or "never"})
        return 0
    ok_before = conf.read_status().get("last_ok")
    deadline = time.time() + max(0, min(a.wait, WAIT_MAX))
    # A run already holding the lock is waited for first: it may be a check or a prune alone (Settings, `backup
    # check`), not a backup, so whether one went through is told by last_ok, and a backup starts when none did
    while running.read() and time.time() < deadline:
        time.sleep(POLL)
    started = done = False
    if not running.read() and conf.read_status().get("last_ok") == ok_before:
        tried = conf.read_status().get("last_try")
        cli.background()
        started, seen, begun = True, False, time.time()
        while time.time() < deadline:
            time.sleep(POLL)
            now = running.read()
            seen = seen or bool(now)
            if not now and (seen or conf.read_status().get("last_try") != tried):
                done = True
                break
            if not seen and time.time() - begun > START_SECONDS:
                break
    else:
        done = not running.read()
    out = overview.status()
    answer(dict(out, started=started, done=done, backed_up=bool(out.get("last_ok")) and out["last_ok"] != ok_before))
    return 0


# --- versions ---------------------------------------------------------------------------------------------------

def cmd_versions(a, cfg):
    path = looked_at(a.path, below=False)
    found, end = [], {}

    def tell(line):
        if "version" in line:
            found.append(line["version"])
        elif line.get("done"):
            end.update(line)
    code = versions.stoppable(lambda: versions.look(cfg, path, tell))
    if code:
        return code
    answer({"path": path, "versions": found[:VERSIONS_MAX], "more": max(0, len(found) - VERSIONS_MAX),
            "snapshots": end.get("snapshots", 0), "unread": end.get("unread", 0), "left_out": end.get("left_out")})
    return 0


# --- fetch ------------------------------------------------------------------------------------------------------

def kind_in(cfg, snapshot, path):
    """(cfg with its password, the snapshot's full id, its time, the file's size) or dies: only a file comes back."""
    cfg = trees.session(cfg)
    snaps = [s for s in versions.own(cfg) if s["id"].startswith(snapshot)]
    if len(snaps) != 1:
        files_rules.die(f"No backup {snapshot} of this computer's (backup_versions gives them).")
    paths = versions.names(versions.roots_of(cfg, snaps), path)
    reader = trees.Reader(cfg)
    try:
        got = versions.node_at(reader, snaps[0]["id"], paths)
    finally:
        reader.stop()
    if not got:
        files_rules.die(f"That backup has no {path}.")
    if got[0]["type"] != "file":
        files_rules.die(f"{path} is a {versions.KINDS.get(got[0]['type'], got[0]['type'])} in that backup: Claude "
                        "brings back one file at a time. The user can bring back a folder in Files › Previous versions.")
    return cfg, snaps[0]["id"], snaps[0]["time"], got[0].get("size", 0)


def cmd_fetch(a, cfg):
    path = looked_at(a.path)
    folder, _ = files_rules.destination(os.path.dirname(path), new=False)
    if a.check:
        answer({"Bring back": files_rules.shown(Path(path)), "From the backup": a.snapshot[:8],
                "Put": "beside it, with the backup's date in its name if the name is taken"})
        return 0

    def go():
        versions.reach(cfg)
        session, sid, when, size = kind_in(cfg, a.snapshot, path)
        made = versions.fetch(session, sid, os.path.join(str(folder), os.path.basename(path)))
        answer({"made": made, "what": os.path.basename(made), "in": files_rules.shown(Path(made).parent),
                "snapshot": sid[:8], "time": versions.local(when), "size": size})
    return versions.stoppable(go) or 0


def add_commands(sub, cli):
    c = sub.add_parser("claude", help="Claude's backup tools (backup_run, backup_versions, backup_restore)")
    cs = c.add_subparsers(dest="claude_command", required=True)
    r = cs.add_parser("run", help="back up now, waiting for it a while")
    r.add_argument("--wait", type=int, default=240, help="seconds to wait for it, 0: not at all (at most %d)" % WAIT_MAX)
    r.add_argument("--check", action="store_true", help="the card's lines")
    r.set_defaults(fn=lambda a: cmd_run(a, cli))
    v = cs.add_parser("versions", help="a file's versions, in Claude's folders")
    v.add_argument("path")
    v.set_defaults(fn=lambda a: cmd_versions(a, cli.need_cfg()))
    f = cs.add_parser("fetch", help="one file back beside the present one, in Claude's folders")
    f.add_argument("snapshot")
    f.add_argument("path")
    f.add_argument("--check", action="store_true", help="the card's lines")
    f.set_defaults(fn=lambda a: cmd_fetch(a, cli.need_cfg()))
