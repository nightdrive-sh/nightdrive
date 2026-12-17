"""3MF files, read and written (#4468).

Read: the plate as its designer laid it out, each build item standing on the bed, as one mesh; parts that aren't
printed (PrusaSlicer's and Bambu Studio's modifiers, support blockers and enforcers) left out; and of the settings saved
in it, only those in KEEP. The rest of them are another printer's, and some run things: `post_process` is a command the
slicer starts, and the G-code fields go to the printer as they are. So the slicer never gets a downloaded 3MF, only the
plain one written here.
"""
import json
import lzma
import re
import xml.parsers.expat
import zipfile
import zlib
from array import array
from xml.sax.saxutils import quoteattr

import numpy as np

from mesh import Mesh, ModelError, join

CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
UNITS = {"micron": 0.001, "millimeter": 1, "centimeter": 10, "inch": 25.4, "foot": 304.8, "meter": 1000}
MAX_MODELS = 1 << 30        # bytes of the .model files inside, unpacked, all together
MAX_CONFIG = 16 << 20       # and of any other file that is read: as a tree it takes many times its size
MAX_DEPTH = 16              # components inside components
# A few hundred bytes can say "ten of these" inside "ten of these" and so on, so what comes out is limited too
MAX_OBJECTS = 100_000       # objects, components and items of one .model file, and objects put on the plate
MAX_MESH = 10_000_000       # triangles on the plate, and points: repairing that many takes some 3 GB
TOO_BIG = "the 3MF is too big"
IDENTITY = np.eye(4)

# What a designer's settings may say: PrusaSlicer's name, Bambu Studio's and OrcaSlicer's, and the values it can have
PERCENT, COUNT, FLAG = r"\d{1,3}(\.\d+)?%", r"\d{1,2}", r"[01]"
KEEP = (("support_material", "enable_support", FLAG),
        ("support_material_buildplate_only", "support_on_build_plate_only", FLAG),
        ("fill_density", "sparse_infill_density", PERCENT),
        ("perimeters", "wall_loops", COUNT),
        ("top_solid_layers", "top_shell_layers", COUNT),
        ("bottom_solid_layers", "bottom_shell_layers", COUNT),
        ("brim_width", None, r"\d{1,2}(\.\d+)?"))
# And what Forge's own rules add to them (rules.py)
SAFE = {**{name: shape for name, _, shape in KEEP}, "skirts": COUNT}


def safe(settings):
    """Those of a print's settings the slicer may have. Its project.json may be somebody else's, as a 3MF may: the
    folder is plain files, copied as any others."""
    return {k: str(v) for k, v in settings.items() if k in SAFE and re.fullmatch(SAFE[k], str(v))}


def matrix(text):
    """A 3MF transform (12 numbers, rows of a 4 x 3) as a 4 x 4 for row vectors."""
    if not text:
        return IDENTITY
    m = np.eye(4)
    m[:, :3] = np.array([float(x) for x in text.split()]).reshape(4, 3)
    return m


class Model:
    """One .model file inside: its objects (points, triangles, components) and build items."""

    def __init__(self, data):
        self.unit, self.objects, self.items, self.at = 1.0, {}, [], None
        self.count = 0
        p = xml.parsers.expat.ParserCreate()
        p.StartElementHandler = self.start
        p.buffer_text = True
        p.Parse(data, True)

    def start(self, tag, a):
        tag = tag.rpartition(":")[2]
        # Points and triangles first: there are millions of them, and one of each of the rest
        if tag == "vertex":
            self.at["v"].extend((float(a["x"]), float(a["y"]), float(a["z"])))
        elif tag == "triangle":
            self.at["f"].extend((int(a["v1"]), int(a["v2"]), int(a["v3"])))
        elif tag in ("object", "component", "item"):
            self.count += 1
            if self.count > MAX_OBJECTS:
                raise ModelError(TOO_BIG)
            self.part(tag, a)
        elif tag == "model":
            self.unit = UNITS.get(a.get("unit", "millimeter"), 1)

    def part(self, tag, a):
        if tag == "object":
            self.at = {"v": array("d"), "f": array("q"), "parts": [], "type": a.get("type", "model")}
            self.objects[a["id"]] = self.at
        elif tag == "component":
            self.at["parts"].append((self.path(a), a["objectid"], matrix(a.get("transform"))))
        elif a.get("printable", "1") != "0":
            self.items.append((self.path(a), a["objectid"], matrix(a.get("transform"))))

    @staticmethod
    def path(a):
        """The production extension's p:path, whatever its prefix: the .model file an object is in (Bambu's)."""
        return next((v for k, v in a.items() if k.endswith(":path")), None)


class Reader:
    def __init__(self, path):
        self.zip, self.models, self.notes = zipfile.ZipFile(path), {}, []
        self.names = {n.lstrip("/").lower(): n for n in self.zip.namelist()}
        self.ranges, self.skipped, self.plate = {}, set(), None
        self.room, self.objects, self.points, self.triangles = MAX_MODELS, 0, 0, 0

    def bytes(self, name, most=MAX_CONFIG):
        real = self.names.get(name.lstrip("/").lower())
        if real is None:
            return None
        if self.zip.getinfo(real).file_size > most:
            raise ModelError(TOO_BIG)
        return self.zip.read(real)

    def model(self, name):
        if name not in self.models:
            data = self.bytes(name, self.room)
            if data is None:
                raise ModelError("the 3MF is broken (%s is missing)" % name)
            self.room -= len(data)
            self.models[name] = Model(data)
        return self.models[name]

    def root(self):
        rels = (self.bytes("_rels/.rels") or b"").decode("utf-8", "replace")
        for rel in re.findall(r"<Relationship\b[^<>]*>", rels):
            target = re.search(r'Target="([^"]+)"', rel)
            if target and "3dmodel" in re.sub(r'Target="[^"]*"', "", rel):
                return target[1]
        return "3D/3dmodel.model"

    def slicer_parts(self):
        """Which volumes aren't printed, from the slicer that saved it: PrusaSlicer names ranges of an object's
        triangles, Bambu Studio components by id, and the objects on its first plate."""
        import xml.etree.ElementTree as ET
        prusa, bambu = self.bytes("Metadata/Slic3r_PE_model.config"), self.bytes("Metadata/model_settings.config")
        if prusa:
            for obj in ET.fromstring(prusa).iter("object"):
                for vol in obj.iter("volume"):
                    meta = {m.get("key"): m.get("value") for m in vol.iter("metadata")}
                    kind = meta.get("volume_type", "ModelPart")
                    if kind != "ModelPart" or meta.get("modifier") == "1":
                        self.ranges.setdefault(obj.get("id"), []).append((int(vol.get("firstid")), int(vol.get("lastid"))))
                        self.note_cut(kind == "NegativeVolume")
        if bambu:
            top = ET.fromstring(bambu)
            for obj in top.iter("object"):
                for part in obj.iter("part"):
                    if part.get("subtype", "normal_part") != "normal_part":
                        self.skipped.add((obj.get("id"), part.get("id")))
                        self.note_cut(part.get("subtype") == "negative_part")
            plates = top.findall("plate")
            if len(plates) > 1:
                self.plate = {m.get("value") for i in plates[0].iter("model_instance")
                              for m in i.iter("metadata") if m.get("key") == "object_id"}
                self.notes.append("It has %d plates: this is the first" % len(plates))

    def note_cut(self, negative):
        text = "A hole the designer cut with a slicer isn't in it: check the model"
        if negative and text not in self.notes:
            self.notes.append(text)

    def weigh(self, obj):
        """Counts an object each time it is put on the plate, before anything is made of it. One without triangles too:
        going through enough of them takes for ever."""
        self.objects += 1
        self.points += len(obj["v"]) // 3
        self.triangles += len(obj["f"]) // 3
        if self.objects > MAX_OBJECTS or max(self.points, self.triangles) > MAX_MESH:
            raise ModelError(TOO_BIG)

    def collect(self, name, oid, transform, out, depth=0):
        m = self.model(name)
        obj = m.objects.get(oid)
        if obj is None or depth > MAX_DEPTH:
            raise ModelError("the 3MF is broken (an object is missing)")
        self.weigh(obj)
        if obj["type"] not in ("model", "solidsupport"):
            return
        if len(obj["f"]):
            f = np.frombuffer(obj["f"], dtype=np.int64).reshape(-1, 3)
            keep = np.ones(len(f), dtype=bool)
            for first, last in self.ranges.get(oid, []) if depth == 0 else []:
                keep[first:last + 1] = False
            if keep.any():
                v = np.frombuffer(obj["v"], dtype=np.float64).reshape(-1, 3)
                v = (np.c_[v, np.ones(len(v))] @ transform)[:, :3]
                # A mirrored transform turns the triangles inside out
                f = f[keep] if np.linalg.det(transform[:3, :3]) > 0 else f[keep][:, ::-1]
                out.append(Mesh(v * m.unit, f))
        for path, part, t in obj["parts"]:
            if (oid, part) not in self.skipped:
                self.collect(path or name, part, t @ transform, out, depth + 1)

    def read(self):
        root = self.root()
        top = self.model(root)
        self.slicer_parts()
        items = [i for i in top.items if self.plate is None or i[1] in self.plate]
        standing = []
        for path, oid, t in items or top.items:
            parts = []
            self.collect(path or root, oid, t, parts)
            if parts:
                one = join(parts)
                standing.append(Mesh(one.v - [0, 0, one.low()[2]], one.f))
        return join(standing)

    def settings(self):
        """The designer's choices in KEEP, by PrusaSlicer's names; {} when the file has none."""
        found = {}
        prusa = (self.bytes("Metadata/Slic3r_PE.config") or b"").decode("utf-8", "replace")
        bambu = self.bytes("Metadata/project_settings.config")
        values = dict(re.findall(r"^; (\w+) = (.*)$", prusa, re.M))
        try:
            other = json.loads(bambu) if bambu else {}
        except ValueError:
            other = {}
        for name, theirs, shape in KEEP:
            value = values.get(name, other.get(theirs) if isinstance(other, dict) and theirs else None)
            if isinstance(value, str) and re.fullmatch(shape, value.strip()):
                found[name] = value.strip()
        return found


def read(path):
    """(mesh, the designer's settings, notes for the user)."""
    try:
        r = Reader(path)
        with r.zip:
            return r.read(), r.settings(), r.notes
    except (zipfile.BadZipFile, xml.parsers.expat.ExpatError, SyntaxError, KeyError, ValueError, TypeError, IndexError,
            RuntimeError, NotImplementedError, EOFError, zlib.error, lzma.LZMAError):
        raise ModelError("the 3MF file is broken") from None


TYPES = ('<?xml version="1.0" encoding="UTF-8"?>\n'
         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
         'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" '
         'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
RELS = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship '
        'Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        '</Relationships>')


def write(path, mesh, places):
    """One object, and an item of it at each (x, y) in places: any slicer opens it."""
    write_plate(path, [(mesh, places, {})])


def write_plate(path, objects):
    """Objects of (mesh, places, its own settings): an item at each (x, y) or (x, y, 90), turned a quarter. The settings
    are where PrusaSlicer keeps an object's own."""
    objects = [(mesh, places, safe(settings)) for mesh, places, settings in objects]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        z.writestr("[Content_Types].xml", TYPES)
        z.writestr("_rels/.rels", RELS)
        with z.open("3D/3dmodel.model", "w") as out:
            def put(s):
                out.write(s.encode())
            put('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xmlns="%s"><resources>' % CORE)
            for n, (mesh, _, _) in enumerate(objects, 1):
                put('<object id="%d" type="model"><mesh><vertices>' % n)
                put("".join('<vertex x="%.5f" y="%.5f" z="%.5f"/>' % tuple(p) for p in mesh.v.tolist()))
                put("</vertices><triangles>")
                put("".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t) for t in mesh.f.tolist()))
                put("</triangles></mesh></object>")
            put("</resources><build>")
            for n, (_, places, _) in enumerate(objects, 1):
                put("".join('<item objectid="%d" transform="%s 0 0 1 %.4f %.4f 0"/>'
                            % (n, "0 1 0 -1 0 0" if p[2:] == (90,) else "1 0 0 0 1 0", p[0], p[1]) for p in map(tuple, places)))
            put("</build></model>")
        if any(settings for _, _, settings in objects):
            z.writestr("Metadata/Slic3r_PE_model.config", '<?xml version="1.0" encoding="UTF-8"?>\n<config>%s</config>' % "".join(
                '<object id="%d">%s<volume firstid="0" lastid="%d"><metadata type="volume" key="volume_type" value="ModelPart"/>'
                "</volume></object>" % (n, "".join('<metadata type="object" key=%s value=%s/>' % (quoteattr(k), quoteattr(v))
                                                   for k, v in sorted(settings.items())), len(mesh.f) - 1)
                for n, (mesh, _, settings) in enumerate(objects, 1)))


def read_object(path, n=1):
    """The nth object of a plate written here, where it was before its items placed it."""
    r = Reader(path)
    with r.zip:
        obj = r.model("3D/3dmodel.model").objects[str(n)]
    return Mesh(np.frombuffer(obj["v"], dtype=np.float64), np.frombuffer(obj["f"], dtype=np.int64))
