"""Shapes for Forge's tests (#4468): boxes put together, written as STL, and one as STEP, as there is no CAD program
in CI to make it with."""
import numpy as np

from mesh import Mesh, join

SIDES = ((0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7), (0, 4, 2), (2, 4, 6),
         (1, 3, 5), (3, 7, 5))
KEY = "test-key-not-real"


def box(x, y, z, at=(0, 0, 0), without=()):
    """A box with its corner at `at`; `without`: triangles left out (0 and 1 the bottom, 2 and 3 the top)."""
    v = [(at[0] + x * i, at[1] + y * j, at[2] + z * k) for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    return Mesh(v, [f for n, f in enumerate(SIDES) if n not in without])


def profile(points, depth):
    """A polygon of (x, z), drawn counterclockwise as seen from the front (-y), pulled `depth` along y. One whole
    surface, so an overhang has neighbours to be held by."""
    n = len(points)
    v = [(x, y, z) for y in (0, depth) for x, z in points]
    f = [t for i in range(n) for j in [(i + 1) % n] for t in ((j, i, i + n), (j, i + n, j + n))]
    ears = list(range(n))
    while len(ears) > 2:
        for k in range(len(ears)):
            a, b, c = ears[k - 1], ears[k], ears[(k + 1) % len(ears)]
            if clear(points, a, b, c, ears):
                f += [(a, b, c), (a + n, c + n, b + n)]
                del ears[k]
                break
    return Mesh(v, f)


def clear(points, a, b, c, ears):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    pa, pb, pc = points[a], points[b], points[c]
    return side(pa, pb, pc) > 0 and not any(
        min(side(pa, pb, points[i]), side(pb, pc, points[i]), side(pc, pa, points[i])) >= 0
        for i in ears if i not in (a, b, c))


def ball(r, rings=16):
    """A ball, its lowest point at z = 0."""
    up, round_ = np.linspace(0, np.pi, rings + 1), np.linspace(0, 2 * np.pi, 2 * rings, endpoint=False)
    v = [(r * np.sin(a) * np.cos(b), r * np.sin(a) * np.sin(b), r - r * np.cos(a)) for a in up for b in round_]
    n, f = 2 * rings, []
    for i in range(rings):
        for j in range(n):
            a, b, c, d = i * n + j, i * n + (j + 1) % n, (i + 1) * n + j, (i + 1) * n + (j + 1) % n
            f += [(a, b, c), (b, d, c)]
    return Mesh(v, f)


def write_stl(path, m):
    with open(path, "w", encoding="ascii") as f:
        f.write("solid a\n")
        for t in m.corners():
            f.write("facet normal 0 0 0\nouter loop\n%sendloop\nendfacet\n" % "".join("vertex %.6f %.6f %.6f\n" % tuple(p) for p in t))
        f.write("endsolid a\n")


def step_box(x, y, z):
    """A box as a STEP file's text (AP214)."""
    lines = []

    def e(text):
        lines.append(text)
        return "#%d" % len(lines)

    def numbers(kind, p):
        return e("%s('',(%s))" % (kind, ",".join("%.6f" % n for n in p)))

    def axes(at, up, right):
        return e("AXIS2_PLACEMENT_3D('',%s,%s,%s)" % (numbers("CARTESIAN_POINT", at), numbers("DIRECTION", up),
                                                      numbers("DIRECTION", right)))
    app = e("APPLICATION_CONTEXT('automotive design')")
    product = e("PRODUCT('box','box','',(%s))" % e("PRODUCT_CONTEXT('',%s,'mechanical')" % app))
    formed = e("PRODUCT_DEFINITION_FORMATION('','',%s)" % product)
    defined = e("PRODUCT_DEFINITION('design','',%s,%s)" % (formed, e("PRODUCT_DEFINITION_CONTEXT('part definition',%s,'design')" % app)))
    shape = e("PRODUCT_DEFINITION_SHAPE('','',%s)" % defined)
    mm = e("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
    rad = e("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
    sr = e("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
    exact = e("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),%s,'distance_accuracy_value','')" % mm)
    space = e("(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((%s))GLOBAL_UNIT_ASSIGNED_CONTEXT"
              "((%s,%s,%s))REPRESENTATION_CONTEXT('',''))" % (exact, mm, rad, sr))
    corners = [(x * i, y * j, z * k) for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    points = [e("VERTEX_POINT('',%s)" % numbers("CARTESIAN_POINT", p)) for p in corners]
    edges = {}

    def edge(i, j):
        a, b = min(i, j), max(i, j)
        if (a, b) not in edges:
            way = np.sign(np.subtract(corners[b], corners[a]))
            line = e("LINE('',%s,%s)" % (numbers("CARTESIAN_POINT", corners[a]), e("VECTOR('',%s,1.)" % numbers("DIRECTION", way))))
            edges[a, b] = e("EDGE_CURVE('',%s,%s,%s,.T.)" % (points[a], points[b], line))
        return e("ORIENTED_EDGE('',*,*,%s,%s)" % (edges[a, b], ".T." if i < j else ".F."))
    faces = []
    for ring, up, right in (((0, 2, 3, 1), (0, 0, -1), (1, 0, 0)), ((4, 5, 7, 6), (0, 0, 1), (1, 0, 0)),
                            ((0, 1, 5, 4), (0, -1, 0), (1, 0, 0)), ((2, 6, 7, 3), (0, 1, 0), (1, 0, 0)),
                            ((0, 4, 6, 2), (-1, 0, 0), (0, 1, 0)), ((1, 3, 7, 5), (1, 0, 0), (0, 1, 0))):
        loop = e("EDGE_LOOP('',(%s))" % ",".join(edge(ring[i], ring[(i + 1) % 4]) for i in range(4)))
        faces.append(e("ADVANCED_FACE('',(%s),%s,.T.)" % (e("FACE_OUTER_BOUND('',%s,.T.)" % loop),
                                                         e("PLANE('',%s)" % axes(corners[ring[0]], up, right)))))
    solid = e("MANIFOLD_SOLID_BREP('',%s)" % e("CLOSED_SHELL('',(%s))" % ",".join(faces)))
    whole = e("ADVANCED_BREP_SHAPE_REPRESENTATION('',(%s,%s),%s)" % (axes((0, 0, 0), (0, 0, 1), (1, 0, 0)), solid, space))
    e("SHAPE_DEFINITION_REPRESENTATION(%s,%s)" % (shape, whole))
    return ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('box','',(''),(''),'','','');\n"
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n%sENDSEC;\nEND-ISO-10303-21;\n"
            % "".join("#%d=%s;\n" % (i + 1, t) for i, t in enumerate(lines)))


__all__ = ["KEY", "ball", "box", "join", "profile", "step_box", "write_stl"]
