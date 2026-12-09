"""Which layer is being printed, and of how many (#4792). OctoPrint tells only how far it has read the file, and a status
comes every few seconds from the window, the bar and the menu: reading the whole G-code each time took 57 ms and 122 MB
for 109 MB of it. So the layers are counted once per file, and the one being printed from where the last status was,
remembered beside plate.gcode by its size and time."""
import contextlib
import json
import os
import tempfile

LAYER = b";LAYER_CHANGE"
CHUNK = 1 << 20


def count(f, start, end):
    """LAYER in f between start and end, a chunk at a time. Each chunk is read after the last one's end but a few bytes,
    too few to hold a whole LAYER, so one across two chunks is counted once."""
    f.seek(start)
    n, tail, at = 0, b"", start
    while at < end:
        chunk = f.read(min(CHUNK, end - at))
        if not chunk:
            break
        at += len(chunk)
        data = tail + chunk
        n += data.count(LAYER)
        tail = data[-(len(LAYER) - 1):]
    return n


def memo_path(path):
    return os.path.join(os.path.dirname(path), "." + os.path.basename(path) + ".layers")


def recall(path, st):
    try:
        with open(memo_path(path), encoding="utf-8") as f:
            m = json.load(f)
        if m["size"] == st.st_size and m["mtime"] == st.st_mtime_ns:
            return {k: int(m[k]) for k in ("size", "mtime", "layers", "at", "done")}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def remember(path, m):
    """Written whole or not at all: the window, the bar and the menu may ask at the same moment."""
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".layers-", dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(m, f)
        os.replace(tmp, memo_path(path))
    except OSError:
        if tmp:
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def layer(path, position, size):
    """(layer being printed, layers): (None, None) when the file here isn't the one the printer has (sliced again since)."""
    try:
        st = os.stat(path)
        if position is None or st.st_size != size:
            return None, None
        position = max(0, min(int(position), size))
        m = recall(path, st)
        fresh = m is None
        with open(path, "rb") as f:
            if fresh:
                m = {"size": size, "mtime": st.st_mtime_ns, "layers": count(f, 0, size), "at": 0, "done": 0}
            if position >= m["at"]:
                # Those that end after where it was: one that began a little before it wasn't counted then
                done = m["done"] + count(f, max(0, m["at"] - len(LAYER) + 1), position)
            else:
                done = count(f, 0, position)
    except OSError:
        return None, None
    if fresh or (m["at"], m["done"]) != (position, done):
        m.update(at=position, done=done)
        remember(path, m)
    return done, m["layers"]
