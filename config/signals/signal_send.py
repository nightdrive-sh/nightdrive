"""One signal from Python to the bus, for whoever has something to tell (the apps' lib/signal_emit.py and the others that
bus_isolation_test.py lists): a datagram to its emit socket (wire.py). It never waits and never fails, so a change never
depends on the bus. Apart from wire.py, which stays free of json and socket for `signals emit`."""
import json
import socket
import time
import uuid

import wire


def send(src, topic, data, key=None, kind="event", ts=None):
    """True when the bus had it; False with no bus (not running, or no XDG_RUNTIME_DIR: wire.runtime_dir). A name that
    isn't UTF-8 goes out with ? in it (#4684). ts: when it happened, if not now."""
    msg = {"v": wire.VERSION, "t": topic, "kind": kind, "id": uuid.uuid4().hex[:8],
           "ts": time.time() if ts is None else ts, "src": src, "data": data, **({"key": key} if key else {})}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.setblocking(False)
            s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), wire.emit_path())
        return True
    except OSError:
        return False
