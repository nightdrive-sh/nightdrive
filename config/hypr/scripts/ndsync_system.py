"""What this machine has of the programs on sync's list, and how it installs them (#3361, ndsync_programs.py): dnf
packages, Flatpak apps, Nightdrive's plugins and web apps.

System asks the machine itself (rpm, flatpak, `nightdrive plugins`, webapp-remove --list) and installs through the
same commands a person would run: `sudo dnf install`, `flatpak install --user`, `nightdrive plugins install`,
webapp-add. Each install's output goes to the terminal it runs in (sudo and a plugin's installer ask there).

Fake stands in for it when NIGHTDRIVE_PROGRAMS_FAKE names a JSON file (the tests): what is installed, what isn't
available, which installs fail; an install adds to the file's "installed". Nothing on the machine is touched then.
"""
import json
import os
import platform
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
NIGHTDRIVE = os.path.join(ROOT, "bin/nightdrive")
FLATHUB = "https://dl.flathub.org/repo/flathub.flatpakrepo"
# A URL's user[:password]@: a plugin cloned from https://TOKEN@host/… keeps the token in its origin, which must not
# go to the shared list (software's public())
USERINFO = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*://)[^/?#]*@")
# A Flatpak app's id: reverse DNS, three parts at least. Any such id in the files Nightdrive installs from is one of
# its own (a plugin's installer, flatpaks.txt), not one the user picked
FLATPAK_IN_TEXT = re.compile(r"\b[A-Za-z][\w-]*(?:\.[A-Za-z0-9_-]+){2,}\b")
NIGHTDRIVE_FILES = ("plugins.txt", "flatpaks.txt", "plugins/*/plugin.conf", "plugins/*/install.sh")


def public(url):
    return USERINFO.sub(r"\1", url or "")


def _run(cmd, timeout=120, quiet=True, env=None):
    """(exit status, stdout); a command that isn't there or hangs is a failure (127, "")."""
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=quiet, text=True, timeout=timeout,
                           env=dict(os.environ, LC_ALL="C", **(env or {})))
    except OSError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, ""
    return p.returncode, p.stdout or ""


class Unread(Exception):
    """A source that didn't answer (a failure, a timeout): what it has isn't known, which isn't "nothing"."""


def _loud(cmd, env=None):
    """A command whose output and questions go to this terminal (sudo's password, a plugin's installer)."""
    try:
        return subprocess.run(cmd, env=dict(os.environ, **(env or {}))).returncode
    except OSError as e:
        print("  %s: %s" % (cmd[0], e))
        return 127


def _unbundled(folder):
    """An app that doesn't come with every install: bundled=no in its plugin.conf (Forge, Photos)."""
    try:
        with open(os.path.join(folder, "plugin.conf"), errors="replace") as f:
            return any(line.strip() == "bundled=no" for line in f)
    except OSError:
        return False


def nightdrive_flatpaks():
    """The Flatpak ids Nightdrive's own files install (plugins' installers, flatpaks.txt)."""
    import glob
    out = set()
    for pattern in NIGHTDRIVE_FILES:
        for path in glob.glob(os.path.join(ROOT, pattern)):
            try:
                with open(path, errors="replace") as f:
                    out |= set(FLATPAK_IN_TEXT.findall(f.read()))
            except OSError:
                pass
    return out


class System:
    arch = platform.machine()

    def __init__(self):
        self._plugins = None
        self.unasked = set()        # the kinds whose source unavailable() couldn't ask

    def plugins(self):
        """{id: {name, default, install, installed, group, dir, external, bundled}} from `nightdrive plugins`."""
        if self._plugins is None:
            rc, out = _run([NIGHTDRIVE, "plugins"], timeout=180)
            if rc or not out.strip():
                raise Unread("nightdrive plugins didn't answer (%d)" % rc)
            self._plugins = {}
            for line in out.splitlines():
                f = line.split("\t")
                if len(f) >= 11:
                    self._plugins[f[0]] = {"name": f[1], "default": f[4], "install": f[5], "installed": f[6] == "1",
                                           "group": f[7], "dir": f[8], "external": f[10] == "external",
                                           "bundled": f[7] == "app" and f[10] != "external" and
                                           not _unbundled(f[8])}
        return self._plugins

    def plugin_url(self, ident):
        p = self.plugins().get(ident) or {}
        if not p.get("external") or not p.get("dir"):
            return None
        _, out = _run(["git", "-C", p["dir"], "remote", "get-url", "origin"], timeout=10)
        return public(out.strip()) or None

    def user_flatpaks(self):
        rc, out = _run(["flatpak", "list", "--app", "--user", "--columns=application"])
        if rc not in (0, 127):          # 127: no Flatpak on this machine, so none of its apps
            raise Unread("flatpak list failed (%d)" % rc)
        return [l.strip() for l in out.splitlines() if l.strip()]

    def webapps(self):
        """[(slug, name, url)] of the web apps here."""
        rc, out = _run([os.path.join(HERE, "webapp-remove"), "--list"], timeout=20)
        if rc:
            raise Unread("webapp-remove --list failed (%d)" % rc)
        return [(f[0], f[1], f[3]) for f in (l.split("\t") for l in out.splitlines()) if len(f) >= 4]

    def installed(self, entries):
        """The keys of entries that are installed here."""
        have = set()
        dnf = [e.id for e in entries if e.kind == "dnf"]
        if dnf:
            _, out = _run(["rpm", "-q", "--qf", "%{NAME}\n"] + dnf, timeout=60)
            have |= {"dnf:" + l for l in out.splitlines() if l in dnf}
        if any(e.kind == "flatpak" for e in entries):
            _, out = _run(["flatpak", "list", "--app", "--columns=application"])
            have |= {"flatpak:" + l.strip() for l in out.splitlines() if l.strip()}
        if any(e.kind == "webapp" for e in entries):
            have |= {"webapp:" + w[0] for w in self.webapps()}
        if any(e.kind == "plugin" for e in entries):
            have |= {"plugin:" + i for i, p in self.plugins().items() if p["installed"]}
        return {e.key for e in entries if e.key in have}

    def unavailable(self, entries):
        """{key: why} of entries this machine can't install: no package of that name in its repositories (another
        architecture's, or a repository the other machine added), no Flatpak for it on Flathub, a plugin this
        Nightdrive doesn't have. Where a source can't be asked (offline), nothing is left out: the install says."""
        out = {}
        self.unasked = set()
        dnf = [e.id for e in entries if e.kind == "dnf"]
        if dnf:
            rc, got = _run(["dnf", "repoquery", "-q", "--available", "--queryformat", "%{name}\n"] + dnf, timeout=300)
            if rc == 0:
                found = set(got.split())
                out.update({"dnf:" + n: "not in this machine's repositories (%s)" % self.arch
                            for n in dnf if n not in found})
            else:
                self.unasked.add("dnf")
        flat = [e.id for e in entries if e.kind == "flatpak"]
        if flat:
            _run(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB])
            rc, got = _run(["flatpak", "remote-ls", "--user", "--app", "--columns=application", "flathub"], timeout=300)
            if rc == 0:
                found = set(got.split())
                out.update({"flatpak:" + i: "not on Flathub for %s" % self.arch for i in flat if i not in found})
            else:
                self.unasked.add("flatpak")
        for e in entries:
            if e.kind == "plugin" and e.id not in self.plugins() and not e.value.get("url"):
                out[e.key] = "this Nightdrive hasn't got it (nightdrive update brings newer plugins)"
        return out

    def install(self, entries):
        """{key: None (installed) or why not}, each source in its turn: plugins first (one may add a repository
        dnf then uses), dnf in one transaction, then Flatpak apps and web apps one by one."""
        res = {}
        for e in (e for e in entries if e.kind == "plugin"):
            res[e.key] = self._plugin(e)
        dnf = [e for e in entries if e.kind == "dnf"]
        if dnf:
            print("==> dnf: %s" % " ".join(e.id for e in dnf))
            rc = _loud(["sudo", "dnf", "install", "-y", "--skip-unavailable", "--skip-broken"] + [e.id for e in dnf])
            have = self.installed(dnf)
            res.update({e.key: None if e.key in have else "dnf couldn't install it (exit %d)" % rc for e in dnf})
        flat = [e for e in entries if e.kind == "flatpak"]
        if flat:
            _run(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB])
        for e in flat:
            print("==> Flatpak: %s" % e.id)
            rc = _loud(["flatpak", "install", "--user", "-y", "--noninteractive", "flathub", e.id])
            res[e.key] = None if rc == 0 else "flatpak install failed (exit %d)" % rc
        for e in (e for e in entries if e.kind == "webapp"):
            rc = _loud([os.path.join(HERE, "webapp-add"), e.value["name"], e.value["url"]], env={"NIGHTDRIVE_PROGRAMS": "0"})
            res[e.key] = None if rc == 0 else "webapp-add failed (exit %d)" % rc
        if any(e.kind in ("flatpak", "webapp") and res.get(e.key) is None for e in entries):
            _run([os.path.join(ROOT, "config/fuzzel/sync-apps")], timeout=60)     # the launcher's list of apps
        return res

    def _plugin(self, e):
        url = e.value.get("url")
        if e.id not in self.plugins() and url:
            print("==> Adding the plugin %s from %s" % (e.id, url))
            # Its own question, not sync's: its code runs as you, and the address came from another machine
            if _loud([NIGHTDRIVE, "plugins", "add", url, e.id]):
                return "couldn't add it from %s" % url
        # Its output has scrolled past by the summary: an installer that knows why it failed writes that here too (#6181)
        with tempfile.NamedTemporaryFile("r", prefix="nightdrive-why-", errors="replace") as why:
            rc = _loud([NIGHTDRIVE, "plugins", "install", e.id], env={"NIGHTDRIVE_INSTALL_WHY": why.name})
            if rc == 0:
                return None
            return " ".join(why.read(500).split()) or "its installer failed (exit %d)" % rc


class Fake:
    """The tests' machine: NIGHTDRIVE_PROGRAMS_FAKE's JSON {arch, installed: [key], unavailable: {key: why},
    fail: {key: why}, plugins: {id: {...}}, user_flatpaks: [id], webapps: [[slug, name, url]], unread: true (its
    Flatpaks can't be read), unasked: [kind] (its source can't be asked what it has)}."""

    def __init__(self, path):
        self.path = path
        with open(path) as f:
            self.d = json.load(f)
        self.arch = self.d.get("arch", "x86_64")
        self.unasked = set(self.d.get("unasked", []))

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(self.d, f, indent=1, sort_keys=True)

    def plugins(self):
        return {i: dict({"name": i, "default": "off", "install": "true", "installed": "plugin:" + i in
                         self.d.get("installed", []), "group": "plugin", "dir": "", "external": False, "bundled": False}, **p)
                for i, p in self.d.get("plugins", {}).items()}

    def plugin_url(self, ident):
        return public((self.d.get("plugins", {}).get(ident) or {}).get("url")) or None

    def user_flatpaks(self):
        if self.d.get("unread"):
            raise Unread("flatpak list failed (1)")
        return list(self.d.get("user_flatpaks", []))

    def webapps(self):
        return [tuple(w) for w in self.d.get("webapps", [])]

    def installed(self, entries):
        have = set(self.d.get("installed", [])) | {"flatpak:" + i for i in self.user_flatpaks()} | \
            {"webapp:" + w[0] for w in self.webapps()}
        return {e.key for e in entries if e.key in have}

    def unavailable(self, entries):
        bad = dict(self.d.get("unavailable", {}))
        bad.update({e.key: "this Nightdrive hasn't got it" for e in entries if e.kind == "plugin" and
                    e.id not in self.plugins() and not e.value.get("url")})      # as System's
        return {e.key: bad[e.key] for e in entries if e.key in bad and e.kind not in self.unasked}

    def install(self, entries):
        res = {}
        for e in entries:
            why = self.d.get("fail", {}).get(e.key)
            res[e.key] = why
            if why is None:
                self.d.setdefault("installed", []).append(e.key)
                print("==> installed %s" % e.key)
        self._save()
        return res


def system():
    fake = os.environ.get("NIGHTDRIVE_PROGRAMS_FAKE")
    return Fake(fake) if fake else System()
