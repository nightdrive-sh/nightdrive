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


def camera():
    """The rows right, up and towards the viewer: from the front left, a little above."""
    side, above = np.radians(-30), np.radians(28)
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


def draw(mesh, size=SIZE):
    """size x size x 4 bytes"""
    n = size * OVER
    cam = camera()
    cross = mesh.cross()
    normals = cross / np.maximum(np.linalg.norm(cross, axis=1), 1e-12)[:, None]
    shade = 0.38 + 0.62 * np.clip(normals @ LIGHT, 0, 1)
    p = mesh.corners() @ cam.T
    lo, hi = p.reshape(-1, 3).min(axis=0), p.reshape(-1, 3).max(axis=0)
    scale = n * (1 - 2 * MARGIN) / max((hi - lo)[:2].max(), 1e-9)
    p[:, :, :2] = (p[:, :, :2] - (lo + hi)[:2] / 2) * scale + n / 2
    facing = normals @ cam[2] > 0
    p, shade = p[facing], shade[facing]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    area = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2
    depth, colour = np.full(n * n, -np.inf), np.zeros(n * n)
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
    hit, colour = close(np.isfinite(depth).reshape(n, n), colour.reshape(n, n))
    hit = hit.reshape(size, OVER, size, OVER)
    cover = hit.mean(axis=(1, 3))
    light = colour.reshape(size, OVER, size, OVER).sum(axis=(1, 3)) / np.maximum(hit.sum(axis=(1, 3)), 1)
    return np.dstack([light[:, :, None] * GREY, cover * 255]).round().astype(np.uint8)


def png(pixels):
    h, w = pixels.shape[:2]
    rows = np.concatenate([np.zeros((h, 1), np.uint8), pixels.reshape(h, -1)], axis=1).tobytes()

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def picture(mesh, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "wb") as f:
        f.write(png(draw(mesh)))
    os.replace(tmp, path)
