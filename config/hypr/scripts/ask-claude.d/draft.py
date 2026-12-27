#!/usr/bin/python3 -I
"""Ask Claude's pieces before they are sent (#4440, part 2 of #3712): what the field holds above it (the kit's
ClaudePaste) until Enter sends it with `ask-claude --attach` (mcp/attachments.py copies each into the conversation).
A picture pasted (⌘V) or a capture's part (send-capture's folder, which the next capture empties) is kept meanwhile in
the draft folder ($XDG_RUNTIME_DIR, only yours, gone at logout); a file dropped stays where it is and is copied only
as it is sent. Its answers are ClaudePaste's ({"pasted": [{name, path, image, label?, glyph?}]}), so the kit's part
takes them as Tasks' paste.py gives them.

    draft.py paste [--json] [--] [FILE…]       the clipboard's picture (none: [], the field pastes its text), or FILEs
    draft.py capture [--json] [--] DIR KIND    send-capture's KIND (files, selection, image, clipboard, screenshot)
    draft.py unpaste [--json] [--] PATH…       takes pieces back: only the draft folder's own files are removed
"""
import json, os, re, subprocess, sys, time
from datetime import datetime
from pathlib import Path

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "")
DRAFT = Path(RUNTIME) / "nightdrive/ask-claude/draft" if RUNTIME else None
KEEP_HOURS = 24                  # a piece never sent (Quickshell restarted meanwhile) goes after this
PICTURE_MAX = 25 * 1024 * 1024   # attachments.py's FILE_MAX: a bigger one couldn't be sent anyway
TITLE_MAX = 60                   # characters of a window's title in a text piece's name
# The clipboard's picture types, the best first, and the suffix each is kept with (Tasks' paste.py)
TYPES = (("image/png", ".png"), ("image/jpeg", ".jpg"), ("image/webp", ".webp"), ("image/gif", ".gif"))
SECRET_HINT = "x-kde-passwordManagerHint"   # a password manager's copy: never read (send-capture's rule)
PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
STEM_BYTES = 200                 # of a title in a picture's file name, with room for the time after it
UNSAFE = re.compile(r"[\x00-\x1f\x7f/\\]")


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def folder():
    if DRAFT is None:
        die("No runtime folder for the pieces (XDG_RUNTIME_DIR).")
    DRAFT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if DRAFT.is_symlink() or not DRAFT.is_dir():
        die("The pieces' folder isn't Ask Claude's own.")
    cutoff = time.time() - KEEP_HOURS * 3600
    for f in DRAFT.iterdir():
        try:
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass
    return DRAFT


def claim(name):
    """A new file in the draft folder by name, " 2" before its suffix when taken; opened exclusively, mode 600."""
    stem, suffix = os.path.splitext(name)
    n = 1
    while True:
        p = folder() / (name if n == 1 else f"{stem} {n}{suffix}")
        try:
            return p, os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            n += 1


def keep(name, data):
    p, fd = claim(name)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return p


def piece(path, **more):
    p = Path(path)
    return {"name": p.name, "path": str(p), "image": p.suffix.lower() in PICTURES, **more}


def run(cmd, text=False):
    try:
        p = subprocess.run(cmd, capture_output=True, text=text, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def stamp():
    return datetime.now().strftime("%Y-%m-%d-%H%M%S")


def cmd_paste(files):
    if files:
        found = [Path(f) for f in files if Path(f).is_file()]
        if not found:
            die("No file among them (a folder can't go with a question): nothing was attached.", 2)
        return [piece(f.resolve()) for f in found]
    types = (run(["wl-paste", "--list-types"], text=True) or "").split()
    if any(t.startswith(SECRET_HINT) for t in types):
        return []
    for mime, suffix in TYPES:
        if mime in types:
            data = run(["wl-paste", "--no-newline", "--type", mime])
            if not data:
                return []
            if len(data) > PICTURE_MAX:
                die(f"The picture is over {PICTURE_MAX // 1024 // 1024} MB: not attached.", 2)
            return [piece(keep(f"pasted-{stamp()}{suffix}", data))]
    return []


def chars(n):
    return f"{n:,}".replace(",", " ") + (" character" if n == 1 else " characters")


def title_name(title):
    t = UNSAFE.sub(" ", title).strip(" .") or "Selected text"
    return (t[:TITLE_MAX].rstrip() + "…") if len(t) > TITLE_MAX else t


def cmd_capture(d, kind):
    d = Path(d)
    try:
        meta = json.loads((d / "meta.json").read_text())
    except (OSError, ValueError):
        die("Nothing was gathered there.", 2)
    title = str(meta.get("title") or meta.get("class") or "")

    def read(name):
        p = d / name
        if p.is_symlink() or not p.is_file():
            die("That part wasn't gathered.", 2)
        return p.read_bytes()

    if kind == "files":
        paths = [line for line in read("files").decode(errors="replace").splitlines() if line]
        return cmd_paste(paths)
    if kind == "selection" or kind == "clipboard":
        data = read("primary.txt" if kind == "selection" else "clipboard.txt")
        text = data.decode(errors="replace")
        where = title_name(title) if kind == "selection" else "Clipboard"
        p = keep(f"{where}.txt", data)
        return [piece(p, image=False, label=f"{where} · {chars(len(text))}",
                      glyph="text-cursor" if kind == "selection" else "clipboard")]
    if kind == "image":
        return [piece(keep(f"clipboard-{stamp()}.png", read("clipboard.png")))]
    if kind == "screenshot":
        # The window's title names it for Claude and in the field. The time keeps a newer picture of the same window
        # apart from the one it replaces (#6104), which is still there while this one is kept
        where = title_name(title or "Window")
        # A file's name is at most 255 bytes, and 60 emoji alone are 240
        stem = where.encode()[:STEM_BYTES].decode(errors="ignore")
        return [piece(keep(f"{stem} {stamp()}.png", read("window.png")), label=where)]
    die(f"capture: unknown kind {kind!r}", 2)


def cmd_unpaste(paths):
    if DRAFT is None:
        return
    own = DRAFT.resolve()
    for p in paths:
        p = Path(p)
        # Only the draft folder's own: a dropped file is the user's and stays
        if p.parent.resolve() == own and p.is_file() and not p.is_symlink():
            p.unlink(missing_ok=True)


def main(argv):
    if not argv:
        die(__doc__, 2)
    cmd, rest, args = argv[0], argv[1:], []
    while rest:   # --json (always JSON) before --; everything after -- is a path, whatever it looks like
        a = rest.pop(0)
        if a == "--":
            args += rest
            break
        if a != "--json":
            args.append(a)
    if cmd == "paste":
        print(json.dumps({"pasted": cmd_paste(args)}, ensure_ascii=False))
    elif cmd == "capture" and len(args) == 2:
        print(json.dumps({"pasted": cmd_capture(*args)}, ensure_ascii=False))
    elif cmd == "unpaste":
        cmd_unpaste(args)
        print("{}")
    else:
        die(__doc__, 2)


if __name__ == "__main__":
    main(sys.argv[1:])
