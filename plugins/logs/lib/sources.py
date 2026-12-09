"""Logs' sources: what the sidebar lists and `logs sources` prints, and the user's own files.

  journal:UNIT          a user unit; Nightdrive's own (nightdrive-*) first, in their own group
  journal:user          every user unit at once
  journal:system[:UNIT] the system journal, or one of its units
  file:PATH             a log file, or a glob whose newest match is read (a daily log)
  signals[:PATTERN]     the signal bus
  docker:NAME, podman:NAME  a container (containers.py)
  ssh:HOST:journal:…, ssh:HOST:file:PATH   another computer's, read over ssh (remote.py)

A web server's logs (Apache, nginx, PHP-FPM) are found by themselves in WEB_DIRS, with their units in the system
journal (group Web). Fedora keeps /var/log/httpd root's alone: its main log is listed anyway, "denied", and reading it
says how to let the user in (filelog.denied_hint).

Files come from DISCOVER (Laravel's storage/logs under ~/Projects) and from what the user added (`logs add`), kept in
~/.config/nightdrive/logs.json as {"files": [path or glob, …], "remote": [ssh:… id, …]}: per machine, never synced. A daily log's files
(laravel-2026-12-05.log …) are one source, their glob.
"""
import contextlib
import fcntl
import glob
import json
import os
import re

import filelog
import remote

DISCOVER = ("~/Projects/*/storage/logs/*.log",)   # where log files are found without being added
# A web server's log folder → its name, and the log listed when the folder can't be read (whose files aren't known)
WEB_DIRS = (("/var/log/httpd", "Apache", "error_log"), ("/var/log/apache2", "Apache", "error.log"),
            ("/var/log/nginx", "nginx", "error.log"), ("/var/log/php-fpm", "PHP-FPM", "error.log"))
WEB_UNITS = (("httpd.service", "Apache"), ("apache2.service", "Apache"), ("nginx.service", "nginx"),
             ("php-fpm.service", "PHP-FPM"))
UNIT_DIRS = ("/etc/systemd/system", "/usr/lib/systemd/system", "/lib/systemd/system")
CURRENT_LOG = re.compile(r"^[\w.-]*(_log|\.log)$")    # error_log, access.log; not error_log-20261206, error.log.1.gz
OWN_PREFIX = "nightdrive-"
DAILY = re.compile(r"^(.*)-\d{4}-\d\d-\d\d(\.log)$")
KINDS = ("journal", "file", "signals", "docker", "podman", "ssh")


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "nightdrive", "logs.json")


def load_all(strict=False):
    """logs.json as a dict, {} when there is none. One that can't be read is {} too for a reader, but strict (a
    change about to be written) raises ValueError: written over, the user's sources would be gone (#4805)"""
    try:
        with open(config_path()) as f:
            got = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        if strict:
            raise ValueError(f"{config_path()} can't be read ({e}): fix or remove it, nothing was changed") from None
        return {}
    if not isinstance(got, dict):
        if strict:
            raise ValueError(f"{config_path()} isn't a JSON object: fix or remove it, nothing was changed")
        return {}
    return got


def items_of(got, key):
    items = got.get(key, [])
    return [p for p in items if isinstance(p, str) and p] if isinstance(items, list) else []


def load(key="files"):
    """One of logs.json's lists: files, remote, alerts"""
    return items_of(load_all(), key)


@contextlib.contextmanager
def locked():
    """One writer at a time (logs add and logs alert add at once): each reads what the other wrote"""
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def edit(key, change):
    """One list of logs.json changed, the others kept: change(items) → (the new items or None to keep them, what
    edit returns). Under the lock, read strictly (load_all)"""
    with locked():
        got = load_all(strict=True)
        items, result = change(items_of(got, key))
        if items is not None:
            got[key] = items
            path = config_path()
            tmp = path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(got, f, indent=2)
                f.write("\n")
            os.replace(tmp, path)   # whole or not at all: the window reads it while it may be written
        return result


def save(items, key="files"):
    """One list into logs.json, the others kept"""
    edit(key, lambda _: (items, None))


def tidy(path):
    """A path as kept: ~ for the home, absolute otherwise (a glob stays a glob)"""
    full = os.path.abspath(os.path.expanduser(path))
    home = os.path.expanduser("~")
    return "~" + full[len(home):] if full == home or full.startswith(home + os.sep) else full


def add(path):
    """Adds a file or glob, or a remote source (ssh:…) → (its kept form, whether it was new); ValueError when a file
    matches none, or a remote source isn't one"""
    if path.startswith("ssh:"):
        kept = remote.canonical(path)
        return edit("remote", lambda added: (None, (kept, False)) if kept in added else (added + [kept], (kept, True)))
    kept = tidy(path)
    full = os.path.expanduser(kept)
    if not (glob.glob(full) if filelog.is_glob(full) else os.path.isfile(full)):
        raise ValueError(f"{path}: no such file")
    return edit("files", lambda files: (None, (kept, False)) if kept in files else (files + [kept], (kept, True)))


def remove(path):
    """Takes a file or glob out of the added ones (by its path or its source id), or a remote source → whether it was
    there"""
    if path.startswith("ssh:"):
        try:
            kept = remote.canonical(path)
        except ValueError:
            return False
        return edit("remote", lambda added: ([p for p in added if p != kept], True) if kept in added else (None, False))
    kept = tidy(path[len("file:"):] if path.startswith("file:") else path)
    return edit("files", lambda files: ([p for p in files if p != kept], True) if kept in files else (None, False))


def title_of(path):
    """A file's name in the list: Laravel's under its project (dashboard · laravel.log), else its path with ~"""
    parts = path.split(os.sep)
    name = parts[-1].replace("*", "…")
    if len(parts) >= 4 and parts[-3:-1] == ["storage", "logs"]:
        return f"{parts[-4]} · {name}"
    return tidy(path).replace("*", "…")


def collapse(paths):
    """Files → the patterns shown: a daily log's files become one glob (laravel-*.log), the rest stay as they are"""
    out = []
    for p in sorted(set(paths)):
        m = DAILY.match(os.path.basename(p))
        # The folder escaped: [x] in it is a name, not a set (#4804)
        pat = os.path.join(glob.escape(os.path.dirname(p)), m.group(1) + "-*" + m.group(2)) if m else p
        if pat not in out:
            out.append(pat)
    return out


def file_sources(added=None, discover=DISCOVER):
    """The files' sources: discovered ones, then the user's. A row the user added has "added": the path or glob they
    gave, which `logs remove` takes (a discovered file they also added has it too)."""
    added = load() if added is None else added
    rows, by_path = [], {}
    for pattern, mine in [(p, False) for p in discover] + [(p, True) for p in added]:
        full = os.path.expanduser(pattern)
        found = [f for f in glob.glob(full) if os.path.isfile(f)] if filelog.is_glob(full) else [full]
        for path in collapse(found):
            row = by_path.get(path)
            if row is None:
                row = by_path[path] = {"id": "file:" + tidy(path), "title": title_of(path), "group": "Files",
                                       "path": tidy(path), "added": None,
                                       "missing": not glob.has_magic(path) and not os.path.isfile(path)}
                rows.append(row)
            if mine and not row["added"]:
                row["added"] = pattern
    return rows


def web_sources(dirs=WEB_DIRS, units=WEB_UNITS, unit_dirs=UNIT_DIRS):
    """The web servers' logs here: each server's unit (in the system journal), then its current log files. A folder
    that can't be read lists its main log, denied"""
    rows, seen = [], set()
    for unit, name in units:
        if any(os.path.isfile(os.path.join(d, unit)) for d in unit_dirs):
            rows.append({"id": "journal:system:" + unit, "title": f"{name} service", "group": "Web"})
    for folder, name, main in dirs:
        if not os.path.isdir(folder) or folder in seen:
            continue
        seen.add(folder)
        try:
            files = sorted(f for f in os.listdir(folder) if CURRENT_LOG.match(f)
                           and os.path.isfile(os.path.join(folder, f)))
            denied = False
        except PermissionError:
            files, denied = [main], True
        except OSError:
            continue
        for f in files:
            path = os.path.join(folder, f)
            rows.append({"id": "file:" + path, "title": f"{name} · {f}", "group": "Web", "path": path,
                         "denied": denied or not os.access(path, os.R_OK)})
    return rows


def remote_sources(added=None):
    """The user's remote sources, as added (nothing is asked of the other computer to list them)"""
    rows = []
    for source in load("remote") if added is None else added:
        try:
            rows.append({"id": remote.canonical(source), "title": remote.title_of(source), "group": "Remote",
                         "added": source})
        except ValueError:
            continue
    return rows


def journal_sources(user_units, system=True):
    own = [u for u in user_units if u.startswith(OWN_PREFIX)]
    other = [u for u in user_units if not u.startswith(OWN_PREFIX)]
    rows = [{"id": "journal:" + u, "title": u, "group": "Nightdrive"} for u in own]
    rows.append({"id": "journal:user", "title": "All user units", "group": "Journal"})
    rows += [{"id": "journal:" + u, "title": u, "group": "Journal"} for u in other]
    if system:
        rows.append({"id": "journal:system", "title": "System", "group": "System"})
    return rows


def listing(user_units, added=None, discover=DISCOVER, containers=(), remotes=None, web=None):
    """Every source, in the sidebar's order: Nightdrive's units, the journal, System, Signals, Files, Web, Containers
    (containers.container_sources()), Remote"""
    rows = journal_sources(user_units)
    rows.append({"id": "signals", "title": "Signals", "group": "Signals"})
    rows += file_sources(added, discover)
    rows += web_sources() if web is None else web
    rows += list(containers)
    rows += remote_sources(remotes)
    for r in rows:
        r["kind"] = r["id"].split(":", 1)[0]
    return rows


def kind_of(source):
    """A source id's kind, or ValueError for one Logs doesn't know"""
    kind = source.split(":", 1)[0]
    if kind == "ssh":
        remote.split(source)
    elif kind not in KINDS or (kind in ("file", "docker", "podman") and not source[len(kind) + 1:]):
        raise ValueError(f"{source}: not a source (journal:UNIT, journal:system, file:PATH, signals, docker:NAME, "
                         "podman:NAME, ssh:HOST:…)")
    return kind
