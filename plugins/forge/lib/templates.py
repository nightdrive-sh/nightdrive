"""Models made from a few fields, without a CAD program (#4586): each templates/*.scad is one, and OpenSCAD makes it.

A template tells its own fields, so a new one is a new file and nothing else. Its first lines are its name and what it is,
then "Icon:" (a Lucide name) and "Print:" (what a print of it is called, {field} being its value), and "Brim:" (mm) when it always needs one. The fields are the
assignments up to "/* [Hidden] */", as OpenSCAD's own Customizer has them: the line before is the label, with what is said
of it in brackets, and the line's end its limits: "// 24" for a text's longest, "// [from:step:to]" for a number.

The user's own (#4626, design.py) are in the library's Templates folder, a folder each with its template.scad. One that
can't be read is listed with its error, and the others are there all the same.
"""
import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata

import library
import scad
from scad import TemplateError, command, literal  # noqa: F401  (the commands and the tests take them from here)

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
OWN = "Templates"           # in the library. A print's folder is in small letters (library.slug), so none can be this one
FILE = "template.scad"
ASKED = "asked.txt"         # beside it: what the user asked Claude for, in a line
HIDDEN = "/* [Hidden] */"
KEPT = 24                   # models in the cache: one is made for every pause in the typing
FIELD = re.compile(r'(\w+) = ("[^"\\]*"|-?[\d.]+);\s*//\s*(?:\[([\d.]+):([\d.]+):([\d.]+)\]|(\d+))\s*$')
FONT = re.compile(r'font = "([^":]+):style=(\w+)"')


def number(text):
    n = float(text)
    return int(n) if n == int(n) else n


def wrong(n, text):
    return TemplateError("line %d: %s" % (n, text))


def field(n, line, before):
    """Line n's field. `before`: the line over it, its label."""
    m = FIELD.match(line)
    if not m or m[2].startswith('"') != (m[6] is not None):
        raise wrong(n, 'a field is written  name = 5; // [from:step:to]  or  name = "text"; // 24  (its longest), and what isn\'t one goes after ' + HIDDEN)
    label = re.match(r"// ([^(]+?)(?: \((.*)\))?$", before)
    if not label:
        raise wrong(n, "the line before a field is its label: // Width (mm)")
    f = {"id": m[1], "label": label[1], "hint": label[2] or ""}
    try:
        if m[6] is not None:
            f.update(kind="text", default=m[2][1:-1], most=int(m[6]))
        else:
            f.update(kind="number", default=number(m[2]), min=number(m[3]), step=number(m[4]), max=number(m[5]))
            if not f["min"] < f["max"] or not f["step"] > 0:
                raise wrong(n, "its limits are [from:step:to]")
        check(f, f["default"])
    except ValueError:
        raise wrong(n, "a number in it isn't one") from None
    except TemplateError as e:
        raise e if str(e).startswith("line ") else wrong(n, "its own value isn't within its limits: %s" % e) from None
    return f


def read(path, name=None):
    """A template as --json gives it: id, name, about, icon, print, brim, its fields and its file. `name`: the id of one of
    the user's own."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = [line.rstrip() for line in f]
    except UnicodeDecodeError:
        raise TemplateError("it isn't a text file") from None
    for n, start in enumerate(("// ", "// ", "// Icon: ", "// Print: ")):
        if len(lines) <= n or not lines[n].startswith(start) or not lines[n][len(start):].strip():
            raise wrong(n + 1, "the first lines are // its name, // what it is, // Icon: a Lucide name and // Print: what a print is called")
    if HIDDEN not in lines:
        raise TemplateError("the fields end with a line " + HIDDEN)
    fields = []
    for i, line in enumerate(lines[:lines.index(HIDDEN)]):
        if line.strip() and not line.startswith("//"):
            fields.append(field(i + 1, line, lines[i - 1]))
    ids = [f["id"] for f in fields]
    if len(set(ids)) < len(ids):
        raise TemplateError("two of its fields have the same name")
    odd = [x for x in re.findall(r"\{(\w+)\}", lines[3]) if x not in ids]
    if odd:
        raise wrong(4, "there is no field %s" % odd[0])
    brim = re.fullmatch(r"// Brim: (\d+)", lines[4]) if len(lines) > 4 else None
    return {"id": name or os.path.basename(path)[:-5], "name": lines[0][3:], "about": lines[1][3:], "icon": lines[2][9:],
            "print": lines[3][10:], "brim": int(brim[1]) if brim else 0, "fields": fields, "own": name is not None,
            "path": path, "sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest()}


def own_folder():
    return os.path.join(library.root(), OWN)


def called(folder):
    """What one without a template.scad is called: what was asked for (design.new), else its folder's name."""
    with contextlib.suppress(OSError, UnicodeDecodeError), open(os.path.join(folder, ASKED), encoding="utf-8") as f:
        return f.readline().strip() or "New"
    return os.path.basename(folder).replace("-", " ").capitalize()


def own_templates():
    """The user's. One being designed has no template.scad yet, and one changed by hand may be broken: both are listed, as
    they are opened to go on with them, with no fields and an `error` of what is wrong."""
    found = []
    with contextlib.suppress(FileNotFoundError, NotADirectoryError):
        for name in os.listdir(own_folder()):
            path = os.path.join(own_folder(), name, FILE)
            if name.startswith(".") or not os.path.isdir(os.path.dirname(path)):
                continue
            blank = {"id": name, "name": called(os.path.dirname(path)), "about": "", "icon": "shapes", "print": "", "brim": 0,
                     "fields": [], "own": True, "path": path}
            try:
                found.append(read(path, name))
            except FileNotFoundError:
                found.append({**blank, "about": "Not designed yet", "empty": True, "error": "it has no model yet"})
            except (TemplateError, OSError) as e:
                found.append({**blank, "about": "It can't be read: %s" % e, "error": "%s can't be read: %s" % (path, e)})
    return found


def all_templates():
    """The user's own, then Forge's, each by their names. One of the user's with a Forge one's name is the one meant."""
    own = own_templates()
    taken = {t["id"] for t in own}
    forge = [t for t in (read(os.path.join(FOLDER, n)) for n in os.listdir(FOLDER) if n.endswith(".scad")) if t["id"] not in taken]
    return [t for group in (own, forge) for t in sorted(group, key=lambda t: t["name"].casefold())]


def find(name):
    found = {t["id"]: t for t in all_templates()}
    if name not in found:
        raise TemplateError("no such template: %s (there are %s)" % (name, ", ".join(sorted(found))))
    if found[name].get("error"):
        raise TemplateError("%s: %s" % (found[name]["name"], found[name]["error"]))
    return found[name]


def forge(name):
    """Forge's own of that name, whatever the user's are called."""
    path = os.path.join(FOLDER, os.path.basename(name) + ".scad")
    if not os.path.exists(path):
        raise TemplateError("Forge no longer has the template %s" % name)
    return read(path)


def used(project):
    """The template a print was made from: Forge's, or the print's own copy of one of the user's."""
    t = project.data.get("template")
    if not t:
        raise TemplateError("%s isn't made from a template" % project.data["name"])
    if not t.get("own"):
        return forge(t["id"])
    try:
        return read(project.path("source", FILE), t["id"])
    except FileNotFoundError:
        raise TemplateError("%s has lost the template it was made from" % project.data["name"]) from None


def pairs(words):
    """["text=Anna", "size=12"] as a dict."""
    for w in words:
        if "=" not in w:
            raise TemplateError("%s isn't FIELD=VALUE" % w)
    return dict(w.split("=", 1) for w in words)


def check(field, value):
    """The value as its field has it, or a TemplateError that says what it takes."""
    if field["kind"] == "text":
        # NFC: a decomposed ä is an a and a dot the font puts beside it. No control characters: it is one line
        text = "".join(c for c in unicodedata.normalize("NFC", str(value)) if c.isprintable() or c.isspace())
        text = " ".join(text.split())
        if not text:
            raise TemplateError("%s is empty" % field["label"])
        if len(text) > field["most"]:
            raise TemplateError("%s: at most %d letters" % (field["label"], field["most"]))
        return text
    try:
        n = float(str(value).strip().replace(",", "."))
    except ValueError:
        n = math.nan
    if not field["min"] <= n <= field["max"]:
        raise TemplateError("%s: from %g to %g" % (field["label"], field["min"], field["max"]))
    if field["step"] == int(field["step"]) and n != int(n):
        raise TemplateError("%s: a whole number" % field["label"])
    return number(round(n, 2))


def values(template, given, before=None):
    """Every field's value: the given one, else the one from before, else its default. One from before that the template
    no longer takes (an older Forge's) is its default."""
    fields = {f["id"]: f for f in template["fields"]}
    for name in given:
        if name not in fields:
            raise TemplateError("%s has no %s: it has %s" % (template["name"], name, ", ".join(fields)))
    out = {}
    for name, field in fields.items():
        if name in given:
            out[name] = check(field, given[name])
            continue
        out[name] = field["default"]
        if before and name in before:
            with contextlib.suppress(TemplateError):
                out[name] = check(field, before[name])
    return out


def title(template, vals):
    """What a print of it is called: "Anna tag"."""
    return re.sub(r"\{(\w+)\}", lambda m: str(vals[m[1]]), template["print"])


def missing(source, vals):
    """The letters the template's font doesn't have, which would come out as empty boxes (an emoji). [] when unknown."""
    font, odd = FONT.search(source), sorted({c for v in vals.values() if isinstance(v, str) for c in v if ord(c) > 0xff})
    if not font or not odd or not shutil.which("fc-list"):
        return []

    def has(c):
        r = subprocess.run(["fc-list", "%s:style=%s:charset=%x" % (font[1], font[2], ord(c)), "file"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return r.returncode != 0 or r.stdout.strip()
    return [c for c in odd if not has(c)]


def cache():
    return os.path.join(library.cache(), "templates")


def prune():
    """Only the latest few stay. A .glb goes with its .stl."""
    with contextlib.suppress(OSError):
        found = sorted((e for e in os.scandir(cache()) if e.is_file()), key=lambda e: e.stat().st_mtime, reverse=True)
        for e in found[2 * KEPT:]:
            os.unlink(e.path)


def source(template):
    with open(template["path"], encoding="utf-8") as f:
        return f.read()


def build(template, vals):
    """The model as an STL in the cache: the same fields again are the same file."""
    text = source(template)
    key = hashlib.sha256(json.dumps([text, vals], sort_keys=True).encode()).hexdigest()[:24]
    out = os.path.join(cache(), key + ".stl")
    if os.path.exists(out):
        os.utime(out)
        return out
    odd = missing(text, vals)
    if odd:
        raise TemplateError("the letters have no %s" % " ".join(odd))
    os.makedirs(cache(), exist_ok=True)
    prune()
    with tempfile.TemporaryDirectory(prefix=".make-", dir=cache()) as tmp:
        stl = os.path.join(tmp, "model.stl")
        scad.make(template["path"], vals, stl, template["own"])
        os.replace(stl, out)
    return out
