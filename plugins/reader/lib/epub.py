"""An EPUB book as Reader reads it: its title, author and cover, its table of contents, and each chapter as the same
blocks an article is made of (article.py), so a book is set in the same columns and turned the same way.

An EPUB is a zip of XHTML files: META-INF/container.xml names the package (.opf), whose manifest lists the files, whose
spine gives the reading order, and whose nav document (EPUB 3) or NCX (EPUB 2) the contents.
"""
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urldefrag

import article

# A part longer than this is cut in two (at a heading where there is one): the window measures every block of the part
# it shows, and a book in one file (Project Gutenberg's often are) would be thousands of them at once
PART_BLOCKS = 360
# A file in the zip bigger than this unpacked isn't read: a few kilobytes of zip can unpack to gigabytes (a zip bomb).
# A picture rarely has more than ten megabytes. Text is parsed into a tree some 40 times its size, so its files have a
# lower limit (a whole book in one file, as Project Gutenberg's, is a few megabytes), and all of a book's together one
# more: past it, the rest of its parts are left out.
MEMBER_LIMIT = 64 * 1024 * 1024
TEXT_LIMIT = 8 * 1024 * 1024
BOOK_TEXT_LIMIT = 24 * 1024 * 1024


class TooBig(Exception):
    pass


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _find(el, name):
    return [x for x in el.iter() if _local(x.tag) == name]


def _join(base, href):
    """A path inside the zip: href relative to the file base it appears in."""
    href = unquote(urldefrag(href)[0])
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), href)) if href else ""


class Book:
    def __init__(self, path):
        self.zip = zipfile.ZipFile(path)
        self.text_read = 0      # bytes of text read so far, against BOOK_TEXT_LIMIT
        container = ET.fromstring(self.text("META-INF/container.xml"))
        self.opf = next(r.get("full-path") for r in _find(container, "rootfile"))
        pkg = ET.fromstring(self.text(self.opf))
        meta = next(iter(_find(pkg, "metadata")), pkg)
        text = lambda name: next((x.text.strip() for x in _find(meta, name) if x.text and x.text.strip()), "")
        self.title = text("title")
        self.author = text("creator")
        self.language = text("language")
        self.items = {}         # id: (path, media type, properties)
        for it in _find(pkg, "item"):
            self.items[it.get("id")] = (_join(self.opf, it.get("href", "")), it.get("media-type", ""), it.get("properties", ""))
        self.spine = [self.items[r.get("idref")][0] for r in _find(pkg, "itemref")
                      if r.get("idref") in self.items and r.get("linear", "yes") != "no"]
        cover_id = next((m.get("content") for m in _find(meta, "meta") if m.get("name") == "cover"), None)
        self.cover = next((p for p, t, props in self.items.values() if "cover-image" in props), "")
        if not self.cover and cover_id in self.items:
            self.cover = self.items[cover_id][0]
        if not self.cover:      # a manifest image named so
            self.cover = next((p for p, t, _ in self.items.values() if t.startswith("image/") and "cover" in p.lower()), "")
        self.toc = self._toc()

    def read(self, path, limit=None):
        """A file's bytes; KeyError when the zip hasn't it, TooBig past limit (MEMBER_LIMIT; read in that much at
        most: the size the zip states may lie)."""
        limit = limit or MEMBER_LIMIT
        if self.zip.getinfo(path).file_size > limit:
            raise TooBig(path)
        with self.zip.open(path) as f:
            data = f.read(limit + 1)
        if len(data) > limit:
            raise TooBig(path)
        return data

    def text(self, path):
        """A text file's bytes (XHTML, the package, the contents), within TEXT_LIMIT and the book's BOOK_TEXT_LIMIT."""
        data = self.read(path, max(1, min(TEXT_LIMIT, BOOK_TEXT_LIMIT - self.text_read)))
        self.text_read += len(data)
        return data

    def _toc(self):
        """{ file in the spine: title } from the nav document or the NCX: a chapter's name where the book gives one."""
        names = {}
        nav = next((p for p, t, props in self.items.values() if "nav" in props.split()), "")
        if nav:
            t = article.tree(self.text(nav).decode("utf-8", "replace"))
            for n in t.root.find_all("nav"):
                kind = n.attrs.get("epub:type", "") + n.attrs.get("role", "")
                if "toc" not in kind and names:
                    continue
                for a in n.find_all("a"):
                    target = _join(nav, a.attrs.get("href", ""))
                    title = re.sub(r"\s+", " ", a.text()).strip()
                    if target and title:
                        names.setdefault(target, title)
        if not names:
            ncx = next((p for p, t, _ in self.items.values() if t == "application/x-dtbncx+xml"), "")
            if ncx:
                root = ET.fromstring(self.text(ncx))
                for point in _find(root, "navPoint"):
                    label = next((x.text for x in _find(point, "text") if x.text), "")
                    src = next((c.get("src") for c in _find(point, "content")), "")
                    if src and label.strip():
                        names.setdefault(_join(ncx, src), re.sub(r"\s+", " ", label).strip())
        return names


def _chapter_blocks(book, path):
    t = article.tree(book.text(path).decode("utf-8", "replace"))
    body = next(t.root.find_all("body"), t.root)
    # A book's own markup is all text: only what can't be read goes (the cleaning for web pages would take headers,
    # which in a book hold the chapter's title)
    drop = {"script", "style", "noscript", "form", "button", "iframe", "template", "canvas", "video", "audio", "nav"}

    def prune(n):
        kids = []
        for k in n.kids:
            if isinstance(k, str):
                kids.append(k)
            elif k.tag == "svg":                # a cover set as <svg><image href>: its picture as an <img>
                img = next((x for x in _svg_images(k)), None)
                if img is not None:
                    kids.append(img)
            elif k.tag not in drop:
                prune(k)
                kids.append(k)
        n.kids = kids
    prune(body)
    b = article.Blocks(path, max_images=10 ** 6)     # a web page's cap on pictures is no book's: keep them all
    b.walk(body)
    b.flush("p")
    return b.out


def _svg_images(n):
    for k in n.kids:
        if isinstance(k, article.Node):
            if k.tag == "image":
                href = k.attrs.get("xlink:href") or k.attrs.get("href") or ""
                yield article.Node("img", {"src": href}, n)
            else:
                yield from _svg_images(k)


def _split(blocks):
    """A long part in even pieces of at most PART_BLOCKS, each cut before a heading when one is near."""
    pieces = -(-len(blocks) // PART_BLOCKS)
    out = []
    while pieces > 1:
        target = len(blocks) // pieces
        cut = next((i for i in range(target, target - target // 4, -1) if blocks[i]["t"] == "h"), target)
        out.append(blocks[:cut])
        blocks = blocks[cut:]
        pieces -= 1
    out.append(blocks)
    return out


def _plain(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h or "")).strip()


def _words(s):
    return " " + re.sub(r"\W+", " ", s.lower()).strip() + " "


def chapters(book):
    """The book's parts in reading order: [{ title, blocks }] (an image's block has its path in the zip as src).

    A part opens without the heading that names it: the window sets the name above the text, as a chapter opening.
    Parts with nothing in them (an empty page between two) are left out.
    """
    out = []
    for path in book.spine:
        try:
            blocks = _chapter_blocks(book, path)
        except Exception:       # a part that doesn't read (missing, damaged, too big) is left out, not the whole book
            continue
        if not blocks:
            continue
        title = book.toc.get(path, "")
        # The headings it opens with name it, when the contents don't (or say the same)
        heads = []
        while blocks and blocks[0]["t"] == "h" and len(heads) < 3:
            heads.append(_plain(blocks.pop(0)["h"]))
        if heads and not title:
            title = " · ".join(heads[-2:]) if len(heads) > 1 and len(heads[-1]) > 2 else heads[0]
        elif heads and _words(heads[-1]) not in _words(title):     # a heading of its own under the chapter's name
            blocks.insert(0, {"t": "h", "h": article.esc(heads[-1])})
        if not blocks:
            if title:               # a part's title page: its name alone, as the book sets it
                out.append({"title": title, "blocks": []})
            continue
        for i, piece in enumerate(_split(blocks)):
            out.append({"title": title if i == 0 else "", "cont": title if i else "", "blocks": piece})
    return out
