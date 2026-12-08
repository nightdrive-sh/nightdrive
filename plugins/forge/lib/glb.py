"""A model for the window's 3D view (#4469): a .glb in the cache, one copy of it, drawn as many times as there are copies.

Qt reads the STL and the 3MF too, but the STL without smooth surfaces and the 3MF in its own dark colour, which
RuntimeLoader can't change. Here every model gets one material, the library pictures' grey, and normals of its own: a
curve is smooth, an edge stays an edge.
"""
import json
import os
import struct
import tempfile

import numpy as np

VERSION = 1                 # in the file's name: another look makes new files
SMOOTH = np.cos(np.radians(40))         # two faces that meet at less than this are one curved surface
MEET = 200                  # faces at one point that are looked at: more is the middle of a flat fan
GREY = [0.48, 0.49, 0.53, 1.0]


def normals(mesh):
    """Each triangle's three corner normals (M x 3 x 3): the mean of the faces at that point that are nearly its own way,
    each by its angle there, so how a flat side is cut into triangles doesn't show."""
    cross = mesh.cross()
    face = cross / np.maximum(np.linalg.norm(cross, axis=1), 1e-12)[:, None]
    c = mesh.corners()
    a, b = np.roll(c, -1, axis=1) - c, np.roll(c, 1, axis=1) - c
    cos = np.einsum("ijk,ijk->ij", a, b) / np.maximum(np.linalg.norm(a, axis=2) * np.linalg.norm(b, axis=2), 1e-12)
    angle = np.arccos(np.clip(cos, -1, 1)).reshape(-1)
    # The corners in their points' order: those at one point are next to each other, 1, 2, 3 … apart
    order = np.argsort(mesh.f.reshape(-1), kind="stable")
    point, own, weight = mesh.f.reshape(-1)[order], face[order // 3], angle[order]
    total = own * np.maximum(weight, 1e-6)[:, None]
    at = np.arange(len(order))
    for apart in range(1, MEET):
        at = at[at + apart < len(order)]
        at = at[point[at] == point[at + apart]]
        if not len(at):
            break
        near = at[np.einsum("ij,ij->i", own[at], own[at + apart]) > SMOOTH]
        total[near] += own[near + apart] * weight[near + apart][:, None]
        total[near + apart] += own[near] * weight[near][:, None]
    out = np.empty_like(total)
    out[order] = total / np.maximum(np.linalg.norm(total, axis=1), 1e-12)[:, None]
    return out.reshape(-1, 3, 3)


def data(mesh):
    """The .glb's bytes. Every triangle has its own corners, as neighbours differ in their normals."""
    v = mesh.corners().reshape(-1, 3).astype("<f4")
    n = normals(mesh).reshape(-1, 3).astype("<f4")
    blob = v.tobytes() + n.tobytes()
    size = len(v) * 12
    doc = {"asset": {"version": "2.0", "generator": "Nightdrive Forge"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "material": 0}]}],
           "materials": [{"pbrMetallicRoughness": {"baseColorFactor": GREY, "metallicFactor": 0, "roughnessFactor": 0.75}}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(v), "type": "VEC3",
                          "min": v.min(axis=0).tolist(), "max": v.max(axis=0).tolist()},
                         {"bufferView": 1, "componentType": 5126, "count": len(v), "type": "VEC3"}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": size, "target": 34962},
                           {"buffer": 0, "byteOffset": size, "byteLength": size, "target": 34962}],
           "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob)) + struct.pack("<I4s", len(text), b"JSON")
            + text + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def cached(folder, picture):
    """Its path in the cache, beside the model's picture."""
    return os.path.join(folder, "%s-%d.glb" % (os.path.splitext(os.path.basename(picture))[0], VERSION))


def write(mesh, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "wb") as f:
        f.write(data(mesh))
    os.replace(tmp, path)
