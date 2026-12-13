"""Why the backup doesn't hold a path, in words (#5042): outside what is backed up, on another disk, in a folder marked
as a cache, or on the excludes list. Only told when no version is found or the path has none after it was left out, so
it answers "why isn't it there?"; what is backed up is restic's own doing (restic.BACKUP_FLAGS, --exclude-file)."""
import fnmatch
import os
import re

import conf

# The file that marks a folder as a cache, and how it has to begin (--exclude-caches)
CACHE_TAG, CACHE_SIGN = "CACHEDIR.TAG", b"Signature: 8a477f597d28d172789f06886806bc55"


def patterns(text):
    """The excludes file's patterns, as restic reads it: # comments, $HOME filled in ($$ is a dollar)."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(re.sub(r"\$(?:(\$)|\{(\w+)\}|(\w+))",
                              lambda m: m[1] or os.environ.get(m[2] or m[3], ""), line))
    return out


def _here(pattern, parts):
    """Whether pattern's parts match the first of parts, ** any number of them: a match above a path leaves it out too."""
    if not pattern:
        return True
    if pattern[0] == "**":
        return any(_here(pattern[1:], parts[i:]) for i in range(len(parts) + 1))
    return bool(parts) and fnmatch.fnmatchcase(parts[0], pattern[0]) and _here(pattern[1:], parts[1:])


def excluded(path, pats):
    """Whether path or a folder it is in matches: the last pattern that does decides, as ! takes one back."""
    parts, out = [p for p in path.split("/") if p], False
    for pat in pats:
        back = pat.startswith("!")
        pat = pat[1:] if back else pat
        want = [p for p in pat.split("/") if p]
        starts = [0] if pat.startswith("/") else range(len(parts))
        if want and any(_here(want, parts[i:]) for i in starts):
            out = not back
    return out


def _there(path):
    """The path, or the nearest folder above it that is there now."""
    while not os.path.lexists(path) and path != "/":
        path = os.path.dirname(path)
    return path


def _in_cache(path, root):
    while True:
        try:
            with open(os.path.join(path, CACHE_TAG), "rb") as f:
                if f.read(len(CACHE_SIGN)) == CACHE_SIGN:
                    return True
        except OSError:
            pass
        if path == root or path == "/":
            return False
        path = os.path.dirname(path)


def inside(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def reason(cfg, path):
    """Why the backups leave path out now, or None when they hold it."""
    roots = [r for r in (os.path.abspath(p) for p in cfg["path"]) if inside(path, r)]
    if not roots:
        if any(inside(os.path.abspath(p), path) for p in cfg["path"]):
            return None                         # a folder above what is backed up: its part of it is there
        return "it is outside what is backed up (path in %s)" % conf.CONF
    root, there = max(roots, key=len), _there(path)
    try:
        if os.lstat(there).st_dev != os.lstat(root).st_dev:
            return "it is on another disk than %s" % root
    except OSError:
        pass
    if _in_cache(there, root):
        return "it is in a folder marked as a cache"
    try:
        text = conf.ensure_excludes().read_text(errors="replace")
    except OSError:
        return None
    return "%s leaves it out" % conf.EXCLUDES if excluded(path, patterns(text)) else None
