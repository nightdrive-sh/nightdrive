"""Where a library's cloud can be: the remotes rclone has, and a new one for a Hetzner Storage Box, made from its user name and
password as `rclone config` would, but tried before it is kept."""
import configparser
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from . import Stop, conf, remote

HOST = "{}.your-storagebox.de"
PORT = 23                   # SSH, by which the box counts checksums itself; 22 is files alone
# The key every Storage Box has, from https://docs.hetzner.com/storage/storage-box/general (SSH host keys)
KEY = "SHA256:XqONwb1S0zuj5A1CDxpOSuD2hnAArV1A3wKY7Z3sdgM"
CLOSED = "{} doesn't answer on port {}. In Hetzner Console, are SSH support and External Reachability on in the box's settings?"
TRY = "ndphotostry"         # the remote's name for as long as it is tried, in the environment alone


def _run(*args, given=None, env=None, limit=40):
    if not shutil.which(args[0]):
        raise Stop("setup", "Photos Cloud needs rclone: sudo dnf install rclone" if args[0] == "rclone" else f"{args[0]} is missing.")
    try:
        return subprocess.run(args, input=given, stdin=None if given is not None else subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=limit, env={**remote.env(), **(env or {})})
    except subprocess.TimeoutExpired:
        raise Stop("unreachable", f"{args[0]} didn't answer in time.") from None


def _rclone(*args, **more):
    r = _run("rclone", *args, "--ask-password=false", **more)
    if r.returncode:
        raise Stop("setup", f"rclone: {remote.said(r.stderr)}")
    return r.stdout


def listed():
    """{rclone: whether it is installed, remotes: [{name, type}]}"""
    if not shutil.which("rclone"):
        return {"rclone": False, "remotes": []}
    got = json.loads(_rclone("listremotes", "--json") or "[]")
    return {"rclone": True, "remotes": [{"name": r["name"].rstrip(":"), "type": r.get("type", "")} for r in got or []]}


def kind(spec):
    """What a remote is, for people: "storagebox", else rclone's type of it, "" when that can't be told. Read from rclone's own file, as
    this is asked at each status; nothing depends on it but words"""
    file = Path(os.environ.get("RCLONE_CONFIG") or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "rclone/rclone.conf")
    got = configparser.RawConfigParser(strict=False)
    try:
        got.read_string(file.read_text())
        section = got[spec.partition(":")[0]]
    except (OSError, ValueError, KeyError, configparser.Error):
        return ""
    return "storagebox" if section.get("host", "").endswith(HOST[2:]) else section.get("type", "")


def hosts():
    return conf.file().with_name("photos-cloud-hosts")


def storage_box(user, password, host=None):
    """A new remote for it: {remote}. host: another SSH server than the box of that name, HOST or HOST:PORT"""
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,63}", user):
        raise Stop("setup", "The user name is the box's, as u123456, or a sub-account's, as u123456-sub1.")
    if not password or "\n" in password:
        raise Stop("setup", "Its password is needed.")
    name, _, port = (host or HOST.format(user.lower())).partition(":")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", name) or port and not re.fullmatch(r"\d{1,5}", port):
        raise Stop("setup", f"{host} isn't a server's name.")
    port = port or str(PORT)
    _known(name, port, None if host else KEY)
    options = {"type": "sftp", "host": name, "port": port, "user": user, "known_hosts_file": str(hosts()),
               "host_key_algorithms": "ssh-ed25519",
               # On stdin: another user of this computer sees a command's arguments
               "pass": _rclone("obscure", "-", given=f"{password}\n").strip()}
    _tried(options, name, port)
    return {"remote": _kept("storagebox", options)}


def _known(name, port, key):
    """The server's key in a file of Photos Cloud's own, by which rclone knows the server each time: without one it gives the
    password to whoever answers. key: the only one it may be; without one, the first seen"""
    line = next((x for x in _run("ssh-keyscan", "-T", "10", "-p", port, "-t", "ed25519", name).stdout.splitlines()
                 if x and not x.startswith("#")), None)
    if not line:
        raise Stop("unreachable", CLOSED.format(name, port))
    got = _run("ssh-keygen", "-l", "-f", "-", given=f"{line}\n").stdout.split()
    if key and (len(got) < 2 or got[1] != key):
        raise Stop("setup", f"{name} answers with a key that isn't a Storage Box's, so the password wasn't sent to it.")
    file = hosts()
    try:
        old = file.read_text().splitlines()
    except FileNotFoundError:
        old = []
    who = line.split()[0]
    if any(x.split()[:1] == [who] and x != line for x in old):
        raise Stop("setup", f"{name} has another key than before, so the password wasn't sent to it. If the server was changed, "
                   f"remove its line from {file}.")
    if line not in old:
        _write(file, "".join(f"{x}\n" for x in (*old, line)))


def _tried(options, name, port):
    env = {f"RCLONE_CONFIG_{TRY.upper()}_{k.upper()}": v for k, v in options.items()}
    r = _run("rclone", "lsjson", "--dirs-only", "--contimeout=10s", "--timeout=20s", "--low-level-retries=1", "--retries=1",
             "--ask-password=false", f"{TRY}:", env=env)
    if r.returncode:
        why = remote.said(r.stderr)
        if "unable to authenticate" in why:
            raise Stop("setup", "The user name or the password isn't right.")
        raise Stop("unreachable", CLOSED.format(name, port) if re.search(r"refused|timeout|no such host|no route", why) else why)


def _kept(name, options):
    """In rclone's own settings, under a name that isn't taken: the remote as NAME:. One made here before for the same box gets
    the password, so trying again leaves no second one"""
    file = Path(os.path.realpath(_rclone("config", "file").strip().splitlines()[-1]))
    try:
        old = file.read_text()
    except FileNotFoundError:
        old = ""
    if "RCLONE_ENCRYPT_V" in old:
        raise Stop("setup", f"rclone's settings ({file}) are encrypted, so a remote can be added only with rclone config.")
    for m in re.finditer(r"^\[(.+?)\]\n((?:(?!\s*\[).*\n?)*)", old, re.M):
        has = dict(re.split(r"\s*=\s*", x.strip(), maxsplit=1) for x in m[2].splitlines() if "=" in x)
        # rclone adds what it finds out of the server (shell_type, md5sum_command)
        if "pass" in has and all(has.get(k) == v for k, v in options.items() if k != "pass"):
            section = re.sub(r"^\s*pass\s*=.*$", lambda _: f"pass = {options['pass']}", m[0], flags=re.M)
            _write(file, old[:m.start()] + section + old[m.end():])
            return f"{m[1]}:"
    taken, n = {m.lower() for m in re.findall(r"^\s*\[(.+?)\]", old, re.M)}, 1
    while (one := name if n == 1 else f"{name}{n}") in taken:
        n += 1
    section = f"[{one}]\n" + "".join(f"{k} = {v}\n" for k, v in options.items())
    _write(file, f"{old.rstrip()}\n\n{section}" if old.strip() else section)
    return f"{one}:"


def _write(file, text):
    """Whole or not at all; a new one for the user alone, as rclone makes it, for it has passwords"""
    file.parent.mkdir(parents=True, exist_ok=True)
    fd, part = tempfile.mkstemp(dir=file.parent, prefix=f".{file.name}-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if file.exists():
            os.chmod(part, stat.S_IMODE(file.stat().st_mode))
        os.replace(part, file)
    except BaseException:
        os.unlink(part)
        raise
