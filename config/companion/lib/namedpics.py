"""The pictures Claude names by their paths in a conversation (#6024), as thumbnails under its words, as on the desktop
(kit/AppFileRefs.qml): in a session's, a task's, a project manager's and Ask Claude's, and under a question.

    GET /api/named/ID?of=WHERE      a small one for the thread (WebP)
    GET /api/named/ID?of=WHERE&big=1    for the whole screen
    GET /api/named?of=WHERE         [{path, name, url}] of all a conversation names, for Ask Claude's (web/asknamed.js),
                                    whose answers the page puts together itself; the others' come with their lines

The pictures sent with your own messages are small ones in your bubble the same way (#6091, web/sentpics.js): a message
names each as "[Image: /path]" (kit/ClaudePasted.js), its line comes with `pics` [{path, name, url, w, h}], and Ask
Claude's request has its conversation's copies (ask.py). w and h: its place is reserved before it loads.

WHERE is "task:N", "pm:LIST", "session:ID" or "ask:ID". The page never sends a path, only an ID this gave it: the
server finds the paths in Claude's own words of that conversation, by the desktop's rule (kit/NamedPictures.js), and in
the marks of yours, and an ID that isn't one of them there is 404. An ID it doesn't know (Companion started again) has
the conversation read anew.

What a message names is still only words, which a web page or a mail Claude read may have put there, so a path opens
only as a picture: each part of it opened without following a symlink and without "..", a plain file, its type read
from its bytes, and what goes out is ImageMagick's new picture of it, read with the coder its bytes name. An SVG may
draw other files into itself, so it isn't one here: its path stays words, as a picture's that is gone.
"""
import functools
import hashlib
import importlib.util
import os
import re
import shutil
import stat
import subprocess
import threading
from collections import OrderedDict
from urllib.parse import quote

import picsize
import sharedjs


def _sniff():
    """The bytes a picture begins with: message_pictures.sniff of Tasks' library, loaded by its file, as the folder on
    the path would put Tasks' ask.py before Companion's. None in a copy of Companion without the repo beside it: no
    thumbnails then, the paths stay words"""
    spec = importlib.util.spec_from_file_location(
        "message_pictures", os.path.join(sharedjs.REPO, "plugins/tasks/lib/message_pictures.py"))
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except OSError:
        return None
    return module.sniff


sniff = _sniff()
SENT = re.compile(r"\[Image: (/[^\]\n]+)\]")    # a picture sent with a message (kit/ClaudePasted.js, msgpics.js)
RULE = re.compile(r"^const NAMED = /(.*)/g$", re.M)     # its line in NamedPictures.js
READ_MAX = 40 * 1024 * 1024     # a file bigger than this isn't read
SMALL = ["-thumbnail", "800x480>"]      # a thread's, 120 px high on a screen of 3 pixels to one
# The whole screen's: its shorter side made 1600, so a long page's picture can still be read zoomed in, within WebP's 16383
BIG = ["-thumbnail", "1600x1600^>", "-thumbnail", "16000x16000>"]
# As config/mcp/attachments.py's: a small file can unpack to gigabytes
LIMITS = ["-limit", "memory", "256MiB", "-limit", "map", "512MiB", "-limit", "disk", "1GiB", "-limit", "area", "128MP"]
AS_IT_IS = {"image/png", "image/jpeg", "image/gif", "image/webp"}   # sent whole without ImageMagick
CONVERSATIONS = 32              # whose IDs are remembered; an older one's is read again when asked
PICTURES = 500                  # of one conversation
_turns = threading.Semaphore(2)     # a thread of many opened: two made at a time, the rest wait


@functools.lru_cache(maxsize=1)
def rule():
    """NamedPictures.js's NAMED as Python's, or None without the file"""
    try:
        with open(sharedjs.FILES["shared/NamedPictures.js"], encoding="utf-8") as f:
            m = RULE.search(f.read())
    except OSError:
        return None
    return re.compile(m[1]) if m else None


@functools.lru_cache(maxsize=512)       # a thread is read every few seconds, its texts the same
def find(text):
    """The paths a text names, as written (~ kept), each once: NamedPictures.js's find(text, "~")"""
    out, folder = [], ""
    for m in rule().finditer(text) if rule() else ():
        path = m[2] or ""
        if path:
            folder = path[:path.rindex("/")]
        elif folder and m[4]:
            path = folder + "/" + m[4]
        if path:
            out.append(path)
    return tuple(dict.fromkeys(out))


def named(e):
    """The paths of the pictures a thread's line has: those Claude's words name, those sent with yours"""
    text = str(e.get("text") or "")
    return find(text) if claudes(e) else tuple(dict.fromkeys(SENT.findall(text))) if yours(e) else ()


def opened(path):
    """The plain file at path as a descriptor, or None. Walked a folder at a time, none of its parts a symlink: a check
    of the whole path first could be true and the file another one by the time it is opened (/tmp is everyone's)"""
    if path.startswith("~/"):
        path = os.path.expanduser("~") + path[1:]
    parts = path.split("/")
    if parts[0] or ".." in parts or "\0" in path:
        return None
    parts = [p for p in parts if p not in ("", ".")]
    if not parts:
        return None
    at = os.open("/", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for p in parts[:-1]:
            inner = os.open(p, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=at)
            os.close(at)
            at = inner
        # O_NONBLOCK: a named pipe would wait for its writer
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=at)
    except (OSError, ValueError):
        return None
    finally:
        os.close(at)
    if stat.S_ISREG(os.fstat(fd).st_mode):
        return fd
    os.close(fd)
    return None


def look(path):
    """(its stamp, its kind as sniff gives it) of a picture there now, or None"""
    fd = opened(path) if sniff else None
    if fd is None:
        return None
    with open(fd, "rb") as f:
        try:
            st, kind = os.fstat(fd), sniff(f.read(16))
        except OSError:
            return None
    return (f"{st.st_mtime_ns:x}-{st.st_size:x}", kind) if kind and st.st_size <= READ_MAX else None


@functools.lru_cache(maxsize=1024)      # stamp: the file as it was when looked at
def size(path, stamp):
    """(width, height) of a picture as it is shown, or None"""
    fd = opened(path)
    if fd is None:
        return None
    with open(fd, "rb") as f:
        try:
            return picsize.size(f.read(picsize.HEAD))
        except OSError:
            return None


def picture(path, big=False):
    """(bytes, type) of the picture made smaller, or None when it is none (any more)"""
    fd = opened(path) if sniff else None
    if fd is None:
        return None
    with open(fd, "rb") as f:
        try:
            data = f.read(READ_MAX + 1)
        except OSError:
            return None
    kind = sniff(data[:16])
    if not kind or len(data) > READ_MAX:
        return None
    media, coder = kind
    magick = shutil.which("magick")
    if not magick:
        return (data, media) if media in AS_IT_IS else None
    try:
        with _turns:
            # [0]: a GIF's first frame. Its bytes, not its path: what was checked is what is read
            p = subprocess.run([magick, *LIMITS, f"{coder}:-[0]", "-auto-orient", *(BIG if big else SMALL),
                                "-quality", "85", "webp:-"], input=data, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return (p.stdout, "image/webp") if p.returncode == 0 and p.stdout else None


def key(path):
    return hashlib.sha256(path.encode("utf-8", "surrogatepass")).hexdigest()[:24]


class Named:
    """lines_of(where): that conversation's lines now, ValueError when there is no such one (state.py)"""

    def __init__(self, lines_of):
        self.lines_of = lines_of
        self.known = OrderedDict()      # where → {id: path}
        self.lock = threading.Lock()

    def of(self, where, paths):
        """[{path, name, url, stamp}] of the pictures at paths that are there now"""
        out = []
        for path in paths:
            seen = look(path)
            if not seen:
                continue
            pid = key(path)
            with self.lock:
                ids = self.known.setdefault(where, {})
                self.known.move_to_end(where)
                ids.pop(pid, None)
                ids[pid] = path
                while len(ids) > PICTURES:
                    del ids[next(iter(ids))]
                while len(self.known) > CONVERSATIONS:
                    self.known.popitem(last=False)
            # v: the file's stamp, so one written again under its name isn't the old one from the browser's cache
            out.append({"path": path, "name": path[path.rindex("/") + 1:], "stamp": seen[0],
                        "url": f"/api/named/{pid}?of={quote(where, safe='')}&v={seen[0]}"})
        return out

    def sent(self, where, paths):
        """[{path, name, url, w, h}] of the pictures sent with a message of yours; no w and h when they can't be read"""
        out = []
        for p in self.of(where, paths):
            wh = size(p["path"], p["stamp"])
            out.append({"path": p["path"], "name": p["name"], "url": p["url"], **({"w": wh[0], "h": wh[1]} if wh else {})})
        return out

    def lines(self, where, lines):
        """A thread's lines, Claude's own texts and yours with their `pics`. New ones: the lines may be kept by who
        read them"""
        out = []
        for e in lines:
            paths = named(e)
            pics = (self.sent(where, paths) if yours(e) else _page(self.of(where, paths))) if paths else []
            out.append(dict(e, pics=pics) if pics else e)
        return out

    def sessions(self, sessions):
        """The state's sessions, each question with the pictures it names"""
        out = []
        for s in sessions:
            q = s.get("question")
            if q:
                got = [(x, _page(self.of("session:" + s["id"], find(str(x.get("question") or ""))))) for x in q["questions"]]
                s = dict(s, question=dict(q, questions=[dict(x, pics=p) if p else x for x, p in got]))
            out.append(s)
        return out

    def path(self, where, pid):
        with self.lock:
            path = self.known.get(where, {}).get(pid)
        if path:
            return path
        return next((p for e in self.lines_of(where) for p in named(e) if key(p) == pid), None)

    def get(self, parts, query):
        """(code, body, type): GET /api/named…; type "" for JSON"""
        where = (query.get("of") or [""])[0]
        try:
            if not parts:
                got = {}
                for e in self.lines_of(where):
                    if claudes(e):
                        got.update((p["path"], p) for p in self.of(where, named(e)))
                return 200, {"pictures": [dict(p, path=path) for path, p in zip(got, _page(got.values()))]}, ""
            path = self.path(where, parts[0]) if len(parts) == 1 else None
        except (ValueError, OSError, subprocess.SubprocessError):
            path = None
            if not parts:
                return 404, {"error": "No such conversation"}, ""
        got = picture(path, (query.get("big") or [""])[0] == "1") if path else None
        return (200, *got) if got else (404, {"error": "No such picture"}, "")


def claudes(e):
    """Whether a thread's line is Claude's own words: not yours, a step, or another session's message, as ClaudeSaid.qml"""
    return e.get("role") == "assistant" and e.get("kind") == "text" and not e.get("from")


def yours(e):
    """Whether a thread's line is your own message, not another session's in your turn or a run's first prompt"""
    return e.get("role") == "user" and e.get("kind") == "text" and not e.get("from")


def _page(pics):
    return [{"name": p["name"], "url": p["url"]} for p in pics]
