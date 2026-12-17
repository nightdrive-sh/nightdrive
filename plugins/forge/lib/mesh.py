"""Forge's meshes: triangles as numpy arrays, read from STL and OBJ, repaired and measured (#4468).

A Mesh is `v` (N x 3 points, mm) and `f` (M x 3 indices into it). 3MF has its own file (threemf.py) and STEP goes
through the slicer (importer.py). numpy does it all, so Forge needs no mesh library on top of it.
"""
import os

import numpy as np

# Points closer than this are the same one: STL has no shared points, only each triangle's own, rounded to float32
WELD = 1e-4
# A hole with more edges than this isn't a missing triangle or two, and a flat fan over it could be anything
MAX_HOLE = 200


class ModelError(Exception):
    """The model can't be used; its text is for the user."""


class Mesh:
    def __init__(self, v, f):
        self.v = np.asarray(v, dtype=np.float64).reshape(-1, 3)
        self.f = np.asarray(f, dtype=np.int64).reshape(-1, 3)
        if not len(self.f):
            raise ModelError("there is nothing to print in it (no triangles)")
        if self.f.min() < 0 or self.f.max() >= len(self.v) or not np.isfinite(self.v).all():
            raise ModelError("the file is broken (points that aren't there)")

    def corners(self):
        return self.v[self.f]

    def cross(self):
        """Each triangle's normal, as long as twice its area."""
        c = self.corners()
        return np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])

    def low(self):
        return self.v[self.f].reshape(-1, 3).min(axis=0)

    def high(self):
        return self.v[self.f].reshape(-1, 3).max(axis=0)

    def size(self):
        return self.high() - self.low()

    def volume(self):
        c = self.corners() - self.v.mean(axis=0)
        return float(np.einsum("ij,ij->", c[:, 0], np.cross(c[:, 1], c[:, 2])) / 6)

    def turned(self, matrix):
        return Mesh(self.v @ np.asarray(matrix, dtype=float).T, self.f)

    def scaled(self, factor):
        return Mesh(self.v * factor, self.f)

    def on_bed(self):
        """Standing on z = 0, its middle at the origin, where plate.py places it from."""
        lo, hi = self.low(), self.high()
        return Mesh(self.v - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]], self.f)


def join(meshes):
    vs, fs, n = [], [], 0
    for m in meshes:
        vs.append(m.v)
        fs.append(m.f + n)
        n += len(m.v)
    if not vs:
        raise ModelError("there is nothing to print in it")
    return Mesh(np.concatenate(vs), np.concatenate(fs))


def read_stl(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        data = f.read()
    count = int.from_bytes(data[80:84], "little") if size >= 84 else 0
    # By its length, not by "solid" at its start: many binary files begin with that too
    if count and size >= 84 + 50 * count:
        rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        pts = np.frombuffer(data, dtype=rec, count=count, offset=84)["v"].reshape(-1, 3)
    else:
        rows = [line.split()[1:4] for line in data.splitlines() if line.strip().lower().startswith(b"vertex")]
        try:
            pts = np.array(rows, dtype=np.float64).reshape(-1, 3)
        except ValueError:
            raise ModelError("the STL file is broken") from None
        if len(pts) % 3:
            raise ModelError("the STL file is cut short")
    return Mesh(pts, np.arange(len(pts)).reshape(-1, 3))


def read_obj(path):
    v, f = [], []
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            for line in file:
                p = line.split()
                if not p:
                    continue
                if p[0] == "v":
                    v.append([float(x) for x in p[1:4]])
                elif p[0] == "f":
                    # "7/1/3" is point 7; a negative one counts back from the latest
                    ids = [int(x.split("/")[0]) for x in p[1:]]
                    ids = [i - 1 if i > 0 else len(v) + i for i in ids]
                    f += [(ids[0], ids[i], ids[i + 1]) for i in range(1, len(ids) - 1)]
        return Mesh(v, f)
    except (ValueError, IndexError):
        raise ModelError("the OBJ file is broken") from None


def open_edges(f):
    """The edges without a neighbour going the other way (directed, E x 2): none in a watertight mesh."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    n = int(f.max()) + 1
    key, back = e[:, 0] * n + e[:, 1], e[:, 1] * n + e[:, 0]
    keys, counts = np.unique(key, return_counts=True)
    at = np.searchsorted(keys, back)
    at[at == len(keys)] = 0
    matched = np.where(keys[at] == back, counts[at], 0)
    own = counts[np.searchsorted(keys, key)]
    return e[own > matched]


def weld(m):
    """Shared points for triangles that touch, and the triangles that are then a line or a double left out."""
    pts, back = np.unique(np.round((m.v - m.v.min(axis=0)) / WELD).astype(np.int64), axis=0, return_inverse=True)
    first = np.zeros(len(pts), dtype=np.int64)
    first[back.reshape(-1)[::-1]] = np.arange(len(m.v))[::-1]
    f = back.reshape(-1)[m.f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    if not len(f):
        raise ModelError("there is nothing to print in it (all its triangles are flat)")
    # The same triangle twice, whichever corner it starts from; one facing the other way is another triangle
    start = np.argmin(f, axis=1)
    turned = f[np.arange(len(f))[:, None], (start[:, None] + np.arange(3)) % 3]
    return Mesh(m.v[first], f[np.sort(np.unique(turned, axis=0, return_index=True)[1])])


def fill_holes(m):
    """Small holes closed with a fan from their middle. Returns the mesh and how many were closed."""
    edges = open_edges(m.f)
    after = {}
    for a, b in edges.tolist():
        after.setdefault(b, []).append(a)          # the missing triangle runs its edge the other way
    v, f, filled = [], [], 0
    n = len(m.v)
    while after:
        start = at = next(iter(after))
        loop = []
        while at in after:
            loop.append(at)
            nexts = after[at]
            to = nexts.pop()
            if not nexts:
                del after[at]
            at = to
            if at == start:
                break
        if at != start or not 3 <= len(loop) <= MAX_HOLE:
            continue
        if len(loop) == 3:
            f.append(loop)
        else:
            v.append(m.v[loop].mean(axis=0))
            f += [(loop[i], loop[(i + 1) % len(loop)], n + len(v) - 1) for i in range(len(loop))]
        filled += 1
    if not filled:
        return m, 0
    return Mesh(np.concatenate([m.v, np.array(v).reshape(-1, 3)]), np.concatenate([m.f, np.array(f)])), filled


def repair(m):
    """(mesh, what was done and what is left: {"filled": holes, "flipped": bool, "open": edges}). The slicer itself
    closes what is left as well as it can, so an open mesh is told, not refused."""
    m = weld(m)
    m, filled = fill_holes(m)
    flipped = m.volume() < 0          # inside out: every triangle faces in
    if flipped:
        m = Mesh(m.v, m.f[:, ::-1])
    return m, {"filled": filled, "flipped": bool(flipped), "open": len(open_edges(m.f))}
