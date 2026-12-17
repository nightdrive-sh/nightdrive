#!/usr/bin/env python3
"""restic, run for `nightdrive backup` (docs/backup.md): the repository and its password from backup.conf, and the
answer to "is the repository there at all?" before a run, so a laptop away from the network isn't an error."""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import threading
from pathlib import Path
from urllib.parse import urlparse

# Seconds to wait for the repository's host before calling it out of reach
CONNECT_TIMEOUT = 10
# Not ours to back up, whatever the excludes file says: restic's own lock-free cache, other disks and network mounts
# (--one-file-system: a mounted Storage Box would otherwise go into its own backup), and folders marked CACHEDIR.TAG
BACKUP_FLAGS = ["--one-file-system", "--exclude-caches"]
# This machine's own id: two fresh installs are both "fedora", and may share a repository
MACHINE_ID = "/etc/machine-id"
# restic's line for a source path that isn't there (it backs up the rest and exits 3)
# How many of the files it couldn't read keep their names: all are counted
UNREADABLE_MAX = 200
# restic's progress lines a second (RESTIC_PROGRESS_FPS): with --json it writes 60 otherwise
PROGRESS_FPS = "0.5"
MISSING = re.compile(r"^(.+) does not exist, skipping$")
# restic's exit codes (0.17 and newer; an older one's 1 gives its own error line)
NO_REPOSITORY, WRONG_PASSWORD = 10, 12
# What ssh itself says, as restic passes it on ("subprocess ssh: box@host: Permission denied (publickey)."): restic's own
# error line knows only that the connection closed. Not its warnings, which come on a connection that works too
SSH_SAID = re.compile(r"^subprocess ssh: (?!\*\*|Warning:)(.+?)\s*$", re.M)
NO_SESSION = "unable to start the sftp session"
# Seconds setup waits for the repository to open: with wrong S3 keys restic tries again for minutes without a word
OPEN_TIMEOUT = 60


class Missing(RuntimeError):
    """restic isn't installed."""


class Offline(RuntimeError):
    """The repository's host or disk isn't reachable now."""


def env(cfg):
    e = dict(os.environ, RESTIC_REPOSITORY=cfg["repository"], RESTIC_PASSWORD_COMMAND=cfg["password-cmd"])
    # A password left in the environment would win over the command and could open another repository by mistake
    e.pop("RESTIC_PASSWORD", None), e.pop("RESTIC_PASSWORD_FILE", None)
    if cfg.get("password"):     # asked once for many restics (trees.session)
        e.pop("RESTIC_PASSWORD_COMMAND")
        e["RESTIC_PASSWORD"] = cfg["password"]
    return e


def binary():
    path = shutil.which("restic")
    if not path:
        raise Missing("restic isn't installed: sudo dnf install restic")
    return path


def run(cfg, args, capture=True, check=True):
    """restic ARGS against the configured repository. Raises RuntimeError with restic's own last error line."""
    r = subprocess.run([binary()] + args, env=env(cfg), text=True, stdin=subprocess.DEVNULL,
                       capture_output=capture)
    if check and r.returncode:
        raise RuntimeError("restic %s: %s" % (args[0], last_error(r.stderr or "") or "exit %d" % r.returncode))
    return r


def last_error(stderr):
    """restic's own last error line. With --json, restic writes its errors to stderr as JSON lines: their message is
    taken, so the status, the notification and backup.failed get a sentence rather than the JSON."""
    lines = [error_text(ln.strip()) for ln in stderr.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if ln.startswith(("Fatal:", "error:", "Error:")) or "unable to" in ln:
            return ln
    return lines[-1] if lines else ""


def error_text(line):
    try:
        msg = json.loads(line)
    except ValueError:
        return line
    if not isinstance(msg, dict):
        return line
    err = msg.get("error")
    text = msg.get("message") or (err.get("message") if isinstance(err, dict) else err)
    return str(text) if text else line


def machine_tag():
    """A tag of this machine's own on each snapshot, so prune tells two machines of the same host name apart. A hash
    of /etc/machine-id (which isn't to be shown as it is), or None where there is none (a container)."""
    try:
        mid = open(MACHINE_ID).read().strip()
    except OSError:
        return None
    return "machine-" + hashlib.sha256(("nightdrive-backup:" + mid).encode()).hexdigest()[:12] if mid else None


def tags(tag):
    """The tags a backup gets: Nightdrive's and this machine's."""
    mt = machine_tag()
    return [tag, mt] if mt else [tag]


def why_not(cfg):
    """(kind, why the repository can't be opened, in a sentence); (None, None) when it can. kind: "none" (no
    repository there), "password", "timeout" or "other". restic's exit code tells a wrong password from no repository
    and from a server that turns us away: a new computer whose key the server doesn't know yet was told its password
    was wrong (#1614)."""
    try:
        r = subprocess.run([binary(), "cat", "config"], env=env(cfg), text=True, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=OPEN_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        err = e.stderr or b""       # bytes even with text=True
        last = last_error(err.decode(errors="replace") if isinstance(err, bytes) else err)
        return "timeout", "The repository didn't open in %d seconds%s" % (OPEN_TIMEOUT, ": " + last if last else ".")
    if not r.returncode:
        return None, None
    if r.returncode == NO_REPOSITORY:
        return "none", "There is no repository at %s." % cfg["repository"]
    if r.returncode == WRONG_PASSWORD:
        return "password", "That isn't the password of the repository at %s." % cfg["repository"]
    error = last_error(r.stderr) or "restic's exit code %d" % r.returncode
    if NO_SESSION not in error:
        return "other", "Can't open the repository: %s" % error
    said = SSH_SAID.findall(r.stderr)
    rest = cfg["repository"][len("sftp:"):]
    # sftp takes both of restic's forms: user@host, and sftp://user@host:port
    host = "sftp://" + urlparse("sftp:" + rest).netloc if rest.startswith("//") else rest.split(":", 1)[0]
    return "other", ("Can't open the repository: %s\nLog in to the server once by hand (sftp %s): that asks whether to "
                     "trust it, and shows whether it has this computer's SSH key." % (said[-1] if said else error, host))


def init(cfg):
    run(cfg, ["init"])


def streamed(cfg, args, on_line):
    """restic ARGS with each line of its output given to on_line as it comes. Returns (exit code, stderr)."""
    p = subprocess.Popen([binary()] + args, env=dict(env(cfg), RESTIC_PROGRESS_FPS=PROGRESS_FPS), text=True,
                         errors="replace", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = []
    # stderr in a thread of its own: thousands of unreadable files would fill its pipe and stop restic
    reader = threading.Thread(target=lambda: err.extend(p.stderr), daemon=True)
    reader.start()
    try:
        for line in p.stdout:
            on_line(line)
        code = p.wait()
    except BaseException:
        p.kill()
        p.wait()
        raise
    reader.join()
    p.stdout.close(), p.stderr.close()
    return code, "".join(err)


def backup(cfg, excludes, tag, progress=None):
    """One backup of the configured paths. Returns restic's summary: files_new, files_changed, data_added,
    total_files_processed, total_bytes_processed, total_duration, snapshot_id. Exit 3 (some files couldn't be read,
    a socket or a file removed mid-run, a path that isn't there) still made a snapshot, so it isn't a failure here:
    the files not read are counted in "unreadable", and the paths not there listed in "missing" (cli.py makes those
    an error). The names of the files not read are in "unreadable_files" ([{path, error}], UNREADABLE_MAX of them).
    restic 0.19 writes the errors to stderr, the summary to stdout: both are read. progress: called with each of
    restic's status messages as it runs ({percent_done, bytes_done, total_bytes…})."""
    args = ["backup", "--json", "--tag", ",".join(tags(tag)), "--exclude-file", str(excludes)] + BACKUP_FLAGS
    lines = []

    def on_line(line):
        # The status lines aren't kept: a first backup of hours has thousands
        if '"message_type":"status"' not in line:
            lines.append(line)
        elif progress:
            try:
                progress(json.loads(line))
            except ValueError:
                pass
    code, stderr = streamed(cfg, args + cfg["path"], on_line)
    summary, unreadable, files, missing, seen = None, 0, [], [], set()
    for line in lines + stderr.splitlines():
        gone = MISSING.match(line.strip())
        if gone:
            missing.append(gone.group(1))
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict):
            continue
        if msg.get("message_type") == "summary":
            summary = msg
        elif msg.get("message_type") == "error":
            # A folder it can't open gives two: from counting the files, and from backing them up
            if msg.get("item") and msg["item"] in seen:
                continue
            seen.add(msg.get("item"))
            unreadable += 1
            if len(files) < UNREADABLE_MAX and msg.get("item"):
                # "open /home/you/x: permission denied": the path is there already
                files.append({"path": msg["item"], "error": error_text(line.strip()).rpartition(": ")[2]})
    if code not in (0, 3) or not summary:
        raise RuntimeError("restic backup: %s" % (last_error(stderr) or "exit %d" % code))
    summary.update(unreadable=unreadable, unreadable_files=files, missing=missing)
    return summary


def unlock_stale(cfg):
    """Takes away the locks of restic runs that are gone (killed by systemctl stop, a power cut, a laptop shut
    mid-run): prune and check need the repository to themselves, and one such lock failed them every week after.
    Plain `restic unlock` takes only stale locks (this machine's with no process, or 30 minutes without a refresh),
    never a live run's."""
    run(cfg, ["unlock"], check=False)


def forget(cfg, tag):
    """Lets go of the snapshots the keep-* settings don't keep, and frees their space. Only this machine's host name's
    and only Nightdrive's (the tag), so snapshots made by hand are never pruned by it. The keep-* rules apply to each
    group of host, paths and tags apart: two machines of the same name (two fresh installs are both "fedora") differ
    in their machine tag, and a path added or removed starts a group of its own, so neither the other machine's
    snapshots nor the last ones with a folder since dropped are let go for the newer ones."""
    unlock_stale(cfg)
    keep = []
    for key in ("keep-daily", "keep-weekly", "keep-monthly", "keep-yearly"):
        keep += ["--" + key, str(cfg[key])]
    run(cfg, ["forget", "--host", socket.gethostname(), "--tag", tag, "--group-by", "host,paths,tags",
              "--prune"] + keep)


def check(cfg, subset):
    """The repository's structure, and SUBSET (e.g. "5%") of its data read back and verified."""
    unlock_stale(cfg)
    run(cfg, ["check", "--read-data-subset", subset])


def size(cfg):
    """The bytes the repository takes where it is (every computer's that shares it)."""
    return json.loads(run(cfg, ["stats", "--mode", "raw-data", "--json"]).stdout)["total_size"]


def snapshots(cfg, *filters):
    return json.loads(run(cfg, ["snapshots", "--json"] + list(filters)).stdout or "[]")


def latest_own(cfg, tag):
    """The id of this machine's latest Nightdrive snapshot, or None. Those with its machine tag first; without any (a
    reinstall has a new machine id, snapshots from before the tag), its host name's."""
    snaps = snapshots(cfg, "--host", socket.gethostname(), "--tag", tag)
    mt = machine_tag()
    own = [s for s in snaps if mt and mt in (s.get("tags") or [])] or snaps
    return max(own, key=lambda s: s["time"])["id"] if own else None


def reachable(cfg, timeout=CONNECT_TIMEOUT, setup=False):
    """Raises Offline when the repository can't be reached now: its host doesn't answer, or its folder's disk isn't
    there. Backends this can't tell about (rclone:) are left for restic to find out. A local repository is out of
    reach when its own folder has no config file (a disk mounted at /run/media/USER/Disk leaves that folder behind
    when it is unplugged); only for setup, which makes it, its parent folder is enough."""
    repo = cfg["repository"]
    kind, _, rest = repo.partition(":")
    if kind == "sftp":
        host, port = ssh_target(rest)
        if host:
            connect(host, port, timeout)
    elif kind in ("rest", "s3", "b2", "azure", "gs", "swift"):
        u = urlparse(rest) if "://" in rest else None
        if u and u.hostname:
            # rest:http://host/ without a port is port 80: 443 there told a server that answers Offline
            connect(u.hostname, u.port or (80 if u.scheme == "http" else 443), timeout)
    elif kind == "rclone":
        return
    else:
        path = Path(repo[len("local:"):] if kind == "local" else repo).expanduser()
        if setup:
            if not path.parent.is_dir():
                raise Offline("%s isn't there (a disk not mounted?)" % path.parent)
        elif not (path / "config").is_file():
            raise Offline("%s isn't there (a disk not mounted?)" % path)


def ssh_target(rest):
    """(host, port) of sftp:[user@]host:/path or sftp://[user@]host[:port]/path, resolved through ~/.ssh/config as
    ssh would (`ssh -G`): an alias such as backup-server has its HostName and Port there. (None, None) when ssh goes
    through a ProxyJump or ProxyCommand: the host may be reachable only through it, so restic finds out, rather than
    a direct connection that fails calling it Offline every time (and stale after 3 days)."""
    if rest.startswith("//"):
        u = urlparse("sftp:" + rest)
        alias, port = u.hostname, u.port
    else:
        alias, port = rest.split(":", 1)[0].rsplit("@", 1)[-1], None
    host = alias
    try:
        out = subprocess.run(["ssh", "-G", alias], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            k, _, v = line.partition(" ")
            if k == "hostname":
                host = v
            elif k == "port" and not port:
                port = int(v)
            elif k in ("proxyjump", "proxycommand") and v and v != "none":
                return None, None
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return host, port or 22


def connect(host, port, timeout):
    try:
        socket.create_connection((host, port), timeout).close()
    except OSError as e:
        raise Offline("%s:%s out of reach (%s)" % (host, port, e.strerror or e)) from None
