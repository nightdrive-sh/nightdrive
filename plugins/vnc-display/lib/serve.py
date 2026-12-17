#!/usr/bin/python3
"""One device's screen, as nightdrive-vnc-display@NAME.service runs it (`vnc-display run NAME`).

Listens for the device on each of the Tailscale addresses (IPv4 and IPv6: the computer's Tailscale name gives both, and
a device may try either), and on the home network's address while the computer is on that network, if the device was
added with --home. The addresses are checked every TICK seconds, so a Tailscale that comes up later, or a move to another
network, is followed.

The display is there only while the device is connected: a screen nobody watches would hide its windows and catch the
pointer. So this listens itself (lib/listener.py), and when a device connects, makes the headless output (its size,
place and workspace come from config/hypr/virtual-display.lua, which reads the same state file at the reload the new
output brings), starts wayvnc on it and relays the connection to it. Once no connection is left for GRACE seconds,
wayvnc stops, the windows on the display go to workspace 1, and the output is removed: its icon leaves the top bar.

Before any of that, a connection must come from where its listener expects (Tailscale's ranges, or the home subnet)
and within its peer's rate (lib/gate.py), and it keeps the display only once it has logged in, or for AUTH_WAIT seconds
while it does (lib/listener.py, #1926).

The output going away while it's in use stops wayvnc at once: it would otherwise move to the desk's own screen ("Selected
output went away, rotating to previous output") and show it to the device. Hyprland's event socket tells us.
"""
import json
import os
import select
import signal
import socket
import subprocess
import sys
import time

from gate import TAILSCALE, Rate, subnet
from headless import MAIN_WORKSPACE, current, make_output, outputs, remove_output   # the output itself, shared with Companion
from listener import Listener

CONF_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "nightdrive", "vnc-display")
RUN_DIR = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "nightdrive-vnc-display")
KEY = os.path.join(CONF_DIR, "rsa_key.pem")   # install.sh makes it: the computer's identity, the same for every device
TICK = 15    # seconds between the checks of the addresses
GRACE = 5    # seconds the display waits for the device once its last connection is gone: a reconnect doesn't flicker it
FPS = 60


def log(msg):
    print(msg, flush=True)


def read_conf(name):
    conf = {}
    with open(os.path.join(CONF_DIR, name + ".conf")) as f:
        for line in f:
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                conf[k] = v
    return conf


def out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def tailscale_address(family):
    """(the computer's Tailscale address, where its peers may come from)"""
    return out("tailscale", "ip", family).split("\n")[0], TAILSCALE


def home_address(uuid):
    """(the computer's address on the home network (the NetworkManager connection the device was added on), its
    subnet), or ("", ()) while that connection isn't the active one: never a café's network that happens to hand out
    the same address."""
    if not uuid:
        return "", ()
    interface = out("nmcli", "-g", "IP4.ADDRESS", "connection", "show", uuid).split(" | ")[0]
    return interface.split("/")[0], subnet(interface)


def keyboard():
    """The desk's layout: wayvnc types with a virtual keyboard of its own, and a different layout there would switch the
    desk's keymap too as it types."""
    def opt(name):
        try:
            v = json.loads(out("hyprctl", "-j", "getoption", f"input:{name}")).get("str", "")
        except ValueError:
            v = ""
        return v.split(",")[0].strip()
    # In wayvnc's config, not its -k LAYOUT-VARIANT: a layout's own name may have a "-" (fi-viivat)
    return {"xkb_layout": opt("kb_layout"), "xkb_variant": opt("kb_variant")}


def events():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(os.path.join(os.path.dirname(RUN_DIR), "hypr", sig, ".socket2.sock"))
    return s


def removed(line, output):
    """monitorremoved>>NAME, or monitorremovedv2>>ID,NAME,DESCRIPTION"""
    ev, _, data = line.partition(">>")
    return (ev == "monitorremoved" and data == output) or (ev == "monitorremovedv2" and data.split(",")[1:2] == [output])


def gone(lines, output):
    """The output was removed and isn't there now. hide()'s own removal comes in on the event socket later, and a
    device that reconnected meanwhile has a new output by the same name: that event isn't the new one's (#4808)."""
    return any(removed(line.decode(errors="replace"), output) for line in lines) and output not in outputs()


def main(name):
    conf = read_conf(name)
    output = conf["output"]
    os.makedirs(RUN_DIR, mode=0o700, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    ev = events()   # before the output is made, so its removal can't slip past
    # Left over from a run that didn't end cleanly: the display comes only with a device
    remove_output(output)
    kb = keyboard()
    rate = Rate()   # one for all the listeners: a peer may come on IPv4 and IPv6 alike
    listeners = [(Listener(name, "tailscale", conf, True, RUN_DIR, KEY, FPS, rate), lambda: tailscale_address("-4")),
                 (Listener(name, "tailscale6", conf, True, RUN_DIR, KEY, FPS, rate), lambda: tailscale_address("-6")),
                 (Listener(name, "home", conf, False, RUN_DIR, KEY, FPS, rate),
                  lambda: home_address(conf.get("home", "")))]
    shown, last_seen = False, 0.0   # shown: the output is there

    def hide(why):
        nonlocal shown
        for listener, _ in listeners:
            listener.stop()   # before the output goes, or wayvnc moves to the desk's screen
        remove_output(output)
        shown = False
        log(f"{why}: {output} is gone, its windows on workspace {MAIN_WORKSPACE}")

    buf, due = b"", 0.0
    try:
        while True:
            if time.monotonic() >= due:
                for listener, address in listeners:
                    listener.follow(*address())
                due = time.monotonic() + TICK
            for listener, _ in listeners:
                listener.check()
            if shown:
                if any(listener.active for listener, _ in listeners):
                    last_seen = time.monotonic()
                elif time.monotonic() - last_seen > GRACE:
                    hide("the device disconnected")
            # A listener with a connection still logging in takes the next only after it: they wait in its backlog
            socks = [listener.sock for listener, _ in listeners if listener.sock and not listener.pending]
            ready = select.select([ev] + socks, [], [], min(1.0, max(0.0, due - time.monotonic())))[0]
            for listener, _ in listeners:
                if not (listener.sock and listener.sock in ready):
                    continue
                client = listener.accept()   # the peer's address, rate and the cap: before the display is made
                if not client:
                    continue
                if not shown:
                    if not make_output(output):
                        log(f"a device connected, but the output {output} couldn't be made")
                        client.close()
                        continue
                    shown = True
                    log(f"a device connected: {output} is there")
                now = current(output)
                # At scale 1 the blank picture lib/warmup.py is for already has the pixel size: no look needed
                if listener.start(output, kb, now[:2] if now and now[2] != 1 else None):
                    listener.relay(client)
                else:
                    log(f"wayvnc ({listener.kind}) didn't start")
                    client.close()
                last_seen = time.monotonic()
            if ev not in ready:
                continue
            data = ev.recv(65536)
            if not data:
                log("Hyprland is gone")
                return 0
            *lines, buf = (buf + data).split(b"\n")
            if shown and gone(lines, output):
                hide(f"{output} went away")
    finally:
        for listener, _ in listeners:
            listener.close()
        if shown:
            remove_output(output)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
