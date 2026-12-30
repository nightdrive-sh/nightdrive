"""Whether a change gets a review by a new agent before it lands (#4823): nightdrive verify's `review:` line.

Needed past REVIEW_LINES lines of code, or when the change touches a risky path (RISKS), whatever its size. Only said,
never a problem: REVIEW.md tells the session what to do with it. A risk a path doesn't tell is the session's to judge.
"""
import os
import re
import subprocess

# Lines of code added and removed: in two weeks' 975 commits 39 % were past it. The PM tunes it from the first runs
REVIEW_LINES = 100
# Not code, for the count and the risks: tests, docs, assets and generated files (a test named save_test.py saves
# nothing, an icon trash-2.svg deletes nothing). A binary file isn't counted either (git's numstat gives "-", a new one
# is looked at for a NUL byte). REVIEW.md and AGENTS.md are docs too: a change to the rule isn't a risk by its path
NOT_CODE = re.compile(r"(_test\.py|\.md|\.svg|\.png|\.jpg|\.webp|\.gif|\.ico|\.wav|\.ogg|\.oga|\.ttf|\.otf)$|(^|/)(docs|tests?|fixtures|screenshots)/"
                      r"|(^|/)(Icons\.qml|icon-words\.json|mask_samples\.json)$")

# Risky whatever the size: a few lines here can lose data, send something, or open a door. Each: what, the words that
# are a part of a file name, as such or with an ending in ENDINGS (save.py, files_move.py, EventDelete.qml, sender.js,
# uploads.py; not SharedKeys.js or SaverShell.qml), and paths. Measured on 500 commits: words as prefixes flagged 35 %
# by path alone, mostly views (Store.qml, AppEmpty.qml), so those words are out and their real cases are paths
ENDINGS = ("", "s", "es", "er", "ers", "ing")
RISKS = (
    ("deletes, moves or saves user data",
     ("delete", "erase", "trash", "move", "rename", "remove", "archive", "save", "backup", "restore", "undo", "sync",
      "isync", "draft", "drafts", "fsops", "noreplace"),
     r"^config/backup/|^plugins/mail/lib/empty\.py$|^plugins/disk-usage/lib/clean\.py$"),
    ("sends something out",
     ("send", "outgoing", "outbox", "compose", "smtp", "push", "upload", "share", "sharepicker", "vncshare", "remote"),
     r"^config/hub/|^plugins/(ferry|localsend|vnc-display|tailscale)/"),
    ("access (Claude's, ssh)",
     ("access", "permit", "permission", "permissions", "sshd"),
     r"^config/settings/access/|^config/mcp/(allowed|areas|confirm|mask|levels|registry|pace|server|register"
     r"|claude_rules)\.py$|^config/mcp/tools/|(^|/)mcp\.json$|^plugins/tasks/lib/(mcp_servers|turn|plan_mode)\.py$"
     r"|^config/quickshell/ClaudeAccess|^config/hypr/scripts/(ask-claude\.d/|terminal-or-claude$|claude-setup$)"),
    ("passwords",
     ("password", "passwd", "secret", "secrets", "keyring", "credential", "credentials", "signin", "pam"),
     r"^plugins/1password/|^config/hypr/scripts/webapp_passwords\.py$"),
    ("the lock",
     ("lock", "relock", "hyprlock", "lid", "hypridle", "idle"),
     r"^config/greeter/"),
    ("install or update",
     ("install",),
     r"^(bootstrap|link|setup-[^/]*)\.sh$|^install\.d/|^packages[^/]*\.txt$|^bin/nightdrive\.d/(update|channel|repos)"
     r"|^config/systemd/user/nightdrive-update|^config/hypr/scripts/(release[^/]*|software-apply)$"),
)


def git(root, *args):
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    return r.returncode, r.stdout


def name_parts(path):
    """A file name's parts, lower case: EventDelete.qml → event delete qml, files_move.py → files move py."""
    name = os.path.basename(path)
    return [p.lower() for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)]


def risk(path):
    """What makes this path risky, or None."""
    if NOT_CODE.search(path):
        return None
    parts = name_parts(path)
    for what, words, pattern in RISKS:
        if any(p[len(w):] in ENDINGS for p in parts for w in words if p.startswith(w)) or re.search(pattern, path):
            return what
    return None


def is_binary(full):
    try:
        with open(full, "rb") as fh:
            return b"\0" in fh.read(8000)
    except OSError:
        return True


def review(root, base):
    """{needed, lines, risks: [(what, path)…], new: [untracked files], line}. Deleted files count; renames as a
    delete and an add, so a moved test is still a test."""
    if base is None or git(root, "rev-parse", "--verify", "--quiet", base + "^{commit}")[0]:
        return {"needed": None, "lines": 0, "risks": [], "new": [],
                "line": f"review: unknown (no commit {base}): judge it yourself by REVIEW.md"}
    lines, paths = 0, set()
    # -z: a name with other than ASCII would come quoted ("s\303\244ve.py") and match nothing
    for row in git(root, "diff", "--numstat", "--no-renames", "-z", base, "--")[1].split("\0"):
        added, removed, path = (row.split("\t", 2) + ["", ""])[:3]
        if not path:
            continue
        paths.add(path)
        if added.isdigit() and removed.isdigit() and not NOT_CODE.search(path):
            lines += int(added) + int(removed)
    new = sorted(f for f in git(root, "ls-files", "--others", "--exclude-standard", "-z")[1].split("\0")
                 if f and os.path.isfile(os.path.join(root, f)) and not os.path.islink(os.path.join(root, f)))
    for f in new:
        paths.add(f)
        if not NOT_CODE.search(f) and not is_binary(os.path.join(root, f)):
            with open(os.path.join(root, f), "rb") as fh:
                lines += fh.read().count(b"\n")
    risks, seen = [], set()
    for f in sorted(paths):
        what = risk(f)
        if what and what not in seen:
            seen.add(what)
            risks.append((what, f))
    why = ([f"{lines} lines of code (over {REVIEW_LINES})"] if lines > REVIEW_LINES else []) + \
          [f"{what}: {path}" for what, path in risks]
    # On dev the base is HEAD: only what isn't committed yet counts, and a session's own commits there are left out
    head = git(root, "rev-parse", "HEAD")[1].strip()
    on_dev = git(root, "branch", "--show-current")[1].strip() == "dev"
    only = " uncommitted" if on_dev and git(root, "rev-parse", base)[1].strip() == head else ""
    if why:
        diff = f"`git diff {base[:12]}`" + (f" and the new files {', '.join(new)}" if new else "")
        line = f"review: needed ({'; '.join(why)}): a new agent reads {diff} before landing, see REVIEW.md"
    else:
        line = (f"review: not needed ({lines}{only} lines of code, no risky paths), unless the change is risky in a "
                "way its paths don't tell")
        if only:
            line += "; on dev give --base the commit you started from to count your commits too"
    return {"needed": bool(why), "lines": lines, "risks": risks, "new": new, "line": line}
