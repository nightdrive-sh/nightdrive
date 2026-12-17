"""A connection from a device that vanishes without closing it (asleep, off its network) ends within ~30 s (#4808).

Without this, the kernel keeps an accepted socket open for ever on a still screen (nothing sent, nothing to fail), and
for ~15 minutes of retransmissions with data in flight: the device's display, and the windows on it, stay on a screen
nobody sees, and three such leftovers reach listener.MAX_OPEN, so the device itself is refused when it comes back.
Keepalive probes find a silent peer; TCP_USER_TIMEOUT ends one that stops acknowledging what was sent. Used by
lib/listener.py, and by Companion's config/companion/lib/vncshare.py.
"""
import socket

IDLE = 15       # seconds without traffic before the first probe
INTERVAL = 5    # seconds between probes
COUNT = 3       # unanswered probes before the connection is dropped
USER_TIMEOUT = (IDLE + INTERVAL * COUNT) * 1000   # ms data may stay unacknowledged: the same 30 s


def keep_alive(sock):
    """Sets the options on an accepted TCP socket; one the system doesn't have is skipped (Linux has them all)."""
    options = [(socket.SOL_SOCKET, "SO_KEEPALIVE", 1), (socket.IPPROTO_TCP, "TCP_KEEPIDLE", IDLE),
               (socket.IPPROTO_TCP, "TCP_KEEPINTVL", INTERVAL), (socket.IPPROTO_TCP, "TCP_KEEPCNT", COUNT),
               (socket.IPPROTO_TCP, "TCP_USER_TIMEOUT", USER_TIMEOUT)]
    for level, name, value in options:
        opt = getattr(socket, name, None)
        if opt is None:
            continue
        try:
            sock.setsockopt(level, opt, value)
        except OSError:
            pass
