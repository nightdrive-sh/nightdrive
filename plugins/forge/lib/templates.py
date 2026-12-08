"""Models made from a few fields, without a CAD program (#4586): each templates/*.scad is one, and OpenSCAD makes it.

A template tells its own fields, so a new one is a new file and nothing else. Its first lines are its name and what it is,
then "Icon:" (a Lucide name) and "Print:" (what a print of it is called, {field} being its value), and "Brim:" (mm) when it always needs one. The fields are the
assignments up to "/* [Hidden] */", as OpenSCAD's own Customizer has them: the line before is the label, with what is said
of it in brackets, and the line's end its limits: "// 24" for a text's longest, "// [from:step:to]" for a number.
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

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
TIMEOUT = 60                # seconds; the slowest of them takes one
KEPT = 24                   # models in the cache: one is made for every pause in the typing
FIELD = re.compile(r'(\w+) = ("[^"\\]*"|-?[\d.]+);\s*//\s*(?:\[([\d.]+):([\d.]+):([\d.]+)\]|(\d+))\s*$')
FONT = re.compile(r'font = "([^":]+):style=(\w+)"')


class TemplateError(Exception):
    """Its text is for the user."""


def command():
    """openscad's path, or None. FORGE_OPENSCAD: one that isn't installed."""
    return os.environ.get("FORGE_OPENSCAD") or shutil.which("openscad")


def number(text):
    n = float(text)
    return int(n) if n == int(n) else n


def read(path):
    """A template as --json gives it: id, name, about, icon, print and its fields."""
    with open(path, encoding="utf-8") as f:
        lines = [line.rstrip("\n") for line in f]
    head = [line[3:] for line in lines[:4]]
    if not (head[2].startswith("Icon: ") and head[3].startswith("Print: ")):
        raise ValueError("%s: its first lines are its name, what it is, Icon: and Print:" % path)
    brim = int(lines[4][9:]) if lines[4].startswith("// Brim: ") else 0
    fields = []
    for before, line in zip(lines, lines[1:], strict=False):
        if line.startswith("/* [Hidden] */"):
            break
        m = FIELD.match(line)
        if not m:
            continue
        label, hint = re.match(r"// ([^(]+?)(?: \((.*)\))?$", before).groups()
        field = {"id": m[1], "label": label, "hint": hint or ""}
        if m[2].startswith('"'):
            field.update(kind="text", default=m[2][1:-1], most=int(m[6]))
        else:
            field.update(kind="number", default=number(m[2]), min=number(m[3]), step=number(m[4]), max=number(m[5]))
        fields.append(field)
    return {"id": os.path.basename(path)[:-5], "name": head[0], "about": head[1], "icon": head[2][6:], "print": head[3][7:], "brim": brim,
            "fields": fields}


def all_templates():
    """By their names."""
    return sorted((read(os.path.join(FOLDER, n)) for n in os.listdir(FOLDER) if n.endswith(".scad")), key=lambda t: t["name"])


def find(name):
    found = {t["id"]: t for t in all_templates()}
    if name not in found:
        raise TemplateError("no such template: %s (there are %s)" % (name, ", ".join(sorted(found))))
    return found[name]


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


def literal(value):
    """A value in OpenSCAD's language. -D takes code, so what the user typed must not be able to end the string: every
    letter but the plainest is written as its number."""
    if isinstance(value, str):
        return '"%s"' % "".join(c if c.isascii() and c.isalnum() else "\\U%06x" % ord(c) for c in value)
    return "%g" % value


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


def build(template, vals):
    """The model as an STL in the cache: the same fields again are the same file."""
    path = os.path.join(FOLDER, template["id"] + ".scad")
    with open(path, encoding="utf-8") as f:
        source = f.read()
    key = hashlib.sha256(json.dumps([source, vals], sort_keys=True).encode()).hexdigest()[:24]
    out = os.path.join(cache(), key + ".stl")
    if os.path.exists(out):
        os.utime(out)
        return out
    odd = missing(source, vals)
    if odd:
        raise TemplateError("the letters have no %s" % " ".join(odd))
    exe = command()
    if not exe:
        raise TemplateError("OpenSCAD, which makes the models, isn't installed: sudo dnf install openscad")
    os.makedirs(cache(), exist_ok=True)
    prune()
    with tempfile.TemporaryDirectory(prefix=".make-", dir=cache()) as tmp:
        stl = os.path.join(tmp, "model.stl")
        args = [x for name, v in vals.items() for x in ("-D", "%s=%s" % (name, literal(v)))]
        try:
            # No window of its own, whatever the session: it only writes the file
            r = subprocess.run([exe, "-q", "--export-format", "binstl", "-o", stl, *args, path], capture_output=True, text=True,
                               errors="replace", stdin=subprocess.DEVNULL, timeout=TIMEOUT,
                               env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        except subprocess.TimeoutExpired:
            raise TemplateError("making the model took over a minute and was stopped") from None
        except OSError as e:
            raise TemplateError("OpenSCAD didn't start: %s" % e.strerror) from None
        if r.returncode or not os.path.exists(stl) or not os.path.getsize(stl):
            said = (r.stderr.strip().splitlines() or ["OpenSCAD gave no reason"])[0]
            raise TemplateError("the model can't be made with these: %s" % said)
        os.replace(stl, out)
    return out
