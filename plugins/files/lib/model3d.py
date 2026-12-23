#!/usr/bin/env python3
"""A 3D model's picture for the preview (peek.py) and the grid (thumbs.py): a 3MF's own thumbnail, the one its slicer
saved in it, else a still of the model drawn by Forge's renderer (plugins/forge/lib/render.py, with its STL and 3MF
readers), which STL files always get (#5213).

The drawing runs in a process of its own with a time and a memory limit: a big model takes seconds, a huge or broken
one is given up on, and the file keeps its ordinary icon. It needs numpy, which Forge's install brings; without it a
model without a thumbnail has no picture.

    model3d.py --render MODEL OUT.png [PARENT_PID]   # what picture() runs: the still, OUT whole or not at all
"""
import os, posixpath, re, subprocess, sys, zipfile
from pathlib import Path

MODELS = (".3mf", ".stl")
FORGE_LIB = Path(__file__).resolve().parents[2] / "forge" / "lib"
THUMB_MAX = 16 << 20         # bytes of an embedded thumbnail, unpacked: a picture, not a zip bomb
RELS_MAX = 1 << 20
MODEL_MAX = 512 << 20        # bytes of a model file that is drawn at all
RENDER_TIMEOUT = 25          # s
RENDER_MEMORY = 3 << 30      # bytes of address space for the drawing (threemf.py's largest plate takes about this)
THUMB_TYPE = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"
# Where slicers put it when the relationships don't say: PrusaSlicer, Bambu Studio and OrcaSlicer (the first plate)
THUMB_NAMES = ("Metadata/thumbnail.png", "Metadata/plate_1.png", "Metadata/thumbnail.jpg")
PNG, JPEG = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"


def is_model(path):
    return Path(path).suffix.lower() in MODELS


def _read(z, name, limit):
    """A member's bytes, None when it is missing or larger than limit (counted as it unpacks: its header may lie)"""
    try:
        with z.open(name) as f:
            data = f.read(limit + 1)
    except (KeyError, OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, ValueError):
        return None
    return data if len(data) <= limit else None


def _rels_thumbnail(z):
    """The package's thumbnail as its root relationships name it (the 3MF spec's way), or None"""
    rels = _read(z, "_rels/.rels", RELS_MAX)
    if not rels:
        return None
    # Attributes in any order; a regex, not an XML parser, so an entity bomb in a stranger's file does nothing
    for tag in re.findall(rb"<(?:\w+:)?Relationship\b[^>]*>", rels):
        attrs = dict(re.findall(rb'(\w+)\s*=\s*["\']([^"\']*)["\']', tag))
        if attrs.get(b"Type", b"").decode("utf-8", "replace").strip() == THUMB_TYPE and attrs.get(b"Target"):
            target = attrs[b"Target"].decode("utf-8", "replace")
            return posixpath.normpath("/" + target).lstrip("/")      # "/Metadata/x.png" and "../x" alike
    return None


def embedded(path):
    """The 3MF's own thumbnail, PNG or JPEG bytes, or None (not a 3MF, a broken zip, none in it, not a picture)"""
    if Path(path).suffix.lower() != ".3mf":
        return None
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            first = _rels_thumbnail(z)
            for name in ([first] if first else []) + [n for n in THUMB_NAMES if n != first]:
                if name not in names:
                    continue
                data = _read(z, name, THUMB_MAX)
                if data and data.startswith((PNG, JPEG)):
                    return data
    except (OSError, zipfile.BadZipFile, ValueError, EOFError, RuntimeError, NotImplementedError):
        return None
    return None


RENDER_CPU = RENDER_TIMEOUT + 5   # s of CPU: the child's own end, should its parent be gone before the timeout


def _limits(parent):
    """Set in the drawing process itself, not by preexec_fn, which isn't safe in thumbs.py's threads: its memory, its
    CPU time, and its end with the process that asked for it (Files moved on to another folder or file and stopped
    that one, which would leave this drawing on with no timeout over it)"""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (RENDER_MEMORY, RENDER_MEMORY))
        resource.setrlimit(resource.RLIMIT_CPU, (RENDER_CPU, RENDER_CPU))
    except (ImportError, ValueError, OSError):
        pass
    try:
        import ctypes, signal
        ctypes.CDLL(None, use_errno=True).prctl(1, int(signal.SIGKILL), 0, 0, 0)    # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass
    if parent and os.getppid() != parent:       # it was gone before the line above
        sys.exit(1)


def render(path, out, timeout=RENDER_TIMEOUT, run=subprocess.run):
    """The model drawn into out (a PNG, transparent around it); False when it can't be in time"""
    try:
        if os.path.getsize(path) > MODEL_MAX or not (FORGE_LIB / "render.py").exists():
            return False
        r = run([sys.executable, "-I", os.path.abspath(__file__), "--render", str(path), str(out),
                 str(os.getpid())], capture_output=True, timeout=timeout)
        return r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0
    except (OSError, subprocess.SubprocessError):
        return False


def picture(path, out_dir, timeout=RENDER_TIMEOUT, run=subprocess.run):
    """The model's picture written into out_dir (picture.png or picture.jpg); its path, or None. run: what starts the
    drawing (thumbs.py's own, leftovers.run, ends it when the run is stopped)"""
    data = embedded(path)
    if data:
        out = Path(out_dir) / ("picture.png" if data.startswith(PNG) else "picture.jpg")
        out.write_bytes(data)
        return out
    out = Path(out_dir) / "picture.png"
    return out if render(path, out, timeout, run) else None


def _draw(src, out):
    sys.path.insert(0, str(FORGE_LIB))
    import render as forge_render
    from mesh import read_stl
    if src.lower().endswith(".stl"):
        mesh = read_stl(src)
    else:
        import threemf
        mesh = threemf.read(src)[0]
    forge_render.write(os.path.abspath(out), forge_render.png(forge_render.draw(mesh)))   # whole, then moved in


if __name__ == "__main__":
    if len(sys.argv) in (4, 5) and sys.argv[1] == "--render":
        _limits(int(sys.argv[4]) if len(sys.argv) == 5 else 0)
        try:
            _draw(sys.argv[2], sys.argv[3])
        except Exception as e:          # numpy missing, a broken model: no picture, said on stderr
            print(f"model3d: {e}", file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    print(__doc__, file=sys.stderr)
    sys.exit(2)
