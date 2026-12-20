"""The library of prints on disk (#4468): ~/Prints/<name>/ with source/, project.json, plate.3mf, plate.gcode and
history.jsonl. Plain files, so they are backed up and copied as any others."""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import unicodedata

import printer


# This checkout's, for its files trash and restore (the desktop's trash, which Files shows)
NIGHTDRIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "bin", "nightdrive")


# How a finished print came out, as the user says; "none" is asked and not answered, so it isn't asked again
RATINGS = {"yes": "came out right", "loose": "came loose", "stringy": "stringy", "overhangs": "rough overhangs",
           "weak": "too weak", "size": "wrong size", "other": "not right", "none": "done"}


class LibraryError(Exception):
    """Its text is for the user."""


def root():
    return os.path.expanduser(os.environ.get("FORGE_LIBRARY") or printer.settings().get("library") or "~/Prints")


def cache():
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "forge")


def slug(name):
    """A name as its folder's, and as its G-code's on the printer: "Pipe hook (22 mm)" -> "pipe-hook-22-mm"."""
    plain = unicodedata.normalize("NFKD", name.replace("ø", "o").replace("Ø", "O")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60].strip("-") or "print"


def title(path):
    """The name a file gives its print: "pipe_hook-v2.stl" -> "pipe hook v2"."""
    base = os.path.splitext(os.path.basename(path))[0]
    base = re.sub(r"[-_ ]model[-_ ]files$", "", base)           # Printables' zip
    return re.sub(r"[\s_+-]+", " ", base).strip() or "Print"


def write_json(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def write_bytes(path, data):
    """Whole or not at all: the window may be reading the one before it."""
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Project:
    """One print: its folder and project.json's fields in `data`."""

    def __init__(self, folder, data):
        self.folder, self.data = folder, data

    @property
    def id(self):
        return os.path.basename(self.folder)

    def path(self, *names):
        return os.path.join(self.folder, *names)

    def save(self):
        write_json(self.path("project.json"), self.data)

    @contextlib.contextmanager
    def locked(self):
        """One change at a time (the window and a shell), and what the other one wrote read first."""
        with open(self.path(".lock"), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.data = load(self.folder).data
            yield self

    def history(self):
        """Each print, the oldest first. A line cut short by a crash is left out."""
        out = []
        with contextlib.suppress(FileNotFoundError), open(self.path("history.jsonl"), encoding="utf-8") as f:
            for line in f:
                with contextlib.suppress(ValueError):
                    out.append(json.loads(line))
        return out

    def started(self, entry):
        """A print that began. Its result and seconds come with ended()."""
        with self.locked(), open(self.path("history.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": int(time.time()), **entry, "seconds": None, "result": None}) + "\n")

    def change_history(self, change):
        """change(entries) edits them and returns whether it did. `stop` and the watch may both want to at once."""
        with self.locked():
            entries = self.history()
            if not change(entries):
                return False
            tmp = self.path(".history.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                f.writelines(json.dumps(e) + "\n" for e in entries)
            os.replace(tmp, self.path("history.jsonl"))
            return True

    def ended(self, result, seconds=None, why=None):
        """The latest print's result: "done", "stopped" or "failed" (why: in a line). False when none is open."""
        def change(entries):
            if not entries or entries[-1].get("result"):
                return False
            entries[-1].update(result=result, seconds=seconds, **({"why": why} if why else {}))
            return True
        return self.change_history(change)

    def rate(self, rating, note=None, at=None):
        """How it came out (RATINGS), of the latest print that got done, or of the one that began at `at`."""
        def change(entries):
            for e in reversed(entries):
                if e.get("result") == "done" and at in (None, e["at"]):
                    e.pop("note", None)
                    e.update(rating=rating, **({"note": note} if note else {}))
                    return True
            return False
        return self.change_history(change)


def load(folder):
    try:
        with open(os.path.join(folder, "project.json"), encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError
    except FileNotFoundError:
        raise LibraryError("no such print: %s" % os.path.basename(folder)) from None
    except ValueError:
        raise LibraryError("%s/project.json is broken" % folder) from None
    if data.get("material") not in (None, "pla", "petg"):
        import materials        # here: Forge's own need no settings read
        # One of the user's deleted on another machine: back in its base, as that machine's prints went (#5525)
        data["material"] = materials.moved_to(data["material"])
    return Project(folder, data)


def all_projects():
    """The prints, the latest added first. A folder that isn't one is left out."""
    out = []
    with contextlib.suppress(FileNotFoundError):
        for name in os.listdir(root()):
            if not name.startswith("."):
                with contextlib.suppress(LibraryError, OSError):
                    out.append(load(os.path.join(root(), name)))
    return sorted(out, key=lambda p: (-p.data.get("added", 0), p.id))


LEFT_OVER = 3600            # seconds: a hidden folder of a command this old was left by one that was killed


def sweep(now=None):
    """Removes what a command killed midway left (#4792): a print being added (.new-*, up to 2 GB of copied files) or a
    split's parts (.split-*) in the library, a slicing (.slice-*) in a print's folder. Only old ones: a younger one may be another command's, working. Only
    by the names tempfile gives, as the library may be a folder of the user's where another program keeps its own."""
    now = time.time() if now is None else now
    with contextlib.suppress(FileNotFoundError):
        for name in os.listdir(root()):
            path = os.path.join(root(), name)
            if re.fullmatch(r"\.new-[a-z0-9_]{8}", name) and os.path.isdir(os.path.join(path, "source")):
                old(path, now)
            elif re.fullmatch(r"\.(split|cut)-[a-z0-9_]{8}", name):    # a split's parts or a cut's halves before they are added (#5490, #5496)
                old(path, now)
            elif not name.startswith(".") and os.path.isdir(path) and not os.path.islink(path):
                with contextlib.suppress(OSError):
                    for inner in os.listdir(path):
                        if re.fullmatch(r"\.slice-[a-z0-9_]{8}", inner):
                            old(os.path.join(path, inner), now)


def old(path, now):
    """Removes the folder at path when nothing anywhere in it changed for an hour: a big file still being copied is."""
    with contextlib.suppress(OSError):
        st = os.lstat(path)
        if not stat.S_ISDIR(st.st_mode):
            return
        latest = st.st_mtime
        for top, dirs, files in os.walk(path):
            for n in dirs + files:
                with contextlib.suppress(OSError):
                    latest = max(latest, os.lstat(os.path.join(top, n)).st_mtime)
        if now - latest > LEFT_OVER:
            shutil.rmtree(path, ignore_errors=True)


def sent(file):
    """The print whose G-code `file` on the printer is, named for its folder; None when Forge here didn't send it."""
    try:
        return load(os.path.join(root(), os.path.splitext(file)[0])) if "/" not in file else None
    except LibraryError:
        return None


def latest():
    """The print begun last and its line in the history; (None, None) when nothing has been printed."""
    begun = [(p, h[-1]) for p in all_projects() if (h := p.history())]
    return max(begun, key=lambda b: b[1]["at"], default=(None, None))


def last_on_plate(projects):
    """{a model's id: the latest print of it on a plate with others}, so its own row knows it has been printed."""
    found = {}
    for plate in projects:
        history = plate.history() if plate.data.get("parts") else []
        for part in plate.data["parts"] if history else []:
            if part["id"] not in found or found[part["id"]]["at"] < history[-1]["at"]:
                found[part["id"]] = {**history[-1], "plate": plate.id, "name": plate.data["name"]}
    return found


def find(text):
    """A print by its folder, its name, or the beginning or a part of it when only one has that."""
    projects, want = all_projects(), slug(text)
    for test in (lambda p: p.id == text, lambda p: want in (p.id, slug(p.data.get("name", ""))),
                 lambda p: p.id.startswith(want), lambda p: want in p.id):
        hits = [p for p in projects if test(p)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise LibraryError("which one? " + ", ".join(p.id for p in hits))
    raise LibraryError("no such print: %s (nightforge list)" % text)


def rename(project, name):
    """Only its name: the folder stays, as the G-code on the printer is named for it."""
    name = " ".join(name.split())
    if not name:
        raise LibraryError("a print needs a name")
    with project.locked():
        was, project.data["name"] = project.data["name"], name
        project.save()
    return was


def files(*args):
    """`nightdrive files …`. Without the MCP server's variables, which would hold it to the folders Claude may use."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NIGHTDRIVE_MCP")}
    r = subprocess.run([NIGHTDRIVE, "files", *args], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise LibraryError(r.stderr.strip() or "the trash didn't work")
    return r.stdout


def trash_folder(folder):
    """To the desktop's trash. Returns its name there, for restore."""
    return json.loads(files("trash", "--json", "--", folder))["names"][0]


def trash(project):
    return trash_folder(project.folder)


def restore(name):
    files("restore", name)


def cached_picture(project):
    """The model's picture, where it has been drawn."""
    name = project.data.get("picture")
    path = os.path.join(cache(), name) if name else None
    return path if path and os.path.exists(path) else None


def same_source(sha):
    """The print this very file was added as, if it was: the one added, before a copy of it (prepare.copy_of, #5494)"""
    found = [p for p in all_projects() if p.data.get("sha256") == sha]
    return min(found, key=lambda p: bool(p.data.get("copied_from")), default=None)


@contextlib.contextmanager
def new(name):
    """A new print, made in a hidden folder and in the library only once it is whole: yields the Project; after the
    block its folder is the final one."""
    os.makedirs(root(), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".new-", dir=root())
    try:
        os.chmod(tmp, 0o755)
        os.mkdir(os.path.join(tmp, "source"))
        p = Project(tmp, {"version": 1, "name": name, "added": int(time.time())})
        yield p
        p.save()
        n, base = 1, slug(name)
        while True:
            folder = os.path.join(root(), base if n == 1 else "%s-%d" % (base, n))
            try:
                os.mkdir(folder)            # taken first, so two at once can't get the same one
                break
            except FileExistsError:
                n += 1
        os.rename(tmp, folder)
        p.folder = folder
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
