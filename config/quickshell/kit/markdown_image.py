#!/usr/bin/env python3
"""Pictures put in a Markdown text (#4141: the kit's MarkdownEditor, through MarkdownImages.qml): copied beside the
file, and the links to them as the text writes them.

    markdown_image.py add --dir DIR --base BASE FILE…   each picture copied into DIR (made if needed), unless it is
                                                       there already or anywhere under BASE, where it is linked as it is
    markdown_image.py paste --dir DIR --base BASE       the clipboard's picture (a screenshot, a browser's "Copy image")
                                                       saved in DIR as pasted-DATE-TIME.EXT, or the picture files it
                                                       holds (text/uri-list) added as above

Both print JSON: {"links": [path relative to BASE, as Markdown writes it], "skipped": [names that aren't pictures]};
paste's links are empty when the clipboard holds no picture. A file of the same name but other bytes keeps both
("cat 2.png"); the same bytes again are linked, not copied twice.
"""

import argparse
import filecmp
import json
import os
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlparse

# MarkdownImages.qml's exts as a list: keep the two alike (markdowndoc_test.py checks)
EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif", ".heic", ".svg")
# The clipboard's picture types, the most common first, and the file ending each gets
MIMES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif",
         "image/avif": ".avif", "image/bmp": ".bmp", "image/tiff": ".tif", "image/svg+xml": ".svg"}
# Characters a Markdown link's path can't hold as they are: the rest (letters with accents too) stay readable
ESCAPE = {c: "%%%02X" % ord(c) for c in " ()<>[]%\t"}


def is_image(path):
    return path.suffix.lower() in EXTS and not path.name.startswith(".")


def link(path, base):
    rel = os.path.relpath(path, base)
    return "".join(ESCAPE.get(c, c) for c in Path(rel).as_posix())


def inside(path, folder):
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def free(folder, name, same=None):
    """Where a file of this name goes in folder: the name itself, or "name 2.ext" … when it is taken. A file there with
    the same bytes as same is the place (nothing to copy)."""
    stem, ext = os.path.splitext(name)
    for n in range(1, 10000):
        p = folder / (name if n == 1 else f"{stem} {n}{ext}")
        if not p.exists():
            return p
        if same is not None and p.is_file() and filecmp.cmp(p, same, shallow=False):
            return p
    raise SystemExit(f"No free name for {name} in {folder}")


def add(files, folder, base):
    links, skipped = [], []
    for f in files:
        src = Path(f).expanduser()
        if not src.is_file() or not is_image(src):
            skipped.append(src.name)
            continue
        if inside(src, base) or inside(src, folder):
            links.append(link(src.resolve(), base.resolve()))
            continue
        folder.mkdir(parents=True, exist_ok=True)
        # NFC: the Hub refuses macOS's NFD names (#4566)
        dst = free(folder, unicodedata.normalize("NFC", src.name), src)
        if not dst.exists():
            shutil.copy2(src, dst)
        links.append(link(dst.resolve(), base.resolve()))
    return {"links": links, "skipped": skipped}


def clip(*args):
    return subprocess.run(["wl-paste", "--no-newline", *args], capture_output=True, timeout=10)


def paste(folder, base):
    try:
        types = clip("--list-types").stdout.decode(errors="replace").split()
    except (OSError, subprocess.TimeoutExpired):
        return {"links": [], "skipped": []}
    mime = next((t for t in MIMES if t in types), None)
    if mime:
        data = clip("--type", mime).stdout
        if data:
            folder.mkdir(parents=True, exist_ok=True)
            dst = free(folder, time.strftime("pasted-%Y%m%d-%H%M%S") + MIMES[mime])
            dst.write_bytes(data)
            return {"links": [link(dst.resolve(), base.resolve())], "skipped": []}
    if "text/uri-list" in types:
        uris = clip("--type", "text/uri-list").stdout.decode(errors="replace").splitlines()
        files = [unquote(urlparse(u).path) for u in uris if u.startswith("file://")]
        return add(files, folder, base)
    return {"links": [], "skipped": []}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("add", "paste"))
    ap.add_argument("--dir", required=True, help="where pictures are copied to")
    ap.add_argument("--base", required=True, help="the folder the links are relative to")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    folder, base = Path(a.dir).expanduser(), Path(a.base).expanduser()
    out = add(a.files, folder, base) if a.what == "add" else paste(folder, base)
    json.dump(out, sys.stdout)
    print()


if __name__ == "__main__":
    main()
