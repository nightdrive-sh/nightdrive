"""The signal bus's wire format, shared by the broker (broker.py) and its clients (hypr/scripts/signals, request.py).

A signal is one JSON object on one line (Dashboard #3747 › Viestin muoto):
  {"v": 1, "t": "mail.new", "kind": "event", "id": "a1b2c3d4", "ts": 1764246662.12, "src": "mail", "data": {…}}
and an optional "key": which one of many the signal is about (a display DP-1, a VM, a sound sink, a note), so a state
is kept per (t, key) and a rule can ask for one (#3767). kind is event (it happened), state (a value that holds until the next one: the broker keeps the latest, `retained`)
or request (an action that a rule may hold or cancel: request.py).

Two sockets in $XDG_RUNTIME_DIR/nightdrive/, mode 0600:
- emit.sock, datagram: one signal per datagram. Sending never waits: no reply, and with no broker it fails at once.
- signals.sock, stream: one JSON command per line, {"op": …}: emit (the same as a datagram, for clients that only
  have a stream, such as Quickshell's Socket), watch, recent, state, request. See broker.py.

Kept free of imports beyond the standard library's cheapest (no json, no re, no socket) for the emit path: a
process that sends one signal must start and finish in ≤ 10 ms (signals_perf_test.py), and importing json or
socket alone costs ~5 ms of that.
"""
import os

VERSION = 1
KINDS = ("event", "state", "request")
MAX_TOPIC = 64
MAX_SRC = 32
MAX_KEY = 128
MAX_DATAGRAM = 64 * 1024   # a signal is a small fact, not a payload; a path or a subject fits many times over
MAX_DEPTH = 64             # lists and objects inside each other; past it json.dumps may fail on what json.loads took
TOPIC_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_-")


def runtime_dir():
    """$XDG_RUNTIME_DIR/nightdrive: gone at logout, which suits a bus without history. Without XDG_RUNTIME_DIR there is
    no bus (FileNotFoundError, which every client reads as "no bus"): the session and its units always have it, and a
    test's bare environment must not reach the user's bus through /run/user/UID (#3816)."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base:
        raise FileNotFoundError("no XDG_RUNTIME_DIR: no signal bus")
    return os.path.join(base, "nightdrive")


def emit_path():
    return os.path.join(runtime_dir(), "emit.sock")


def stream_path():
    return os.path.join(runtime_dir(), "signals.sock")


def valid_topic(t):
    """Lower case words joined by dots (mail.new, sleep.request, user.backup-done): no wildcards, ≤ 64 characters."""
    if not isinstance(t, str) or not t or len(t) > MAX_TOPIC:
        return False
    for part in t.split("."):
        if not part or not TOPIC_CHARS.issuperset(part):
            return False
    return True


def valid_pattern(p):
    """A topic in which a whole word may be * (mail.*, *.request, *): what watch, recent and the catalogue take."""
    if p == "*":
        return True
    return isinstance(p, str) and 0 < len(p) <= MAX_TOPIC and all(
        w == "*" or (w and TOPIC_CHARS.issuperset(w)) for w in p.split("."))


def matcher(patterns):
    """A function topic → bool for a list of patterns. A * word matches one word, except as the last word, where it
    matches one or more (mail.* is mail.new and mail.sync.done; *.request any request): what one means by "everything
    under mail". Exact topics are a set lookup and the rest a short word compare, so a signal against a few hundred
    patterns stays well under a millisecond (signals_perf_test.py)."""
    patterns = list(patterns or ["*"])
    if "*" in patterns:
        return lambda t: True
    exact = frozenset(p for p in patterns if "*" not in p)
    wild = [tuple(p.split(".")) for p in patterns if "*" in p]

    def match(topic):
        if topic in exact:
            return True
        words = topic.split(".")
        for w in wild:
            n = len(w)
            if len(words) < n or (len(words) > n and w[-1] != "*"):
                continue
            if all(a == "*" or a == b for a, b in zip(w, words)):
                return True
        return False
    return match


def new_id():
    return os.urandom(4).hex()


def json_str(s):
    """A JSON string literal without importing json: the emit path's own, for topics, sources and k=v values."""
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"' or ch == "\\":
            out.append("\\" + ch)
        elif o < 0x20:
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def encode(topic, kind, data_json, src, ts, sid, key=None):
    """One signal as its line, from data already in JSON (an object literal): the emit path doesn't import json."""
    k = ',"key":' + json_str(key) if key else ""
    return ('{"v":%d,"t":%s,"kind":%s,"id":%s,"ts":%.3f,"src":%s%s,"data":%s}'
            % (VERSION, json_str(topic), json_str(kind), json_str(sid), ts, json_str(src), k, data_json))


def clean(v, depth=MAX_DEPTH):
    """v as it can be written in UTF-8: a lone surrogate (a file name that isn't UTF-8, read with surrogateescape)
    becomes ?, as .encode(errors="replace") makes it in the senders. ValueError when it is nested too deep. What the
    bus keeps goes through here, as one such text would fail every later save and `recent`, not only its own (#4684)."""
    if isinstance(v, str):
        return v if v.isascii() else v.encode(errors="replace").decode()
    if not isinstance(v, (dict, list)):
        return v
    if depth <= 0:
        raise ValueError(f"nested deeper than {MAX_DEPTH}")
    if isinstance(v, list):
        return [clean(x, depth - 1) for x in v]
    return {clean(k): clean(x, depth - 1) for k, x in v.items()}


def normalise(msg, now):
    """A signal as the broker accepts it, its missing fields filled, or (None, reason). The sender's id and ts are kept
    when sane, so a source that knows when a thing happened can say so; data must be an object."""
    if not isinstance(msg, dict):
        return None, "not an object"
    t = msg.get("t")
    if not valid_topic(t):
        return None, f"bad topic {t!r}"
    kind = msg.get("kind") or ("request" if t.endswith(".request") else "event")
    if kind not in KINDS:
        return None, f"bad kind {kind!r}"
    if (kind == "request") != t.endswith(".request"):
        return None, "a request's topic ends in .request, and only a request's"
    data = msg.get("data")
    data = {} if data is None else data
    if not isinstance(data, dict):
        return None, "data is not an object"
    src = msg.get("src")
    src = src[:MAX_SRC] if isinstance(src, str) and src else "unknown"
    ts = msg.get("ts")
    ts = float(ts) if isinstance(ts, (int, float)) and not isinstance(ts, bool) and now - 86400 < ts < now + 86400 else now
    sid = msg.get("id")
    sid = sid if isinstance(sid, str) and 0 < len(sid) <= 32 else new_id()
    out = {"v": VERSION, "t": t, "kind": kind, "id": sid, "ts": round(ts, 3), "src": src, "data": data}
    key = msg.get("key")
    if key is not None:
        if isinstance(key, (int, float)) and not isinstance(key, bool):
            key = str(key)
        if not isinstance(key, str) or len(key) > MAX_KEY:
            return None, f"bad key {key!r}: text, at most {MAX_KEY} characters"
        if key:
            out["key"] = key
    try:
        return clean(out), None
    except ValueError as e:
        return None, f"data: {e}"
