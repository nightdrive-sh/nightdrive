#!/usr/bin/python3 -I
"""Downloads on the signal bus (Dashboard #3747 › Luettelo, #3761): nightdrive-signals-downloads.service runs it.

  downloads.py [--dir DIR] [--folder PATH]   DIR: the bus's sockets (wire.runtime_dir() unless given); PATH: the folder
                                             to watch (XDG_DOWNLOAD_DIR from ~/.config/user-dirs.dirs, else ~/Downloads)
  downloads.py --print                       no bus: prints each download.done as a JSON line, until Ctrl+C

It follows the folder with inotify (through ctypes: Fedora has no inotify-tools by default), never polling, and only
the folder itself, not what is inside its subfolders. What counts as done is dl_done.py's; downloads.json has the
signal's data. A folder not there yet is waited for through its parent; one removed or moved away, the same.
Sending never waits (a datagram), and a bus that isn't running loses the signal, nothing else. JSON has no way to say
a name that isn't UTF-8 (an old archive's "käynti.pdf" in Latin-1): those bytes come as ? in name and path.
"""
import argparse, ctypes, ctypes.util, json, os, re, select, socket, struct, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import wire  # noqa: E402
import dl_done  # noqa: E402

# The folder's own events: closed after writing, written, renamed out and in, deleted; and the folder itself going
FOLDER_MASK = 0x8 | 0x2 | 0x40 | 0x80 | 0x200 | 0x400 | 0x800
PARENT_MASK = 0x100 | 0x80          # IN_CREATE, IN_MOVED_TO: waiting for the folder to appear in its parent
IN_IGNORED = 0x8000
EVENT = struct.Struct("iIII")       # wd, mask, cookie, len; then the name, len bytes
READ_SIZE = 64 * 1024

libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)


class Sender:
    def __init__(self, directory):
        self.path = os.path.join(directory, "emit.sock")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        # A broker that is stuck and doesn't read fills its queue: then a send fails (EAGAIN) instead of waiting (#4690)
        self.sock.setblocking(False)

    def __call__(self, topic, data, kind="event"):
        msg = {"t": topic, "kind": kind, "src": "downloads", "ts": round(time.time(), 3), "data": data}
        try:
            self.sock.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), self.path)
        except OSError as e:
            print(f"downloads: {topic} not sent ({e.strerror or e})", flush=True)


def download_dir(home=None, env=None):
    """XDG_DOWNLOAD_DIR as xdg-user-dirs writes it ("$HOME/Lataukset" on a Finnish install), else ~/Downloads."""
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")
    conf = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs")
    try:
        with open(conf, encoding="utf-8", errors="surrogateescape") as f:
            for line in f:
                m = re.match(r'\s*XDG_DOWNLOAD_DIR\s*=\s*"(.*)"\s*$', line)
                if m:
                    path = m.group(1).replace("$HOME", home)
                    # "$HOME/" alone means the home folder: xdg-user-dirs' way of saying the folder is turned off
                    if os.path.isabs(path) and os.path.normpath(path) != os.path.normpath(home):
                        return os.path.normpath(path)
    except OSError:
        pass
    return os.path.join(home, "Downloads")


class Watch:
    """One inotify instance on the folder, or on the nearest parent there is while the folder isn't."""

    def __init__(self, folder):
        self.folder = folder
        self.fd = libc.inotify_init1(os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.wd = None          # the folder's watch, while there is one
        self.parent = None      # (wd, the parent, the name in it that leads to the folder) while waiting

    def setup(self):
        """Watches the folder if it is there (True), else the way to it (False)."""
        if self.parent:
            libc.inotify_rm_watch(self.fd, self.parent[0])
            self.parent = None
        if os.path.isdir(self.folder):
            self.wd = libc.inotify_add_watch(self.fd, os.fsencode(self.folder), FOLDER_MASK)
            if self.wd < 0:
                raise OSError(ctypes.get_errno(), f"inotify_add_watch {self.folder}")
            return True
        self.wd = None
        up = os.path.dirname(self.folder)
        while up != "/" and not os.path.isdir(up):
            up = os.path.dirname(up)
        wd = libc.inotify_add_watch(self.fd, os.fsencode(up), PARENT_MASK)
        self.parent = (wd, up, os.path.relpath(self.folder, up).split(os.sep)[0])
        print(f"downloads: {self.folder} isn't there; waiting for it", flush=True)
        return False

    def read(self, timeout):
        """[(wd, name, mask, cookie)] within timeout seconds (None: until one comes)."""
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return []
        data = os.read(self.fd, READ_SIZE)
        out, i = [], 0
        while i < len(data):
            wd, mask, cookie, n = EVENT.unpack_from(data, i)
            name = data[i + EVENT.size:i + EVENT.size + n].rstrip(b"\0").decode("utf-8", "surrogateescape")
            i += EVENT.size + n
            out.append((wd, name, mask, cookie))
        return out


def run(folder, send):
    w = Watch(folder)
    w.setup()
    dl = dl_done.Downloads(folder, send)
    while True:
        due = dl.due()
        evs = w.read(None if due is None else max(0.0, due - time.monotonic()))
        again = False
        for wd, name, mask, cookie in evs:
            if w.parent and wd == w.parent[0]:
                again = again or name == w.parent[2]        # the folder (or the way to it) appeared
            elif wd == w.wd:
                if mask & (IN_IGNORED | 0x400 | 0x800):     # the folder removed or moved away
                    again = True
                else:
                    dl.event(name, mask, cookie)
        if again:
            if w.wd is not None and w.wd >= 0:
                libc.inotify_rm_watch(w.fd, w.wd)           # moved away: its watch would follow it elsewhere
            dl.pending.clear()
            w.setup()
        dl.tick()


def main():
    ap = argparse.ArgumentParser(description="Downloads on the signal bus")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--folder", default=None)
    ap.add_argument("--print", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")      # a name that isn't UTF-8, here and with --print
    folder = os.path.abspath(os.path.expanduser(args.folder)) if args.folder else download_dir()
    if args.print:
        send = lambda t, d, kind="event": print(json.dumps({"t": t, "data": d}, ensure_ascii=False), flush=True)  # noqa: E731
    else:
        send = Sender(args.dir or wire.runtime_dir())
    try:
        run(folder, send)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
