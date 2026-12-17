"""When a download in the Downloads folder is done, for sensors/downloads.py (Dashboard #3747 › Luettelo, #3761).

It knows nothing of inotify: downloads.py hands it each event (a name in the folder and what happened) and calls
tick() when due() says, so the tests drive it with made-up events and a clock of their own. A download is done when

- a browser's temporary file is renamed to the real name (Firefox's .part, Chrome's .crdownload…): at once, or
- a file written straight under its own name (wget, curl -O, an app saving) is closed after writing and then hasn't
  changed for QUIET_S seconds: a writer that closes and opens again, or keeps writing, is waited for.

Hidden files and the temporaries themselves never count, nor an empty file (Firefox's placeholder under the real name
while the .part fills, `touch`), nor a file renamed inside the folder (that's you, not a download). A file moved in from
elsewhere counts as arrived once it is quiet. The same file (name, size, time) is told once.
"""
import mimetypes, os, stat as st_mod, time

QUIET_S = 2.0         # s a closed file must stay unchanged before it counts as done
# Browsers' and downloaders' temporaries, renamed to the real name when done: Firefox, Chrome/Edge/Brave, Safari and
# WebKit, Opera, aria2/older Edge, and the rest that write a .tmp
TEMP_SUFFIXES = (".part", ".crdownload", ".download", ".opdownload", ".partial", ".tmp", ".aria2")
REMEMBER = 200        # files already told, so a late close of the same file isn't told twice
MOVE_KEEP = 64        # rename halves waiting for their other half (a cookie each)

# inotify's event bits that matter here (linux/inotify.h)
IN_MODIFY = 0x2
IN_CLOSE_WRITE = 0x8
IN_MOVED_FROM = 0x40
IN_MOVED_TO = 0x80
IN_DELETE = 0x200
IN_ISDIR = 0x40000000


def is_temp(name):
    return name.startswith(".") or name.lower().endswith(TEMP_SUFFIXES)


class Downloads:
    def __init__(self, folder, send, now=time.monotonic, stat=os.stat):
        self.folder = folder
        self.send = send            # send(topic, data)
        self.now = now
        self.stat = stat
        self.pending = {}           # name: when to look at it (closed after writing, waiting to be quiet)
        self.moves = {}             # cookie: the name it was renamed from
        self.told = {}              # name: (size, mtime_ns) once told; oldest first

    def event(self, name, mask, cookie=0):
        if not name or mask & IN_ISDIR:
            return                  # a folder (an extracted archive's) isn't a download, nor what goes on in it
        if mask & IN_MOVED_FROM:
            self.pending.pop(name, None)
            self.moves[cookie] = name
            while len(self.moves) > MOVE_KEEP:
                self.moves.pop(next(iter(self.moves)))
        if mask & IN_MOVED_TO:
            src = self.moves.pop(cookie, None)
            if is_temp(name):
                return
            if src is not None and is_temp(src):
                self.finish(name)                       # the browser's rename: done now
            elif src is None:
                self.pending[name] = self.now() + QUIET_S   # moved in from elsewhere: once it is quiet
            # else renamed by hand inside the folder: not a download
        if is_temp(name):
            return
        if mask & IN_CLOSE_WRITE:
            self.pending[name] = self.now() + QUIET_S
        elif mask & IN_MODIFY and name in self.pending:
            self.pending[name] = self.now() + QUIET_S   # written again: wait on
        if mask & IN_DELETE:
            self.pending.pop(name, None)
            self.told.pop(name, None)

    def due(self):
        """When tick() has something to look at (monotonic time), or None."""
        return min(self.pending.values()) if self.pending else None

    def tick(self):
        t = self.now()
        for name in [n for n, at in self.pending.items() if at <= t]:
            del self.pending[name]
            if not self.filling(name):
                self.finish(name)

    def filling(self, name):
        """A temporary beside it still filling (Firefox's placeholder): its rename will tell."""
        return any(self.exists(name + s) for s in TEMP_SUFFIXES[:3])

    def exists(self, name):
        try:
            self.stat(os.path.join(self.folder, name))
            return True
        except OSError:
            return False

    def finish(self, name):
        self.pending.pop(name, None)
        path = os.path.join(self.folder, name)
        try:
            s = self.stat(path)
        except OSError:
            return                  # gone already (opened and deleted, moved on)
        if not st_mod.S_ISREG(s.st_mode) or s.st_size == 0:
            return
        ident = (s.st_size, s.st_mtime_ns)
        if self.told.get(name) == ident:
            return
        self.told.pop(name, None)
        self.told[name] = ident
        while len(self.told) > REMEMBER:
            self.told.pop(next(iter(self.told)))
        self.send("download.done", {"path": path, "name": name, "size": s.st_size,
                                    "mime": mimetypes.guess_type(name)[0] or "application/octet-stream"})
