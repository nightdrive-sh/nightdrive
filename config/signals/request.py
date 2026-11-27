"""Requests: an action sent as a signal first, so a rule may hold or cancel it (Dashboard #3747 › Pyynnöt).

The Sleep button doesn't put the computer to sleep itself: it asks the bus with sleep.request, and does the default
(sleep) only on `go`. The protocol, over signals.sock (wire.py):

  caller → {"op": "request", "msg": {"t": "sleep.request", "data": {…}}}
  broker → {"answer": "go", "id": …}                  nothing holds it: at once
           {"answer": "held", "id": …, "by": …, "text": …}, later {"answer": "go"|"cancel", "id": …}

The caller runs the default itself, so the bus can never keep the computer awake: no broker, a broken one, or no
answer in TIMEOUT means go. A hold ends in HOLD_MAX at the latest, with go. Phase 1 (#3751) has no rules yet, so the
broker always answers go at once; the client already follows held, so phase 3 changes only the broker's side.

Kept free of json and socket imports (wire.py says why): the answer is one short line of the broker's own making.
"""
import _socket, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import wire  # noqa: E402

TIMEOUT = 0.3      # s for the first answer; past it, go (the user pressed a button and must not wait)
HOLD_MAX = 60      # s a held request may wait for its rule's card before it goes anyway


def answer_of(line):
    """("go"|"held"|"cancel", the line) from one answer line, without json: {"answer":"go",…} as the broker writes it."""
    key = '"answer":"'
    i = line.find(key)
    if i < 0:
        return None, line
    j = line.find('"', i + len(key))
    word = line[i + len(key):j] if j > 0 else ""
    return (word if word in ("go", "held", "cancel") else None), line


def ask(topic, data_json="{}", src="cli", timeout=TIMEOUT, hold_max=HOLD_MAX, on_held=None):
    """Send a request and wait for its decision: (answer, why). answer is go or cancel; why says how it was reached:
    "nothing held it", "no bus", "no answer", "held, then …". on_held(line) is called when a rule holds it."""
    if not topic.endswith(".request") or not wire.valid_topic(topic):
        raise ValueError(f"not a request topic: {topic}")
    s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(wire.stream_path())
        msg = wire.encode(topic, "request", data_json, src, time.time(), wire.new_id())
        s.sendall(b'{"op":"request","msg":' + msg.encode() + b'}\n')
        buf = b""
        held = False
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return "go", "held too long" if held else "no answer"
            s.settimeout(left)
            chunk = s.recv(4096)
            if not chunk:
                return "go", "the bus closed" if held else "no answer"
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                word, text = answer_of(line.decode(errors="replace"))
                if word == "held" and not held:
                    held = True
                    deadline = time.monotonic() + hold_max
                    if on_held:
                        on_held(text)
                elif word in ("go", "cancel"):
                    return word, ("held, then " + word) if held else "nothing held it"
    except (FileNotFoundError, ConnectionRefusedError):
        return "go", "no bus"
    except (TimeoutError, OSError):
        return "go", "no answer"
    finally:
        s.close()


class Requests:
    """The broker's side: what answers a request. Rules that hold one come in phase 3 (#3753); until then nothing
    holds, and every request is answered go at once (and still passes the bus as a signal, for watchers)."""

    def decide(self, msg):
        """(answer, extra fields) for a request just received."""
        return "go", {}
