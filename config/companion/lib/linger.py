"""The end of a request answered with its body unread: a refusal (server.py do_POST's 403 and 413), a recording Recorder
stopped reading.

Closed right then, the kernel resets the connection for the bytes nobody read, and the client, still sending, gets a
broken pipe and loses the answer with it (#5807; the Hub's Ask Claude has the same in hub/ask/server.py, #5806).
"""
import socket
import time

import recorderview

SECONDS = 2         # an answered client may still take to send its body
# ... and its most bytes: the largest body a request has, a recording's. Nothing of it is kept, so the time is what
# limits a refused client: through tailscale serve it sends no faster than its network
MOST = recorderview.UPLOAD_MAX
CHUNK = 1024 * 1024


class Linger:
    """For a BaseHTTPRequestHandler, before it in the bases."""

    def finish(self):
        super().finish()
        if getattr(self, "command", None) not in (None, "GET", "HEAD"):     # these have no body left unread
            drain(self.connection)


def drain(conn):
    """Ends the answer, so the client has it now, then reads and throws away what still comes until the client closes:
    at most MOST bytes and SECONDS, so nobody refused holds a thread."""
    end, left = time.monotonic() + SECONDS, MOST
    try:
        conn.shutdown(socket.SHUT_WR)
        while left > 0 and (wait := end - time.monotonic()) > 0:
            conn.settimeout(wait)
            got = len(conn.recv(min(left, CHUNK)))
            if not got:
                break
            left -= got
    except OSError:         # the client went away, or the time is up
        pass
