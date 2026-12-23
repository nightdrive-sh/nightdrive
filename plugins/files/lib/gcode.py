#!/usr/bin/env python3
"""A G-code file's picture and facts for the preview (peek.py) and the grid (thumbs.py), as model3d.py gives a 3D
model's (#5218).

The picture is the thumbnail the slicer put in the file as base64 comment lines (PrusaSlicer, OrcaSlicer, Bambu
Studio and Cura's plugin: "; thumbnail begin WxH LEN", also thumbnail_JPG and thumbnail_QOI; Creality Print: "; png
begin W*H ..." and jpg), the largest of them; QOI, which Qt can't read, is turned into PNG here. Without one, the
toolpath is drawn (toolpath.py) in a process of its own with a time and a memory limit: a huge file keeps its icon.

The facts are the slicer's own comments, at the file's start (Cura, Creality, Orca's header) or end (PrusaSlicer's
and Orca's config): the estimated print time, the filament used and the layer height.
"""
import base64, binascii, os, re, struct, subprocess, sys, zlib
from pathlib import Path

GCODES = (".gcode", ".gco")
HEAD_MAX = 16 << 20          # bytes read from the start for thumbnails: they come before the moves
LINE_MAX = 64 << 10          # bytes of one line read at a time
HEAD_MOVES = 400             # lines of moves after which no thumbnail is looked for any more
THUMB_MAX = 16 << 20         # bytes of base64 in one thumbnail block
FACTS_HEAD = 256 << 10       # bytes read from each end for the facts
FACTS_TAIL = 512 << 10
GCODE_MAX = 1 << 30          # bytes of a file whose toolpath is drawn at all
RENDER_TIMEOUT = 25          # s, as model3d.py
PNG, JPEG, QOI = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"qoif"
BEGIN = re.compile(rb"^;\s*(thumbnail(?:_(?:PNG|JPG|QOI))?|png|jpg)\s+begin\s+(\d+)\s*[x*]\s*(\d+)", re.I)
END = re.compile(rb"^;\s*(thumbnail(?:_(?:PNG|JPG|QOI))?|png|jpg)\s+end\b", re.I)


def is_gcode(path):
    return Path(path).suffix.lower() in GCODES


def _is_move(line):
    return line[:1] in (b"G", b"g") and line[1:2].isdigit()


def thumbnails(path):
    """[(w, h, bytes)] of each thumbnail in the file whose bytes are a PNG, JPEG or QOI; a broken block is left out"""
    out, block, size, used, held = [], None, None, 0, 0
    moves = 0
    with open(path, "rb") as f:
        # A line at most LINE_MAX at a time: a file with no newline isn't read whole into peek.py's or thumbs.py's
        # memory, which have no limit of their own (only toolpath.py's process has)
        while used <= HEAD_MAX and moves <= HEAD_MOVES and (line := f.readline(LINE_MAX)):
            used += len(line)
            line = line.strip()
            if block is not None:
                if END.match(line):
                    try:
                        data = base64.b64decode(b"".join(block), validate=True)
                        if data.startswith((PNG, JPEG, QOI)):
                            out.append((size[0], size[1], data))
                    except (binascii.Error, ValueError):
                        pass
                    block = None
                elif line.startswith(b";"):
                    block.append(line[1:].strip())
                    held += len(block[-1])          # a running count: summing the block on each line was quadratic
                    if held > THUMB_MAX:
                        block = None
                else:                   # a command inside a block: it was never closed
                    block = None
                continue
            m = BEGIN.match(line)
            if m:
                block, size, held = [], (int(m.group(2)), int(m.group(3))), 0
            elif _is_move(line):
                moves += 1
    return out


def qoi_to_png(data):
    """A QOI picture (qoiformat.org) as PNG bytes; None when it is broken"""
    if len(data) < 14 or not data.startswith(QOI):
        return None
    w, h, ch = struct.unpack(">IIB", data[4:13])
    if not (0 < w <= 4096 and 0 < h <= 4096):
        return None
    px, seen, r, g, b, a = bytearray(), [(0, 0, 0, 0)] * 64, 0, 0, 0, 255
    i, n, end = 14, w * h, len(data) - 8
    count = 0
    while count < n:
        if i >= end:
            return None
        t = data[i]
        i += 1
        if t == 0xFE:
            r, g, b = data[i:i + 3]; i += 3
        elif t == 0xFF:
            r, g, b, a = data[i:i + 4]; i += 4
        elif t >> 6 == 0:
            r, g, b, a = seen[t]
        elif t >> 6 == 1:
            r = (r + (t >> 4 & 3) - 2) & 255; g = (g + (t >> 2 & 3) - 2) & 255; b = (b + (t & 3) - 2) & 255
        elif t >> 6 == 2:
            dg = (t & 63) - 32
            t2 = data[i]; i += 1
            r = (r + dg + (t2 >> 4) - 8) & 255; g = (g + dg) & 255; b = (b + dg + (t2 & 15) - 8) & 255
        else:
            run = (t & 63) + 1
            px += bytes((r, g, b, a)) * min(run, n - count)
            count += run
            continue
        seen[(r * 3 + g * 5 + b * 7 + a * 11) % 64] = (r, g, b, a)
        px += bytes((r, g, b, a))
        count += 1
    rows = b"".join(b"\0" + bytes(px[y * w * 4:(y + 1) * w * 4]) for y in range(h))

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    return (PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def embedded(path):
    """The largest thumbnail's bytes, PNG or JPEG (a QOI turned into PNG), or None"""
    try:
        found = thumbnails(path)
    except OSError:
        return None
    for _w, _h, data in sorted(found, key=lambda t: t[0] * t[1], reverse=True):
        if data.startswith(QOI):
            data = qoi_to_png(data)
        if data:
            return data
    return None


def render(path, out, timeout=RENDER_TIMEOUT, run=subprocess.run):
    """The toolpath drawn into out (a PNG); False when it can't be in time"""
    try:
        if os.path.getsize(path) > GCODE_MAX:
            return False
        r = run([sys.executable, "-I", str(Path(__file__).with_name("toolpath.py")), str(path), str(out),
                 str(os.getpid())], capture_output=True, timeout=timeout)
        return r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0
    except (OSError, subprocess.SubprocessError):
        return False


def picture(path, out_dir, timeout=RENDER_TIMEOUT, run=subprocess.run):
    """The file's picture written into out_dir (picture.png or picture.jpg); its path, or None. run: what starts the
    drawing (thumbs.py's own, leftovers.run, ends it when the run is stopped)"""
    data = embedded(path)
    if data:
        out = Path(out_dir) / ("picture.png" if data.startswith(PNG) else "picture.jpg")
        out.write_bytes(data)
        return out
    out = Path(out_dir) / "picture.png"
    return out if render(path, out, timeout, run) else None


# The facts. Each comment is split on ";" (Orca puts two on a line) and then at its first "=" or ":".
def _comments(path):
    """{key: value} of the comments at both ends of the file, keys lower case; the first one of a key wins"""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(FACTS_HEAD)
        tail = b""
        if size > FACTS_HEAD:
            f.seek(max(FACTS_HEAD, size - FACTS_TAIL))
            tail = f.read()
    found = {}
    for line in (head + b"\n" + tail).decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line.startswith(";") or len(line) > 400:
            continue
        for part in line.split(";"):
            m = re.match(r"\s*([^=:]+?)\s*[=:]\s*(.*?)\s*$", part)
            if m and m.group(2):
                found.setdefault(m.group(1).lower(), m.group(2))
    return found


def _numbers(text):
    """The sum of a value's numbers ("12.3, 0.0" for two extruders), None without any"""
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text or "")]
    return sum(nums) if nums else None


def _seconds(text):
    """"1d 2h 3m 4s" (PrusaSlicer, Orca) or plain seconds (Cura's ;TIME:) in seconds, None when it isn't either"""
    if not text:
        return None
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*([dhms])", text)
    if parts:
        return sum(float(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u] for n, u in parts)
    try:
        return float(text)
    except ValueError:
        return None


def _first(c, *keys):
    return next((c[k] for k in keys if c.get(k)), None)


def facts(path):
    """{"time": s, "length": mm, "weight": g, "layer": mm}, each only when the slicer said it"""
    try:
        c = _comments(path)
    except OSError:
        return {}
    out = {}
    t = _seconds(_first(c, "total estimated time", "estimated printing time (normal mode)", "time",
                        "estimated printing time"))
    if t:
        out["time"] = t
    mm = _numbers(_first(c, "total filament length [mm]", "filament used [mm]"))
    if mm is None and (m := _numbers(c.get("filament used"))) is not None:   # Cura and Creality: metres
        mm = m * 1000
    if mm:
        out["length"] = mm
    g = _numbers(_first(c, "total filament weight [g]", "total filament used [g]", "filament used [g]"))
    if g:
        out["weight"] = g
    layer = _numbers(_first(c, "layer_height", "layer height"))
    if layer:
        out["layer"] = layer
    return out


def described(f):
    """facts() as the preview's words: {"time": "1 h 14 min", "filament": "7.50 m, 22.4 g", "layer": "0.2 mm"}"""
    out = {}
    if f.get("time"):
        m = round(f["time"] / 60)
        out["time"] = f"{m // 60} h {m % 60} min" if m >= 60 else f"{max(m, 1)} min"
    amounts = ([f"{f['length'] / 1000:.2f} m"] if f.get("length") else []) + \
              ([f"{f['weight']:.1f} g"] if f.get("weight") else [])
    if amounts:
        out["filament"] = ", ".join(amounts)
    if f.get("layer"):
        out["layer"] = f"{f['layer']:g} mm"
    return out
