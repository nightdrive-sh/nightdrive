"""A picture sent with a message from the page (#4793): in a task's conversation (taskthread.js), a session's field
(writebar.js: a terminal's session, a task's run, a project manager's) and Ask Claude's (ask.js). The page's Picture
button (msgpics.js) sends each one first, POST /api/pictures {to, name, data}, which keeps it on this computer as the
desktop's field keeps one pasted there (Tasks' lib/paste.py) and answers its path. The message then names it on a
line of its own, "[Image: /…/IMG_1234.jpg]" (kit/ClaudePasted.js), and Claude reads it by that path. Ask Claude's
goes with its request instead (ask.py: `ask-claude --attach`), as the desktop's toast sends its pieces.

Where it is kept, as on the desktop:
- to "task:N", or a session that is task N's run: the task's attachments (`tasks paste --task N`), so the Hub carries
  it and Tasks' window shows it;
- a project manager's run, or "pm:LIST" from its page in the Tasks view: Tasks' pasted folder for its project (`tasks paste --list PROJECT`);
- a terminal's session and Ask Claude ("ask"): Companion's own folder (FOLDER), yours alone, a picture removed after
  KEEP_DAYS; Ask Claude's is removed once its request has its own copy (ask.py).
"""
import base64
import binascii
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

import taskruns

STATE = Path(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"))
FOLDER = STATE / "nightdrive/companion/pictures"
KEEP_DAYS = 30          # a terminal session's picture is read in its turn; past this its thread is long gone
# The page scales a photo down (2560 px, JPEG) and sends a screenshot as it is (taskpics.js), so a few MB: the bound
# keeps a body the server reads whole small (server.py's PICTURE_BODY, base64's 4/3), as taskview.PICTURE_MAX
PICTURE_MAX = 8 * 1024 * 1024
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}    # Tasks' attach.IMAGES but .svg: the page sends none
MARK = re.compile(r"\[(?:Image|File): /[^\]\n]+\]")   # a file named in a message (kit/ClaudePasted.js)


def with_marks(text, clean):
    """text cleaned (control.clean: one line) but its files' marks, each on a line of its own after the words, as the
    desktop sends them: a run's thread on the desktop shows them as thumbnails, and a run on another computer has
    them carried there (Tasks' given_files.py) only so"""
    marks = MARK.findall(text)
    if not marks:
        return clean(text)
    return "\n\n".join([w for w in [clean(MARK.sub(" ", text))] if w] + [clean(m) for m in marks])


def clean_name(name):
    """A name Tasks' attach.clean_name would keep: NFC, no slash, control character or leading dot, ≤200 bytes; and
    brackets as parentheses, as the message's "[Image: path]" ends at the first "]" (kit/ClaudePasted.js)"""
    name = unicodedata.normalize("NFC", str(name or "")).replace("[", "(").replace("]", ")")
    name = "".join(ch for ch in name if ch >= " " and ch not in "/\\\x7f").strip().lstrip(".")
    while len(name.encode("utf-8")) > 200:
        stem, ext = Path(name).stem, Path(name).suffix
        name = stem[:-1] + ext if len(stem) > 1 else name[:-1]
    return name


def picture(body):
    """The page's {name, data (base64)} as (its name, its bytes); ValueError with why not"""
    name = clean_name(body.get("name"))
    if not name or Path(name).suffix.lower() not in IMAGES:
        raise ValueError("Only a picture can go with a message (.png, .jpg, …)")
    raw = body.get("data")
    if not isinstance(raw, str) or not raw:
        raise ValueError("No picture")
    if len(raw) > PICTURE_MAX * 4 // 3 + 4:
        raise ValueError(f"The picture is over {PICTURE_MAX // 1024 // 1024} MB")
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The picture isn't base64") from None
    if not data or len(data) > PICTURE_MAX:
        raise ValueError(f"The picture is over {PICTURE_MAX // 1024 // 1024} MB")
    return name, data


def free_name(d, name):
    """name, or "name 2.png" … when the folder has it: a picture never replaces another (Tasks' attach.free_name)"""
    if not (d / name).exists():
        return name
    stem, ext = Path(name).stem, Path(name).suffix
    n = 2
    while (d / f"{stem} {n}{ext}").exists():
        n += 1
    return f"{stem} {n}{ext}"


class Pictures:
    """Keeps the page's pictures; folder: Companion's own (a test's, the demo's); tasks: the `tasks` command, "" with
    none (the demo, a computer without Tasks: a task's picture is kept in folder then)"""

    def __init__(self, sessions, folder=FOLDER, tasks=None):
        self.sessions = sessions
        self.folder = Path(folder)
        self.tasks = taskruns.TASKS if tasks is None else tasks

    def keep(self, body):
        """POST /api/pictures: {to, name, data} → {name, path, image}; ValueError with why not"""
        body = body if isinstance(body, dict) else {}
        name, data = picture(body)
        to = str(body.get("to") or "")
        where = self.where(to)
        if where and self.tasks:
            return self._paste(where, name, data)
        return self._own(name, data)

    def where(self, to):
        """`tasks paste`'s option for to ("task:N", "pm:LIST", "session:ID" or "ask"), or None for Companion's own folder"""
        kind, _, what = to.partition(":")
        if kind == "task":
            return ["--task", str(taskruns._number(what))]
        if kind == "session":
            run = self.sessions.run(self.sessions.window(what))
            if run and run.task:
                return ["--task", str(run.task)]
            if run and run.project:
                return ["--list", run.project]
            return None
        if kind == "pm":
            return ["--list", taskruns._list(what)]       # a project manager's page in the Tasks view (#4982)
        if to == "ask":
            return None
        raise ValueError("Where should the picture go?")

    def _paste(self, where, name, data):
        # A file of the picture's own name in a folder of its own, so Tasks keeps the name (" 2" when it has it)
        with tempfile.TemporaryDirectory(prefix="companion-picture-") as d:
            f = Path(d) / name
            f.write_bytes(data)
            got = taskruns._call([self.tasks, "paste", "--json", *where, "--", str(f)], timeout=30)
        pasted = (got.get("pasted") or [None])[0] if isinstance(got, dict) else None
        if not isinstance(pasted, dict) or not pasted.get("path"):
            raise ValueError("Tasks didn't keep the picture")
        return {"name": str(pasted.get("name") or name), "path": str(pasted["path"]), "image": True}

    def _own(self, name, data):
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.folder, 0o700)        # what you sent is yours alone, as Tasks' pasted folder (#4707)
        self.prune()
        name = free_name(self.folder, name)
        f = self.folder / name
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        return {"name": name, "path": str(f), "image": True}

    def prune(self):
        """Pictures past KEEP_DAYS go: Claude read them in their turn"""
        old = time.time() - KEEP_DAYS * 86400
        for f in self.folder.iterdir():
            try:
                if f.is_file() and f.stat().st_mtime < old:
                    f.unlink()
            except OSError:
                pass

    def own(self, path):
        """path when it is one of Companion's own pictures (Ask Claude's attach), else ValueError: a request can't
        have another file of the user's sent to Claude"""
        p = Path(str(path or ""))
        try:
            real = p.resolve(strict=True)
        except OSError:
            raise ValueError("That picture is gone: pick it again") from None
        if real.parent != self.folder.resolve() or not real.is_file():
            raise ValueError("Only a picture sent from here can go with a request")
        return str(real)

    def drop(self, path):
        """Removes one of Companion's own pictures (Ask Claude's, copied into its conversation); quietly"""
        try:
            Path(self.own(path)).unlink()
        except (ValueError, OSError):
            pass
