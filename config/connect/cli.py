#!/usr/bin/python3
"""nightdrive connect: another Nightdrive computer's own screen in a window here, over ssh (#5057, #3467; docs/commands.md
› Network).

  connect NAME [--output SCREEN] [--wake] [--json]
                 its focused screen (or SCREEN) in TigerVNC's window, in a few seconds and without a password: ssh logs
                 in, wayvnc shares the screen there on a Unix socket and ssh carries it here. Closing the window, Ctrl+C,
                 a lost network or either computer going to sleep ends the share on both sides. A computer that doesn't
                 answer but `nightdrive wake` knows is woken (asked first; --wake: without asking).
                 --json: {name, output, outputs, locked, woke, ended} once it ends. Exit 0 ended, 1 an error.
  connect [--json]
                 your computers in Tailscale and those `nightdrive wake` knows: {machines: [{name, ip, os, online, wake,
                 connect}]}. connect: on and Linux (a server too: whether it has a desktop to share, NAME tells, as
                 the list asks nothing over ssh); wake: off but `nightdrive wake` can start it.

NAME is the one ssh reaches it by (its Tailscale name, a Host in ~/.ssh/config). Errors are one line on stderr ({"error":
…} on stdout too with --json).
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "..", "wake"))   # its store: the learned machines, no need for its plugin

import lib  # noqa: E402
from lib import ConnectError, Unreachable  # noqa: E402

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
# Tailscale's OS of a computer that may run Nightdrive: a Mac, Windows or a phone has no Hyprland to share
DESKTOP_OS = re.compile(r"^(linux|)$", re.I)
# vncviewer: the computer's screen keeps its size (no resize to the window), the clipboard goes both ways, and a lost
# link ends the viewer instead of a dialog asking to reconnect (ours ends with it)
VIEWER_ARGS = ["-RemoteResize=0", "-Shared=1", "-AlertOnFatalError=0", "-ReconnectOnError=0"]


def out(data, as_json, text):
    print(json.dumps(data, ensure_ascii=False) if as_json else text, flush=True)


def check(name, what):
    if not NAME_RE.match(name or ""):
        raise ConnectError(f"{what} is letters, digits, . _ - and doesn't start with - ({name!r} isn't)")
    return name


def tailnet():
    """This user's own machines in Tailscale: [{name, ip, os, online}], [] without Tailscale."""
    try:
        text = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=5).stdout
        j = json.loads(text)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    me = (j.get("Self") or {}).get("UserID")
    rows = []
    for p in (j.get("Peer") or {}).values():
        if me and p.get("UserID") and p.get("UserID") != me:
            continue   # another user's in a shared tailnet
        name = (p.get("DNSName") or "").split(".")[0] or p.get("HostName") or ""
        if name:
            rows.append({"name": name, "ip": (p.get("TailscaleIPs") or [""])[0], "os": p.get("OS") or "",
                         "online": bool(p.get("Online"))})
    return rows


def learned():
    try:
        import store   # config/wake/store.py
        return store.load()
    except Exception:   # noqa: BLE001 - a broken file is "none learned", not the list failing
        return {}


def machines():
    known = learned()
    lower = {n.casefold(): n for n in known}
    rows = []
    for r in tailnet():
        r["wake"] = r["name"].casefold() in lower
        r["connect"] = r["online"] and bool(DESKTOP_OS.match(r["os"]))
        rows.append(r)
    seen = {r["name"].casefold() for r in rows}
    for n in known:
        if n.casefold() not in seen:   # learned for wake, not in Tailscale (a Host in ~/.ssh/config)
            rows.append({"name": n, "ip": known[n].get("ip", ""), "os": "", "online": None, "wake": True,
                         "connect": None})
    rows.sort(key=lambda r: (not r["connect"], r["name"].casefold()))
    return rows


def cmd_list(a):
    rows = machines()
    def line(r):
        state = "on" if r["connect"] else "off, can wake" if r["wake"] and not r["online"] else \
                "not in Tailscale, can wake" if r["online"] is None else "off" if not r["online"] else \
                f"on, not Linux ({r['os']})"
        return f"{r['name']}\t{r['ip']}\t{state}"
    text = "\n".join(line(r) for r in rows) or "No computers of yours in Tailscale, and none learned for nightdrive wake"
    out({"machines": rows}, a.json, text)
    return 0


def wake(name, a):
    """Wakes name if `nightdrive wake` knows it and the user agrees (--wake, or yes at the prompt): True once it
    answers."""
    import store
    found = store.get(name)
    if not found:
        return False
    if not a.wake:
        if a.json or not sys.stdin.isatty():
            raise Unreachable(f"{name} doesn't answer: wake it with --wake, or `nightdrive wake {name}`")
        try:
            if input(f"{name} doesn't answer. Wake it? [Y/n] ").strip().lower() not in ("", "y", "yes"):
                return False
        except EOFError:
            return False
    cmd = [sys.executable, os.path.join(HERE, "..", "wake", "cli.py"), found[0]] + (["--json"] if a.json else [])
    p = subprocess.run(cmd, stdout=subprocess.DEVNULL if a.json else None)
    if p.returncode != 0:
        raise ConnectError(f"{name} didn't wake (see above, or `nightdrive wake {name}`)")
    return True


def cmd_connect(a):
    name = check(a.name, "A computer's name")
    if a.output:
        check(a.output, "A screen's name")
    lib.viewer()   # before ssh: no use sharing a screen nobody here can see
    woke = False
    try:
        info = lib.probe(name)
    except Unreachable:
        if not wake(name, a):
            raise
        woke = True
        info = lib.probe(name)
    err = info.get("error")
    if err == "nodesktop":
        raise ConnectError(f"Nobody is logged in to {name}'s desktop: log in there first (a login screen can't be shared)")
    if err == "noruntime":
        raise ConnectError(f"ssh to {name} has no runtime folder (XDG_RUNTIME_DIR): is systemd-logind's pam on there?")
    if err:
        raise ConnectError(f"{name}: {err}")
    if not info.get("wayvnc"):
        raise ConnectError(f"{name} has no wayvnc: run `nightdrive update` there, or `sudo dnf install wayvnc`")
    outs = info.get("outputs") or []
    names = [o["name"] for o in outs]
    output = a.output or next((o["name"] for o in outs if o.get("focused")), names[0] if names else "")
    if output not in names:
        raise ConnectError(f"{name} has no screen called {output}: it has {', '.join(names)} (--output)")
    # What the far computer answered goes back into its shell line and ssh's -L: checked as the user's own words are
    check(output, "Its screen's name")
    rundir = info.get("rundir") or ""
    if not re.match(r"^/[A-Za-z0-9._/-]+$", rundir):
        raise ConnectError(f"{name}'s runtime folder isn't a plain path: {rundir[:80]!r}")
    def say(text):
        if not a.json:
            print(text, flush=True)
    if info.get("locked"):
        say(f"{name} is locked: you'll see its lock screen")
    session = lib.Session(name, rundir, output, say)
    # Ctrl+C, a closed terminal or a kill: the same ending as a closed window, on both sides
    def stop(*_):
        raise KeyboardInterrupt
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, stop)
    ended = "interrupted"
    try:
        session.start()
        say(f"{name}'s screen {output} is open; close its window to end")
        ended = session.watch(VIEWER_ARGS)
    except KeyboardInterrupt:
        pass
    finally:
        session.end()
    if ended.startswith("FAIL "):
        raise ConnectError(ended[5:])
    reason = {"closed": "Closed", "lost": f"Lost the link to {name} (its network, or it went to sleep)",
              "interrupted": "Stopped"}.get(ended, f"{name} ended it: {ended}")
    out({"name": name, "output": output, "outputs": names, "locked": bool(info.get("locked")), "woke": woke,
         "ended": ended}, a.json, reason)
    return 0


def main(argv):
    if argv and argv[0] in ("-h", "--help", "help"):
        print(__doc__.split("\n\n", 1)[1].rstrip())
        return 0
    p = argparse.ArgumentParser(prog="nightdrive connect")
    p.add_argument("name", nargs="?")
    p.add_argument("--output", metavar="SCREEN")
    p.add_argument("--wake", action="store_true")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        return cmd_connect(a) if a.name else cmd_list(a)
    except ConnectError as e:
        print(e, file=sys.stderr)
        if a.json:
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
