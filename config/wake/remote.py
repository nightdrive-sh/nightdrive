"""ssh for `nightdrive wake` (#4826): reading a machine's network while it is on, and running the helper's send.

Always BatchMode: a password or a new host key would wait for an answer no one sees (Claude's tool, a button), so it
fails instead and the error says to ssh there once by hand. The host goes after `--` and is a checked name, so it
never reads as an option.
"""
import subprocess

CONNECT_TIMEOUT = 10   # s for ssh to reach the host
RUN_TIMEOUT = 30       # s for the whole command there


class RemoteError(Exception):
    pass


def _ssh(host, command, stdin=None, timeout=RUN_TIMEOUT):
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={CONNECT_TIMEOUT}", "--", host, command]
    try:
        return subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise RemoteError("ssh isn't installed") from None
    except subprocess.TimeoutExpired:
        raise RemoteError(f"{host} didn't answer over ssh in {timeout} s") from None


def run(host, command, stdin=None, what="it"):
    """command's output on host; RemoteError saying why when ssh or the command fails."""
    p = _ssh(host, command, stdin)
    if p.returncode == 255:
        last = (p.stderr.strip().splitlines() or ["no answer"])[-1]
        raise RemoteError(f"ssh {host} failed: {last}. Try `ssh {host}` once by hand (a key, the host's fingerprint).")
    if p.returncode == 127:
        raise RemoteError(f"{host} can't run {what}: it isn't installed there")
    if p.returncode != 0:
        last = (p.stderr.strip().splitlines() or [f"exit {p.returncode}"])[-1]
        raise RemoteError(f"{what} failed on {host}: {last}")
    return p.stdout


def target(name):
    """(host, port) that `ssh NAME` connects to, from ssh's own config (a Host alias, its HostName and Port), so the
    wait for a woken machine knocks where ssh would. (name, 22) when ssh can't say."""
    try:
        p = subprocess.run(["ssh", "-G", "--", name], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return name, 22
    host, port = name, 22
    for line in p.stdout.splitlines():
        key, _, val = line.partition(" ")
        if key == "hostname" and val:
            host = val
        elif key == "port" and val.isdigit():
            port = int(val)
    return host, port
