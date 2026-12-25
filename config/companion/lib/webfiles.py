"""The page's files as the app keeps them (#4071): Nightdrive's iOS app saves a copy of the page and opens it from
there (nightdrive://), so it opens with the computer off too. GET /api/app/manifest lists every file the page loads,
each with its sha256, size and Content-Type, the headers every one is served with, and a version: the hash of them all.
The app fetches what changed from the files' own addresses and checks each against its hash (protocol.md › The app's
copy). The state's `web` is the same version, so a page whose files are older than the computer's offers to reload.

Hashing reads the files, so the manifest is kept until a file's name, size or time changes: a look at the state (every
1.5 s while a page is open) costs a few stats, as before.
"""
import hashlib
import json
import mimetypes
import os
import subprocess
import threading

import mapsfiles
import sharedjs

FONT_TYPES = {".otf": "font/otf", ".ttf": "font/ttf", ".woff2": "font/woff2", ".woff": "font/woff"}
# The shell's fonts, served to the iPad (which hasn't got them): name in the URL → fontconfig's family and style. Inter
# (the UI's, Theme.qml) is one variable file for every weight; JetBrains Mono is for code, paths and commands.
FONTS = {"inter": ("Inter Variable", "Regular"), "inter-italic": ("Inter Variable", "Italic"),
         "regular": ("JetBrains Mono", "Regular"), "medium": ("JetBrains Mono", "Medium"),
         "bold": ("JetBrains Mono", "Bold")}
# The desktop's icon font, from this checkout (fonts/, as link.sh installs it), with the stroke the windows' rows use
# (Icons.familyLight): the page's Tasks view draws its icons with it, by Icons.qml's code points (sharedjs.py, #4198)
# Reader's Newsreader (plugins/reader/app/fonts, SIL OFL): the Reader view's stories in the window's type (#5420)
READER_FONTS = os.path.join(sharedjs.REPO, "plugins/reader/app/fonts")
REPO_FONTS = {"lucide": os.path.join(sharedjs.REPO, "fonts/lucide-light.ttf"),
              "newsreader": os.path.join(READER_FONTS, "NewsreaderText-Regular.ttf"),
              "newsreader-italic": os.path.join(READER_FONTS, "NewsreaderText-Italic.ttf"),
              "newsreader-semibold": os.path.join(READER_FONTS, "NewsreaderText-SemiBold.ttf"),
              "newsreader-display": os.path.join(READER_FONTS, "NewsreaderDisplay-Medium.ttf")}


def content_type(path):
    """What a page file is served as (the server's and the app's copy's alike)."""
    if path.endswith(".webmanifest"):
        return "application/manifest+json"
    ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype == "application/javascript" else "")


def font_file(family, style):
    try:
        path = subprocess.run(["fc-match", "-f", "%{file}", f"{family}:style={style}"], capture_output=True,
                              text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    # fc-match always answers with something: only the family's own file, never a fallback passed off as it
    # (Inter's files are InterVariable*.ttf, JetBrains Mono's JetBrainsMono*.ttf)
    ok = os.path.basename(path).lower().startswith(family.split()[0].lower())
    return path if ok and os.path.splitext(path)[1] in FONT_TYPES else None


def _sha256(path, name=""):
    """(sha256, size) of the file as it is served: a shared file's as the module it becomes (sharedjs.py), Maps' (mapsfiles.py)"""
    if name in sharedjs.FILES or name in mapsfiles.FILES:
        data = sharedjs.served(name) if name in sharedjs.FILES else mapsfiles.served(name)
        if data is None:
            raise OSError(f"{name} is gone")
        return hashlib.sha256(data).hexdigest(), len(data)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest(), os.path.getsize(path)


class WebFiles:
    """The page's files: WEB's own (flat, as index.html loads them) and the fonts, as `fonts/NAME`. more(): others that are there
    only now and then, {name: path} (mapsfiles.py)"""

    def __init__(self, web, headers, fonts=None, more=dict):
        self.web = web
        self.more = more
        self.headers = headers
        self._fonts = fonts              # name → path; found once with fc-match (a font rarely moves)
        self._lock = threading.Lock()
        self._stamp = None
        self._manifest = None
        self._hashes = {}                # path → ((size, mtime), (sha256, size served)): only a changed file is read again

    def fonts(self):
        if self._fonts is None:
            self._fonts = {n: p for n, (fam, style) in FONTS.items() if (p := font_file(fam, style))}
            self._fonts.update({n: p for n, p in REPO_FONTS.items() if os.path.isfile(p)})
        return self._fonts

    def font(self, name):
        return self.fonts().get(name)

    def _files(self):
        """[(name in the URL, path, stat)]: the page's files, the desktop's shared with it (shared/), then its fonts."""
        out = []
        for name in sorted(os.listdir(self.web)):
            path = os.path.join(self.web, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            if os.path.isfile(path) and not name.startswith("."):
                out.append((name, path, st))
        for name, path in sorted({**sharedjs.available(), **self.more()}.items()):
            try:
                out.append((name, path, os.stat(path)))
            except OSError:
                pass
        for name, path in sorted(self.fonts().items()):
            try:
                out.append((f"fonts/{name}", path, os.stat(path)))
            except OSError:
                pass
        return out

    def manifest(self):
        with self._lock:
            files = self._files()
            stamp = tuple((n, st.st_size, st.st_mtime_ns) for n, _, st in files)
            if stamp == self._stamp:
                return self._manifest
            entries = {}
            for name, path, st in files:
                key = (st.st_size, st.st_mtime_ns)
                known = self._hashes.get(path)
                try:
                    digest, size = known[1] if known and known[0] == key else _sha256(path, name)
                except OSError:
                    continue
                self._hashes[path] = (key, (digest, size))
                ctype = FONT_TYPES[os.path.splitext(path)[1]] if name.startswith("fonts/") else content_type(name)
                entries[name] = {"sha256": digest, "size": size, "type": ctype}
            whole = hashlib.sha256("".join(f"{n}:{e['sha256']}\n" for n, e in sorted(entries.items())).encode()
                                   # and the headers: one has a file's hash in it (pagepolicy.py), so the app's copy needs both anew
                                   + json.dumps(self.headers, sort_keys=True).encode())
            self._manifest = {"version": whole.hexdigest()[:16], "index": "index.html", "files": entries,
                              "headers": dict(self.headers)}
            self._stamp = stamp
            return self._manifest

    def version(self):
        return self.manifest()["version"]
