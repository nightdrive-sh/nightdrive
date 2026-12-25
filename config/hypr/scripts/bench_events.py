"""When a window or layer came to the screen, for nightdrive bench (#5925): Hyprland's event socket, timed as it is read.

A Wayland surface maps at its first buffer, so Hyprland's openwindow and openlayer events are the first frame, with
nothing asked of the app and no polling. Used on the desk (bench_apps.py) and inside the sandbox (bench_inside.py).
Times are time.time_ns(), which `date +%s%N` in a program's own start shares.
"""
import os
import socket
import threading
import time


def socket_path(env=os.environ):
    return os.path.join(env.get("XDG_RUNTIME_DIR", ""), "hypr", env.get("HYPRLAND_INSTANCE_SIGNATURE", ""), ".socket2.sock")


class Events:
    """with Events() as ev: ev.wait("openlayer", lambda data: …, since, timeout) -> when it came (ns), or None."""

    def __init__(self, path=None):
        self.path = path or socket_path()
        self.seen = []                      # (ns, event, data)
        self.came = threading.Condition()

    def __enter__(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(self.path)
        threading.Thread(target=self.read, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.sock.close()

    def read(self):
        rest = b""
        while True:
            try:
                got = self.sock.recv(65536)
            except OSError:
                return
            now = time.time_ns()
            if not got:
                return
            *lines, rest = (rest + got).split(b"\n")
            with self.came:
                for line in lines:
                    event, _, data = line.decode(errors="replace").partition(">>")
                    self.seen.append((now, event, data))
                self.came.notify_all()

    def find(self, event, match, since):
        return next((t for t, e, d in self.seen if t >= since and e == event and match(d)), None)

    def wait(self, event, match, since, timeout):
        with self.came:
            self.came.wait_for(lambda: self.find(event, match, since) is not None, timeout)
            return self.find(event, match, since)
