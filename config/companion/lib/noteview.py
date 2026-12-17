"""The page's Notes view (web/notes.js, #4074) from this computer: GET /api/notes, /api/notes/search, /api/notes/note,
/api/notes/file and POST /api/notes/save|refile|trash (protocol.md › The Notes view).

Nightdrive's iOS app answers the same requests itself, from its own copy of ~/Notes that it syncs through the Hub
(nightdrive-companion's NotesCopy.swift), so the view works with the computer off. In a browser the page came from the
computer, and this answers them from the notes themselves. The JSON is the same both ways: a change to it is a change
to both.

Everything goes through the `notes` command, as the window's own changes do: what a note is, its title, its file's name
after the title (refile), the check that it wasn't saved elsewhere meanwhile (write --expect), the trash and the signals
are Notes'. Notes' library isn't imported: its modules share names with Tasks' (store.py), which taskview.py has
loaded. Only the look that says nothing changed (a stat of each file) and a note's bytes are read here.
"""
import hashlib
import json
import mimetypes
import os
import subprocess
from pathlib import Path

NOTES = Path(__file__).resolve().parents[3] / "plugins/notes/bin/notes"
SUFFIX = ".md"
# Notes' pictures (plugins/notes/lib/pictures.py EXTS): what /api/notes/file serves
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif", ".heic", ".svg")
UNTITLED = "Untitled"       # notes.py UNTITLED: a new note's file until refile names it after its heading
SEARCH_LIMIT = 100
TEXT_MAX = 1_000_000        # characters of a note the page may save (notes.py TEXT_MAX)
PICTURE_MAX = 32 * 1024 * 1024


class NotFound(LookupError):
    pass


class Conflict(Exception):
    """write --expect didn't hold: the note was saved elsewhere since the page read it. `note` is it as it is now."""

    def __init__(self, message, note):
        super().__init__(message)
        self.note = note


def md5(text):
    """As the window's and notes.py's digest: the MD5 of the text's UTF-8"""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def visible(rel):
    return bool(rel) and not any(p.startswith(".") or p in ("", "..") for p in rel.split("/"))


class Computer:
    def __init__(self, root=None):
        self.root = Path(root or os.environ.get("NOTES_DIR") or Path.home() / "Notes")
        self.env = dict(os.environ, NOTES_DIR=str(self.root))
        self.cached = (None, None)      # (version, `notes list` as read)

    # The command

    def run(self, *args, text=None, ok=(0,)):
        """`notes ARGS` as JSON; a NotFound with its words when it says no, (status, words) for an `ok` status"""
        got = subprocess.run([str(NOTES), *args], input=text, capture_output=True, text=True, timeout=20,
                             env=self.env)
        if got.returncode not in ok:
            raise NotFound((got.stderr or got.stdout).strip() or "Notes didn't answer")
        if got.returncode != 0:
            return got.returncode, got.stderr.strip()
        return json.loads(got.stdout or "null")

    # Reading

    def version(self):
        """A hash of every note's and folder's path, time and size: what changes with any save, new note, move or
        deletion, by a stat of each, so the page's look every few seconds costs no `notes list`"""
        h = hashlib.sha256()
        if not self.root.is_dir():
            return "none"
        for d, dirs, files in os.walk(self.root):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            h.update(d.encode("utf-8", "replace") + b"\0")
            for f in sorted(files):
                if f.endswith(SUFFIX) and not f.startswith("."):
                    try:
                        st = os.stat(os.path.join(d, f))
                    except OSError:
                        continue
                    h.update(f"{f}\0{st.st_mtime_ns}\0{st.st_size}\n".encode("utf-8", "replace"))
        return h.hexdigest()[:16]

    def read(self, since=None):
        v = self.version()
        if since and since == v:
            return {"version": v, "same": True}
        if self.cached[0] != v:
            got = self.run("list", "--json", "--limit", "0")
            self.cached = (v, got)
        got = self.cached[1]
        return {"version": v, "notes": [brief(n) for n in got.get("notes", [])],
                "folders": [{k: f[k] for k in ("path", "name", "depth", "own", "count")} for f in got.get("folders", [])],
                "tags": got.get("tags", []), "source": "computer", "sync": None}

    def search(self, query):
        query = " ".join(str(query or "").split())
        if not query:
            return {"query": "", "notes": []}
        got = self.run("search", "--json", "--limit", str(SEARCH_LIMIT), query)
        return {"query": query, "notes": [dict(brief(n), lines=n.get("lines", [])) for n in got.get("notes", [])]}

    def path(self, nid, kinds=(SUFFIX,)):
        """The file of an id the page sent: inside the notes, nothing hidden, of one of the kinds, there"""
        nid = str(nid or "").strip().lstrip("/")
        if not visible(nid) or not nid.lower().endswith(kinds):
            raise NotFound(f"{nid!r} isn't a note's id")
        p = self.root / nid
        root = self.root.resolve()
        if not p.is_file() or not p.resolve().is_relative_to(root):
            raise NotFound(f"There's no note {nid}")
        return p

    def note(self, nid):
        """{note}: its brief, its text as the file has it (\r\n and all: what write --expect compares) and its MD5"""
        got = self.run("read", "--json", nid)
        text = self.path(got["id"]).read_bytes().decode("utf-8", "replace")
        return {"note": dict(brief(got), text=text, md5=md5(text))}

    def file(self, nid):
        """(bytes, type) of a picture in the notes, for a note's ![](…) on the page"""
        p = self.path(nid, PICTURES)
        if p.stat().st_size > PICTURE_MAX:
            raise NotFound(f"{nid} is too big to show here")
        return p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream"

    # Changes

    def save(self, body):
        """{id?, folder?, text, expect?}: the note's whole text, only while it is still the text of `expect` (else
        Conflict, with the note as it is now); without an id a new note in folder, named after its heading"""
        text = body.get("text")
        if not isinstance(text, str):
            raise ValueError("A save needs the note's text")
        if len(text) > TEXT_MAX:
            raise ValueError(f"The note is longer than {TEXT_MAX} characters")
        nid = body.get("id")
        if not nid:
            if not text.strip() or not text.strip().lstrip("#").strip():
                raise ValueError("The new note is empty")
            made = self.run("create", "--json", "--folder", str(body.get("folder") or ""), "--untitled")
            empty = md5(made["text"])
            try:
                self.run("write", "--json", "--expect", empty, made["id"], text=text)
            except (NotFound, OSError, subprocess.SubprocessError):
                try:        # no empty Untitled left behind; discard keeps one that has words by now
                    self.run("discard", "--json", "--expect", empty, made["id"])
                except (NotFound, OSError, subprocess.SubprocessError):
                    pass    # what went wrong first is what the page hears
                raise
            try:
                done = self.run("refile", "--json", "--", made["id"], UNTITLED)
            except NotFound:        # saved, only not named: an error here would have the page make it again
                done = self.run("read", "--json", made["id"])
            return {"note": dict(brief(done), md5=md5(text))}
        self.path(nid)
        if not body.get("expect"):
            raise ValueError("A save needs expect, the MD5 of the text it began from")
        got = self.run("write", "--json", "--expect", str(body["expect"]), nid, text=text, ok=(0, 3))
        if isinstance(got, tuple):
            raise Conflict(got[1], self.note(nid)["note"])
        return {"note": dict(brief(got), md5=md5(text))}

    def refile(self, body):
        """{id, was}: the note's file named after its title, if it was named after `was` (the title it had when the
        page opened it): the window's own, on leaving a note written in"""
        nid, was = str(body.get("id") or ""), str(body.get("was") or "")
        self.path(nid)
        got = self.run("refile", "--json", "--", nid, was or UNTITLED)
        return {"note": brief(got), "renamed": bool(got.get("renamed")), "old_id": nid}

    def trash(self, body):
        nid = str(body.get("id") or "")
        self.path(nid)
        self.run("trash", "--json", nid)
        return {"id": nid, "trashed": True}


def brief(n):
    """A note's row as the view reads it: what `notes list --json` gives, its size and path left out"""
    return {"id": n["id"], "title": n["title"], "folder": n.get("folder", ""), "modified": n.get("modified", ""),
            "excerpt": n.get("excerpt", ""), "tags": n.get("tags", [])}


# The server's side (server.py): (status, body, type) for a request under /api/notes

def get(view, parts, query):
    """GET /api/notes[?since=V], /api/notes/search?q=, /api/notes/note?id=, /api/notes/file?id="""
    q = lambda k: (query.get(k) or [""])[0]
    try:
        if not parts:
            return 200, view.read(q("since") or None), None
        if parts == ["search"]:
            return 200, view.search(q("q")), None
        if parts == ["note"]:
            return 200, view.note(q("id")), None
        if parts == ["file"]:
            data, ctype = view.file(q("id"))
            return 200, data, ctype
    except NotFound as e:
        return 404, {"error": str(e)}, None
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return 500, {"error": f"Notes didn't answer: {e}"}, None
    return 404, {"error": "Not found"}, None


def post(view, what, body):
    """POST /api/notes/save|refile|trash"""
    if what not in ("save", "refile", "trash"):
        return 404, {"error": "Not found"}
    try:
        return 200, getattr(view, what)(body if isinstance(body, dict) else {})
    except Conflict as e:
        return 409, {"error": str(e), "conflict": True, "note": e.note}
    except (NotFound, ValueError) as e:
        return 400, {"error": str(e)}
    except (OSError, subprocess.SubprocessError) as e:
        return 500, {"error": f"It didn't work: {e}"}
