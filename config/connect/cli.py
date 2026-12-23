#!/usr/bin/python3
"""nightdrive connect: another Nightdrive computer's desktop in a window here, over ssh (#5057, #3467; docs/commands.md
› Network).

  connect NAME [--output SCREEN] [--scale auto|fit|N] [--wake] [--stats] [--json]
                 its desktop in a window here, in a few seconds and without a password, the ⌘
                 keys going to it while the pointer is over the window (view.py; TigerVNC's vncviewer
                 without GTK 3): ssh logs in, wayvnc shares the screen there on a Unix socket and ssh carries it
                 here. Closing the window, Ctrl+C, a lost network or either computer going to sleep ends the share on
                 both sides. A computer that doesn't answer but `nightdrive wake` knows is woken (asked first; --wake:
                 without asking).
                 It is a screen of the window's own there (farscreen.py), as large as the window and following its
                 size: the workspace on its focused screen moves to it, and goes back when the window closes; the
                 computer's own screens don't change.
                 --output: one of its own screens as it is instead (HDMI-A-1), or `own`, the focused one. So it is too
                 with TigerVNC's viewer, and where its Hyprland can't make a screen.
                 --scale: how large its apps are (scale.py), remembered for NAME and changed in the window too (its
                 top edge's middle): auto (the default) this screen's scale, so they look as large as here's; N as at
                 display scale N here (1, 1.5, 2). With --output: the picture's size, panned when larger than the
                 window; fit the whole screen in it, scaled down. TigerVNC's viewer always fits.
                 --stats: how fast it is, a line a second while the picture changes (stats.py).
                 --json: {name, output, window, outputs, locked, woke, ended} (window: a screen of its own) once it ends. Exit 0 ended, 1 an error.
  connect NAME --detach [--json]
                 the same, on its own (closing the terminal leaves it open), for the top bar menu and the Launcher: a
                 notification while it connects and with an error, and this returns once the window is open
                 ({opened: true}) or it failed.
  connect [--json]
                 your computers in Tailscale and those `nightdrive wake` knows, Nightdrive's desktops first: {machines:
                 [{name, ip, os, online, wake, connect, desktop, open, connecting}]}. open: shown here now,
                 connecting: its window still to come. connect: on and Linux (a server too); desktop: known
                 to have a Nightdrive desktop, from files here and never asked over ssh (known.py: the computers in
                 `nightdrive sync`, and those connect has reached once); wake: off but `nightdrive wake` can start it.
                 Tailscale's menu and the Launcher offer its screen where connect and desktop are both true.
  connect close NAME [--json]
                 closes NAME's window here (✕ in Tailscale's menu and the Launcher): the session ends on both sides.
                 A computer has one window: `connect NAME` again brings it forward ({opened: true, already: true}).
  connect show NAME [--json]
                 brings NAME's window here forward, and never opens one: an error when there is none.
  connect viewing [--json]
                 the other way: whose screens are open here now: {viewing: [{name, output, since, open}]} (output "": a
                 screen of the window's own there; open false: still connecting).
  connect viewers [--json]
                 who is looking at this computer's screen from another now: {viewers: [{id, viewer, output, window,
                 since}]}.
  connect stop [ID]
                 ends that look (every one without ID): the other side's window closes.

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
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "..", "wake"))   # its store: the learned machines, no need for its plugin

import here  # noqa: E402
import known  # noqa: E402
import lib  # noqa: E402
import scale  # noqa: E402
import viewers  # noqa: E402
from lib import ConnectError, Unreachable  # noqa: E402

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
RESERVED = {"viewers", "viewing", "show", "stop", "close"}   # the command's own words: a computer by such a name isn't offered (Screen, the Launcher)
CLOSE_WAIT = 15   # s for a closed session to end: Session.end() alone may take 9 (the viewer, ssh, its terminate)
OWN = "own"   # --output's word for its focused screen as it is
DETACH_WAIT = 70   # s for --detach to see the window open: a probe (25) and wayvnc's start (25), with room
# Tailscale's OS of a computer that may run Nightdrive: a Mac, Windows or a phone has no Hyprland to share
DESKTOP_OS = re.compile(r"^(linux|)$", re.I)


def out(data, as_json, text):
    print(json.dumps(data, ensure_ascii=False) if as_json else text, flush=True)


def check(name, what):
    if not NAME_RE.match(name or ""):
        raise ConnectError(f"{what} is letters, digits, . _ - and doesn't start with - ({name!r} isn't)")
    return name


def status():
    try:
        text = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=5).stdout
        return json.loads(text)
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}


def me():
    """This computer's name, for the far side's top bar to say who looks: its Tailscale name, else its host name."""
    s = status().get("Self") or {}
    for n in ((s.get("DNSName") or "").split(".")[0], s.get("HostName") or "", os.uname().nodename.split(".")[0]):
        if NAME_RE.match(n):
            return n
    return ""


def tailnet():
    """This user's own machines in Tailscale: [{name, host, ip, os, online}], [] without Tailscale."""
    j = status()
    if not isinstance(j, dict):
        return []
    uid = (j.get("Self") or {}).get("UserID")
    rows = []
    for p in (j.get("Peer") or {}).values():
        if uid and p.get("UserID") and p.get("UserID") != uid:
            continue   # another user's in a shared tailnet
        name = (p.get("DNSName") or "").split(".")[0] or p.get("HostName") or ""
        if name:
            rows.append({"name": name, "host": p.get("HostName") or "", "ip": (p.get("TailscaleIPs") or [""])[0],
                         "os": p.get("OS") or "", "online": bool(p.get("Online"))})
    return rows


def learned():
    try:
        import store   # config/wake/store.py
        return store.load()
    except Exception:   # noqa: BLE001 - a broken file is "none learned", not the list failing
        return {}


def machines():
    wakeable = learned()
    lower = {n.casefold(): n for n in wakeable}
    desks = known.desktops()
    rows = []
    for r in tailnet():
        r["wake"] = r["name"].casefold() in lower
        r["connect"] = r["online"] and bool(DESKTOP_OS.match(r["os"]))
        # Its host name too: a sync name is the hostname unless given another, and a MagicDNS name may differ from it
        r["desktop"] = bool(DESKTOP_OS.match(r["os"])) and r["name"].casefold() not in RESERVED \
            and known.is_desktop(desks, r["name"], r.pop("host"))
        rows.append(r)
    seen = {r["name"].casefold() for r in rows}
    for n in wakeable:
        if n.casefold() not in seen:   # learned for wake, not in Tailscale (a Host in ~/.ssh/config)
            rows.append({"name": n, "ip": wakeable[n].get("ip", ""), "os": "", "online": None, "wake": True,
                         "connect": None, "desktop": n.casefold() not in RESERVED and known.is_desktop(desks, n)})
    # Nightdrive's desktops that are on, then the other computers that are on, then the rest
    rows.sort(key=lambda r: (not (r["connect"] and r["desktop"]), not r["connect"], r["name"].casefold()))
    return rows


def cmd_list(a):
    rows = machines()
    try:
        folder = lib.local_dir()
    except ConnectError:
        folder = ""
    for r in rows:   # open here now (✕ on its row), and whether its window is still to come
        rec = here.running(folder, r["name"]) if folder else None
        r["open"] = rec is not None
        r["connecting"] = rec is not None and not rec.get("view")
    def line(r):
        state = "on, Nightdrive" if r["connect"] and r["desktop"] else "on" if r["connect"] else "off, can wake" if r["wake"] and not r["online"] else \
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


def only_words(a, cmd):
    """viewers, viewing, show, stop and close take no computer's options: `connect stop --detach` is a computer called stop, not ours to run"""
    if a.output or a.wake or a.detach or a.scale or a.stats:
        raise ConnectError(f"connect {cmd} takes no --output, --scale, --wake or --detach (a computer called {cmd}: ssh it by "
                           "its full name)")


def cmd_viewers(a):
    only_words(a, "viewers")
    rows = viewers.viewers()
    clock = lambda t: time.strftime("%H:%M", time.localtime(t))   # noqa: E731
    text = "\n".join(f"{r['id']}\t{r['viewer']}\t{'its window' if r['window'] else r['output']}\tsince {clock(r['since'])}" for r in rows) \
        or "Nobody is looking at this screen"
    out({"viewers": rows}, a.json, text)
    return 0


def cmd_viewing(a):
    only_words(a, "viewing")
    rows = here.viewing(lib.local_dir())
    def line(r):
        # No time: a session from before `since` was written down (an update while it runs)
        since = "connecting" if not r["open"] else f"since {time.strftime('%H:%M', time.localtime(r['since']))}" if r["since"] else "open"
        return f"{r['name']}\t{r['output'] or 'its window'}\t{since}"
    out({"viewing": rows}, a.json, "\n".join(map(line, rows)) or "No other computer's screen is open here")
    return 0


def cmd_show(a):
    only_words(a, "show")
    name = check(a.extra or "", "A computer's name")
    rec = here.running(lib.local_dir(), name)
    if rec is None or not here.focus(rec):
        raise ConnectError(f"{name}'s screen has no window here")
    out({"shown": name}, a.json, f"{name}'s screen is in front")
    return 0


def cmd_close(a):
    only_words(a, "close")
    name = check(a.extra or "", "A computer's name")
    folder = lib.local_dir()
    rec = here.running(folder, name)
    if rec is None:
        raise ConnectError(f"{name}'s screen has no window here")
    try:
        os.kill(rec["pid"], signal.SIGTERM)   # the lock's holder: its own ending, as Ctrl+C, the far side stops too
    except ProcessLookupError:
        pass   # it ended meanwhile
    end = time.monotonic() + CLOSE_WAIT
    while here.running(folder, name) is not None and time.monotonic() < end:
        time.sleep(0.1)
    if here.running(folder, name) is not None:
        raise ConnectError(f"{name}'s screen didn't close in {CLOSE_WAIT} s")
    out({"closed": name}, a.json, f"Closed {name}'s screen")
    return 0


def cmd_stop(a):
    only_words(a, "stop")
    sid = a.extra
    if sid and not viewers.ID_RE.match(sid):
        raise ConnectError(f"No look called {sid!r}: connect viewers lists them")
    done = viewers.stop(sid)
    if sid and not done:
        raise ConnectError(f"No look {sid} now: connect viewers lists them")
    out({"stopped": done}, a.json, f"Stopped {len(done)}" if done else "Nobody was looking")
    return 0


def notify(title, body="", rid="", critical=False, expire=0):
    """A notification, replacing rid's; its id ("" when there is none: no daemon, a test)."""
    cmd = ["notify-send", "-a", "Connect", "-i", "video-display", "-p", "-e"] + (["-r", rid] if rid.isdigit() else []) \
        + (["-u", "critical"] if critical else []) + (["-t", str(expire)] if expire else []) + ["--", title, body]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def scale_choice(name, given):
    """--scale, checked and remembered for name, or the one remembered (auto without one)."""
    if not given:
        return scale.remembered(name)
    try:
        choice = scale.parse(given)
    except ValueError as e:
        raise ConnectError(f"--scale: {e}") from None
    try:
        scale.remember(name, choice)
    except OSError:
        pass
    return choice


def already(a, name, rec):
    """NAME's screen has a window here already: that one comes forward, and no second session starts."""
    has = rec.get("output")   # "" while its window has a screen of its own there
    if a.output and a.output != has and not (a.output == OWN and has):   # also one still starting
        which = f"{name}'s screen {has}" if has and has != OWN else f"{name}'s screen"
        want = "its own one" if a.output == OWN else a.output
        raise ConnectError(f"{which} is open here already: close it first for {want} (nightdrive connect close {name})")
    if here.focus(rec):
        out({"name": name, "opened": True, "already": True}, a.json, f"{name}'s screen is already open")
    else:   # still connecting: its window is on its way
        out({"name": name, "opened": False, "connecting": True, "already": True}, a.json,
            f"{name}'s screen is already connecting")
    return 0


def cmd_detach(a):
    """connect NAME on its own, told by notifications (Tailscale's menu, the Launcher): returns once it is open."""
    name = check(a.name, "A computer's name")
    if a.output:
        check(a.output, "A screen's name")
    if a.scale:
        scale_choice(name, a.scale)   # a wrong one said here, not in a notification
    folder = lib.local_dir()
    rec = here.running(folder, name)
    if rec is not None:
        return already(a, name, rec)
    log = os.path.join(folder, f"open-{os.getpid()}.log")
    nid = notify(f"Connecting to {name}…", "Its screen opens in a window", expire=2 * DETACH_WAIT * 1000)
    # --notify: the session itself tells an error, also one after its window opened (a refused tunnel, the viewer
    # failing, the other computer stopping it), when nobody reads its output any more
    cmd = [sys.executable, os.path.abspath(__file__), name, "--notify", nid or "-"] \
        + (["--output", a.output] if a.output else []) + (["--scale", a.scale] if a.scale else []) \
        + (["--wake"] if a.wake else [])
    with open(log, "w") as f:
        child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
    end = time.monotonic() + DETACH_WAIT
    opened = False
    try:
        while time.monotonic() < end and child.poll() is None:
            with open(log) as f:
                if "close its window to end" in f.read():
                    opened = True
                    break
            time.sleep(0.2)
        code = child.poll()
        with open(log) as f:
            lines = [ln.strip() for ln in f if ln.strip()]
    finally:
        os.remove(log)   # the session writes on into the gone file, which nobody reads any more
    if opened:
        notify(f"{name}'s screen is open", rid=nid, expire=1)   # takes the "Connecting" one away
        out({"name": name, "opened": True}, a.json, f"{name}'s screen is open")
        return 0
    if code is None:   # still connecting: "Connecting" stays, and an error comes from the session itself
        out({"name": name, "opened": False, "connecting": True}, a.json, "Still connecting")
        return 0
    if code != 0:   # its notification is the session's own (--notify)
        raise ConnectError(lines[-1] if lines else f"exit {code}")
    notify(f"{name}: {lines[-1] if lines else 'Closed'}", rid=nid, expire=1)
    out({"name": name, "opened": False}, a.json, lines[-1] if lines else "Closed")
    return 0


def cmd_connect(a):
    name = check(a.name, "A computer's name")
    if a.output:
        check(a.output, "A screen's name")
    choice = scale_choice(name, a.scale)
    folder = lib.local_dir()
    rec = here.claim(folder, name, a.output or "")   # one window per computer
    if rec is not None:
        return already(a, name, rec)
    # From the claim on, Close (`connect close`: SIGTERM), a closed terminal or Ctrl+C end it in order, while it
    # connects too: the same ending as a closed window, on both sides
    def stop(*_):
        raise KeyboardInterrupt
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, stop)
    try:
        return connect(a, name, folder, choice)
    finally:
        here.release(folder, name)
        here.refresh_bar()


def first_size(choice):
    """The screen to make there before the window here has a size: most of the focused screen here, as a tile would
    get. The window says its own a moment later (view.py)."""
    try:
        mons = json.loads(subprocess.run(["hyprctl", "-j", "monitors"], capture_output=True, text=True,
                                         timeout=3).stdout or "[]")
        m = next(m for m in mons if m.get("focused"))
        s = float(m["scale"])
        w, h = (m["height"], m["width"]) if m.get("transform", 0) % 2 else (m["width"], m["height"])
        return scale.screen(w / s * 0.95, h / s * 0.9, s, choice)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, StopIteration, AttributeError,
            ZeroDivisionError):
        return scale.screen(1280, 720, 1, choice)


def connect(a, name, folder, choice):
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
    try:
        known.remember(name)   # a desktop answered: in Tailscale's menu (Screens) and the Launcher from now on
    except OSError:
        pass
    if not info.get("wayvnc"):
        raise ConnectError(f"{name} has no wayvnc: run `nightdrive update` there, or `sudo dnf install wayvnc`")
    outs = info.get("outputs") or []
    names = [o["name"] for o in outs]
    output = (a.output if a.output != OWN else "") or next((o["name"] for o in outs if o.get("focused")), names[0] if names else "")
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
    size = first_size(choice) if not a.output and lib.own_viewer() else ""
    packed = lib.packs()
    session = lib.Session(name, rundir, output, say, me(), size, packed)
    def on_view(pid):
        here.set_view(folder, name, pid, "" if session.size else output)
        threading.Thread(target=here.refresh_bar, daemon=True).start()   # not waited on: the picture comes meanwhile
    session.on_view = on_view
    ended = "interrupted"
    try:
        session.start()
        what = f"{name}'s desktop" if session.size else f"{name}'s screen {output}"
        say(f"{what} is open; close its window to end")
        far = next((o.get("scale") for o in outs if o["name"] == output), 1)
        far = far if isinstance(far, (int, float)) and 0.25 <= far <= 4 else 1
        extra = ["--scale", choice, "--far-scale", f"{far:g}", "--name", name]
        if session.size:
            extra += ["--own", session.size]
        if packed:
            extra.append("--packed")
        if a.stats:
            extra.append("--stats")
        title = f"{name} · {output}" if len(names) > 1 and not session.size else name
        ended = session.watch(lib.viewer(title, extra))
    except KeyboardInterrupt:
        pass
    finally:
        for s in (signal.SIGTERM, signal.SIGHUP):   # a second Close mustn't cut its cleanup short
            signal.signal(s, signal.SIG_IGN)
        session.end()
    if ended.startswith("FAIL "):
        raise ConnectError(ended[5:])
    reason = {"closed": "Closed", "lost": f"Lost the link to {name} (its network, or it went to sleep)",
              "interrupted": "Stopped"}.get(ended, f"{name} ended it: {ended}")
    if a.notify and ended not in ("closed", "interrupted"):   # the window went without the user closing it: why
        notify(f"{name}'s screen closed", reason, critical=True)
    out({"name": name, "output": output, "window": bool(session.size), "outputs": names, "locked": bool(info.get("locked")), "woke": woke,
         "ended": ended}, a.json, reason)
    return 0


def main(argv):
    if argv and argv[0] in ("-h", "--help", "help"):
        print(__doc__.split("\n\n", 1)[1].rstrip())
        return 0
    p = argparse.ArgumentParser(prog="nightdrive connect")
    p.add_argument("name", nargs="?")
    p.add_argument("extra", nargs="?", help=argparse.SUPPRESS)   # connect stop ID
    p.add_argument("--output", metavar="SCREEN|own")
    p.add_argument("--scale", metavar="auto|fit|N")
    p.add_argument("--wake", action="store_true")
    p.add_argument("--stats", action="store_true")
    p.add_argument("--detach", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--notify", metavar="ID", help=argparse.SUPPRESS)   # --detach's session: tells its errors itself
    a = p.parse_args(argv)
    try:
        if a.name == "viewers":
            return cmd_viewers(a)
        if a.name == "viewing":
            return cmd_viewing(a)
        if a.name == "show":
            return cmd_show(a)
        if a.name == "stop":
            return cmd_stop(a)
        if a.name == "close":
            return cmd_close(a)
        if a.extra:
            raise ConnectError(f"connect takes one computer's name ({a.extra!r} is one too many)")
        if a.detach and a.name:
            return cmd_detach(a)
        return cmd_connect(a) if a.name else cmd_list(a)
    except ConnectError as e:
        print(e, file=sys.stderr)
        if a.notify and a.name:
            notify(f"Couldn't open {a.name}'s screen", str(e), rid=a.notify, critical=True)
        if a.json:
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    except KeyboardInterrupt:   # stopped before its window opened (Close while it connects)
        if a.notify and a.name:
            notify(f"{a.name}: Stopped", rid=a.notify, expire=1)   # takes "Connecting" away
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
