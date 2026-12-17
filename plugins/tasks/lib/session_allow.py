"""Allow for this session (#4956): a permission card's third answer, which lets the same kind of call through for the
rest of the task's session without asking again; anything of another kind still asks. As Claude Code's own "Don't ask
again", never everything (no bypass mode).

- **The kind** is worked out when the card is made (permit.py writes it in the ask as `session`, so the card says what
  it would allow): a command by its program and subcommand (`~/.local/bin/tasks edit …`), a file tool by the file's
  folder, a fetch by its site, any other tool by its name. A command that isn't one plain command (an operator, an
  expansion), or one that runs whatever it is given (a shell, an interpreter, sudo), is allowed only as written: a
  prefix of `python3` would allow any program. AskUserQuestion and ExitPlanMode have none: they ask a choice.
- **Claude Code's own rule** goes with the answer (updatedPermissions, destination session): the rest of the turn's
  process doesn't ask at all, and nothing is written to a settings file.
- **The session's later turns** each start their own Claude Code process, which doesn't keep a session's rules, so the
  kind is also kept in the runs folder (SID.allowed.json) and permit.py allows a call that matches one there without a
  card. Matched here, plainly: a prefix only against one plain command's words, so `tasks edit 1 && rm x` asks.

Standard library only, as permit.py: it runs with the user manager's environment.
"""

import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from plan_mode import shell_words

# Programs that run what they are given: a prefix of theirs would allow anything, so only the command as written
RUNS_ANYTHING = frozenset((
    "sh", "bash", "zsh", "dash", "fish", "ksh", "env", "sudo", "doas", "su", "pkexec", "xargs", "eval", "exec",
    "command", "builtin", "nohup", "nice", "ionice", "timeout", "time", "watch", "setsid", "systemd-run", "flatpak-spawn",
    "python", "python3", "node", "deno", "bun", "perl", "ruby", "php", "lua", "awk", "gawk", "ssh", "toolbox",
    "distrobox", "podman", "docker", "find", "parallel", "script", "stdbuf", "chroot", "nsenter", "unshare", "run0",
    "uv", "uvx", "npx", "pnpx", "pypy", "pypy3", "busybox", "osascript", "tclsh", "R", "Rscript", "julia",
    "make", "gmake", "just", "ninja",           # a target runs its recipe, and VAR=… on the line changes it
))
# Programs whose options or script run commands (sed's e, git -c alias.x=!…, tar --to-command, a Makefile): a prefix
# of the program alone would allow those too, so they get one only with their subcommand, or are allowed as written
RUNS_BY_OPTION = frozenset((
    "sed", "git", "tar", "rsync", "cmake", "meson", "npm", "pnpm", "yarn", "cargo",
    "go", "gradle", "mvn", "hyprctl", "qs", "systemctl", "dbus-send", "gdbus", "busctl", "less", "more", "man", "vi",
    "vim", "nvim", "emacs", "nano", "gdb", "zip", "curl", "wget", "scp", "sftp", "dd", "crontab", "at", "tmux",
    "screen", "xdg-open", "gio", "nightdrive", "tasks", "claude",
))
# Subcommands that run what they are given: a prefix of theirs would allow anything as well
RUNS_SUBCOMMAND = frozenset((
    ("npm", "run"), ("npm", "exec"), ("pnpm", "run"), ("pnpm", "exec"), ("pnpm", "dlx"), ("yarn", "run"),
    ("yarn", "exec"), ("yarn", "dlx"), ("cargo", "run"), ("go", "run"), ("hyprctl", "dispatch"), ("hyprctl", "keyword"),
    ("git", "config"), ("git", "submodule"), ("git", "bisect"), ("git", "rebase"), ("git", "filter-branch"),
    ("systemctl", "edit"), ("flatpak", "run"), ("toolbox", "run"), ("gio", "launch"), ("nightdrive", "sandbox"),
    ("claude", "-p"),
))
VERSIONED = re.compile(r"[\d.-]+\Z")      # python3.12, node22: the program's name without its version
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# A second word taken as the program's subcommand (`git push`, `tasks edit`), not an argument (a path, a flag, a number)
SUBCOMMAND = re.compile(r"[a-z][a-z0-9_-]*\Z")
FILE_TOOLS = {"Edit": "Edit", "Write": "Edit", "MultiEdit": "Edit", "NotebookEdit": "Edit",
              "Read": "Read", "Grep": "Read", "Glob": "Read", "LS": "Read"}
PATH_KEYS = ("file_path", "notebook_path", "path")
NONE = ("AskUserQuestion", "ExitPlanMode", "EnterPlanMode")
SHOWN = 80              # characters of a command allowed as written, on the card's button line


def kind(tool, given, cwd=""):
    """What Allow for this session would allow: {tool, kind (prefix, exact, dir, domain, any), value, label, rule
    (Claude Code's, as toolName and ruleContent)}, or None when the call has no such answer"""
    if not tool or tool in NONE or not isinstance(given, dict):
        return None
    if tool == "Bash":
        return _command(str(given.get("command") or "").strip())
    if tool in FILE_TOOLS:
        return _folder(FILE_TOOLS[tool], given, cwd)
    if tool == "WebFetch":
        h = _host(given.get("url"))
        return _out(tool, "domain", h, f"{tool}: {h}", f"domain:{h}") if h else None
    return _out(tool, "any", "", f"{tool}: every call", None)


def _out(tool, k, value, label, content):
    rule = {"toolName": tool}
    if content is not None:
        rule["ruleContent"] = content
    return {"tool": tool, "kind": k, "value": value, "label": label, "rule": rule}


def _host(url):
    try:
        u = urlsplit(str(url or ""))
        return (u.hostname or "").lower() if u.scheme in ("http", "https") else ""
    except ValueError:
        return ""


def _prefix(words):
    """The words a prefix kind takes, or None when the command is allowed only as written"""
    if not words or ASSIGNMENT.match(words[0]):          # VAR=x python3 …: the program is the second word
        return None
    name = Path(words[0]).name
    if name in RUNS_ANYTHING or VERSIONED.sub("", name) in RUNS_ANYTHING:
        return None
    if len(words) > 1 and SUBCOMMAND.match(words[1]):
        prefix = words[:2]
        if (name, words[1]) in RUNS_SUBCOMMAND:
            return None
    elif name in RUNS_BY_OPTION:
        return None
    else:
        prefix = words[:1]
    return prefix if all(SAFE_WORD.match(w) for w in prefix) else None


def _command(command):
    if not command:
        return None
    prefix = _prefix(shell_words(command))
    if prefix:
        p = " ".join(prefix)
        return _out("Bash", "prefix", p, f"Bash: {p} …", f"{p}:*")
    shown = command if len(command) <= SHOWN else command[:SHOWN - 1] + "…"
    # No Claude Code rule: it reads a * in one as a wildcard (rm -rf build/* would allow rm -rf build/ ~). The
    # session's file matches it as written, for this turn's later calls too
    out = _out("Bash", "exact", command, f"Bash: {shown} (only as written)", command)
    out["rule"] = None
    return out


# A prefix word as Claude Code's rule writes it back: nothing its rule parser or a shell would read otherwise
SAFE_WORD = re.compile(r"[\w./~+@%,=-]+\Z")


def _folder(tool, given, cwd):
    """The folder a file call works in, the call's real path (links followed); None where a folder would allow too
    much: the home folder or above it, /tmp, or a hidden folder (~/.config: a unit, .bashrc, .ssh run things)"""
    pattern = str(given.get("pattern") or "")
    if given.get("pattern") is not None and tool == "Read" and (pattern.startswith(("/", "~")) or ".." in pattern):
        return None                     # Glob's own path in its pattern: not the folder's
    path = next((str(given[k]) for k in PATH_KEYS if isinstance(given.get(k), str) and given[k]), "")
    if not path and (tool == "Edit" or not cwd):
        return None
    full = os.path.realpath(os.path.join(cwd or "/", os.path.expanduser(path or ".")))
    # A file's own folder; Grep's and Glob's path (or none: the session's folder) is a folder already
    folder = full if not given.get("file_path") and not given.get("notebook_path") else os.path.dirname(full)
    if not _narrow(folder):
        return None
    # "//" + an absolute path: Claude Code reads a single / as the project's root
    return _out(tool, "dir", folder, f"{tool}: {folder}/…", "/" + folder + "/**")


def _narrow(folder):
    home = os.path.realpath(os.path.expanduser("~"))
    if not folder.startswith("/") or _inside(home, folder) or folder in ("/tmp", "/var/tmp", "/dev/shm"):
        return False
    return not any(part.startswith(".") for part in Path(folder).parts)


def _inside(path, folder):
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:
        return False


def matches(k, tool, given, cwd=""):
    """Whether a call is of kind k (one kept in the session's file)"""
    if not isinstance(k, dict) or not isinstance(given, dict):
        return False
    if FILE_TOOLS.get(tool, tool) != k.get("tool"):
        return False
    what, value = k.get("kind"), k.get("value") or ""
    if what == "any":
        return True
    if what == "exact":
        return str(given.get("command") or "").strip() == value
    if what == "prefix":
        words = shell_words(str(given.get("command") or ""))
        want = value.split(" ")
        return bool(words) and words[:len(want)] == want
    if what == "domain":
        mine = kind(tool, given, cwd)
        return bool(mine) and mine["kind"] == "domain" and mine["value"] == value
    if what == "dir":
        mine = kind(tool, given, cwd)
        return bool(mine and mine["kind"] == "dir" and value) and _inside(mine["value"], value)
    return False


def kept(path):
    """The kinds allowed in this session so far"""
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [k for k in got if isinstance(k, dict)] if isinstance(got, list) else []


def keep(path, k):
    """Adds kind k to the session's file (whole or not at all: permit.py reads it on every ask)"""
    path = Path(path)
    now = kept(path)
    entry = {key: k[key] for key in ("tool", "kind", "value", "label")}
    if entry in now:
        return
    tmp = path.with_suffix(".allowed.tmp")
    tmp.write_text(json.dumps(now + [entry], ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def allowed(path, tool, given, cwd=""):
    """The kept kind this call is of, or None"""
    return next((k for k in kept(path) if matches(k, tool, given, cwd)), None)


def update(k):
    """Claude Code's answer part: the rule for the rest of this process, kept in the session, not in a settings file"""
    return [{"type": "addRules", "rules": [k["rule"]], "behavior": "allow", "destination": "session"}] \
        if k.get("rule") else []
