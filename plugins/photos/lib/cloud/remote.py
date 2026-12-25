"""The cloud through rclone: what it has, copies to it, moves in it, and its photos' checksums read back. Every copy and move
has --ignore-existing, with which rclone leaves alone what is there already, the source of a move too.

Photos Cloud's own things are in one hidden folder in the remote, which no library's folder is named like:

  .nightdrive-cloud/library.json              which library this is, where it was and which machine writes it
                   /writer-1.json             another machine that writes it since (setup --take-over); the last one does
                   /run-12.json               the last run's number: a record that hasn't come as far is an old one
                   /catalog-7.json.gz         what the timeline has of each photo there (catalog.py), for computers without them
                   /thumbs/KEY                its small picture
                   /trash/2026-12-23/12/PATH  what went on that day, in run 12, under its path in the library"""
import datetime
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import time

import library

from . import Stop

CONTROL = ".nightdrive-cloud"
LIBRARY = f"{CONTROL}/library.json"
TRASH = f"{CONTROL}/trash"
RUN = re.compile(r"run-(\d+)\.json")
WRITER = re.compile(r"writer-(\d+)\.json")
DAY = re.compile(r"\d{4}-\d\d-\d\d")
CATALOG = re.compile(r"catalog-(\d+)\.json\.gz")
THUMBS = f"{CONTROL}/thumbs"
KEY = re.compile(r"[0-9a-f]{32}")       # a small picture's name (meta.key)

# Whose server counts a file's checksum from the bytes it has. Others (S3, B2 with big files) may answer with the one the
# upload gave them, or have none that Python counts too: those photos are downloaded to be checked
COUNTS = ("local", "sftp", "drive", "box", "pcloud")
KINDS = {"sha256": 64, "sha1": 40, "md5": 32}       # the best first; how long each is in hex
PART = ".ndpart"        # the end of a file on its way, by which one cut short is known as ours
MISSING, UNREAD = None, ""      # look()'s answers for a photo that isn't there, and one that couldn't be read
ODD = -1                # sizes()' answer for a path that the remote can't be asked of: a folder is there, its name is too long

FLAGS = ["--ask-password=false", "--contimeout=10s", "--timeout=60s", "--low-level-retries=3", "--retries=1",
         "--checkers=4", "--transfers=4", "--copy-links", "--no-unicode-normalization", f"--partial-suffix={PART}"]
STATS = ["--stats=1s", "--stats-one-line", "--stats-log-level=NOTICE"]
LIST = ["--files-only", "--no-modtime", "--no-mimetype"]
SHORT = 180             # s a question may take in all
SLOWEST = 50_000        # B/s: a copy slower than this has hung
COUNTING = 10_000_000   # B/s: a server counting a checksum slower than this has hung
MANY = ["--transfers=16", "--checkers=16"]      # of small files, whose time goes to asking
EACH = 2                # s that one of those may take, where a server lets only a few be made in a second
READS = ("lsjson", "cat", "hashsum", "listremotes")     # with what brings small pictures here, all that a reader may ask
ERRORS = 4              # so many files failed: is the remote there at all? rclone would try each of the rest for minutes
FULL = re.compile(r"no space left|disk (is )?full|quota exceeded(?! for quota metric)|over quota|storage ?quota.{0,20}exceeded|"
                  r"insufficient.?storage|out of space|not enough space", re.I)


def env():
    """rclone's own settings from the environment (RCLONE_DRY_RUN, RCLONE_INPLACE, a filter) would change what a command
    here does; where its remotes are, and what opens them, stay"""
    return {k: v for k, v in os.environ.items()
            if not k.startswith("RCLONE_") or k.startswith("RCLONE_CONFIG") or k == "RCLONE_PASSWORD_COMMAND"}


def _sent(err):
    """The bytes that a copy has sent, by the last of its STATS lines"""
    got = re.findall(rb" NOTICE: +([\d.]+) ([KMGT]i)?B / ", err[-2000:])
    return int(float(got[-1][0]) * 1024 ** (b"KMGT".index(got[-1][1][:1]) + 1 if got[-1][1] else 0)) if got else 0


def _last_run(names):
    return max((int(m[1]) for n in names if (m := RUN.fullmatch(n))), default=0)


def said(err):
    """rclone's own reason, from the last line that has one"""
    err = "\n".join(x for x in err.splitlines() if not re.search(r" NOTICE: .* ETA ", x))
    lines = [re.sub(r"^\S+ \S+ [A-Z]+ *: *", "", x).strip() for x in err.splitlines()
             if re.search(r" (ERROR|CRITICAL|NOTICE: Failed)", x)]
    return (lines or [err.strip().splitlines()[-1] if err.strip() else "rclone failed"])[-1][:300]


class Remote:
    def __init__(self, spec, reads=False):
        """reads: for a computer that only looks at the cloud (browse.py): what could change it isn't even asked of rclone"""
        self.reads = reads
        if not spec or spec.startswith("-") or "\n" in spec or not (":" in spec or os.path.isabs(spec)):
            raise Stop("setup", f"{spec or 'nothing'} isn't an rclone remote (box:Photos; rclone listremotes has yours).")
        self.spec = spec if spec.endswith(":") else spec.rstrip("/") or "/"
        if not shutil.which("rclone"):
            raise Stop("setup", "Photos Cloud needs rclone: sudo dnf install rclone")
        self.odd = {}           # {path: why} of sizes()' ODD ones
        self.fault = ""         # what rclone said when the last copy or move failed
        self._type = self._kinds = None

    def at(self, path=""):
        return self.spec + ("" if not path or self.spec.endswith((":", "/")) else "/") + path

    def _rclone(self, *args, paths=None, given=None, limit=SHORT, into=None, told=None):
        """(exit code, stdout, stderr). paths: the only files it is about, on stdin; into: a file that takes its stdout;
        told: called each second it takes, with stderr so far. It ends with this process, or a copy from a run that was killed would go on under
        the next one"""
        if self.reads and not self._only_reads(args):
            raise Stop("writer", f"This computer only looks at {self.spec}: nothing is changed there.")
        if paths is not None:
            args += ("--files-from-raw=-", "--no-traverse")
            given = "".join(f"{p}\n" for p in paths)
        with subprocess.Popen(["setpriv", "--pdeathsig=KILL", "rclone", args[0], *FLAGS, *args[1:]], env=env(),
                              stdin=subprocess.PIPE, stdout=into or subprocess.PIPE, stderr=subprocess.PIPE) as p:
            try:
                out, err = self._heard(p, given.encode() if isinstance(given, str) else given or b"", limit, paths is not None, told)
            except BaseException:       # Stop: the remote has gone
                p.kill()
                raise
            if err is None:
                return 1, "", "x x ERROR : it didn't answer in time"
        return p.returncode, (out or b"").decode(errors="surrogateescape"), err.decode(errors="replace")

    def _only_reads(self, args):
        """Whether a command changes nothing in the cloud. What a copy brings is known by both its ends"""
        return args[0] in READS or args[:2] == ("backend", "features") or \
            args[0] == "copy" and args[-2] == self.at(THUMBS) and os.path.isabs(args[-1]) and not args[-1].startswith(self.spec)

    def _heard(self, p, given, limit, many, told):
        """What it answers; (None, None) when that took too long. many: about many files, of which some may fail"""
        end, asked = time.monotonic() + limit, ERRORS
        while True:
            try:
                return p.communicate(given, timeout=1)
            except subprocess.TimeoutExpired as e:
                given = None
                if told:
                    told(e.stderr or b"")
                if time.monotonic() > end:
                    p.kill()
                    p.communicate()
                    return None, None
                if many and (e.stderr or b"").count(b" ERROR ") >= asked:
                    asked *= 4
                    self.names(CONTROL)

    def _ask(self, *args, **more):
        """stdout of what only reads; without an answer nothing can be told of what the cloud has"""
        code, out, err = self._rclone(*args, **more)
        if code:
            raise Stop("unreachable", f"{self.spec} can't be read: {said(err)}")
        return out

    def _listed(self, out):
        try:
            return json.loads(out)
        except ValueError:
            raise Stop("unreachable", f"{self.spec} gave an answer that can't be read.") from None

    # ── What it has ──

    def names(self, folder, dirs=False):
        """The names in a folder, files' or folders'; None when there is no such folder"""
        code, out, err = self._rclone("lsjson", "--dirs-only" if dirs else "--files-only", "--no-modtime", "--no-mimetype",
                                      self.at(folder))
        if code == 3:       # rclone's "directory not found", which an unreachable remote doesn't answer
            return None
        if code:
            raise Stop("unreachable", f"{self.spec} can't be read: {said(err)}")
        return [e["Name"] for e in self._listed(out)]

    def sizes(self, paths):
        """{path: bytes} of those of paths that are there, ODD for one that can't be told of"""
        paths = list(paths)
        if not paths:
            return {}
        code, out, err = self._rclone("lsjson", "-R", *LIST, self.at(), paths=paths)
        if not code:
            return {e["Path"]: e["Size"] for e in self._listed(out)}
        # One path that it can't look at fails them all. Is it that, or the remote? This stops when it is the remote
        self.names(CONTROL)
        if len(paths) == 1:
            self.odd[paths[0]] = said(err)
            return {paths[0]: ODD}
        half = len(paths) // 2
        return {**self.sizes(paths[:half]), **self.sizes(paths[half:])}

    def everything(self):
        """{path: bytes} of the library in the cloud; hidden folders are something else's (a server's snapshots)"""
        got = self._listed(self._ask("lsjson", "-R", *LIST, "--exclude", f"/{CONTROL}/**", self.at(), limit=3600))
        ours = lambda p: not p.endswith(PART) and not any(      # noqa: E731
            x.startswith(".") for x in p.removeprefix(".photos-trash/files/").split("/"))
        return {e["Path"]: e["Size"] for e in got if ours(e["Path"])}

    # ── Checksums ──

    def type(self):
        if self._type is None:
            name = self.spec.partition(":")[0].partition(",")[0]
            if self.spec.startswith("/"):
                self._type = "local"
            elif self.spec.startswith(":"):
                self._type = re.match(r":([\w-]*)", self.spec)[1]
            else:
                known = self._listed(self._ask("listremotes", "--json"))
                self._type = next((r.get("type", "") for r in known if r.get("name", "").rstrip(":") == name), "")
        return self._type

    def features(self):
        return self._listed(self._ask("backend", "features", self.at()))

    def kinds(self):
        """The checksums the server itself counts, the best first; none: the photos are downloaded"""
        if self._kinds is None:
            has = (self.features().get("Hashes") or []) if self.type() in COUNTS else []
            self._kinds = [k for k in KINDS if k in has]
        return self._kinds

    def look(self, wanted, download=False):
        """The photos' checksums read back: {path: (kind, hex)}, or MISSING, or UNREAD. wanted: {path: (the kinds that
        there is something to compare with, bytes)}"""
        out, groups = {}, {}
        for path, (has, size) in wanted.items():
            kind = None if download else next((k for k in self.kinds() if k in has), None)
            groups.setdefault((kind or next(k for k in KINDS if k in has), not kind), {})[path] = size
        for (kind, fetch), sizes in groups.items():
            # A server is silent while it counts a big file, which rclone would take for a dead line
            silent = 60 + max(sizes.values()) // COUNTING
            _, text, _ = self._rclone("hashsum", kind, *(["--download"] if fetch else [f"--timeout={silent}s"]), self.at(),
                                      paths=sizes, limit=SHORT + sum(sizes.values()) / SLOWEST)
            for line in text.split("\n"):
                got, _, path = line.partition("  ")
                if path in sizes and re.fullmatch(f"[0-9a-f]{{{KINDS[kind]}}}", got):
                    # Two files of one name (Drive can have them) with different bytes: which is the photo isn't known
                    out[path] = (kind, got) if out.get(path, (kind, got)) == (kind, got) else UNREAD
        rest = [p for p in wanted if p not in out]
        there = self.sizes(rest)        # an error here stops it all: not there and not readable aren't the same
        out.update((p, UNREAD if p in there else MISSING) for p in rest)
        # Where the server couldn't count, the bytes themselves can
        again = {p: wanted[p] for (_, fetch), sizes in groups.items() if not fetch for p in sizes
                 if out[p] == UNREAD and there.get(p) != ODD}
        return {**out, **(self.look(again, True) if again else {})}

    # ── A photo's bytes ──

    def fetch(self, path, into, size, told=None):
        """A photo into the open file into; told(bytes so far). Whether they are its bytes is for its checksum to tell"""
        self.fault = ""
        code, _, err = self._rclone("cat", self.at(path), into=into, limit=SHORT + size / SLOWEST,
                                    told=told and (lambda _: told(os.fstat(into.fileno()).st_size)))
        self._did(code, err, [path])

    def dated(self, path):
        """The time of a file there, in ns; None when it has none"""
        code, out, _ = self._rclone("lsjson", "--stat", "--no-mimetype", self.at(path))
        try:
            return int(datetime.datetime.fromisoformat(json.loads(out)["ModTime"]).timestamp()) * 10**9 if not code else None
        except (ValueError, KeyError, TypeError):
            return None

    # ── What changes it ──

    def _did(self, code, err, paths=()):
        """paths: those it was about, whose names (Storage/full size) say nothing of the remote"""
        if code:
            self.fault = said(err)
            for p in sorted({x for p in paths for x in (p, posixpath.dirname(p)) if x}, key=len, reverse=True):
                err = err.replace(p, "")
            if FULL.search(err):
                self.fault = f"it is full: {self.fault}"

    @property
    def full(self):
        return self.fault.startswith("it is full")

    def copy(self, root, sizes, told=None):
        """The library's files to their places; told(bytes so far). Whether they came is for look() to tell"""
        self.fault = ""
        code, _, err = self._rclone("copy", "--ignore-existing", *STATS, root, self.at(), paths=sizes,
                                    limit=SHORT + sum(sizes.values()) / SLOWEST,
                                    told=told and (lambda err: told(min(_sent(err), sum(sizes.values())))))
        self._did(code, err, sizes)

    def move(self, pairs):
        """[(from, to)] in the cloud, a folder's at a time where the names stay. Whether they went is for sizes() to tell"""
        self.fault = ""
        groups = {}
        for src, dst in pairs:
            a, b, tail = src.split("/"), dst.split("/"), []
            while a and b and a[-1] == b[-1]:
                tail.insert(0, a.pop())
                b.pop()
            a, b, tail = "/".join(a), "/".join(b), "/".join(tail)
            # A folder moved into itself, or out: rclone refuses when the files' folders lead from one end to the other
            # ("overlapping remotes"), so then it is told of the files alone
            deep, top = (b, a) if library.under(b, a) or not a else (a, b)
            if tail and (library.under(deep, top) or not top) and library.under(tail, deep[len(top):].strip("/")):
                (a, tail), b = posixpath.split(src), posixpath.dirname(dst)
            groups.setdefault((a, b, not tail), []).append(tail)
        for (a, b, renamed), tails in groups.items():
            if renamed:
                code, _, err = self._rclone("moveto", "--ignore-existing", self.at(a), self.at(b), limit=900)
            else:
                code, _, err = self._rclone("move", "--ignore-existing", self.at(a), self.at(b), paths=tails,
                                            limit=3600 + 10 * len(tails))
            self._did(code, err, [p for pair in pairs for p in pair])
            if code:
                self.names(CONTROL)     # each of the rest would wait for a remote that has gone

    # ── Its own folder ──

    def library(self):
        """{id, machine, host, root, writers, run}: library.json, with the machine that writes it now and the last run's
        number, of one look at the folder: each is a connection of its own. None when this isn't a Photos Cloud"""
        names = self.names(CONTROL) or []
        if posixpath.basename(LIBRARY) not in names:
            return None
        last = max((int(m[1]) for n in names if (m := WRITER.fullmatch(n))), default=0)
        try:
            got = json.loads(self._ask("cat", self.at(LIBRARY)))
            if last:
                got.update(json.loads(self._ask("cat", self.at(f"{CONTROL}/writer-{last}.json"))))
            return {**{k: str(got[k]) for k in ("id", "machine", "host", "root")}, "writers": last, "run": _last_run(names)}
        except (ValueError, KeyError, TypeError):
            raise Stop("elsewhere", f"{self.at(CONTROL)} can't be read, and it tells whose the folder is.") from None

    def read(self, path, size=0):
        """The bytes of a file of its own there; size: about how many"""
        with tempfile.TemporaryFile() as f:
            code, _, err = self._rclone("cat", self.at(path), into=f, limit=SHORT + size / SLOWEST)
            if code:
                raise Stop("unreachable", f"{self.spec} can't be read: {said(err)}")
            f.seek(0)
            return f.read()

    def last_run(self):
        return _last_run(self.names(CONTROL) or [])

    def keep(self, path, data):
        """A file that tells whose the cloud is: whole under its name or not there at all, as half of one would stop everything"""
        self._whole(path, f"{json.dumps(data)}\n".encode())

    def _whole(self, path, raw):
        part = f"{path}.new-{os.urandom(4).hex()}"
        self._write(part, raw)
        if self.read(part, len(raw)) != raw:
            raise Stop("unreachable", f"{self.spec} doesn't keep what is written to it.")
        code, _, err = self._rclone("moveto", "--ignore-existing", self.at(part), self.at(path))
        if code:
            raise Stop("unreachable", f"{self.spec} can't be written to: {said(err)}")

    def write(self, path, data):
        self._write(path, f"{json.dumps(data)}\n".encode())

    def _write(self, path, raw):
        code, _, err = self._rclone("rcat", self.at(path), given=raw, limit=SHORT + len(raw) / SLOWEST)
        if code:
            self._did(code, err)
            raise Stop("full" if self.full else "unreachable", f"{self.spec} can't be written to: {said(err)}")

    def mark(self, n, cloud):
        """This run's number, and then the ones before it away; whether it is seen there"""
        self.write(f"{CONTROL}/run-{n}.json", {"id": cloud, "run": n})
        names = self.names(CONTROL) or []
        for name in names:
            if (m := RUN.fullmatch(name)) and int(m[1]) < n:
                self._rclone("deletefile", self.at(f"{CONTROL}/{name}"))
        return f"run-{n}.json" in names

    def folds(self):
        """Whether IMG.jpg and img.jpg are one file there, asked of the remote: a server's own disk decides"""
        name = posixpath.basename(LIBRARY).upper()
        return bool(self.sizes([f"{CONTROL}/{name}"]))

    def trash_days(self):
        return [d for d in self.names(TRASH, dirs=True) or [] if DAY.fullmatch(d)]

    def trash_files(self, day):
        """[(path in the library, bytes)] of what went on a day"""
        got = self._listed(self._ask("lsjson", "-R", *LIST, self.at(f"{TRASH}/{day}"), limit=3600))
        return [(e["Path"].partition("/")[2], e["Size"]) for e in got]

    def drop_day(self, day):
        """A day of the trash for good: the only thing here that deletes photos"""
        if not DAY.fullmatch(day):
            raise ValueError(day)
        code, _, err = self._rclone("purge", self.at(f"{TRASH}/{day}"), limit=3600)
        self._did(code, err)
        return not code

    # ── What other computers show of it: the list of its photos, and their small pictures ──

    def catalogs(self):
        """The numbers of the lists there, the last one's last"""
        return sorted(int(m[1]) for n in self.names(CONTROL) or [] if (m := CATALOG.fullmatch(n)))

    def catalog(self, n):
        return self.read(f"{CONTROL}/catalog-{n}.json.gz", 50_000_000)

    def keep_catalog(self, n, raw):
        """A new list, and away the older ones but for the one before it, which another computer may be reading; those that were
        cut short too"""
        self._whole(f"{CONTROL}/catalog-{n}.json.gz", raw)
        for name in self.names(CONTROL) or []:
            m = CATALOG.match(name)
            if m and (int(m[1]) < n - 1 or name != m[0]):
                self._rclone("deletefile", self.at(f"{CONTROL}/{name}"))

    def thumbs(self):
        """{key: bytes} of the small pictures there"""
        code, out, err = self._rclone("lsjson", *LIST, self.at(THUMBS), limit=900)
        if code and code != 3:          # 3: no such folder yet
            raise Stop("unreachable", f"{self.spec} can't be read: {said(err)}")
        return {e["Name"]: e["Size"] for e in (self._listed(out) if not code else []) if KEY.fullmatch(e["Name"])}

    def send_thumbs(self, folder, sizes):
        """{key: bytes} of a folder here; whether they came is for sizes() to tell"""
        self.fault = ""
        code, _, err = self._rclone("copy", "--ignore-existing", *MANY, str(folder), self.at(THUMBS), paths=sizes,
                                    limit=SHORT + EACH * len(sizes) + sum(sizes.values()) / SLOWEST)
        self._did(code, err)

    def bring_thumbs(self, keys, folder):
        """Those that there are of keys, into a folder here"""
        self.fault = ""
        code, _, err = self._rclone("copy", *MANY, self.at(THUMBS), str(folder), paths=keys, limit=SHORT + EACH * len(keys))
        self._did(code, err)

    def drop_thumbs(self, keys):
        """Small pictures away: ones that didn't come whole, and those of photos long gone"""
        if bad := [k for k in keys if not KEY.fullmatch(k)]:
            raise ValueError(bad[0])
        self.fault = ""
        if keys:
            code, _, err = self._rclone("delete", self.at(THUMBS), paths=keys, limit=SHORT + EACH * len(keys))
            self._did(code, err)
