#!/usr/bin/python3 -I
"""Files' search in the text of files below a folder (Search.qml runs it, the filter's third scope): the files under
FOLDER, at every depth, that have WORDS in them, found with ripgrep and printed as they come, one JSON object a line:

  grep.py [--wire] FOLDER WORDS [--hidden]       (--wire: as search.py takes it)

  {"rows": [{"name", "path", "dir", "size", "modified", "folder",      a batch, as search.py's, each row with its first
             "line", "text", "at", "len", "hits", "more"}, …]}           match: its line's number, the line ("text",
                                                                       trimmed around the match), where the match is in
                                                                       it and how long (characters), how many lines
                                                                       match ("hits"; "more" when it stopped counting)
  {"done": true, "count": N, "capped": bool}                           the last line
  {"missing": "rg"}                                                    ripgrep isn't installed (exit 1)

ripgrep leaves out what fd does (search.py): hidden files unless --hidden (.git never), what .gitignore, .ignore and
.rgignore exclude, other disks; and binary files, so a PDF or a picture isn't searched. WORDS is plain text, case left
aside. At most search.LIMIT files are found. The JSON is ASCII, as search.py's.
"""
import base64, json, os, shutil, subprocess, sys
from urllib.parse import unquote_to_bytes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I leaves the script's folder out
from search import BATCH, LIMIT, dies_with_us, row, stop_on_term  # noqa: E402

PER_FILE = 100      # matching lines counted in a file at most: "+99 more" is enough to know there are many
BEFORE = 24         # characters kept before the match; the rest of a long line's start becomes "…" (a narrow row still shows it)
LONGEST = 300       # characters of the line kept at most (the row elides it further)


def command(rg, folder, words, hidden):
    cmd = [rg, "--json", "--fixed-strings", "--ignore-case", "--one-file-system", "--max-count", str(PER_FILE),
           "--no-messages"]
    if hidden:
        cmd += ["--hidden", "--glob", "!.git"]
    # -e so that words starting with "-" stay words; the folder is rg's search path
    return cmd + ["-e", words, "--", folder]


def text_of(d):
    """rg's text, or its base64 bytes when they aren't UTF-8"""
    if "text" in d:
        return d["text"]
    return base64.b64decode(d.get("bytes", "")).decode("utf-8", "replace")


def path_of(d):
    """rg's path, as Python names it: one that isn't UTF-8 comes in base64, and "replace" would make it a name
    that isn't there (#4721)"""
    return d["text"] if "text" in d else os.fsdecode(base64.b64decode(d.get("bytes", "")))


def excerpt(line, start, end):
    """The line as the row shows it, from rg's byte offsets: (text, at, len) in characters, its start cut when the
    match is far in, its end at LONGEST, and its whitespace at either end left out"""
    raw = line.encode("utf-8", "surrogateescape") if isinstance(line, str) else line
    before = raw[:start].decode("utf-8", "replace")
    match = raw[start:end].decode("utf-8", "replace")
    after = raw[end:].decode("utf-8", "replace").rstrip()
    stripped = before.lstrip()
    if len(stripped) > BEFORE:
        stripped = "…" + stripped[-BEFORE:].lstrip()
    text = (stripped + match + after).replace("\t", " ")
    if len(text) > LONGEST:
        text = text[:LONGEST - 1] + "…"
    return text, len(stripped), len(match)


def search(folder, words, hidden=False, emit=print, rg=None):
    """Runs rg and emits the batches and the last line; returns the number of files found, or None when rg is missing"""
    rg = rg or shutil.which("rg")
    if not rg:
        emit(json.dumps({"missing": "rg"}))
        return None
    root = os.path.realpath(folder)
    proc = subprocess.Popen(command(rg, root, words, hidden), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            preexec_fn=dies_with_us)
    count, batch, first = 0, [], {}     # first: path -> its row, from its first match until its "end" counts the rest
    try:
        for raw in proc.stdout:
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            kind, d = ev.get("type"), ev.get("data", {})
            if kind == "match":
                path = path_of(d["path"])
                if path in first:
                    continue
                r = row(path, root)
                if r is None:
                    continue
                sub = (d.get("submatches") or [{"start": 0, "end": 0}])[0]
                line = d["lines"]["text"] if "text" in d["lines"] else base64.b64decode(d["lines"]["bytes"])
                r["text"], r["at"], r["len"] = excerpt(line, sub["start"], sub["end"])
                r["line"] = d.get("line_number") or 0
                first[path] = r
            elif kind == "end":
                r = first.pop(path_of(d["path"]), None)
                if r is None:
                    continue
                hits = d.get("stats", {}).get("matched_lines", 1) or 1
                r["hits"], r["more"] = hits, hits >= PER_FILE
                batch.append(r)
                count += 1
                if len(batch) >= BATCH:
                    emit(json.dumps({"rows": batch}))
                    batch = []
                if count >= LIMIT:
                    break
    finally:
        if proc.poll() is None:
            proc.terminate()            # LIMIT reached, or stopped (SIGTERM): rg would go on through the rest of home
        proc.stdout.close()
        proc.wait()
    if batch:
        emit(json.dumps({"rows": batch}))
    emit(json.dumps({"done": True, "count": count, "capped": count >= LIMIT}))
    return count


def main(argv):
    if argv[:1] == ["--wire"]:      # Format.wire's "%XX": a folder named in Latin-1 keeps its byte (#4900)
        argv = [os.fsdecode(unquote_to_bytes(a)) for a in argv[1:]]
    args = [a for a in argv if a != "--hidden"]
    if len(args) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    found = search(args[0], args[1], hidden="--hidden" in argv, emit=lambda s: print(s, flush=True))
    return 1 if found is None else 0


if __name__ == "__main__":
    stop_on_term()
    try:
        sys.exit(main(sys.argv[1:]))
    except (BrokenPipeError, KeyboardInterrupt):
        # The window stops a search that a new letter replaced: no traceback for that
        sys.exit(0)
