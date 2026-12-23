#!/usr/bin/env python3
"""A picture pasted (⌘V) or a file dropped into a message field (#3937, #4172): kept where it stays, so the message can
name it.

Claude reads a file by its path ("[Image: /…/pasted-….png]" or "[File: /…/notes.pdf]" in the message,
kit/ClaudePasted.js), and one in /tmp would be gone after a reboot, the thread's thumbnail with it. A task's field (its Claude pane) keeps it as the task's attachment
(attach.py, #3894); a project manager's, or New task's before the task exists, in Tasks' own folder,
`<state>/pasted/<list>/` (or `new/`), from which New task attaches its files to the task it adds. An app's own
conversation's is there too, `chat-<app>/`, until the conversation it was sent in ends (chat_files.py).

    cli.py paste [--json] [--task ID | --list LIST] [FILE...]   the files copied in a file manager (else the
                                                                clipboard's picture), or the FILEs given (a drop;
                                                                not folders);
                                                                {"pasted": [{name, path, image}]}, empty when it has none
                                                                --pictures: for a Claude with no Read, which gets
                                                                the pictures alone: any other file is refused
    cli.py unpaste [--json] PATH...     one taken back before it was sent (✕): an attachment to the trash, one of
                                        Tasks' own deleted
"""

import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import attach
import private
import store

PASTED = store.STATE / "pasted"
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")     # what message_pictures.py gives a Claude with no Read
# The clipboard's picture types, the best first, and the suffix each is kept with
TYPES = (("image/png", ".png"), ("image/jpeg", ".jpg"), ("image/webp", ".webp"), ("image/gif", ".gif"),
         ("image/bmp", ".bmp"), ("image/svg+xml", ".svg"))
FILE_TYPES = ("x-special/gnome-copied-files", "text/uri-list")


def wl_paste(*args, text=False, timeout=5):
    """wl-paste's output, None when it fails or hangs: a clipboard owner that never answers mustn't leave a Python
    error where the paste was (#4709)"""
    try:
        p = subprocess.run(["wl-paste", *args], capture_output=True, text=text, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def clipboard_types():
    out = wl_paste("--list-types", text=True)
    return out.split() if out else []


def from_clipboard(tmp):
    """The clipboard's files and pictures as files: the files copied in a file manager (several pictures come so, #5570),
    else its image (a screenshot, a copied picture) written into tmp; [] when it holds neither (text: the field pastes it
    itself)"""
    types = clipboard_types()
    # Files first: a file manager may offer a copied picture as image/png beside its file, whose name is better kept.
    # Nautilus's and Files' own type before the uri-list everyone offers, as Mail's clipfiles.py reads them
    for mime in FILE_TYPES:
        if mime in types:
            files = files_among(uri_paths(wl_paste("--no-newline", "--type", mime, text=True) or ""))
            if files:
                return files
    for mime, suffix in TYPES:
        if mime in types:
            data = wl_paste("--no-newline", "--type", mime, timeout=10)
            if not data:
                return []
            if len(data) > attach.MAX_BYTES:
                raise ValueError(f"The picture is over {attach.MAX_BYTES // 1024 // 1024} MB: not pasted.")
            f = Path(tmp) / ("pasted-" + datetime.now().strftime("%Y-%m-%d-%H%M%S") + suffix)
            f.write_bytes(data)
            return [f]
    return []


def uri_paths(text):
    """The local paths in a uri-list or a gnome-copied-files (its first line copy or cut, which isn't one)"""
    from urllib.parse import unquote, urlsplit
    out = []
    for line in text.splitlines():
        u = urlsplit(line.strip())
        if u.scheme == "file" and u.netloc in ("", "localhost") and u.path.startswith("/"):
            out.append(unquote(u.path))
    return out


def files_among(paths):
    """The files among paths: a folder dropped or copied isn't one Claude can be given whole, so it is left out"""
    return [Path(p) for p in paths if Path(p).is_file()]


def keep(files, task=None, lst=""):
    """Copies the files where they stay: the task's attachments, else Tasks' own folder for the list"""
    if task is not None:
        names = attach.attach(task, files)
        d = attach.folder(task)
    else:
        d = PASTED / (attach.clean_name(lst) if lst else "new")
        private.folder(PASTED)          # what the user pasted is theirs alone (#4707)
        private.folder(d)
        names = []
        for f in files:
            if f.stat().st_size > attach.MAX_BYTES:
                raise ValueError(f"{f.name} is over {attach.MAX_BYTES // 1024 // 1024} MB: not pasted.")
        for f in files:
            # No [ or ]: the message names it as "[Image: …]", whose readers (ClaudePasted.js, message_pictures.py) end at
            # the first ], and "shot [1].png" never reached a Claude with no Read (#5810)
            name = attach.free_name(d, attach.clean_name(f.name.replace("[", "(").replace("]", ")")))
            shutil.copyfile(f, d / name)
            names.append(name)
    # image: shown as a thumbnail and sent as "[Image: …]"; another file as a chip and "[File: …]" (ClaudePasted.js)
    return [{"name": n, "path": str(d / n), "image": Path(n).suffix.lower() in attach.IMAGES} for n in names]


def unpaste(paths):
    """Takes back files pasted but not sent: only Tasks' own (an attachment or one in its pasted folder), never
    another file, so a wrong path can't delete one of the user's"""
    done = []
    for p in paths:
        f = Path(p).resolve()
        if f.is_relative_to(PASTED.resolve()) and f.is_file():
            f.unlink()
        elif f.is_relative_to(store.DATA.resolve()) and f.parent.name.endswith(attach.SUFFIX) and f.is_file():
            attach.detach(f.parent.with_suffix(".ics"), [f.name])
        else:
            raise ValueError(f"{p} isn't a pasted file: nothing was removed.")
        done.append(str(f))
    return done


# The commands -------------------------------------------------------------------------------------------------------

def cmd_paste(a):
    task = store.find(a.task)[1] if a.task else None
    with tempfile.TemporaryDirectory() as tmp:
        files = files_among(a.files) if a.files else from_clipboard(tmp)
        if a.files and not files:
            raise ValueError("No file among them (a folder can't go with a message): nothing was pasted.")
        others = [f.name for f in files if f.suffix.lower() not in PICTURES] if a.pictures else []
        if others:
            raise ValueError("Claude here sees pictures only, not " + ", ".join(others))
        out = keep(files, task, a.list or "") if files else []
    if a.json:
        return {"pasted": out}
    return "\n".join(f["path"] for f in out) or "No picture on the clipboard."


def cmd_unpaste(a):
    done = unpaste(a.paths)
    return {"removed": done} if a.json else "Removed: " + ", ".join(done)


def add_commands(command):
    c = command("paste", cmd_paste)
    where = c.add_mutually_exclusive_group()
    where.add_argument("--task")
    where.add_argument("--list")
    c.add_argument("--pictures", action="store_true", help="refuse a file that isn't a picture (#5528)")
    c.add_argument("files", nargs="*")
    command("unpaste", cmd_unpaste).add_argument("paths", nargs="+")
