"""The git repository under the shared settings (~/.config/nightdrive/settings/.git) for `nightdrive sync` (#3359).

Every change here is made with git's plumbing, never `git merge` or a checkout: a merge in the working tree would leave
conflict markers in bar.json while the bar reads it. So a sync builds the merged commit beside the files, writes only
the files that change (ndsync.py, through ndsettings' lock), and moves the branch last.

git runs without the person's own configuration (GIT_CONFIG_GLOBAL, GIT_CONFIG_NOSYSTEM): their commit signing, hooks
or aliases would ask for a key or change what a sync does. The repository is made without git's template, so it has no
sample hooks either. Each machine commits under its own name, which the history then shows.

git's own housekeeping never runs in the background here (HOUSEKEEPING): a fetch leaves `git maintenance` running after
it, whose repack removes the empty folders under .git/objects, also the one the sync's next command has just made for
an object of its own: that command failed, and the sync with it (#6169). tidy() does it instead, waited for, in the
sync's lock.
"""
import os
import re
import subprocess
import tempfile

BRANCH = "refs/heads/main"
# What the Hub has of this machine's settings (ndsync.on_hub): a ref, so git never prunes it
SENT = "refs/nightdrive/sent"
# Only the settings' own files are tracked: a writer's temporary file (ndsettings' bar.json.tmp123, Qt's) never is.
# A folder gets its lines here when an area moves in (docs/sync.md › Folders).
IGNORE = ("/*\n!/*.json\n!/.gitignore\n"
          "!/machines/\n/machines/*/*\n!/machines/*/*.json\n"
          "!/themes/\n/themes/*\n!/themes/*.json\n"
          "!/claude/\n/claude/*\n!/claude/write.txt\n")
# Over the repository's own configuration, for every call. auto: none after a fetch; the two others: tidy()'s own ends
# before it returns (gc's is what an older git's maintenance starts)
HOUSEKEEPING = (("maintenance.auto", "false"), ("maintenance.autoDetach", "false"), ("gc.autoDetach", "false"))
OLD_IGNORES = ("/*\n!/*.json\n!/.gitignore\n",)    # before #3360: written anew by ensure_ignore()
# The only files a commit may hold, as plain files: another machine's bundle comes through the Hub, and a tree with
# "../x" or ".git/hooks/x" in it would otherwise be written outside the folder or into git's own (files()). Each name
# starts with a letter or digit, so none is "." or "..".
FILE_RE = re.compile(r"^(?:[A-Za-z0-9_-]+\.json|\.gitignore"
                     r"|machines/[A-Za-z0-9][A-Za-z0-9_-]{0,31}/[a-z][a-z0-9-]*\.json"
                     r"|themes/\w[\w-]*\.json|claude/write\.txt)$")    # a theme's id: theme's slug(), any language's


class GitError(Exception):
    pass


class Repo:
    def __init__(self, path, machine="nightdrive"):
        self.path = path
        self.machine = machine

    def env(self, extra=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        who = self.machine or "nightdrive"
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                   GIT_AUTHOR_NAME=who, GIT_AUTHOR_EMAIL=who + "@nightdrive", GIT_COMMITTER_NAME=who,
                   GIT_COMMITTER_EMAIL=who + "@nightdrive", LC_ALL="C", GIT_CONFIG_COUNT=str(len(HOUSEKEEPING)))
        for i, (key, value) in enumerate(HOUSEKEEPING):
            env.update({"GIT_CONFIG_KEY_%d" % i: key, "GIT_CONFIG_VALUE_%d" % i: value})
        env.update(extra or {})
        return env

    def git(self, *args, data=None, env=None, ok=(0,)):
        """git's output as bytes; GitError on an exit code not in ok."""
        r = subprocess.run(["git", "-C", self.path] + list(args), input=data, capture_output=True, env=self.env(env))
        if r.returncode not in ok:
            raise GitError("git %s: %s" % (args[0], r.stderr.decode(errors="replace").strip() or r.returncode))
        return r.stdout

    def text(self, *args, **kw):
        return self.git(*args, **kw).decode().strip()

    def exists(self):
        return os.path.isdir(os.path.join(self.path, ".git"))

    def init(self):
        os.makedirs(self.path, exist_ok=True)
        self.git("init", "-q", "--template=", "-b", "main")
        gi = os.path.join(self.path, ".gitignore")
        if not os.path.exists(gi):
            with open(gi, "w") as f:
                f.write(IGNORE)

    def ensure_ignore(self):
        """The .gitignore of a repository made before the folders synced, as init() writes it now. One changed by
        hand stays: it is the person's own."""
        gi = os.path.join(self.path, ".gitignore")
        try:
            with open(gi) as f:
                old = f.read()
        except OSError:
            old = None
        if old is None or old in OLD_IGNORES:
            with open(gi + ".tmp", "w") as f:
                f.write(IGNORE)
            os.replace(gi + ".tmp", gi)

    def head(self):
        """The branch's commit, or None before the first."""
        return self.ref(BRANCH)

    def ref(self, name):
        out = self.git("rev-parse", "-q", "--verify", name + "^{commit}", ok=(0, 1)).decode().strip()
        return out or None

    def set_sent(self, commit):
        self.git("update-ref", SENT, commit)

    def files(self, commit):
        """{path: blob id} of a commit's files ({} for None). GitError on any other entry than FILE_RE's plain files: a
        commit from another machine's bundle with one is never merged, nor written."""
        if not commit:
            return {}
        out = {}
        for line in self.git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if line:
                meta, path = line.split(b"\t", 1)
                mode, kind, oid = meta.decode().split()
                path = path.decode(errors="replace")
                if kind != "blob" or mode != "100644" or not FILE_RE.fullmatch(path):
                    raise GitError("commit %s holds %r, which isn't a settings file" % (commit[:12], path))
                out[path] = oid
        return out

    def blob(self, oid):
        return self.git("cat-file", "blob", oid) if oid else None

    def snapshot(self, parent, message):
        """A commit of the files as they are now on parent, without moving the branch, or parent itself when nothing
        changed (a first commit is always made)."""
        with tempfile.TemporaryDirectory(prefix="ndsync-") as d:
            env = {"GIT_INDEX_FILE": os.path.join(d, "index")}
            if parent:
                self.git("read-tree", parent, env=env)
            self.git("add", "-A", ".", env=env)
            # A file IGNORE lets in that isn't a settings file ("my theme.json"): left out, else files() refuses it
            odd = [p for p in self.git("ls-files", "-z", env=env).decode(errors="replace").split("\0")
                   if p and not FILE_RE.fullmatch(p)]
            if odd:
                self.git("--literal-pathspecs", "rm", "-q", "--cached", "--", *odd, env=env)   # "[t]heme.json"
            tree = self.text("write-tree", env=env)
        if parent and tree == self.text("rev-parse", parent + "^{tree}"):
            return parent
        return self.commit(tree, [parent] if parent else [], message)

    def tree(self, files):
        """A tree of {path: bytes or blob id}."""
        with tempfile.TemporaryDirectory(prefix="ndsync-") as d:
            env = {"GIT_INDEX_FILE": os.path.join(d, "index")}
            lines = []
            for path, v in sorted(files.items()):
                oid = self.text("hash-object", "-w", "--stdin", data=v) if isinstance(v, bytes) else v
                lines.append("100644 %s\t%s\0" % (oid, path))
            self.git("update-index", "-z", "--index-info", data="".join(lines).encode(), env=env)
            return self.text("write-tree", env=env)

    def commit(self, tree, parents, message):
        args = ["commit-tree", tree]
        for p in parents:
            args += ["-p", p]
        return self.text(*args, data=message.encode())

    def merge_bases(self, a, b):
        """Every best common ancestor: more than one after a criss-cross (two machines that each merged the other's
        before seeing its merge), [] for unrelated histories."""
        return self.git("merge-base", "--all", a, b, ok=(0, 1)).decode().split()

    def merge_base(self, a, b):
        bases = self.merge_bases(a, b)
        return bases[0] if bases else None

    def is_ancestor(self, a, b):
        r = subprocess.run(["git", "-C", self.path, "merge-base", "--is-ancestor", a, b], env=self.env(),
                           capture_output=True)
        if r.returncode not in (0, 1):
            raise GitError("git merge-base: " + r.stderr.decode(errors="replace").strip())
        return r.returncode == 0

    def set_head(self, commit, old):
        """Moves the branch to commit, only from old (another sync moved it meanwhile: GitError), and the index with
        it, so `git status` there says nothing changed."""
        self.files(commit)
        self.git("update-ref", BRANCH, commit, old or "0" * 40)
        self.git("read-tree", commit)

    def fetch(self, bundle, machine, ref=None):
        """The other machine's branch from its bundle into refs/remotes/<machine>/main (or ref); its commit."""
        ref = ref or "refs/remotes/%s/main" % machine
        self.git("-c", "fetch.fsckObjects=true", "fetch", "-q", "--no-tags", "--no-write-fetch-head", bundle,
                 "+%s:%s" % (BRANCH, ref))
        return self.text("rev-parse", ref)

    def tidy(self):
        """git's housekeeping, when it is due (each fetch leaves a pack). Only in the sync's lock, with no other git
        command of the sync running (HOUSEKEEPING)."""
        self.git("maintenance", "run", "--auto", "--quiet")

    def bundle(self, dest):
        """This machine's branch whole as a bundle at dest, written beside it under a hidden name and renamed, so the
        Hub's sync never sends half of one."""
        tmp = os.path.join(os.path.dirname(dest), ".%s.tmp%d" % (os.path.basename(dest), os.getpid()))
        try:
            self.git("bundle", "create", "-q", tmp, "main")
            os.replace(tmp, dest)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def bundle_head(self, bundle):
        """The branch's commit a bundle holds (git bundle list-heads), or None."""
        out = self.git("bundle", "list-heads", bundle, BRANCH, ok=(0, 1)).decode().split()
        return out[0] if out else None
