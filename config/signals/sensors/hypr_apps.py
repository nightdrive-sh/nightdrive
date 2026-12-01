"""What a window is, for sensors/hypr_windows.py (Dashboard #3766): its app's name, and whether its title stays off
the signal bus.

A window's title is private when Send to Claude leaves the window out: a password manager, a keyring or polkit prompt,
a private browser window, or a class the user blocked there. That list lives in claude-write (BLOCKED_CLASSES,
BLOCKED_TITLES, and `blocked` in its settings); it is read from there, so the two can't drift apart, and if it can't
be read every title is private rather than none.
"""
import configparser, json, os, re, time

SCRIPTS = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../hypr/scripts"))
WRITE = os.path.join(SCRIPTS, "claude-write")
SETTINGS = os.path.expanduser("~/.local/state/nightdrive/claude-write.json")
SETTINGS_EVERY = 5     # s between looks at claude-write's settings for the user's own blocked classes
APPS_EVERY = 60        # s before an unknown class makes the desktop entries be read again (an app just installed)


class Private:
    def __init__(self, write=WRITE, settings=SETTINGS):
        self.settings, self.read_at, self.mtime, self.own = settings, 0.0, None, set()
        try:
            with open(write) as f:
                src = f.read()
            self.classes = re.compile(re.search(r"^readonly BLOCKED_CLASSES='(.+)'$", src, re.M).group(1), re.I)
            self.titles = re.compile(re.search(r"^readonly BLOCKED_TITLES='(.+)'$", src, re.M).group(1), re.I)
        except (OSError, AttributeError, re.error):
            self.classes = self.titles = None

    def own_blocked(self):
        now = time.monotonic()
        if now - self.read_at >= SETTINGS_EVERY:
            self.read_at = now
            try:
                m = os.stat(self.settings).st_mtime_ns
                if m != self.mtime:
                    self.mtime = m
                    with open(self.settings) as f:
                        self.own = {str(c).lower() for c in json.load(f).get("blocked") or []}
            except (OSError, ValueError, AttributeError):
                self.mtime, self.own = None, set()
        return self.own

    def __call__(self, cls, title):
        if self.classes is None:
            return True
        return bool(self.classes.search(cls) or self.titles.search(title) or cls.lower() in self.own_blocked())


def entry_dirs():
    data = [os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))]
    data += os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    return [os.path.join(d, "applications") for d in data if d]


def entries(dirs=None):
    """{id: (name, StartupWMClass)}, the first of an id winning as in XDG (as `nightdrive windows` reads them)."""
    out = {}
    for d in dirs or entry_dirs():
        for root, _dirs, names in os.walk(d):
            for n in sorted(names):
                if not n.endswith(".desktop"):
                    continue
                path = os.path.join(root, n)
                eid = os.path.relpath(path, d)[:-8].replace("/", "-")
                if eid in out:
                    continue
                cp = configparser.RawConfigParser(strict=False, interpolation=None)
                cp.optionxform = str
                try:
                    cp.read(path, encoding="utf-8")
                    e = cp["Desktop Entry"]
                except (configparser.Error, KeyError, UnicodeDecodeError):
                    continue
                out[eid] = (e.get("Name", eid), e.get("StartupWMClass", ""))
    return out


class AppNames:
    """A window class as its app's name: org.mozilla.firefox → Firefox, a web app by its StartupWMClass; the class
    itself when no entry has it."""

    def __init__(self, dirs=None):
        self.dirs, self.byclass, self.read_at = dirs, {}, None

    def load(self):
        self.read_at = time.monotonic()
        self.byclass = {}
        found = entries(self.dirs).items()
        # A whole id or StartupWMClass first, then an id's last part (org.gnome.Nautilus → nautilus)
        for eid, (name, wmclass) in found:
            for k in (wmclass.lower(), eid.lower()):
                if k:
                    self.byclass.setdefault(k, name)
        for eid, (name, _) in found:
            self.byclass.setdefault(eid.lower().rsplit(".", 1)[-1], name)

    def __call__(self, cls):
        low = cls.lower()
        if self.read_at is None or (low not in self.byclass and time.monotonic() - self.read_at >= APPS_EVERY):
            self.load()
        return self.byclass.get(low, cls)
