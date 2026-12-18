"""The library: the EPUB and PDF files in a folder (~/Documents/Books, or "library" in ~/.config/reader/settings.json),
with their titles and covers, and where each was left.

Books (EPUBs, and PDFs that look like books) are set as text in columns, a chapter at a time (epub.py); magazines (PDFs
of a magazine's size, or in a folder named so) are shown as their own pages (pdf.py). What is read from a file is kept
in the cache, under the book's id, until the file changes.
"""
import hashlib
import json
import os
import re
import shutil
import time
from urllib.parse import unquote

import epub
import images
import pdf
import store

BOOKS_CACHE = os.path.join(store.CACHE_DIR, "books")
POSITIONS = os.path.join(store.DATA_DIR, "books.json")      # { id: { pos, progress, opened } }
SETTINGS = os.path.join(store.CONFIG_DIR, "settings.json")
COVER_HEIGHT = 520              # a PDF's first page as its cover, this high
RENDER_LIMIT = 700 << 20        # rendered PDF pages kept in the cache, in bytes: the oldest looked at go first
# A PDF is a magazine when a folder under the library's says so, or when it has a magazine's page and not a book's pages
MAGAZINE_DIR = re.compile(r"magazin|lehti|lehdet|zine", re.I)
BOOK_DIR = re.compile(r"book|kirj|novel|romaan", re.I)
MAGAZINE_MIN_WIDTH = 540        # points: 19 cm and wider
MAGAZINE_MAX_PAGES = 260
VERSION = 1                     # of what is cached: a new one reads every file again


def library_dir():
    d = store.load(SETTINGS, {}).get("library")
    if d:
        return os.path.expanduser(d)
    docs = os.path.join(store.HOME, "Documents")
    try:        # the Documents folder by its own name in the user's language (xdg-user-dirs)
        with open(os.path.join(store.HOME, ".config", "user-dirs.dirs"), encoding="utf-8") as f:
            m = re.search(r'^XDG_DOCUMENTS_DIR="([^"]+)"', f.read(), re.M)
            if m:
                docs = m.group(1).replace("$HOME", store.HOME)
    except OSError:
        pass
    return os.path.join(docs, "Books")


def book_id(path):
    return hashlib.sha1(os.path.abspath(path).encode()).hexdigest()[:12]


def cache_dir(bid):
    return os.path.join(BOOKS_CACHE, bid)


def _title_from_name(path):
    name = os.path.splitext(os.path.basename(path))[0]
    name = re.sub(r"[_]+|(?<=\w)-(?=\w)", " ", name)
    return name[:1].upper() + name[1:]


def _kind(path, root, info):
    rel = os.path.relpath(os.path.dirname(path), root)
    folders = "" if rel == "." else rel
    if path.lower().endswith(".epub") or BOOK_DIR.search(folders):
        return "book"
    if MAGAZINE_DIR.search(folders):
        return "magazine"
    return "magazine" if info["w"] >= MAGAZINE_MIN_WIDTH and info["pages"] <= MAGAZINE_MAX_PAGES else "book"


def _read(path, root, bid):
    """The file's entry for the library: title, author, cover, and a PDF's pages."""
    d = cache_dir(bid)
    os.makedirs(d, exist_ok=True)
    entry = {"id": bid, "path": path, "format": path.rsplit(".", 1)[-1].lower(), "cover": None}
    if entry["format"] == "epub":
        b = epub.Book(path)
        entry.update(title=b.title, author=b.author, language=b.language)
        if b.cover:
            try:
                data = b.read(b.cover)
            except Exception:       # a cover named but not there, damaged, or a bomb: the book without one
                data = b""
            wh = images.size(data)
            if wh:
                out = images.write(data, os.path.join(d, "cover"))     # a WebP as a JPEG or PNG (#5453)
                entry["cover"] = {"path": out, "w": wh[0], "h": wh[1]}
        entry["kind"] = "book"
    else:
        # Another file under the same name: its old cover and pages mustn't stand in for its own
        for x in os.listdir(d):
            if re.fullmatch(r"r\d+", x):
                shutil.rmtree(os.path.join(d, x), ignore_errors=True)
            elif x == "cover.jpg":
                os.remove(os.path.join(d, x))
        info = pdf.info(path)
        entry.update(title=info["title"], author=info["author"], pages=info["pages"], pw=info["w"], ph=info["h"])
        entry["kind"] = _kind(path, root, info)
        try:
            entry["cover"] = pdf.render(path, 1, COVER_HEIGHT, os.path.join(d, "cover.jpg"))
        except pdf.Error:
            entry["retry"] = True       # read again next time: poppler may only have been slow
    entry["title"] = entry.get("title") or _title_from_name(path)
    return entry


def scan():
    """{ dir, books }: every EPUB and PDF under the library's folder, newest file first."""
    root = library_dir()
    positions = store.load(POSITIONS, {})
    books = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for name in files:
            if name.startswith(".") or not name.lower().endswith((".epub", ".pdf")):
                continue
            path = os.path.join(dirpath, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            bid = book_id(path)
            meta_path = os.path.join(cache_dir(bid), "meta.json")
            key = [VERSION, st.st_size, int(st.st_mtime)]
            entry = store.load(meta_path, {})
            if entry.get("key") != key:
                try:
                    entry = _read(path, root, bid)
                except Exception as e:      # a damaged file is listed with what went wrong, not left out unexplained
                    entry = {"id": bid, "path": path, "format": name.rsplit(".", 1)[-1].lower(), "kind": "book",
                             "title": _title_from_name(path), "cover": None, "error": str(e) or type(e).__name__,
                             # poppler missing or slow passes: only a file that doesn't read stays known as broken
                             "retry": isinstance(e, pdf.Error)}
                # Kept with the file's key, so it isn't read again until it changes, unless it should be
                entry["key"] = None if entry.pop("retry", False) else key
                store.save(meta_path, entry)
            else:       # a WebP cover read before they were turned (#5453)
                new = images.turned((entry.get("cover") or {}).get("path"))
                if new:
                    entry["cover"]["path"] = new
                    store.save(meta_path, entry)
            entry = dict(entry, added=int(st.st_mtime), **positions.get(bid, {}))
            entry.pop("key", None)
            books.append(entry)
    books.sort(key=lambda b: -b["added"])
    if os.path.isdir(root):         # not while the folder is away (a drive not mounted): its books come back
        _forget_gone({b["id"] for b in books})
    prune()
    return {"dir": root, "books": books}


def find(bid):
    for dirpath, dirs, files in os.walk(library_dir()):
        for name in files:
            path = os.path.join(dirpath, name)
            if book_id(path) == bid:
                return path
    raise SystemExit("No such book: " + bid)


def chapter(bid, n):
    """{ n, count, titles, title, blocks } of an EPUB's part n, its pictures in the cache. The whole book is read once
    into the cache, so a turn to the next part reads one small file."""
    d = cache_dir(bid)
    toc_path = os.path.join(d, "parts.json")
    toc = store.load(toc_path, None)
    path = find(bid)
    key = [VERSION, os.path.getsize(path), int(os.path.getmtime(path))]
    if not toc or toc.get("key") != key:
        b = epub.Book(path)
        parts = epub.chapters(b)
        shutil.rmtree(os.path.join(d, "parts"), ignore_errors=True)
        os.makedirs(os.path.join(d, "parts"))
        os.makedirs(os.path.join(d, "img"), exist_ok=True)
        for i, part in enumerate(parts):
            keep = []
            for blk in part["blocks"]:
                if blk["t"] == "img":
                    got = _picture(b, blk["src"], d)
                    if not got:
                        continue
                    blk.update(path=got["path"], iw=got["w"], ih=got["h"])
                keep.append(blk)
            store.save(os.path.join(d, "parts", "%d.json" % i), keep)
        toc = {"key": key, "titles": [p["title"] or p.get("cont", "") for p in parts],
               "opens": [bool(p["title"]) for p in parts]}
        store.save(toc_path, toc)
    count = len(toc["titles"])
    n = max(0, min(count - 1, n))
    part = os.path.join(d, "parts", "%d.json" % n)
    blocks = store.load(part, [])
    turned = False
    for blk in blocks:          # a part's WebPs, read before they were turned (#5453)
        new = images.turned(blk.get("path")) if blk.get("t") == "img" else None
        if new:
            blk["path"], turned = new, True
    if turned:
        store.save(part, blocks)
    return {"id": bid, "n": n, "count": count, "titles": toc["titles"], "opens": toc["opens"],
            "title": toc["titles"][n] if count else "", "blocks": blocks}


def _picture(book, src, d):
    src = unquote(src)          # article.Blocks keeps an href as written ("my%20pic.png"), the zip has its name
    try:
        data = book.read(src)
    except Exception:           # not there, damaged (a bad CRC, encrypted), or a bomb: the part without it
        return None
    wh = images.size(data)
    if not wh:
        return None
    out = images.write(data, os.path.join(d, "img", hashlib.sha1(src.encode()).hexdigest()[:16]))
    return {"path": out, "w": wh[0], "h": wh[1]}


def pages(bid, height, numbers):
    """{ id, height, pages: { n: path } } of a PDF's pages at height pixels (in steps of 100: a resized window reuses
    them), rendered now where the cache hasn't them."""
    path = find(bid)
    height = max(200, min(4000, (int(height) + 99) // 100 * 100))
    got, errors = {}, []
    for n in numbers:
        try:
            got[str(n)] = pdf.render(path, int(n), height, os.path.join(cache_dir(bid), "r%d" % height, "%d.jpg" % int(n)))["path"]
        except pdf.Error as e:
            errors.append(str(e))
    return {"id": bid, "height": height, "pages": got, "error": "; ".join(errors)}


def position(bid, pos, progress):
    with store.locked():
        p = store.load(POSITIONS, {})
        p[bid] = {"pos": pos, "progress": max(0.0, min(1.0, float(progress))), "opened": int(time.time())}
        store.save(POSITIONS, p)


def _forget_gone(ids):
    """The cache of a book no longer in the library (removed, renamed, moved) goes: its place in books.json stays."""
    try:
        names = os.listdir(BOOKS_CACHE)
    except OSError:
        return
    for name in names:
        if name not in ids and re.fullmatch(r"[0-9a-f]{12}", name):
            shutil.rmtree(os.path.join(BOOKS_CACHE, name), ignore_errors=True)


def prune():
    """The rendered pages over RENDER_LIMIT go, the longest unlooked at first."""
    files = []
    for dirpath, _, names in os.walk(BOOKS_CACHE):
        if os.path.basename(dirpath).startswith("r"):
            for name in names:
                p = os.path.join(dirpath, name)
                try:
                    st = os.stat(p)
                    files.append((st.st_mtime, st.st_size, p))
                except OSError:
                    pass
    total = sum(f[1] for f in files)
    for _, size, p in sorted(files):
        if total <= RENDER_LIMIT:
            break
        try:
            os.remove(p)
            total -= size
        except OSError:
            pass


def cli(cmd, args):
    if cmd == "library":
        return scan()
    if cmd == "chapter":
        return chapter(args[0], int(args[1]))
    if cmd == "pages":
        return pages(args[0], args[1], args[2:])
    if cmd == "add-books":
        import addbooks
        return addbooks.add(args)
    if cmd == "position":
        position(args[0], json.loads(args[1]), args[2])
        return None
    raise SystemExit("Unknown command: " + cmd)
