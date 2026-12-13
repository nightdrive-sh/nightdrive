"""The far end of `nightdrive connect` (#5057): runs on the other computer, sent there whole over ssh by lib.py, so it
needs nothing of Nightdrive there (an older one, or none) but python3, Hyprland and wayvnc. The standard library only.

  probe            one line of JSON: {rundir, outputs: [{name, focused, dpms, width, height, scale}], wayvnc, locked}
                   or {error: nodesktop|noruntime|nowayvnc, …}
  serve ID OUTPUT [VIEWER]
                   wayvnc on OUTPUT, listening only on the Unix socket RUNDIR/nightdrive-connect/ID.sock (no port, no
                   password: the folder is the user's alone, and ssh is the way in). Prints READY once a viewer can
                   connect, WOKE first when the screen was off (DPMS) and was turned on. Then it lives on the heartbeat:
                   a line on stdin every few seconds. EOF (ssh closed), no line for BEAT_TIMEOUT (the network gone, either
                   end asleep: the boot clock counts sleep too) or a signal stop wayvnc and remove its files. wayvnc
                   ending by itself prints EXIT and its last log line, and a stop here (the top bar's mark: SIGTERM)
                   EXIT that it was stopped.
                   While it shares, ID.json says who looks ({viewer, output, since}): the top bar's mark there reads it
                   (#5058, config/connect/viewers.py). A Nightdrive there also gets the signal screen.viewed and its
                   bar refreshed; without one, neither.

Each run has its own control socket (-S) and config (-C): wayvnc's default control socket is RUNDIR/wayvncctl, and a
second one there would take it from VNC Display's or Companion's Desktop view. -C also keeps ~/.config/wayvnc/config
(an address, a password) out of it.
"""
import json
import os
import re
import select
import signal
import subprocess
import sys
import time

BEAT_TIMEOUT = 20   # s without a heartbeat (sent every 5): the viewer's side is gone
START_WAIT = 8      # s for wayvnc's socket
READY = 0.5         # s more: a client there as wayvnc starts capturing makes it die (plugins/vnc-display/lib/listener.py)
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
ID_RE = re.compile(r"^[0-9a-f]{8,32}$")


def say(obj):
    print(json.dumps(obj) if isinstance(obj, dict) else obj, flush=True)


def run(cmd, env=None, timeout=5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def rundir():
    # Never a /run/user/UID guess: an ssh login without logind's runtime folder has no desktop of its own to reach
    d = os.environ.get("XDG_RUNTIME_DIR", "")
    return d if d and os.path.isdir(d) else ""


def instance(rd):
    """(HYPRLAND_INSTANCE_SIGNATURE, WAYLAND_DISPLAY) of the newest running Hyprland, or None: nobody on the desktop."""
    try:
        found = json.loads(run(["hyprctl", "instances", "-j"]) or "[]")
    except ValueError:
        found = []
    found = [i for i in found if isinstance(i, dict) and i.get("instance")]
    if not found:
        # An older hyprctl without `instances`: its folders, newest first
        hypr = os.path.join(rd, "hypr")
        try:
            dirs = sorted(os.listdir(hypr), key=lambda d: os.path.getmtime(os.path.join(hypr, d)), reverse=True)
        except OSError:
            dirs = []
        found = [{"instance": d} for d in dirs if os.path.exists(os.path.join(hypr, d, ".socket.sock"))]
    if not found:
        return None
    best = max(found, key=lambda i: i.get("time", 0))
    wl = best.get("wl_socket") or next((f for f in sorted(os.listdir(rd)) if re.match(r"^wayland-\d+$", f)), "")
    return best["instance"], wl


def env_for(sig, wl):
    return dict(os.environ, HYPRLAND_INSTANCE_SIGNATURE=sig, WAYLAND_DISPLAY=wl)


def outputs(env):
    try:
        mons = json.loads(run(["hyprctl", "-j", "monitors"], env) or "[]")
    except ValueError:
        mons = []
    return [{"name": m.get("name", ""), "focused": bool(m.get("focused")), "dpms": m.get("dpmsStatus", True) is not False,
             "width": m.get("width", 0), "height": m.get("height", 0), "scale": m.get("scale", 1)}
            for m in mons if isinstance(m, dict) and not str(m.get("name", "")).startswith("HEADLESS-")]


def locked():
    """Nightdrive's lock screen (config/greeter/lock.qml) or hyprlock runs: the viewer will see the lock, as it should."""
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\0", b" ")
        except OSError:
            continue
        if b"greeter/lock.qml" in cmd or cmd.startswith(b"hyprlock"):
            return True
    return False


def wayvnc_version():
    m = re.search(r"wayvnc: v?([\d.]+)", run(["wayvnc", "--version"]))
    return m.group(1) if m else ("?" if run(["sh", "-c", "command -v wayvnc"]).strip() else "")


def probe():
    rd = rundir()
    if not rd:
        return say({"error": "noruntime"})
    inst = instance(rd)
    if not inst:
        return say({"error": "nodesktop"})
    outs = outputs(env_for(*inst))
    if not outs:
        return say({"error": "nodesktop"})
    say({"rundir": rd, "outputs": outs, "wayvnc": wayvnc_version(), "locked": locked()})


def keyboard(env):
    """The desk's layout for wayvnc's virtual keyboard, as VNC Display gives it: another would switch the desk's keymap."""
    def opt(name):
        try:
            v = json.loads(run(["hyprctl", "-j", "getoption", f"input:{name}"], env) or "{}").get("str", "")
        except (ValueError, AttributeError):
            v = ""
        v = str(v).split(",")[0].strip()
        return v if re.match(r"^[A-Za-z0-9_()+-]*$", v) else ""
    return {"xkb_layout": opt("kb_layout"), "xkb_variant": opt("kb_variant")}


def screen_on(env, name):
    """Turns a screen that is off (DPMS) on: only a name Hyprland has just listed, as an unknown one would act on every
    screen. The Lua dispatcher of today's Hyprland, then the older text one."""
    lua = f'hl.dsp.dpms({{action = "on", monitor = "{name}"}})'
    if run(["hyprctl", "dispatch", lua], env).strip() != "ok":
        run(["hyprctl", "dispatch", "dpms", "on", name], env)


def remove(paths):
    for p in paths:
        try:
            os.remove(p)
        except OSError:
            pass


def sweep(folder):
    """Files of an earlier run killed outright (its machine lost power): its pid isn't alive."""
    for f in os.listdir(folder):
        if not f.endswith(".pid"):
            continue
        try:
            with open(os.path.join(folder, f)) as fh:
                os.kill(int(fh.read().strip()), 0)
            continue
        except (OSError, ValueError):
            pass
        base = os.path.join(folder, f[:-4])
        remove([base + e for e in (".pid", ".sock", ".ctl", ".conf", ".log", ".json")])


def nightdrive(*args):
    """A Nightdrive command there, if it has one (an older one may not know it: no matter)."""
    cmd = os.path.expanduser("~/.local/bin/nightdrive")
    if os.access(cmd, os.X_OK):
        run([cmd, *args], timeout=3)


def told(env, viewer, output, viewing):
    """The bar's mark and the signal, as the share starts and ends."""
    run(["qs", "ipc", "--any-display", "call", "bar", "refresh"], env, timeout=3)
    # One state per share: a computer may look at two screens here, and one closing says nothing of the other
    share = f"{viewer}/{output}"
    nightdrive("signals", "emit", "-q", "--state", "--src", "connect", "--key", share, "screen.viewed",
               f"share={share}", f"viewer={viewer}", f"output={output}", f"viewing:={'true' if viewing else 'false'}")


def serve(sid, output, viewer=""):
    viewer = viewer if NAME_RE.match(viewer) else "another computer"
    if not ID_RE.match(sid) or not NAME_RE.match(output):
        return say("EXIT bad arguments")
    rd = rundir()
    inst = instance(rd) if rd else None
    if not inst:
        return say("EXIT nobody is logged in to the desktop")
    env = env_for(*inst)
    outs = {o["name"]: o for o in outputs(env)}
    if output not in outs:
        return say(f"EXIT no screen called {output}")
    folder = os.path.join(rd, "nightdrive-connect")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    sweep(folder)
    base = os.path.join(folder, sid)
    files = [base + e for e in (".pid", ".sock", ".ctl", ".conf", ".log", ".json")]
    proc = None
    shared = []   # a list: set from serve's body, read in stop()

    def stop(sig=None, _frame=None):
        if sig == signal.SIGTERM:
            # The viewer's side then says why it ended, not that the link was lost
            say(f"EXIT {os.uname().nodename} stopped sharing its screen")
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        remove(files)
        if shared:
            told(env, viewer, output, False)
        os._exit(0)

    for s in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT, signal.SIGPIPE):
        signal.signal(s, stop)
    with open(base + ".pid", "w") as f:
        f.write(str(os.getpid()))
    fd = os.open(base + ".conf", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.writelines(f"{k}={v}\n" for k, v in keyboard(env).items() if v)
    if not outs[output]["dpms"]:
        screen_on(env, output)
        say("WOKE")
    log = open(base + ".log", "w")
    try:
        # -R: the viewer's window size never resizes the computer's own screen
        proc = subprocess.Popen(["wayvnc", "-C", base + ".conf", "-o", output, "-R", "-n", os.uname().nodename,
                                 "-S", base + ".ctl", "-u", base + ".sock"],
                                env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    except OSError:
        say("EXIT wayvnc isn't installed")
        stop()
    end = time.monotonic() + START_WAIT
    while not os.path.exists(base + ".sock") and proc.poll() is None and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(READY)
    if proc.poll() is not None or not os.path.exists(base + ".sock"):
        say("EXIT " + last_line(base + ".log", "wayvnc didn't start"))
        stop()
    fd = os.open(base + ".json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"viewer": viewer, "output": output, "since": int(time.time())}, f)
    shared.append(True)
    say("READY")
    told(env, viewer, output, True)
    beat = time.clock_gettime(time.CLOCK_BOOTTIME)
    while True:
        ready, _, _ = select.select([0], [], [], 1.0)
        if ready:
            if not os.read(0, 4096):
                stop()   # EOF: ssh closed its end
            beat = time.clock_gettime(time.CLOCK_BOOTTIME)
        if proc.poll() is not None:
            say("EXIT " + last_line(base + ".log", f"wayvnc ended ({proc.returncode})"))
            stop()
        if time.clock_gettime(time.CLOCK_BOOTTIME) - beat > BEAT_TIMEOUT:
            stop()


def last_line(path, default):
    try:
        with open(path) as f:
            lines = [ln.strip() for ln in f if ln.strip()]
    except OSError:
        lines = []
    return lines[-1][:200] if lines else default


def main(argv):
    if argv[:1] == ["probe"]:
        probe()
    elif argv[:1] == ["serve"] and len(argv) in (3, 4):
        serve(*argv[1:])
    else:
        say("EXIT usage: probe | serve ID OUTPUT [VIEWER]")


if __name__ == "__main__":
    # Run as `python3 -Ic 'exec(...)' B64 ARGS` (lib.py): the arguments follow the script's own
    main(sys.argv[2:] if sys.argv[:1] == ["-c"] else sys.argv[1:])
