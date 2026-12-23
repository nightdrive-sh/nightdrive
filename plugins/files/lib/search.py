#!/usr/bin/python3 -I
"""Files' search below a folder (Search.qml runs it): the names under FOLDER, at every depth, that have WORDS in them,
found with fd and printed as they come, one JSON object a line:

  search.py [--wire] FOLDER WORDS [--hidden]     (--wire: the arguments as Format.wire writes them, #4900)

  {"rows": [{"name", "path", "dir", "size", "modified", "folder"}, …]}   a batch of what was found ("folder": where it
                                                                       is, relative to FOLDER, "" for FOLDER itself)
  {"done": true, "count": N, "capped": bool}                           the last line
  {"missing": "fd"}                                                    fd isn't installed (exit 1)

fd is always up to date (no index to build) and fast. Its own rules decide what is left out: hidden files (shown with
--hidden, as the list's . does, but .git never), what .gitignore, .ignore and .fdignore exclude, and other disks under
FOLDER (--one-file-system: a search from / doesn't walk a USB stick or a network share). WORDS is plain text, case
left aside, in the name only. At most LIMIT are found: more than that is a sign to type more.
The JSON is ASCII, so a name that isn't UTF-8 comes as its lone surrogates (cli.py says why) rather than stopping the
search at it (#4721).
"""
import ctypes, json, os, shutil, signal, subprocess, sys
from urllib.parse import unquote_to_bytes

LIMIT = 2000        # rows at most; the list stays quick and the window's sort with it
BATCH = 50          # rows a line: the window adds each line at once, so fewer lines are fewer rebuilds


def command(fd, folder, words, hidden):
    cmd = [fd, "--fixed-strings", "--ignore-case", "--one-file-system", "--color", "never", "--print0",
           "--absolute-path", "--max-results", str(LIMIT)]
    if hidden:
        cmd += ["--hidden", "--exclude", ".git"]
    # "--" so that words starting with "-" stay words; the folder is fd's search path
    return cmd + ["--", words, folder]


def dies_with_us():
    """preexec_fn: the child (fd, rg) gets SIGKILL when this helper goes, however it goes. Search.qml stops a search
    with SIGTERM at every letter typed, which ends Python before a finally could stop the child, and fd or rg then
    went on through the whole home on its own (#4723)"""
    try:
        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL)     # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass
    if os.getppid() == 1:           # the helper went before prctl took hold
        os._exit(1)


def stop_on_term():
    """SIGTERM ends the helper as an exit does, so its finally stops the child too (dies_with_us is the backstop)"""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))


def row(path, root):
    """One found path as the list's row: lstat, so a link to a folder isn't counted as one (fd doesn't follow them)"""
    path = path.rstrip("/") or "/"
    try:
        st = os.lstat(path)
    except OSError:
        return None                      # gone between fd and here
    is_dir = os.path.isdir(path) and not os.path.islink(path)
    parent = os.path.dirname(path)
    folder = os.path.relpath(parent, root) if parent != root else ""
    return {"name": os.path.basename(path), "path": path, "dir": is_dir,
            "size": 0 if is_dir else st.st_size, "modified": int(st.st_mtime * 1000), "folder": folder}


def stream(cmd, rows, emit):
    """Runs cmd (fd, rg) and emits what it finds, rows(its output) giving one row at a time: the batches, then the last
    line; returns the number of rows"""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, preexec_fn=dies_with_us)
    count, batch = 0, []
    try:
        for r in rows(proc.stdout):
            batch.append(r)
            count += 1
            if len(batch) >= BATCH:
                emit(json.dumps({"rows": batch}))
                batch = []
            if count >= LIMIT:
                break
    finally:
        if proc.poll() is None:
            proc.terminate()            # LIMIT reached, or stopped (SIGTERM, a closed pipe): it would go on alone
        proc.stdout.close()
        proc.wait()
    if batch:
        emit(json.dumps({"rows": batch}))
    emit(json.dumps({"done": True, "count": count, "capped": count >= LIMIT}))
    return count


def search(folder, words, hidden=False, emit=print, fd=None):
    """Runs fd and emits the batches and the last line; returns the number found, or None when fd is missing"""
    fd = fd or shutil.which("fd") or shutil.which("fdfind")     # Debian and Ubuntu name it fdfind
    if not fd:
        emit(json.dumps({"missing": "fd"}))
        return None
    root = os.path.realpath(folder)

    def rows(out):
        rest = b""
        for chunk in iter(lambda: out.read1(65536), b""):
            *paths, rest = (rest + chunk).split(b"\0")
            yield from filter(None, (row(os.fsdecode(p), root) for p in paths))
    return stream(command(fd, root, words, hidden), rows, emit)


def main(argv, doc, find):
    """The command line of this and grep.py, find being its search()"""
    if argv[:1] == ["--wire"]:      # Format.wire's "%XX": a folder named in Latin-1 keeps its byte (#4900)
        argv = [os.fsdecode(unquote_to_bytes(a)) for a in argv[1:]]
    args = [a for a in argv if a != "--hidden"]
    if len(args) != 2:
        print(doc.strip(), file=sys.stderr)
        return 2
    stop_on_term()
    try:
        found = find(args[0], args[1], hidden="--hidden" in argv, emit=lambda s: print(s, flush=True))
    except (BrokenPipeError, KeyboardInterrupt):
        # The window stops a search that a new letter replaced: no traceback for that
        return 0
    return 1 if found is None else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], __doc__, search))
