#!/usr/bin/env python3
"""A G-code file's toolpath as a still picture, for one without a thumbnail of its own (gcode.py, #5218): the moves
that extrude, seen from the front left and a little above, in the same grey as a 3D model's still (Forge's
render.py), lighter towards the top and every other layer a shade darker, so the layers show.

Run as a process of its own by gcode.render(), which gives up on it after its timeout; model3d's limits hold its
memory and CPU and end it with the process that asked. It needs numpy, which Forge's install brings.

    toolpath.py GCODE OUT.png [PARENT_PID]
"""
import array, math, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SIZE = 512
OVER = 2                     # drawn this many times bigger and averaged, for smooth edges
MARGIN = 0.06
LINE = 0.45                  # mm: an extruded line's width, which it is drawn with
GREY = (205.0, 208.0, 214.0)
SIDE, ABOVE = -30, 40        # degrees: higher than a model's still, as most prints are flat
ARC_STEP = 1.0               # mm of an arc (G2, G3) per straight piece
CHUNK = 1 << 21              # points at a time
PURGE_GAP = 15               # mm around the print's upper layers that its first layer's lines may reach (a skirt)


def segments(lines):
    """array('f') of x0 y0 z0 x1 y1 z1 for each move that extrudes. Absolute and relative moves and extrusion (G90,
    G91, M82, M83), G92 and arcs (G2, G3, by I and J) are followed; travel, retraction and the rest are not drawn."""
    out = array.array("f")
    pos = {"X": 0.0, "Y": 0.0, "Z": 0.0, "E": 0.0}
    absolute, e_absolute = True, True
    for raw in lines:
        if raw[:1] not in b"GgMm":         # most comments, at once
            continue
        code = raw.split(b";", 1)[0].split()
        if not code:
            continue
        cmd = code[0].upper()
        if cmd in (b"G0", b"G1", b"G00", b"G01", b"G2", b"G3", b"G02", b"G03", b"G92"):
            args = {}
            for w in code[1:]:
                try:
                    args[chr(w[0]).upper()] = float(w[1:])
                except (ValueError, IndexError):
                    pass
            if cmd == b"G92":
                pos.update({k: v for k, v in args.items() if k in pos})
                continue
            new = dict(pos)
            for k in "XYZ":
                if k in args:
                    new[k] = args[k] if absolute else pos[k] + args[k]
            extrudes = False
            if "E" in args:
                e = args["E"] if e_absolute else pos["E"] + args["E"]
                extrudes = e > pos["E"] + 1e-9
                new["E"] = e
            if extrudes and (new["X"], new["Y"]) != (pos["X"], pos["Y"]):
                if cmd in (b"G2", b"G3", b"G02", b"G03") and ("I" in args or "J" in args):
                    _arc(out, pos, new, args.get("I", 0.0), args.get("J", 0.0), cmd in (b"G2", b"G02"))
                else:
                    out.extend((pos["X"], pos["Y"], pos["Z"], new["X"], new["Y"], new["Z"]))
            pos = new
        elif cmd == b"G90":
            absolute = e_absolute = True
        elif cmd == b"G91":
            absolute = e_absolute = False
        elif cmd == b"M82":
            e_absolute = True
        elif cmd == b"M83":
            e_absolute = False
    return out


def _arc(out, start, end, i, j, clockwise):
    """An arc from start to end around start + (i, j), as straight pieces"""
    cx, cy = start["X"] + i, start["Y"] + j
    r = math.hypot(i, j)
    a0 = math.atan2(start["Y"] - cy, start["X"] - cx)
    a1 = math.atan2(end["Y"] - cy, end["X"] - cx)
    sweep = a1 - a0
    if clockwise and sweep >= 0:
        sweep -= 2 * math.pi
    elif not clockwise and sweep <= 0:
        sweep += 2 * math.pi
    n = max(1, min(360, int(abs(sweep) * r / ARC_STEP)))
    x, y, z = start["X"], start["Y"], start["Z"]
    for k in range(1, n + 1):
        t = k / n
        nx, ny = (cx + r * math.cos(a0 + sweep * t), cy + r * math.sin(a0 + sweep * t)) if k < n else (end["X"], end["Y"])
        nz = start["Z"] + (end["Z"] - start["Z"]) * t
        out.extend((x, y, z, nx, ny, nz))
        x, y, z = nx, ny, nz


def camera(np):
    side, above = math.radians(SIDE), math.radians(ABOVE)
    to = np.array([math.sin(side) * math.cos(above), -math.cos(side) * math.cos(above), math.sin(above)])
    right = np.cross([0, 0, 1], to)
    right /= np.linalg.norm(right)
    return np.array([right, np.cross(to, right), to])


def draw(segs, size=SIZE):
    """size x size x 4 bytes of the toolpath, clear around it; None when nothing extrudes"""
    import numpy as np
    if len(segs) == 0:
        return None
    s = _without_purge(np, np.frombuffer(segs, dtype=np.float32).astype(np.float64).reshape(-1, 2, 3))
    n = size * OVER
    cam = camera(np)
    p = s @ cam.T
    lo, hi = p.reshape(-1, 3).min(axis=0), p.reshape(-1, 3).max(axis=0)
    scale = n * (1 - 2 * MARGIN) / max((hi - lo)[:2].max(), 1e-9)
    p[:, :, :2] = (p[:, :, :2] - (lo + hi)[:2] / 2) * scale + n / 2
    # How high each line is in the print, and which layer: every other one a shade darker
    z = s[:, 0, 2]
    zlo, zhi = z.min(), z.max()
    height = (z - zlo) / max(zhi - zlo, 1e-9)
    layer = np.unique(np.round(z, 3), return_inverse=True)[1].reshape(-1)
    shade = (0.5 + 0.5 * height) * np.where(layer % 2, 0.9, 1.0)
    length = np.ceil(np.hypot(*(p[:, 1, :2] - p[:, 0, :2]).T)).astype(np.int64) + 1
    ends = np.cumsum(length)
    depth, colour = np.full(n * n, -np.inf), np.zeros(n * n)
    start = 0
    while start < len(p):
        before = ends[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(ends, before + CHUNK)))
        which = np.repeat(np.arange(start, stop), length[start:stop])
        offset = np.arange(len(which)) - np.repeat(ends[start:stop] - length[start:stop] - before, length[start:stop])
        t = offset / np.maximum(length[which] - 1, 1)
        at = p[which, 0] + t[:, None] * (p[which, 1] - p[which, 0])
        x, y = at[:, 0].astype(np.int64), n - 1 - at[:, 1].astype(np.int64)
        pixel = np.clip(y, 0, n - 1) * n + np.clip(x, 0, n - 1)
        order = np.argsort(at[:, 2], kind="stable")          # the nearest is written last and stays
        pixel, d, c = pixel[order], at[order, 2], shade[which][order]
        nearer = d > depth[pixel]
        depth[pixel[nearer]], colour[pixel[nearer]] = d[nearer], c[nearer]
        start = stop
    depth, colour = _widen(np, depth.reshape(n, n), colour.reshape(n, n), int(round(LINE / 2 * scale)))
    hit = np.isfinite(depth).reshape(size, OVER, size, OVER)
    cover = hit.mean(axis=(1, 3))
    light = np.where(hit, colour.reshape(size, OVER, size, OVER), 0).sum(axis=(1, 3)) / np.maximum(hit.sum(axis=(1, 3)), 1)
    return np.dstack([light[:, :, None] * np.array(GREY), cover * 255]).round().astype(np.uint8)


def _without_purge(np, s):
    """Without the line the printer primes its nozzle with at the bed's edge, which would shrink the print to a corner
    of the picture: lines of the two lowest heights (the purge is often a little above the first layer) more than
    PURGE_GAP mm from where the layers above them are. A skirt or brim stays; a print of two layers keeps everything."""
    z = np.round(s[:, :, 2].min(axis=1), 3)
    heights = np.unique(z)
    if len(heights) < 3:
        return s
    above = z >= heights[2]
    lo = s[above][:, :, :2].reshape(-1, 2).min(axis=0) - PURGE_GAP
    hi = s[above][:, :, :2].reshape(-1, 2).max(axis=0) + PURGE_GAP
    inside = ((s[:, :, :2] >= lo) & (s[:, :, :2] <= hi)).all(axis=2).any(axis=1)
    return s[above | inside]


def _widen(np, depth, colour, radius):
    """The lines drawn as wide as they print: each step a pixel takes its nearest neighbour's depth and colour, where
    that is nearer than its own (a line in front stays in front)"""
    for _ in range(max(1, min(radius, 8))):
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            d = np.roll(depth, (dy, dx), axis=(0, 1))
            c = np.roll(colour, (dy, dx), axis=(0, 1))
            nearer = d > depth
            depth, colour = np.where(nearer, d, depth), np.where(nearer, c, colour)
    return depth, colour


def main(argv):
    import model3d
    model3d._limits(int(argv[3]) if len(argv) == 4 else 0)
    with open(argv[1], "rb") as f:
        pixels = draw(segments(f))
    if pixels is None:
        return 1
    sys.path.insert(0, str(model3d.FORGE_LIB))
    import render as forge_render              # its PNG writer, and its writing whole then moving in
    forge_render.write(os.path.abspath(argv[2]), forge_render.png(pixels))
    return 0


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    try:
        sys.exit(main(sys.argv))
    except Exception as e:             # numpy missing, a broken file: no picture, said on stderr
        print(f"toolpath: {e}", file=sys.stderr)
        sys.exit(1)
