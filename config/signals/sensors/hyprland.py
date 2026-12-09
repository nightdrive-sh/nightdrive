#!/usr/bin/python3 -I
"""Hyprland's events on the signal bus (Dashboard #3747 › Luettelo, #3766): nightdrive-signals-hyprland.service runs it.

  hyprland.py [--dir DIR]     DIR: the bus's sockets (wire.runtime_dir() unless given: the tests' and a worktree's own)

It reads Hyprland's event socket (socket2): one line per event, EVENT>>DATA. Windows and apps (window.opened, app.closed,
window.focused, workspace.changed…) are hypr_windows.py's, windows.json has their data; displays plugged in and out
(display.added, display.removed) are hypr_displays.py's, devices.json has theirs; whether a game runs (game.running)
is hypr_games.py's, plugins/games/signals.json has its; the keyboard layout (keyboard.layout) is hypr_keyboard.py's,
windows.json has its. Another handler goes beside them in run().

At the start, and again when Hyprland restarts, the open windows come from hyprctl without an event each: only the
states (the focused window and workspace) are sent then. Without Hyprland it waits for one, RETRY_S apart.
Sending never waits (a datagram, wire.py), and a bus that isn't running loses an event; a
state goes again once it is back (sender.py).
"""
import argparse, functools, json, os, select, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import wire  # noqa: E402
import sender  # noqa: E402
import hypr_apps, hypr_displays, hypr_games, hypr_keyboard, hypr_windows  # noqa: E402

RETRY_S = 2            # s between tries to reach Hyprland's socket
HYPRCTL_TIMEOUT = 5    # s


# The sensors' shared sender (sender.py): a state the bus missed while away goes again once it is back (#3801)
Sender = functools.partial(sender.Sender, src="hyprland")


def socket_dir():
    """Hyprland's own runtime folder: its instance's, or the newest one when the unit's environment has none."""
    base = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "hypr")
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if sig and os.path.exists(os.path.join(base, sig, ".socket2.sock")):
        return os.path.join(base, sig)
    try:
        dirs = [os.path.join(base, d) for d in os.listdir(base)]
    except OSError:
        return None
    dirs = [d for d in dirs if os.path.exists(os.path.join(d, ".socket2.sock"))]
    return max(dirs, key=os.path.getmtime) if dirs else None


def hyprctl(sdir, what):
    env = {**os.environ, "HYPRLAND_INSTANCE_SIGNATURE": os.path.basename(sdir)}
    try:
        out = subprocess.run(["hyprctl", "-j", what], capture_output=True, text=True, timeout=HYPRCTL_TIMEOUT,
                             env=env).stdout
        return json.loads(out or "null")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def snapshot(sdir):
    """(clients, active address, workspace, monitor) as Hyprland has them now."""
    clients = hyprctl(sdir, "clients") or []
    active = (hyprctl(sdir, "activewindow") or {}).get("address", "")
    ws = hyprctl(sdir, "activeworkspace") or {}
    return clients, active, ws.get("name", ""), ws.get("monitor", "")


def follow(sdir, handlers):
    """Reads socket2 until Hyprland goes; handlers each have line(raw), due() and tick()."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.connect(os.path.join(sdir, ".socket2.sock"))
    clients, active, ws, mon = snapshot(sdir)
    for h in handlers:
        h.start(clients, active, ws, mon)
    print(f"hyprland: following {os.path.basename(sdir)}", flush=True)
    buf = b""
    while True:
        dues = [d for d in (h.due() for h in handlers) if d is not None]
        wait = max(0.0, min(dues) - time.monotonic()) if dues else None
        ready, _, _ = select.select([sock], [], [], wait)
        if ready:
            chunk = sock.recv(65536)
            if not chunk:
                return
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for raw in lines:
                text = raw.decode("utf-8", "replace")
                for h in handlers:
                    h.line(text)
        for h in handlers:
            h.tick()


def game_on_bus(send):
    """Whether the bus holds game.running as on, None when it didn't answer (hypr_games.Games.start)."""
    got = send.states("game.running")
    return None if got is None else any(m["data"].get("on") is True for m in got)


def run(directory):
    send = Sender(directory)
    now = {"sdir": None}   # the Hyprland followed now, for a handler that reads its windows again (games)
    handlers = [hypr_windows.Windows(send, hypr_apps.AppNames(), hypr_apps.Private()), hypr_displays.Displays(send),
                hypr_games.Games(send, lambda: hyprctl(now["sdir"], "clients"), on_bus=lambda: game_on_bus(send)),
                hypr_keyboard.Keyboard(send, lambda: hyprctl(now["sdir"], "devices"))]
    said = None            # the last error told, so a stale socket doesn't fill the journal every RETRY_S
    while True:
        sdir = now["sdir"] = socket_dir()
        if sdir:
            try:
                follow(sdir, handlers)
                said = None
                print("hyprland: the socket closed", flush=True)
            except OSError as e:
                if str(e) != said:
                    said = str(e)
                    print(f"hyprland: {e}", flush=True)
        time.sleep(RETRY_S)


def main():
    ap = argparse.ArgumentParser(description="Hyprland's events on the signal bus")
    ap.add_argument("--dir", default=None)
    args = ap.parse_args()
    try:
        run(args.dir or wire.runtime_dir())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
