"""The computer's own screen for the app's Desktop view (protocol.md › Desktop, #3185, #4362): POST /api/vnc/start and
/api/vnc/stop.

A start runs wayvnc on one of the desk's outputs with a password made for that start alone, and answers where to
connect. wayvnc itself listens only on a Unix socket: the port the app connects to is ours, on the computer's Tailscale
IPv4 address alone (never the LAN's), and it takes a connection only from Tailscale's own addresses, then relays it to
wayvnc. Linux would take a packet for the Tailscale address on any interface, so the address alone isn't enough: a
machine on the same Wi-Fi could route to it.

Auth is Apple's Diffie-Hellman (relax_encryption): the app's RoyalVNCKit has no RSA-AES or VeNCrypt, and Tailscale's
WireGuard encrypts the link anyway. It stops by itself when no client came within CONNECT_WAIT of the start, once the
last one has been gone GRACE seconds, or when wayvnc exits; a new start (another output) replaces it.

Extend (#4364, #4395) shares a screen of its own instead: a virtual monitor of the device's size (EXTEND_OUTPUT), made
and removed by VNC Display's own code (plugins/vnc-display/lib/headless.py: its line in the state file
config/hypr/virtual-display.lua reads, then the headless output), beside the desk like an iPad of VNC Display's, or
far off for a phone. Every stop removes it, after wayvnc: wayvnc would move to a desk screen as its output went.

While it runs, STATE says so for the top bar's mark (topbar/scripts/status › screenshare), and the bar is told at
once (refresh). The bar's mark's menu (ScreenshareMenu.qml) stops it with `wayvncctl -S CONTROL wayvnc-exit`, which ends wayvnc
and so this.
"""
import ipaddress
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time

# VNC Display's virtual screens, with no need for the plugin to be on: only its library, in the same checkout. Appended,
# so none of its names hide ours
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "plugins", "vnc-display", "lib"))
try:
    import headless  # noqa: E402
except ImportError:     # Companion copied without the rest of Nightdrive (the iOS app's simulator tests): mirror only
    headless = None
try:
    # An app that vanishes without closing (the phone asleep, off its network) lets go within ~30 s (#4808)
    from keepalive import keep_alive  # noqa: E402
except ImportError:
    def keep_alive(sock):
        pass

TAILSCALE = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
PORTS = range(5970, 5980)   # VNC Display's devices take 5900 up, the sandboxes 5901 up
USERNAME = "companion"
FPS = 30
CONNECT_WAIT = 60   # seconds a start waits for the app's connection before it stops
GRACE = 10          # seconds after the last connection went: the app reconnecting (a network change) doesn't need a start
START_WAIT = 5      # seconds wayvnc has to make its socket
READY = 0.5         # seconds more before the answer: a client there as wayvnc starts capturing makes it die (vnc-display)
MAX_CLIENTS = 2     # connections at once: the app's, and one more while it reconnects
TICK = 1.0          # seconds between the watcher's looks
VIRTUAL = "HEADLESS-"   # VNC Display's and the sandbox's own outputs (virtual-display.lua): not the desk's screens
EXTEND_OUTPUT = "HEADLESS-COMPANION"   # Extend's screen; VNC Display's are HEADLESS-<device>, so a device can't be named so
EXTEND_SIZES = range(200, 8193)   # pixels a side
EXTEND_SCALES = (1, 2, 3)   # UIScreen's scales; another is rounded to one
PHONE = 600   # points: a device narrower than this is a phone, its screen put far off the desk (virtual-display.lua: away)


def run_dir():
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base:
        raise Unavailable("No runtime folder (XDG_RUNTIME_DIR)")
    return os.path.join(base, "nightdrive", "companion-vnc")


class Unavailable(Exception):
    """The computer can't share its screen now (no wayvnc, no Tailscale address): 503 with why"""


def _out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def outputs():
    """The desk's screens, the focused one first: [{name, label, width, height}] (pixels, as wayvnc sends them)"""
    try:
        mons = json.loads(_out("hyprctl", "-j", "monitors"))
    except ValueError:
        return []
    found = []
    for m in mons:
        name = m.get("name", "")
        if not name or name.startswith(VIRTUAL) or m.get("disabled"):
            continue
        label = "Built-in display" if name.startswith(("eDP", "LVDS", "DSI")) else \
            " ".join(x for x in (m.get("make"), m.get("model")) if x).strip() or name
        found.append({"name": name, "label": label, "width": m.get("width"), "height": m.get("height"),
                      "focused": bool(m.get("focused"))})
    found.sort(key=lambda o: not o["focused"])
    for o in found:
        del o["focused"]
    return found


def tailnet_address():
    for line in _out("tailscale", "ip", "-4").splitlines():
        if line.strip():
            return line.strip()
    return ""


def keyboard():
    """The desk's layout for wayvnc's virtual keyboard: the app sends keysyms, and ä or an AltGr symbol lands only in
    the layout that has it (as vnc-display's serve.py)"""
    def opt(name):
        try:
            v = json.loads(_out("hyprctl", "-j", "getoption", f"input:{name}")).get("str", "")
        except (ValueError, AttributeError):
            v = ""
        return v.split(",")[0].strip()
    return {"xkb_layout": opt("kb_layout"), "xkb_variant": opt("kb_variant")}


def refresh_bar():
    try:
        subprocess.Popen(["qs", "ipc", "call", "bar", "refresh"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def log(msg):
    print("companion: vnc:", msg, flush=True)


class Share:
    """One wayvnc at a time. address, networks and refresh are the test's to change."""

    def __init__(self, address=tailnet_address, networks=TAILSCALE, refresh=refresh_bar):
        self.address, self.networks, self.refresh = address, networks, refresh
        self.lock = threading.Lock()
        self.run = None     # the running one: a dict (below), or None
        self.cleanup()

    # -- the files

    def path(self, name):
        return os.path.join(run_dir(), name)

    def cleanup(self):
        """What a server that didn't end cleanly left: its wayvnc died with the service's cgroup, its files didn't"""
        try:
            d = run_dir()
        except Unavailable:
            return
        if os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)
            self.refresh()
        if headless and (headless.has_line(EXTEND_OUTPUT) or EXTEND_OUTPUT in headless.outputs()):
            self._unmake()     # Extend's screen, left by a server that died with it

    def write_state(self, run):
        data = {"output": run["output"], "watched": run["open"] > 0, "since": run["started"],
                "control": self.path("control")}
        tmp = self.path("state.json.new")
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, self.path("state.json"))

    # -- start and stop

    def start(self, output=None, extend=None):
        """extend: (width, height, scale) for a screen of its own in that size (extend_size checks it), else output's"""
        if not shutil.which("wayvnc"):
            raise Unavailable("wayvnc isn't installed (sudo dnf install wayvnc)")
        if extend and headless is None:
            raise Unavailable("This Nightdrive has no virtual screens (plugins/vnc-display)")
        outs = outputs()
        if not outs and not extend:
            raise Unavailable("No screen to share")
        if extend:
            output = EXTEND_OUTPUT
        elif output is None:
            output = outs[0]["name"]
        elif output not in [o["name"] for o in outs]:
            raise ValueError(f"No such screen: {output}")
        address = self.address()
        if not address:
            raise Unavailable("Tailscale has no address on this computer")
        with self.lock:
            self._stop("a new start")
            if extend:
                self._make(*extend)
            try:
                run = self._start(output, address)
            except BaseException:
                if extend:
                    self._unmake()
                raise
            run["virtual"] = bool(extend)
            self.run = run
        threading.Thread(target=self._watch, args=(run,), daemon=True).start()
        self.refresh()
        log(f"sharing {output} on {address}:{run['port']}")
        return {"host": address, "port": run["port"], "username": USERNAME, "password": run["password"],
                "output": output, "outputs": outs, "mode": "extend" if extend else "mirror"}

    def _make(self, width, height, scale):
        """Extend's screen, once Hyprland has it at its size: its line first, which the reload a new output brings reads"""
        place = "away" if min(width, height) / scale < PHONE else "beside"
        # Its workspace named, as vnc-display add does, so make_output waits for it too: wayvnc capturing while
        # Hyprland still moves workspaces dies. None free (four VNC Display devices): virtual-display.lua gives none
        ws = headless.free_workspace(EXTEND_OUTPUT)
        line = f"{EXTEND_OUTPUT} {width}x{height}@60 {scale} {place}" + (f" {ws}" if ws else "")
        headless.set_line(EXTEND_OUTPUT, line)
        if not headless.make_output(EXTEND_OUTPUT, log=log):
            self._unmake()
            raise Unavailable("The virtual screen couldn't be made")
        log(f"made {EXTEND_OUTPUT} at {width}x{height}, scale {scale}, {place}")

    def _unmake(self):
        """Its windows to the main screen, the output gone, then its line (a line alone only waits for a screen)"""
        headless.remove_output(EXTEND_OUTPUT)
        headless.set_line(EXTEND_OUTPUT, None)

    def _start(self, output, address):
        d = run_dir()
        os.makedirs(d, mode=0o700, exist_ok=True)
        sock = None
        for port in PORTS:
            try:
                sock = socket.create_server((address, port), family=socket.AF_INET6 if ":" in address else socket.AF_INET)
                break
            except OSError:
                continue
        if sock is None:
            raise Unavailable(f"No free port from {PORTS.start} to {PORTS.stop - 1}")
        password = secrets.token_urlsafe(12)   # 16 characters; Apple DH takes up to 64
        conf = self.path("wayvnc.conf")
        fd = os.open(conf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # the password: the user's alone from the start
        with os.fdopen(fd, "w") as f:
            f.write(f"enable_auth=true\nrelax_encryption=true\nusername={USERNAME}\npassword={password}\n")
            f.writelines(f"{k}={v}\n" for k, v in keyboard().items() if v)
        vnc = self.path("vnc.sock")
        for p in (vnc, self.path("control")):
            try:
                os.remove(p)
            except FileNotFoundError:
                pass
        # -r: the pointer drawn into the picture, as the app draws none of its own. -R: the client doesn't resize the
        # desk's screen. -u: wayvnc on a Unix socket, the address being its path (our port relays to it)
        proc = subprocess.Popen(["wayvnc", "-C", conf, "-o", output, "-r", "-R", "-f", str(FPS),
                                 "-S", self.path("control"), "-u", vnc], stdin=subprocess.DEVNULL)
        end = time.monotonic() + START_WAIT
        while not os.path.exists(vnc) and proc.poll() is None and time.monotonic() < end:
            time.sleep(0.05)
        if not os.path.exists(vnc):
            sock.close()
            if proc.poll() is None:
                proc.terminate()
            raise Unavailable("wayvnc didn't start")
        time.sleep(READY)
        run = {"proc": proc, "sock": sock, "port": sock.getsockname()[1], "password": password, "output": output,
               "started": time.time(), "open": 0, "seen": False, "last": time.monotonic(), "conns": set()}
        self.write_state(run)
        threading.Thread(target=self._accept, args=(run,), daemon=True).start()
        return run

    def stop(self, why="stopped"):
        with self.lock:
            stopped = self._stop(why)
        if stopped:
            self.refresh()
        return stopped

    def _stop(self, why):
        run, self.run = self.run, None
        if not run:
            return False
        try:
            run["sock"].shutdown(socket.SHUT_RDWR)    # wakes _accept: a close alone leaves it listening there
        except OSError:
            pass
        run["sock"].close()
        for c in list(run["conns"]):
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if run["proc"].poll() is None:
            run["proc"].terminate()
            try:
                run["proc"].wait(3)
            except subprocess.TimeoutExpired:
                run["proc"].kill()
        if run.get("virtual"):
            self._unmake()     # after wayvnc: it would move to a desk screen as its output went
        for name in ("state.json", "wayvnc.conf", "vnc.sock", "control"):
            try:
                os.remove(self.path(name))
            except FileNotFoundError:
                pass
        log(f"{run['output']} no longer shared: {why}")
        return True

    def post(self, parts, body):
        return post(self, parts, body)

    def state(self):
        """{output, watched} while it runs, else None"""
        run = self.run
        return {"output": run["output"], "watched": run["open"] > 0} if run else None

    # -- the connections

    def _allowed(self, peer):
        try:
            ip = ipaddress.ip_address(peer.split("%")[0])
        except ValueError:
            return False
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return any(ip in n for n in self.networks if n.version == ip.version)

    def _accept(self, run):
        while True:
            try:
                client, peer = run["sock"].accept()
            except OSError:
                return      # stopped: the socket closed
            if not self._allowed(peer[0]) or run["open"] >= MAX_CLIENTS:
                log(f"refused {peer[0]}")
                client.close()
                continue
            keep_alive(client)
            inner = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                inner.connect(self.path("vnc.sock"))
            except OSError as e:
                log(f"couldn't reach wayvnc: {e}")
                client.close()
                inner.close()
                continue
            with self.lock:
                if self.run is not run:
                    client.close()
                    inner.close()
                    return
                run["open"] += 1
                run["seen"] = True
                run["conns"].update((client, inner))
                self.write_state(run)
            self.refresh()
            log(f"{peer[0]} connected")
            threading.Thread(target=self._relay, args=(run, client, inner, peer[0]), daemon=True).start()

    def _relay(self, run, client, inner, peer):
        def pipe(a, b):
            try:
                while data := a.recv(65536):
                    b.sendall(data)
            except OSError:
                pass
            for s in (a, b):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        back = threading.Thread(target=pipe, args=(inner, client), daemon=True)
        back.start()
        pipe(client, inner)
        back.join()
        client.close()
        inner.close()
        with self.lock:
            run["open"] -= 1
            run["last"] = time.monotonic()
            run["conns"].discard(client)
            run["conns"].discard(inner)
            if self.run is run:
                self.write_state(run)
        self.refresh()
        log(f"{peer} left")

    def _watch(self, run):
        """Stops it when nobody came, everyone left, or wayvnc exited (the bar's mark, a crash)"""
        while self.run is run:
            time.sleep(TICK)
            why = None
            if run["proc"].poll() is not None:
                why = f"wayvnc exited ({run['proc'].returncode})"
            elif run.get("virtual") and EXTEND_OUTPUT not in headless.outputs():
                why = "its screen was removed"    # wayvnc then shows a desk screen: stop it at once
            elif run["open"] == 0 and time.monotonic() - run["last"] > (GRACE if run["seen"] else CONNECT_WAIT):
                why = "the app left" if run["seen"] else "the app didn't connect"
            if why:
                with self.lock:
                    stopped = self.run is run and self._stop(why)
                if stopped:
                    self.refresh()
                return


class Demo:
    """The demo shares nothing"""

    def start(self, output=None, extend=None):
        raise Unavailable("The demo doesn't share a screen")

    def stop(self, why="stopped"):
        return False

    def state(self):
        return None

    def post(self, parts, body):
        return post(self, parts, body)


def extend_size(body):
    """(width, height, scale) from Extend's start: whole pixels, scale one of EXTEND_SCALES (another rounded to the
    nearest), and each side cut to a multiple of it, so Hyprland takes the scale as it is (logical pixels whole)"""
    width, height, scale = body.get("width"), body.get("height"), body.get("scale", 2)
    for v in (width, height, scale):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("extend needs width, height and scale as numbers")
    scale = min(EXTEND_SCALES, key=lambda s: abs(s - scale))
    width, height = int(width) // scale * scale, int(height) // scale * scale
    if width not in EXTEND_SIZES or height not in EXTEND_SIZES:
        raise ValueError(f"width and height are {EXTEND_SIZES.start} to {EXTEND_SIZES.stop - 1} pixels")
    return width, height, scale


def post(share, parts, body):
    """POST /api/vnc/start {output?} or {mode: "extend", width, height, scale}, and /api/vnc/stop: (status, body) for
    server.py"""
    body = body if isinstance(body, dict) else {}
    try:
        if parts == ["start"]:
            mode = body.get("mode", "mirror")
            if mode == "extend":
                return 200, share.start(extend=extend_size(body))
            if mode != "mirror":
                raise ValueError("mode is mirror or extend")
            output = body.get("output")
            if output is not None and not isinstance(output, str):
                raise ValueError("output is a screen's name")
            return 200, share.start(output or None)
        if parts == ["stop"]:
            share.stop("the app stopped it")
            return 200, {"ok": True}
    except ValueError as e:
        return 400, {"error": str(e)}
    except Unavailable as e:
        return 503, {"error": str(e)}
    except OSError as e:
        return 500, {"error": f"It didn't work: {e}"}
    return 404, {"error": "No such request"}
