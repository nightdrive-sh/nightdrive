"""Models in (#4468): the files Forge takes, a zip unpacked (Printables' "Download all"), and one read as a mesh."""
import os
import shutil
import stat
import tempfile
import lzma
import zipfile
import zlib

import mesh
import slicer
import threemf
from mesh import ModelError

MODELS = (".3mf", ".step", ".stp", ".stl", ".obj")       # the first of them in a zip is the one printed
# What else of a zip is kept beside them: how to print it, and whose it is
EXTRAS = (".txt", ".md", ".pdf", ".html", ".jpg", ".jpeg", ".png", ".webp")
MAX_FILES = 500
MAX_BYTES = 2 << 30


def kind(name):
    return os.path.splitext(name)[1].lower()


def free_name(folder, name):
    """`name` as a plain file name not yet in folder: "a.stl", then "a-2.stl"."""
    name = "".join(c for c in os.path.basename(name.replace("\\", "/")) if c.isprintable()).lstrip(".")
    name = name.encode("utf-8", "ignore")[-200:].decode("utf-8", "ignore") or "model"
    base, ext = os.path.splitext(name)
    n = 1
    while os.path.exists(os.path.join(folder, name)):
        n += 1
        name = "%s-%d%s" % (base, n, ext)
    return name


def unpack(path, folder):
    """A zip's models and what belongs to them, flat into folder: a name in it never decides where a file goes."""
    try:
        with zipfile.ZipFile(path) as z:
            files = [i for i in z.infolist() if not i.is_dir() and not stat.S_ISLNK(i.external_attr >> 16)
                     and kind(i.filename) in MODELS + EXTRAS and "__MACOSX/" not in i.filename]
            if len(files) > MAX_FILES or sum(i.file_size for i in files) > MAX_BYTES:
                raise ModelError("the zip is too big")
            for i in files:
                with z.open(i) as src, open(os.path.join(folder, free_name(folder, i.filename)), "xb") as out:
                    shutil.copyfileobj(src, out)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error, lzma.LZMAError):
        # RuntimeError: it has a password; zlib's and lzma's: a file in it is damaged (#4792)
        raise ModelError("the zip can't be opened") from None


def bring(path, folder):
    """Copies a model, or what a zip has, into folder. Returns the models' names, the one to print first."""
    if not os.path.isfile(path):
        raise ModelError("no such file: %s" % path)
    if kind(path) == ".zip":
        unpack(path, folder)
    elif kind(path) in MODELS:
        shutil.copyfile(path, os.path.join(folder, free_name(folder, path)))
    else:
        raise ModelError("%s isn't a model: Forge takes STL, 3MF, OBJ, STEP and a zip of them" % os.path.basename(path))
    found = models(folder)
    if not found:
        raise ModelError("there is no model in the zip (STL, 3MF, OBJ or STEP)")
    return found


def models(folder):
    """The models in folder, the likeliest first: by kind (a designer's 3MF has the most in it), then the biggest."""
    names = [n for n in os.listdir(folder) if kind(n) in MODELS]
    order = {".stp": ".step"}
    return sorted(names, key=lambda n: (MODELS.index(order.get(kind(n), kind(n))),
                                        -os.path.getsize(os.path.join(folder, n)), n))


def read(path):
    """(mesh, the designer's slicer settings, notes). Only a 3MF saved in a slicer has settings."""
    k = kind(path)
    if k == ".3mf":
        return threemf.read(path)
    if k == ".stl":
        return mesh.read_stl(path), {}, []
    if k == ".obj":
        return mesh.read_obj(path), {}, []
    with tempfile.TemporaryDirectory(prefix="forge-step-") as tmp:
        stl = os.path.join(tmp, "model.stl")
        slicer.to_stl(path, stl)
        return mesh.read_stl(stl), {}, []
