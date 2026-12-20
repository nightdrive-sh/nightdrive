"""The sure rules (#4468): what Forge changes by itself so a model prints, without asking and without Claude.

Too big for the bed: turned, else made smaller. A small base: a brim. Overhangs nothing holds: supports. Each change
is told in a line. Anything that needs judgement isn't here.
"""
import numpy as np

import orient

BARE = 1.0                  # mm kept free at the bed's edge
SKIRT = 5.0                 # and with the skirt around it
BRIM = 5.0
MIN_BRIM = 2.0
# An overhang smaller than this, or a lip narrower than LIP held along one side, prints as it is
SMALL_OVERHANG = 15.0       # mm2
LIP = 2.0
LOW = 1.0                   # mm: nor one that rises no higher than this from the bed
BRIDGE = 25.0               # mm the printer spans between two sides


def spin(angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def best_spin(mesh, bed):
    """(how many times over it fits, the angle around z), at most 1 for "it fits": as it is if that does."""
    room = np.array([bed[0] - 2 * BARE, bed[1] - 2 * BARE])
    tall = bed[2] / max(mesh.size()[2], 1e-9)
    found = (0.0, 0.0)
    for degree in [0, 90] + [d for d in range(1, 180) if d != 90]:
        a = np.radians(degree)
        x = mesh.v[:, 0] * np.cos(a) - mesh.v[:, 1] * np.sin(a)
        y = mesh.v[:, 0] * np.sin(a) + mesh.v[:, 1] * np.cos(a)
        fits = min(1.0, tall, room[0] / max(np.ptp(x), 1e-9), room[1] / max(np.ptp(y), 1e-9))
        if fits > found[0] + 1e-9:
            found = (fits, a)
        if fits >= 1:
            break
    return found


def fit(mesh, bed):
    """(mesh, lines): on a bed of x, y and z mm. Turned on the plate, then to another side, then made smaller."""
    return fitted(mesh, bed)[:2]


def fitted(mesh, bed):
    """fit's, and the factor it was made smaller by (1: not at all), so the size the user chose is known apart from
    Forge's (prepare.make_printable's scale_now, #5493)"""
    size, angle = best_spin(mesh, bed)
    if size >= 1:
        return (mesh, [], 1.0) if angle == 0 else (mesh.turned(spin(angle)), ["Turned on the bed to fit"], 1.0)
    options = [(size, angle, mesh)]
    for _, down in orient.ranked(mesh)[1:]:
        other = mesh.turned(orient.turn(down))
        size, angle = best_spin(other, bed)
        if size >= 1:
            return other.turned(spin(angle)), ["Laid on another side to fit the printer"], 1.0
        options.append((size, angle, other))
    # Too big whichever way: the way it is, unless another side leaves it clearly bigger
    most = max(options, key=lambda o: o[0])
    size, angle, way = most if most[0] > 1.05 * options[0][0] else options[0]
    percent = np.floor(size * 1000) / 10
    return (way.turned(spin(angle)).scaled(percent / 100),
            ["Too big for the printer: made smaller, to %g %%" % percent], percent / 100)


def neighbours(f):
    """Pairs of triangles that share an edge, and the edge: (K x 2 faces, K x 2 points)."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    owner = np.tile(np.arange(len(f)), 3)
    e.sort(axis=1)
    order = np.lexsort((e[:, 1], e[:, 0]))
    e, owner = e[order], owner[order]
    same = np.flatnonzero((e[1:] == e[:-1]).all(axis=1))
    return np.c_[owner[same], owner[same + 1]], e[same]


def patches(count, pairs):
    """A label for each of `count` faces: those joined by pairs have the same."""
    label = np.arange(count)
    while len(pairs):
        low = np.minimum(label[pairs[:, 0]], label[pairs[:, 1]])
        new = label.copy()
        np.minimum.at(new, label[pairs[:, 0]], low)
        np.minimum.at(new, label[pairs[:, 1]], low)
        new = new[new]
        if (new == label).all():
            break
        label = new
    return label


def spans(points, middles, out, length):
    """Held on two opposite sides, near enough to each other for the printer to bridge?"""
    for degree in (0, 45, 90, 135):
        a = np.radians(degree)
        d, across = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        side, wide = out @ d, np.ptp(points @ across)
        one, other = side > 0.7, side < -0.7
        if min(length[one].sum(), length[other].sum()) < 0.5 * wide or np.ptp(points @ d) > BRIDGE:
            continue
        # The sides face each other over the gap; around a foot (a rounded bottom) they have their backs together
        at = middles @ d
        if np.average(at[one], weights=length[one]) > np.average(at[other], weights=length[other]):
            return True
    return False


def hanging(mesh):
    """mm2 of overhang that nothing holds: not a bridge between two sides, not a narrow lip."""
    normals, areas = orient.faces(mesh)
    bed, over = orient.lying(mesh, normals)
    if areas[over].sum() < SMALL_OVERHANG:
        return 0.0
    pairs, edges = neighbours(mesh.f)
    both = over[pairs].all(axis=1)
    label = patches(len(mesh.f), pairs[both])
    # The edges where an overhang ends, and whether the model goes down from there: that side is held
    rim = over[pairs].sum(axis=1) == 1
    pairs, ends = pairs[rim], mesh.v[edges[rim]]
    first = over[pairs[:, 0]]
    mine, other = np.where(first, pairs[:, 0], pairs[:, 1]), np.where(first, pairs[:, 1], pairs[:, 0])
    centre = mesh.corners().mean(axis=1)
    middle, along = ends.mean(axis=1), ends[:, 1] - ends[:, 0]
    length = np.linalg.norm(along, axis=1)
    # From the edge straight into the neighbour: its third corner, less what is along the edge
    into = mesh.v[mesh.f[other].sum(axis=1) - edges[rim].sum(axis=1)] - ends[:, 0]
    unit = along / np.maximum(length, 1e-12)[:, None]
    into -= np.einsum("ij,ij->i", into, unit)[:, None] * unit
    held = bed[other] | (into[:, 2] < -0.3 * np.linalg.norm(into, axis=1))
    out = np.c_[along[:, 1], -along[:, 0]]
    out /= np.maximum(np.linalg.norm(out, axis=1), 1e-12)[:, None]
    out[np.einsum("ij,ij->i", out, middle[:, :2] - centre[mine][:, :2]) < 0] *= -1
    floor, total = mesh.low()[2], 0.0
    for patch in np.unique(label[over]):
        here = over & (label == patch)
        area = areas[here].sum()
        points = mesh.v[mesh.f[here]].reshape(-1, 3)
        if area < SMALL_OVERHANG or points[:, 2].max() < floor + LOW:
            continue
        edge = label[mine] == patch
        h = edge & held
        if h.any():
            if 2 * area / max(length[edge].sum(), 1e-9) <= LIP:
                continue
            if spans(points[:, :2], middle[h][:, :2], out[h], length[h]):
                continue
        total += area
    return float(total)


def settings(mesh, bed, designer, brim=0):
    """(the slicer's settings for it, lines). The designer's own choices win over the rules. brim: mm of one it has
    whatever its base (a template's own: templates.py)."""
    chosen, lines = dict(designer), []
    size = mesh.size()
    if "support_material" not in chosen and hanging(mesh) > 0:
        chosen["support_material"] = "1"
        lines.append("Supports: parts of it hang in the air")
    room = (min(bed[0] - size[0], bed[1] - size[1]) / 2) - BARE
    if "brim_width" not in chosen:
        normals, areas = orient.faces(mesh)
        base = areas[orient.lying(mesh, normals)[0]].sum()
        width = min(brim or BRIM, np.floor(room))
        if (brim or base < orient.base_wanted(size[2])) and width >= MIN_BRIM:
            chosen["brim_width"] = "%g" % width
            lines.append("Brim: it holds it to the bed" if brim else "Brim: it stands on a small base")
    if room + BARE < SKIRT + float(chosen.get("brim_width", 0)):
        chosen["skirts"] = "0"          # no room for it; the purge line at the bed's edge does the same
    return chosen, lines
