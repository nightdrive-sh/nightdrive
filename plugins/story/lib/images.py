"""A story's images (#4142): the pictures of a character (or of any file in the tree), shown in a row on its page, and
the story's other images, for its Claude to read.

A node's images are files beside its text, named after it, so the story reads the same in Files: "Characters/Jack.jpg",
"Characters/Jack 2.png" for Characters/Jack.md (a group's in its folder: "Characters/Jack/Jack.jpg"). Their order is
kept in .story.json under "images" ({node id: [paths in the project]}), never in the Markdown, which stays as it was. A
listed image may have any name (one dragged in from elsewhere in the project); one named after the node but not listed
(put there with Files) comes last, by name. When the node is renamed or moved, its images named after it follow it
(follow(), from tree.py), so they stay its own on disk too; trashed, they go to the trash with it (own()).

    story.py [-p PROJECT] images [--json]                      every image in the story, with whose it is and the
                                                               files whose text shows it (![](…))
    story.py [-p PROJECT] images ID [--add FILE… | --remove IMAGE | --move IMAGE --to N] [--json]
"""

import os
import re
import shutil
from pathlib import Path
from urllib.parse import unquote

from projects import StoryError
from tree import SUFFIX, title_of

KEY = "images"
EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif", ".heic", ".svg")
# An image shown in a text: ![alt](path "title"), its path maybe in <…> (one with spaces)
SHOWN = re.compile(r'!\[[^\]]*\]\(\s*(?:<([^>]+)>|([^)"]+?))\s*(?:"[^"]*")?\s*\)')


def is_image(name):
    return name.lower().endswith(EXTS) and not os.path.basename(name).startswith(".")


def stored(tree):
    """The order file's lists, cleaned: {node id: [paths]}"""
    data = tree.kept.get(KEY)
    if not isinstance(data, dict):
        return {}
    root = tree.path.resolve()
    return {k: [p for p in v if inside(root, p)] for k, v in data.items() if isinstance(k, str) and isinstance(v, list)}


def inside(root, p):
    """A path the order file may list: relative, without "..", and in the story where it leads (not through a link
    out of it). One written there by hand or by another program ("../../x", "/home/…") would be trashed with ×
    (remove()) or renamed into the story (follow()) (#4795)."""
    if not isinstance(p, str) or not p or os.path.isabs(p) or ".." in Path(p).parts:
        return False
    return (root / p).resolve().is_relative_to(root)


def store(tree, data):
    """The lists kept back in the tree's order file: only those with an image still there"""
    data = {k: v for k, v in data.items() if any((tree.path / p).is_file() for p in v)}
    if data:
        tree.kept[KEY] = data
    else:
        tree.kept.pop(KEY, None)
    tree.save()


def place(tree, nid):
    """(the folder a node's images go in, the name they are named after): beside a file, in a group's folder"""
    if tree.kind(nid) == "group":
        return nid, title_of(nid)
    return os.path.dirname(nid), title_of(nid)


def named(folder, title, root, others=()):
    """The images in folder named after title ("Jack.jpg", "Jack 2.png"), by name; not one named after another file
    there ("Jack 2.jpg" when there is a "Jack 2.md")."""
    try:
        names = os.listdir(root / folder) if folder else os.listdir(root)
    except OSError:
        return []
    texts = {n[:-len(SUFFIX)] for n in names if n.endswith(SUFFIX)} | {n for n in names if (root / folder / n).is_dir()}
    texts.discard(title)
    mine = re.compile(re.escape(title) + r"(?: \d+)?\.[^.]+", re.IGNORECASE)
    out = [n for n in names if is_image(n) and mine.fullmatch(n) and os.path.splitext(n)[0] not in texts]
    out = [os.path.join(folder, n) for n in sorted(out, key=lambda n: (len(n), n.casefold()))]
    return [p for p in out if p not in others]


def of(tree, nid, data=None):
    """A node's images in their order: those listed (still there), then the ones named after it that no node lists"""
    data = stored(tree) if data is None else data
    listed = [p for p in data.get(nid, []) if (tree.path / p).is_file()]
    elsewhere = {p for k, v in data.items() if k != nid for p in v}
    folder, title = place(tree, nid)
    return listed + [p for p in named(folder, title, tree.path, elsewhere) if p not in listed]


def own(tree, nid):
    """The images to trash with a node: those beside it named after it ("Jack.jpg", "Jack 2.png"), but not one in its
    folder (a group's go with the folder), one another node lists, or one another file's text shows. One listed for it
    from elsewhere in the story ("Images/map.png", which a chapter shows) stays where it is (#4795)."""
    data = stored(tree)
    elsewhere = {p for k, v in data.items() if k != nid for p in v}
    folder, title = place(tree, nid)
    named_so = set(named(folder, title, tree.path, elsewhere))
    mine = [p for p in of(tree, nid, data) if p in named_so and not p.startswith(nid + "/")]
    if not mine:
        return []
    # Its own text, or a group's files, may show it: they go with it
    shown = shown_in(tree.path)
    return [p for p in mine if all(f == nid or f.startswith(nid + "/") for f in shown.get(p, []))]


def free(root, folder, title, ext):
    """folder/title.ext, numbered when an image has the name with any ending ("Jack 2.png" beside "Jack.jpg")"""
    try:
        stems = {os.path.splitext(n)[0].casefold() for n in os.listdir(root / folder) if is_image(n)}
    except OSError:
        stems = set()
    n = 1
    while (title + ("" if n == 1 else f" {n}")).casefold() in stems:
        n += 1
    return os.path.join(folder, title + ("" if n == 1 else f" {n}") + ext)


def add(tree, nid, paths):
    """Pictures given to a node: one in the story already is listed as it is, one from elsewhere copied in beside the
    node, named after it. The answer: the paths added."""
    tree.node(nid)
    data = stored(tree)
    mine = of(tree, nid, data)
    root = tree.path.resolve()
    folder, title = place(tree, nid)
    added = []
    for given in paths:
        src = Path(given).expanduser().resolve()
        if not src.is_file():
            raise StoryError(f"No file {given!r}.")
        if not is_image(src.name):
            raise StoryError(f"{src.name} isn't a picture ({', '.join(e[1:] for e in EXTS)}).")
        if src.is_relative_to(root):
            rel = str(src.relative_to(root))
            if any(part.startswith(".") for part in Path(rel).parts):
                raise StoryError(f"{rel} is in a hidden folder of the story.")
        else:
            rel = free(root, folder, title, src.suffix.lower())
            shutil.copy2(src, root / rel)
        if rel not in mine:
            mine.append(rel)
            added.append(rel)
    data[nid] = mine
    store(tree, data)
    return added


def remove(tree, nid, image):
    """An image of the node to the trash (as the tree's own trash: `nightdrive files trash`)"""
    from tree import nightdrive
    data = stored(tree)
    mine = of(tree, nid, data)
    if image not in mine:
        raise StoryError(f"{image} isn't one of {title_of(nid)}'s images.")
    answer = nightdrive("trash", "--json", "--", str(tree.path / image))
    mine.remove(image)
    data[nid] = mine
    store(tree, data)
    return answer.get("names", [])


def move(tree, nid, image, to):
    """An image of the node to place `to` (0 the first) in its row"""
    data = stored(tree)
    mine = of(tree, nid, data)
    if image not in mine:
        raise StoryError(f"{image} isn't one of {title_of(nid)}'s images.")
    mine.remove(image)
    mine.insert(max(0, min(to, len(mine))), image)
    data[nid] = mine
    store(tree, data)
    return mine


def follow(tree, old, new):
    """After a node's path changed on disk (renamed, moved, a file made a group, tree.py): its list, and those of what
    is under it, under their new ids; paths in a folder that moved with it rewritten; and its own images named after it
    moved and renamed after it, beside its text again. Doesn't save: the tree's change does."""
    if old == new:
        return
    data = stored(tree)
    under = old + "/"

    def moved(p):
        return new + p[len(old):] if p.startswith(under) else p
    out = {}
    for k, v in data.items():
        out[new + k[len(old):] if k == old or k.startswith(under) else k] = [moved(p) for p in v]
    # The node's own images: the listed ones, and those named after it where they are now (a group's moved with it)
    old_title = title_of(old)
    old_folder = new if not old.endswith(SUFFIX) and tree.kind(new) == "group" else os.path.dirname(old)
    elsewhere = {p for k, v in out.items() if k != new for p in v}
    mine = out.get(new, []) + [p for p in named(old_folder, old_title, tree.path, elsewhere) if p not in out.get(new, [])]
    folder, title = place(tree, new)
    # Its number kept ("Jack 3.png" becomes "John 3.png"), so Files shows them as the row has them
    pattern = re.compile(re.escape(old_title) + r"((?: \d+)?\.[^.]+)", re.IGNORECASE)
    kept = []
    for p in mine:
        m = pattern.fullmatch(os.path.basename(p))
        if m and (tree.path / p).is_file():
            target = os.path.join(folder, title + m.group(1))
            if target != p:
                if os.path.lexists(tree.path / target):
                    target = free(tree.path, folder, title, os.path.splitext(p)[1])
                os.rename(tree.path / p, tree.path / target)
                p = target
        kept.append(p)
    if kept:
        out[new] = kept
    if out:
        tree.kept[KEY] = out
    else:
        tree.kept.pop(KEY, None)


def shown_in(root):
    """{image path in the story: [the files whose text shows it]}: ![](…) in every Markdown file, relative to the file
    (or to the story)"""
    out = {}
    for md in sorted(root.rglob("*" + SUFFIX)):
        rel = md.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        try:
            text = md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in SHOWN.finditer(text):
            ref = (m.group(1) or m.group(2)).strip()
            if re.match(r"[a-z]+:", ref, re.IGNORECASE) and not ref.startswith("file:"):
                continue                      # a web address: not a file of the story
            ref = unquote(ref.removeprefix("file://"))
            for base in (md.parent, root):
                p = (base / ref).resolve()
                if p.is_file() and p.is_relative_to(root.resolve()):
                    out.setdefault(str(p.relative_to(root.resolve())), []).append(str(rel))
                    break
    return out


def everything(tree):
    """Every image in the story: its path, the node it is a picture of (and that node's title), the files showing it"""
    root = tree.path
    data = stored(tree)
    whose = {}
    for row in tree.rows():
        for p in of(tree, row["id"], data):
            whose.setdefault(p, row)
    shown = shown_in(root)
    out = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in sorted(files, key=str.casefold):
            if not is_image(f):
                continue
            rel = os.path.relpath(os.path.join(dirpath, f), root)
            row = whose.get(rel)
            out.append({"path": rel, "abs": str(root / rel), "of": row["id"] if row else "",
                        "title": row["title"] if row else "", "shown_in": shown.get(rel, [])})
    # A character's in its row's order, so the first is its main picture
    order = {p: i for v in data.values() for i, p in enumerate(v)}
    out.sort(key=lambda r: (r["of"] == "", r["of"], order.get(r["path"], 1 << 20), r["path"]))
    return out


def brief(tree, nid):
    return {"id": nid, "title": title_of(nid),
            "images": [{"path": p, "abs": str(tree.path / p), "name": os.path.basename(p)} for p in of(tree, nid)]}


def run(tree, args):
    """The images command's answer and its words"""
    if not args.id:
        if args.add or args.remove or args.move:
            raise StoryError("images ID: whose images to change (a file's id, as tree gives it).")
        found = everything(tree)
        words = [r["path"] + (f"  ({r['title']})" if r["title"] else "")
                 + (f"  in {', '.join(r['shown_in'])}" if r["shown_in"] else "") for r in found]
        return found, "\n".join(words) or "No images in this story."
    tree.node(args.id)
    if args.add:
        added = add(tree, args.id, args.add)
        return dict(brief(tree, args.id), added=added), "\n".join(f"Added {p}" for p in added) or "Nothing new."
    if args.remove:
        names = remove(tree, args.id, args.remove)
        return dict(brief(tree, args.id), removed=args.remove, names=names), f"Moved {args.remove} to the trash"
    if args.move:
        if args.to is None:
            raise StoryError("--move IMAGE --to N: its place in the row, 0 the first.")
        move(tree, args.id, args.move, args.to)
        return brief(tree, args.id), f"Moved {args.move} to place {args.to}"
    b = brief(tree, args.id)
    return b, "\n".join(i["path"] for i in b["images"]) or f"No images of {b['title']}."
