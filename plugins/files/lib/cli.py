#!/usr/bin/python3 -I
"""Files' helper: the window (Ops.qml, Places.qml, Preview.qml) runs these and reads the JSON they print, one object a
line. A copy, move, compress or extract prints {"progress": bytes, "total": bytes, "name": …} as it goes; the last
line is the result.
A change's result carries "undo": the command that takes it back, as the window runs it for Undo and ⌘Z. What can't be
done exits 1 with the reason on stderr, in words for the toast. What takes long (a copy, move, its undo, compress, extract …: LONG)
runs on in a session of its own when the window closes (detached), its state in a record any window reads (jobs.py),
and one that fails partway has "error" beside what it did, and its undo.

  copy --into FOLDER PATH…     copies, " (2)" when a name is taken           undo: trash the copies
  move --into FOLDER PATH…     moves (a rename on the same disk)             undo: move-back
  drop --into FOLDER PATH…     a drag let go there, as in Finder: moved on the same disk, copied onto another (#5028)
  drop-kind --into FOLDER PATH…   which of them it would be: {"kind": "move"|"copy"}
  rename PATH NAME             a new name in the same folder                 undo: move-back
  new FOLDER NAME [--dir]      an empty file, or a folder                    undo: trash it
  compress --into FOLDER --name NAME --format zip|tar.gz|tar.xz|tar PATH…   an archive   undo: trash it
  extract ARCHIVE [--into FOLDER]   unpacked beside it (pack.py, unpack.py)          undo: trash what it made
  archive-list ARCHIVE         its members, without unpacking (members.py; progress as it reads a big tar)
  member-peek ARCHIVE NAME --slot SLOT [--long]   peek of one member, taken out into the window's slot
  member-clean --slot SLOT     the slot's members gone
  extract-members ARCHIVE --into FOLDER NAME…   only those members (a folder with all in it)   undo: trash them
  trash PATH…                  to the trash                                  undo: restore
  move-back NEW OLD …          each NEW back to OLD                          stopped: move-back, of the rest
  restore ID…                  back from the trash (ID: its info file, as trash and trash-list give it)
  trash-list | trash-empty | delete ID…
  peek PATH [--long]           what the preview shows (--long: more of a text, for the big preview)
  pdf-page PATH N              page N of a PDF drawn into the cache, for the big preview's ← → (#5358)
  places                       the sidebar's rows
  jobs                         the changes under way that a window may show, and those over that nobody was told of (jobs.py)
  job-stop ID                  one of them stopped, as its own window's Stop does
  uploads                      what each network drive has still to upload (netdrives.py)
  bookmark PATH | unbookmark PATH
  unpin PATH                   out of the sidebar's first group (pinned.py)
  place-move PATH… --to places|bookmarks [--before PATH]  folders to a group, before another of it or at its end
  place-back STEP                                         that undone (its result's "undo")
  mount DEVICE | unmount PATH
  info PATH                    owner, permissions, size, times and type (info.py)
  executable PATH on|off       the execute bit (x wherever r is; off: for no one)   undo: set-mode
  set-mode PATH MODE           a file's mode back as it was (octal)
  version-list PATH            its versions in the backups, a line each as they are found (versions.py)
  version-contents SNAPSHOT PATH   what the folder had in that backup
  version-peek SNAPSHOT PATH --slot SLOT [--size N] [--long]   peek of a version, fetched into the window's slot
  version-restore SNAPSHOT PATH [--replace]   beside the present one, or in its place   undo: trash it; version-back
  version-back PATH ID INODE   the version at PATH to the trash, the one it replaced (ID, INODE) back
  offer-accept ID N[,N…]|all   Claude's proposal made, some changes or all that wait (chat_apply.py)   undo: offer-back
  offer-back STEP              that undone

`cli.py --args-from -` reads the command's arguments from stdin instead, separated by NUL (no NUL after the last, so
an empty last argument stays): the window runs every change so (Ops.qml), as 20 000 paths in argv pass ARG_MAX and the
process never starts (#4722). A "%" in them comes as "%25", and a byte of a name that isn't UTF-8 (a Latin-1 one
from an old USB stick or a Windows zip) as "%XX" (Format.wire): Qt drops it when it writes the string out (#4721).
`cli.py --wire …` takes the arguments in argv, each written so: the reads of one path (info, peek, pdf-page,
archive-list, member-peek) come so, as a search hit's Latin-1 name lost its byte there and wasn't found (#4895).

The JSON is ASCII (\\uXXXX): such a byte is Python's lone surrogate (surrogateescape), which UTF-8 can't carry and
the window's JSON.parse keeps, so the name goes there and back whole.
"""
import argparse, json, os, signal, subprocess, sys, time, traceback
from pathlib import Path
from urllib.parse import unquote_to_bytes

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script's folder out
import fsops, info, jobs, members, netdrives, pack, peek, pinned, places, trash, trash_signal, transfer_signal, unpack, versions   # noqa: E402
from fsops import Refused                                  # noqa: E402


LONG = tuple(jobs.LABELS)      # the commands that run detached

_gone = False      # the window's end of the pipe closed (it was shut mid-copy): the copy goes on, its record told of
_job = None        # this process's record (jobs.Job), in a detached one


def emit(obj):
    global _gone
    if _gone:
        return
    try:
        print(json.dumps(obj), flush=True)      # ASCII: see the top
    except BrokenPipeError:
        _gone = True
        null = os.open(os.devnull, os.O_WRONLY)  # so that nothing more written there, an error line too, fails
        os.dup2(null, 1)
        os.dup2(null, 2)


def progress(done, total, name, **more):
    emit({"progress": done, "total": total, "name": name, **more})
    if _job:
        _job.tell(done, total, name, **more)


def with_undo(result):
    """The undo command for a change's result, which the window keeps as it is"""
    if result.get("replaced"):
        result["undo"] = ["version-back", "--"] + result["made"] + [result["replaced"], str(result["inode"])]
    elif result.get("made"):
        result["undo"] = ["trash", "--"] + result["made"]
    elif result.get("moved"):
        result["undo"] = ["move-back", "--"] + [p for pair in result["moved"] for p in pair]
    elif result.get("trashed"):
        result["undo"] = ["restore", "--"] + result["trashed"]
    return result


def transfer(op, a, report=progress):
    """A copy or move, and files.transfer.done when it took long (transfer_signal.py), failed or not"""
    fsops.watch_stop()
    started = time.monotonic()
    try:
        result = (fsops.copy if op == "copy" else fsops.move)(a.paths, a.into, report)
    except (Refused, OSError):
        transfer_signal.told(op, a.into, started, {}, failed=True)
        raise
    transfer_signal.told(op, a.into, started, result, failed=bool(result.get("error")))
    return with_undo(result)


def drop_kind(a):
    """What a drop does; what lies in the folder already stays out of it (a mounted drive let go where it is has a
    disk of its own, and was copied whole beside itself): a.paths is left with the rest, if there is any"""
    into = os.path.realpath(a.into)
    rest = [p for p in a.paths if os.path.realpath(os.path.dirname(os.path.abspath(p))) != into]
    if not rest:
        return "move"                          # fsops.move: "Already here"
    a.paths = rest
    return "move" if fsops.same_disk(rest, a.into) else "copy"


def detached(a):
    """The command run in a child in a session of its own, this process waiting for it and passing SIGTERM (the row's
    Stop) on. The window kills its helper when it closes, and a copy or move cut there is work lost: the child goes on
    to the end, and once nobody reads (emit) its record tells the other windows (jobs.py). Its exit code is this one's."""
    global _job
    parent = os.getpid()
    child = [None, False]                      # its pid, and a SIGTERM that came before it was known

    def on_term(*_):
        if os.getpid() != parent:              # the child, before it set its own: a Stop all the same
            fsops._stop = True
        elif child[0]:
            os.kill(child[0], signal.SIGTERM)
        else:
            child[1] = True
    signal.signal(signal.SIGTERM, on_term)
    pid = os.fork()
    if pid == 0:
        code = 1
        try:
            os.setsid()
            fsops.watch_stop()
            _job = jobs.Job(a, parent)
            code = answer(a)
        except Exception as e:                 # noqa: BLE001  (ours to mend, but said, and the record's end)
            progress(0, 0, "")                 # as in failed(): with nobody reading, print_exc would fail
            traceback.print_exc()
            code = failed(a, f"{type(e).__name__}: {e}")
        finally:
            try:
                sys.stdout.flush()
            except OSError:
                pass
            os._exit(code)
    child[0] = pid
    if child[1]:
        os.kill(pid, signal.SIGTERM)
    _, status = os.waitpid(pid, 0)
    if os.WIFSIGNALED(status):                 # killed: the window says so, and no other one has to
        jobs.forget(pid)
    return os.waitstatus_to_exitcode(status)


def pairs(flat):
    if len(flat) % 2:
        raise Refused("move-back takes NEW OLD pairs.")
    return [flat[i:i + 2] for i in range(0, len(flat), 2)]


def moved_back(result):
    """An undo that was stopped has the rest of itself as its undo; one that didn't take all back has the reason"""
    rest, left = result.pop("rest", []), result["left"]
    if rest:
        result["undo"] = ["move-back", "--"] + [p for pair in rest for p in pair]
    if result.get("why"):
        result["error"] = result["why"]
    elif left and not rest:
        result["error"] = "Not undone: " + (
            f"{left[0]} has" if len(left) == 1 else f"{len(left)} items have") + " changed since"
    return result


def run(a):
    v = a.verb
    if v in ("copy", "move"):
        return transfer(v, a)
    if v == "drop":
        op = drop_kind(a)                      # the row's word, which the window doesn't know
        progress(0, 0, "", label="Copying" if op == "copy" else "Moving")      # before the files are counted, which can take long
        return transfer(op, a, lambda *p: progress(*p, label="Copying" if op == "copy" else "Moving"))
    if v == "drop-kind":
        return {"kind": drop_kind(a)}
    if v == "compress":
        fsops.watch_stop()
        return with_undo(pack.compress(a.paths, a.into, a.name, a.format, progress))
    if v == "extract":
        fsops.watch_stop()
        return with_undo(unpack.extract(a.archive, a.into, progress))
    if v == "extract-members":
        fsops.watch_stop()
        return with_undo(members.extract(a.archive, a.names, a.into, progress))
    if v == "archive-list":
        fsops.watch_stop()
        try:
            return members.listing(a.archive, progress)
        except fsops.Stopped:
            return {"stopped": True}
    if v == "member-peek":
        return members.peek_member(a.archive, a.name, a.slot, a.long)
    if v == "member-clean":
        return members.clean(a.slot)
    if v == "version-list":
        versions.become("versions", "--json", "--", a.path)
    if v == "version-contents":
        versions.become("versions", "--json", "--at", a.snapshot, "--", a.path)
    if v == "version-peek":
        return versions.look(a.snapshot, a.path, a.slot, a.size, a.long)
    if v == "version-restore":
        return with_undo(versions.restore(a.snapshot, a.path, a.replace, progress))
    if v == "version-back":
        return versions.back(a.path, a.id, a.inode)
    if v == "rename":
        return with_undo(fsops.rename(a.path, a.name))
    if v == "new":
        return with_undo(fsops.new(a.folder, a.name, a.dir))
    if v == "trash":
        result = trash.trash(a.paths)
        trash_signal.told(a.paths, result)      # files.trashed (trash_signal.py, #3774)
        return with_undo(result)
    if v == "move-back":
        return moved_back(fsops.move_back(pairs(a.paths), progress))
    if v in ("offer-accept", "offer-back"):
        import chat_apply                       # only here: it brings Claude's conversation in
        if v == "offer-back":
            return chat_apply.back(a.step)
        fsops.watch_stop()                      # its row's Stop ends a long conversion between pictures (#5169)
        return chat_apply.accept(a.id, a.which, lambda *p: progress(*p, label="Converting"))
    if v == "restore":
        return trash.restore(a.ids)
    if v == "trash-list":
        return {"items": trash.listing()}
    if v == "trash-empty":
        return trash.empty()
    if v == "delete":
        return trash.delete(a.ids)
    if v == "peek":
        return peek.peek(a.path, a.long)
    if v == "pdf-page":
        return peek.pdf_page(a.path, a.page)
    if v == "job-stop":
        return jobs.stop(a.id)
    if v == "uploads":
        return {"drives": netdrives.uploads()}
    if v == "places":
        return {"pinned": pinned.rows(), **places.all_places()}
    if v == "unpin":
        return pinned.remove(a.path)
    if v == "place-move":
        return pinned.move(a.paths, a.to, a.before)
    if v == "place-back":
        return pinned.back(a.step)
    if v in ("bookmark", "unbookmark"):
        return places.bookmark(a.path, v == "bookmark")
    if v == "mount":
        return places.mount(a.device)
    if v == "unmount":
        return places.unmount(a.path)
    if v == "info":
        return info.info(a.path)
    if v == "executable":
        return info.set_executable(a.path, a.state == "on")
    if v == "set-mode":
        return info.set_mode(a.path, a.mode)
    raise Refused(f"No command {v}.")


def parser():
    p = argparse.ArgumentParser(prog="cli.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="verb", required=True)
    for verb in ("copy", "move", "drop", "drop-kind"):
        s = sub.add_parser(verb)
        s.add_argument("--into", required=True)
        s.add_argument("paths", nargs="+")
    s = sub.add_parser("compress"); s.add_argument("--into", required=True); s.add_argument("--name", required=True)
    s.add_argument("--format", choices=tuple(pack.FORMATS), default="zip"); s.add_argument("paths", nargs="+")
    s = sub.add_parser("extract"); s.add_argument("archive"); s.add_argument("--into", default="")
    s = sub.add_parser("extract-members"); s.add_argument("archive"); s.add_argument("--into", required=True)
    s.add_argument("names", nargs="+")
    sub.add_parser("archive-list").add_argument("archive")
    s = sub.add_parser("member-peek"); s.add_argument("archive"); s.add_argument("name"); s.add_argument("--slot", required=True)
    s.add_argument("--long", action="store_true")
    sub.add_parser("member-clean").add_argument("--slot", required=True)
    s = sub.add_parser("rename"); s.add_argument("path"); s.add_argument("name")
    s = sub.add_parser("new"); s.add_argument("folder"); s.add_argument("name"); s.add_argument("--dir", action="store_true")
    for verb in ("trash", "move-back"):
        sub.add_parser(verb).add_argument("paths", nargs="+")
    for verb in ("restore", "delete"):
        sub.add_parser(verb).add_argument("ids", nargs="+")
    for verb in ("trash-list", "trash-empty", "places", "uploads", "jobs"):
        sub.add_parser(verb)
    for verb in ("bookmark", "unbookmark", "unmount"):
        sub.add_parser(verb).add_argument("path")
    sub.add_parser("job-stop").add_argument("id")
    sub.add_parser("unpin").add_argument("path")
    s = sub.add_parser("place-move"); s.add_argument("paths", nargs="+"); s.add_argument("--to", choices=("places", "bookmarks"), required=True)
    s.add_argument("--before", default="")
    sub.add_parser("place-back").add_argument("step")
    s = sub.add_parser("peek"); s.add_argument("path"); s.add_argument("--long", action="store_true")
    s = sub.add_parser("pdf-page"); s.add_argument("path"); s.add_argument("page", type=int)
    sub.add_parser("mount").add_argument("device")
    sub.add_parser("info").add_argument("path")
    s = sub.add_parser("executable"); s.add_argument("path"); s.add_argument("state", choices=("on", "off"))
    s = sub.add_parser("set-mode"); s.add_argument("path"); s.add_argument("mode")
    sub.add_parser("version-list").add_argument("path")
    for verb in ("version-contents", "version-peek", "version-restore"):
        s = sub.add_parser(verb)
        s.add_argument("snapshot")
        s.add_argument("path")
        if verb == "version-peek":
            s.add_argument("--slot", required=True)
            s.add_argument("--size", type=int, default=0)
            s.add_argument("--long", action="store_true")
        elif verb == "version-restore":
            s.add_argument("--replace", action="store_true")
    s = sub.add_parser("offer-accept"); s.add_argument("id"); s.add_argument("which")
    sub.add_parser("offer-back").add_argument("step")
    s = sub.add_parser("version-back"); s.add_argument("path"); s.add_argument("id")
    s.add_argument("inode", type=int)
    return p


def args_from(stream):
    """The arguments as Ops.qml writes them: UTF-8, separated by NUL, "%XX" a byte (Format.wire). A name that isn't
    UTF-8 comes as argv would have it."""
    data = stream.read()
    return [os.fsdecode(unquote_to_bytes(b)) for b in data.split(b"\0")] if data else []


def unwire(args):
    """Arguments in argv as Format.wire writes them ("%XX" a byte), so a name that isn't UTF-8 stays whole"""
    return [os.fsdecode(unquote_to_bytes(a)) for a in args]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:2] == ["--args-from", "-"]:
        argv = args_from(sys.stdin.buffer) + argv[2:]
    elif argv[:1] == ["--wire"]:
        argv = unwire(argv[1:])
    a = parser().parse_args(argv)
    if a.verb == "jobs":
        jobs.follow()
        return 0
    # offer-accept too: a conversion of many pictures takes minutes, and cut there it would leave its claim and no Undo
    if a.verb in LONG:
        return detached(a)
    return answer(a)


def answer(a):
    """The command run, its result printed; the exit code"""
    try:
        result = run(a)
    except Refused as e:
        return failed(a, str(e))
    except OSError as e:
        name = os.path.basename(e.filename) if e.filename else ""
        return failed(a, f"{name}: {e.strerror}" if name else str(e.strerror or e))
    emit(result)
    over(a, result, result.get("error", "") if isinstance(result, dict) else "")
    return 0


def failed(a, why):
    progress(0, 0, "")                         # finds out whether anyone still reads (emit); after it stderr is safe too
    print(why, file=sys.stderr)
    over(a, None, why)
    return 1


FAILED = {"copy": "Not copied whole", "move": "Not moved whole", "drop": "Not dropped whole", "compress": "Not compressed",
          "extract": "Not extracted", "extract-members": "Not all extracted", "version-restore": "Not restored",
          "offer-accept": "Not all changed", "move-back": "Not all moved back"}


def over(a, result, why):
    """The end of a change. A copy or move that failed: its drive's uploads don't end in "All uploaded" (netdrives.uploads).
    One whose window was closed, or loaded again, leaves its result for the next to tell, with its Undo; a failure no
    window tells soon is a notification too, or the user takes a copy that isn't whole for done (#6171)"""
    if why and a.verb in ("copy", "move", "drop"):
        netdrives.not_whole(a.into)
    elif a.verb == "move-back":                # only where a copy failed: a rename's undo refused left the drive as it was
        for folder in (result or {}).get("partly", []):
            netdrives.not_whole(folder)
    if not _job:
        return
    if not _gone:
        _job.drop()
        return
    kept = _job.end(result, why)
    if not kept or why and not _job.claimed():
        # Not kept (a full disk) and all well: the next window can't tell it, so this does
        said = [FAILED[a.verb], why] if why else [f"{_job.rec['label']} is over", "Its result couldn't be saved, so Files has no Undo for it."]
        try:
            subprocess.run(["notify-send", "-a", "Files", "-u", "critical" if why else "normal", "--", *said],
                           stdin=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass


if __name__ == "__main__":
    sys.exit(main())
