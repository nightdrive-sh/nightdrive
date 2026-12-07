"""Which way up a model prints (#4468): the overhangs and the base of a mesh, and the turn that does best.

Most files come the way their designer prints them, so a turn has to be clearly better to be made; a 3MF saved in a
slicer isn't turned at all (prepare.py).
"""
import numpy as np

# A face closer to level than this, looking down, needs something under it (the profile's support_material_threshold)
STEEP = np.cos(np.radians(40))
ON_BED = 0.05               # mm: a face this near the bed is on it
FACES = 14                  # the biggest flat directions tried, besides the six sides
CLEARLY = 0.4               # a turn is made when it leaves at most this much of the trouble there was
SMALL_TROUBLE = 60          # mm2: less than this isn't worth a turn
DOWN = np.array([0.0, 0.0, -1.0])


def faces(mesh):
    """(unit normals, areas)"""
    cross = mesh.cross()
    length = np.linalg.norm(cross, axis=1)
    return cross / np.maximum(length, 1e-12)[:, None], length / 2


def lying(mesh, normals, down=DOWN):
    """(the faces flat on the bed, the faces that hang over it), with `down` towards the bed."""
    depth = mesh.v @ down
    far = depth.max() - depth[mesh.f].min(axis=1)        # each face's highest point over the bed
    facing = normals @ down
    bed = (facing > 0.99) & (far < ON_BED)
    return bed, (facing > STEEP) & (far >= ON_BED)


def base_wanted(height):
    """mm2 on the bed for a model this tall to hold on without a brim."""
    return max(60.0, min(400.0, height * height / 25))


def trouble(mesh, normals, areas, down):
    """What printing it this way up costs, in mm2: overhangs, a base too small, and a little for height."""
    bed, over = lying(mesh, normals, down)
    depth = mesh.v @ down
    height = depth.max() - depth.min()
    return areas[over].sum() + 2 * max(0.0, base_wanted(height) - areas[bed].sum()) + 0.2 * height


def directions(normals, areas):
    """The ways down worth trying: as it is first, then the sides, then the directions its biggest flat faces look."""
    sides = [DOWN, -DOWN] + [np.array(d, dtype=float) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]
    rounded, back = np.unique(np.round(normals, 2), axis=0, return_inverse=True)
    total = np.bincount(back.reshape(-1), weights=areas)
    for i in np.argsort(-total)[:FACES]:
        length = np.linalg.norm(rounded[i])
        if length < 0.5:
            continue
        # The faces' own direction, not the rounded one: a base half a degree off isn't flat on the bed
        mine = back.reshape(-1) == i
        d = (normals[mine] * areas[mine][:, None]).sum(axis=0)
        d /= np.linalg.norm(d)
        if all(d @ s < 0.9999 for s in sides):
            sides.append(d)
    return sides


def turn(down):
    """The rotation that takes `down` to straight down."""
    d = np.asarray(down, dtype=float) / np.linalg.norm(down)
    c = float(d @ DOWN)
    if c > 1 - 1e-12:
        return np.eye(3)
    if c < -1 + 1e-12:
        return np.diag([1.0, -1.0, -1.0])
    x, y, z = np.cross(d, DOWN)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def ranked(mesh):
    """[(trouble, down)…], the way it is now first and the rest from the best."""
    normals, areas = faces(mesh)
    all_ = [(trouble(mesh, normals, areas, d), d) for d in directions(normals, areas)]
    return all_[:1] + sorted(all_[1:], key=lambda t: t[0])


def best(mesh):
    """The turned mesh, or None when it is as well as it is."""
    now, *others = ranked(mesh)
    if others and now[0] > SMALL_TROUBLE and others[0][0] < CLEARLY * now[0]:
        return mesh.turned(turn(others[0][1]))
    return None
