"""What a snapshot holds at one path, read from restic for versions.py (#5042): a folder's entries, a file in many
snapshots at once, and whether two folders differ.

Read without a lock (--no-lock): a look works while the weekly prune holds the repository, and one cut short leaves no
lock behind to stop the next prune. restic checks every blob against its hash, so the worst a prune under it can do is
an error, never wrong data.
"""
import json
import os
import re
import shlex
import subprocess
import threading

import restic

# restic's words for a path a snapshot doesn't have (restic 0.16–0.19)
ABSENT = re.compile(r"path .*: (not found|not a directory)|not found$")
# A name in restic's trees is quoted as Go quotes it: \" \\ \n, \x.. for a byte that isn't UTF-8
QUOTED = re.compile(rb'\\(x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|.)', re.S)
SHORT = {b"a": b"\a", b"b": b"\b", b"f": b"\f", b"n": b"\n", b"r": b"\r", b"t": b"\t", b"v": b"\v"}


def session(cfg):
    """cfg with the password itself: a look at a folder starts restic once per snapshot, and a password manager's
    command would ask its owner to approve each one. One that has it already is kept as it is."""
    if cfg.get("password"):
        return cfg
    try:
        r = subprocess.run(shlex.split(cfg["password-cmd"]), stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except (OSError, ValueError) as e:
        raise RuntimeError("The repository's password: %s" % e) from None
    if r.returncode or not r.stdout.strip():
        raise RuntimeError("The repository's password didn't come (password-cmd in backup.conf)%s"
                           % (": " + r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ""))
    return dict(cfg, password=r.stdout.strip())


def name_of(quoted):
    def back(m):
        s = m.group(1)
        if s[:1] == b"x":
            return bytes([int(s[1:], 16)])
        if s[:1] in b"uU" and len(s) > 1:
            return chr(int(s[1:], 16)).encode("utf-8", "surrogatepass")
        return SHORT.get(s, s)
    return os.fsdecode(QUOTED.sub(back, quoted.encode("utf-8", "surrogatepass")))


def escape(path):
    """path as a restic pattern that means itself alone"""
    return re.sub(r"([\\*?\[\]])", r"\\\1", path)


class Reader:
    """restic on one repository, its processes stopped together: a look is cancelled, or enough was read."""

    def __init__(self, cfg):
        self.cfg, self.procs, self.lock, self.stopped = cfg, set(), threading.Lock(), False

    def _start(self, args):
        with self.lock:
            if self.stopped:
                raise RuntimeError("stopped")
            p = subprocess.Popen([restic.binary(), "--no-lock"] + args, env=restic.env(self.cfg), text=True,
                                 errors="surrogateescape", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE)
            self.procs.add(p)
        return p

    def _done(self, p):
        with self.lock:
            self.procs.discard(p)

    def stop(self):
        with self.lock:
            self.stopped = True
            for p in self.procs:
                p.kill()

    def read(self, args):
        """restic's output, or None when the path isn't in the snapshot."""
        return self.said(args)[0]

    def said(self, args):
        """read's, with what restic said on stderr."""
        p = self._start(args)
        try:
            out, err = p.communicate()
        except BaseException:       # cancelled: stop() no longer knows it once it is done here
            p.kill()
            p.wait()
            raise
        finally:
            self._done(p)
        if p.returncode:
            why = restic.last_error(err)
            if ABSENT.search(why):
                return None, err
            raise RuntimeError("restic %s: %s" % (args[0], why or "exit %d" % p.returncode))
        return out, err

    def entries(self, snapshot, folder):
        """The folder's entries in the snapshot by name ({name: restic's node}), or None when it has no such folder."""
        out = self.read(["cat", "tree", "%s:%s" % (snapshot, folder)])
        return None if out is None else {name_of(n["name"]): n for n in json.loads(out).get("nodes") or []}

    def find(self, snapshots, path):
        """{snapshot id: node} of the snapshots that hold path, by one restic for them all."""
        args = ["find", "--json"]
        for s in snapshots:
            args += ["--snapshot", s]
        out, err = self.said(args + ["--", escape(path)])
        try:
            found = json.loads(out or "[]")
        except ValueError:          # a damaged snapshot: words among the JSON, and exit 0 all the same
            raise RuntimeError("restic find: %s" % (restic.last_error(err) or "unreadable answer")) from None

        # restic writes bytes that aren't UTF-8 as U+FFFD here (Go one for each, Python one for a cut character): the
        # pattern has matched the real name
        def seen(p):
            return re.sub("\ufffd+", "\ufffd", p)
        want = seen(os.fsencode(path).decode("utf-8", "replace"))
        return {f["snapshot"]: m for f in found for m in f.get("matches") or [] if seen(m["path"]) == want}

    def differ(self, older, newer):
        """Whether anything under the folder differs between the two, each (snapshot, folder): what files hold, not
        their inode or ctime."""
        p = self._start(["diff", "--json", "%s:%s" % older, "%s:%s" % newer])
        err = []
        reader = threading.Thread(target=lambda: err.extend(p.stderr), daemon=True)
        reader.start()
        try:
            for line in p.stdout:
                if '"message_type":"change"' in line:
                    return True                 # one is enough: a large folder's list could be thousands of lines
            if p.wait():
                reader.join()
                raise RuntimeError("restic diff: %s" % (restic.last_error("".join(err)) or "exit %d" % p.returncode))
            return False
        finally:
            p.kill()
            p.wait()
            p.stdout.close()
            self._done(p)
