"""A model's picture for the library (#4468): a PNG with a clear background, drawn with numpy alone.

Points are scattered on the triangles, as dense as the pixels, and the nearest one colours each pixel. No window, no
OpenGL: it is made while a model is added, from a shell too. A plain grey, so it goes with every theme.
"""
import os
import struct
import tempfile
import zlib

import numpy as np

VERSION = 1                 # in the file's name (prepare.picture_path): another look makes new pictures
SIZE = 512
OVER = 2                    # drawn this many times bigger and averaged, for smooth edges
MARGIN = 0.06
LIGHT = np.array([-0.45, -0.65, 0.95]) / np.linalg.norm([-0.45, -0.65, 0.95])
GREY = np.array([205.0, 208.0, 214.0])
CHUNK = 1 << 21             # points at a time: a big model must not take the memory


def camera(side=-30, above=28):
    """The rows right, up and towards the viewer: from the front left, a little above."""
    side, above = np.radians(side), np.radians(above)
    to = np.array([np.sin(side) * np.cos(above), -np.cos(side) * np.cos(above), np.sin(above)])
    right = np.cross([0, 0, 1], to)
    right /= np.linalg.norm(right)
    return np.array([right, np.cross(to, right), to])


def close(hit, colour):
    """A pixel no point fell on, between two that are drawn, gets their colour: else flat faces have specks."""
    for one, other in ((np.s_[1:-1, :-2], np.s_[1:-1, 2:]), (np.s_[:-2, 1:-1], np.s_[2:, 1:-1])):
        inner = np.s_[1:-1, 1:-1]
        gap = ~hit[inner] & hit[one] & hit[other]
        colour[inner][gap] = ((colour[one] + colour[other]) / 2)[gap]
        hit[inner][gap] = True
    return hit, colour


def draw(mesh, size=SIZE, cam=None, tint=None):
    """size x size x 4 bytes. tint: an RGB of each triangle (a cut's halves, cut.py), else all GREY"""
    n = size * OVER
    cam = camera() if cam is None else cam
    cross = mesh.cross()
    normals = cross / np.maximum(np.linalg.norm(cross, axis=1), 1e-12)[:, None]
    shade = 0.38 + 0.62 * np.clip(normals @ LIGHT, 0, 1)
    p = mesh.corners() @ cam.T
    lo, hi = p.reshape(-1, 3).min(axis=0), p.reshape(-1, 3).max(axis=0)
    scale = n * (1 - 2 * MARGIN) / max((hi - lo)[:2].max(), 1e-9)
    p[:, :, :2] = (p[:, :, :2] - (lo + hi)[:2] / 2) * scale + n / 2
    facing = normals @ cam[2] > 0
    p, shade = p[facing], shade[facing]
    if tint is not None:
        shade = shade[:, None] * np.asarray(tint, dtype=float)[facing]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    area = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2
    depth, colour = np.full(n * n, -np.inf), np.zeros((n * n,) + shade.shape[1:])
    rng = np.random.default_rng(1)          # the same picture every time
    # 6 points a pixel leave 1 in 400 empty: close() fills those
    counts = np.ceil(area * 6).astype(np.int64) + 1
    ends = np.cumsum(counts)
    start = 0
    while start < len(p):
        before = ends[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(ends, before + CHUNK)))
        which = np.repeat(np.arange(start, stop), counts[start:stop])
        a, b = rng.random(len(which)), rng.random(len(which))
        flip = a + b > 1
        a[flip], b[flip] = 1 - a[flip], 1 - b[flip]
        at = p[which, 0] + a[:, None] * e1[which] + b[:, None] * e2[which]
        x, y = at[:, 0].astype(np.int64), n - 1 - at[:, 1].astype(np.int64)
        pixel = np.clip(y, 0, n - 1) * n + np.clip(x, 0, n - 1)
        order = np.argsort(at[:, 2], kind="stable")          # the nearest is written last and stays
        pixel, z, c = pixel[order], at[order, 2], shade[which][order]
        nearer = z > depth[pixel]
        depth[pixel[nearer]], colour[pixel[nearer]] = z[nearer], c[nearer]
        start = stop
    rest = shade.shape[1:]
    hit, colour = close(np.isfinite(depth).reshape(n, n), colour.reshape((n, n) + rest))
    hit = hit.reshape(size, OVER, size, OVER)
    cover = hit.mean(axis=(1, 3))
    count = np.maximum(hit.sum(axis=(1, 3)), 1)
    light = colour.reshape((size, OVER, size, OVER) + rest).sum(axis=(1, 3)) / (count[:, :, None] if rest else count)
    return np.dstack([light if rest else light[:, :, None] * GREY, cover * 255]).round().astype(np.uint8)


def png(pixels):
    h, w = pixels.shape[:2]
    rows = np.concatenate([np.zeros((h, 1), np.uint8), pixels.reshape(h, -1)], axis=1).tobytes()

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def sheet(mesh, path, views, size=SIZE):
    """Several views in one picture on white, two in a row: what Claude looks at (design_check.py). The light is from above
    the model, so one from below is dark."""
    tiles = [draw(mesh, size, camera(*v)) for v in views]
    rows = [np.concatenate(tiles[i:i + 2], axis=1) for i in range(0, len(tiles), 2)]
    whole = np.concatenate(rows, axis=0).astype(float)
    cover = whole[:, :, 3:] / 255
    write(path, png(np.dstack([whole[:, :, :3] * cover + 255 * (1 - cover), np.full(whole.shape[:2], 255.0)]).round().astype(np.uint8)))


def picture(mesh, path, tint=None):
    write(path, png(draw(mesh, tint=tint)))
