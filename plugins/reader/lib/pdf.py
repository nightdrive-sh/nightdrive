"""A PDF through poppler's tools: pdfinfo for its pages and size, pdftoppm for a page as a picture at the height the
window shows it. A PDF is already laid out (a magazine's own pages), so the window shows its pages as they are, a
spread at a time, instead of setting its text again as it does an EPUB's.
"""
import os
import re
import subprocess

import images

RENDER_TIMEOUT = 60     # seconds for one page: a heavy page of a magazine takes one or two


class Error(Exception):
    pass


def info(path):
    """{ pages, title, author, w, h }: w and h are the first page's size in points."""
    try:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=30, errors="replace")
    except FileNotFoundError:
        raise Error("pdfinfo is missing (poppler-utils)")
    except subprocess.TimeoutExpired:
        raise Error("pdfinfo took too long")
    if out.returncode != 0:
        raise Error((out.stderr.strip().splitlines() or ["not a PDF"])[-1])
    f = {}
    for line in out.stdout.splitlines():
        k, _, v = line.partition(":")
        f[k.strip()] = v.strip()
    size = re.match(r"([\d.]+) x ([\d.]+)", f.get("Page size", ""))
    w, h = (float(size.group(1)), float(size.group(2))) if size else (595.0, 842.0)
    rot = f.get("Page rot", "0")
    if rot in ("90", "270"):
        w, h = h, w
    return {"pages": int(f.get("Pages", "0") or 0), "title": good_title(f.get("Title", "")), "author": f.get("Author", ""),
            "w": round(w, 1), "h": round(h, 1)}


def good_title(t):
    """The PDF's own title, unless it is the file it was made from or the program's: those say nothing."""
    t = t.strip()
    if not t or re.search(r"\.(indd|docx?|pdf|qxd|odt)$|^untitled|^microsoft word|^layout|^\d+$", t, re.I):
        return ""
    return t


def render(path, page, height, out):
    """Page (1-based) at height pixels into out (JPEG), once; { path, w, h }."""
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = out + ".part"
        try:
            subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-singlefile", "-scale-to-y", str(height),
                            "-scale-to-x", "-1", "-jpeg", "-jpegopt", "quality=88", path, tmp],
                           capture_output=True, timeout=RENDER_TIMEOUT, check=True)
        except FileNotFoundError:
            raise Error("pdftoppm is missing (poppler-utils)")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            raise Error("page %d didn't render" % page)
        os.replace(tmp + ".jpg", out)       # pdftoppm adds the extension itself
    else:
        os.utime(out)                       # used: the cache keeps what was looked at last (books.prune)
    with open(out, "rb") as f:
        w, h = images.size(f.read(65536)) or (0, 0)
    return {"path": out, "w": w, "h": h}
