"""A story's tree: groups that hold items in the order the user gave them, to any depth (Chapter 1 › Day 1 › its
story and dialogue files), kept in the project's .story.json. The disk mirrors the tree, so the story reads the same in
Files or any editor: a group is a folder, a file is a Markdown file in its group's folder, and a group's own text, when
it has one, is the note in its folder named after it ("Chapter 1/Chapter 1.md"). A node is {"id": its path in the
project, "children": [...]}: "Chapter 1", "Chapter 1/Day 1/Dialogue.md".

The disk decides what there is: the tree is read against the folder each time, so what is made, renamed or removed
elsewhere (Files, Claude) shows as it is; something new comes last in its group. The tree decides the order.

A file gets an item under it by becoming a group: "Day 1.md" becomes "Day 1/Day 1.md", its text kept as the group's."""

import json
import os
import re
import subprocess
from pathlib import Path

from projects import ORDER_FILE, StoryError, clean_name, locked, write_json

SUFFIX = ".md"
TRASHED_KEEP = 20          # the trashed nodes' order kept for restore: the latest so many
NIGHTDRIVE = Path(__file__).resolve().parents[3] / "bin/nightdrive"   # this checkout's, for its files trash


def note_of(group):
    """A group's own text: its folder's note named after it."""
    return os.path.join(group, os.path.basename(group) + SUFFIX)


def title_of(nid):
    name = os.path.basename(nid)
    return name[:-len(SUFFIX)] if name.endswith(SUFFIX) else name


def pictures_only(folder):
    """A folder of pictures and no text (Images, where the editor puts the texts' pictures: #4141) is no group. An empty
    one is: a group just made."""
    from images import is_image     # images.py uses this file's names
    pictures = False
    for _, _, files in os.walk(folder):
        for f in files:
            if f.endswith(SUFFIX):
                return False
            pictures = pictures or is_image(f)
    return pictures


class Tree:
    def __init__(self, path):
        self.path = Path(path)
        self.nodes = self.synced(self.stored())

    # Reading -----------------------------------------------------------------------------------------------------

    def stored(self):
        """The order file's tree; its trashed nodes (what was under them, in order, for restore) go to self.trashed, and
        what else it keeps (the last draft id given, drafts.py) to self.kept, written back as it was."""
        try:
            data = json.loads((self.path / ORDER_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        trashed = data.get("trashed")
        self.trashed = trashed if isinstance(trashed, dict) else {}
        self.kept = {k: v for k, v in data.items() if k not in ("version", "tree", "trashed")}
        self.read_kept = json.loads(json.dumps(self.kept))    # as read: what this command changed, save() tells by it
        tree = data.get("tree", [])
        return tree if isinstance(tree, list) else []

    def on_disk(self):
        """Every group (folder) and file in the project by id, but hidden ones and the groups' own notes."""
        found = {}
        for dirpath, dirs, files in os.walk(self.path):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".") and not pictures_only(Path(dirpath) / d)),
                             key=str.casefold)
            rel = os.path.relpath(dirpath, self.path)
            rel = "" if rel == "." else rel
            for d in dirs:
                found[os.path.join(rel, d)] = "group"
            for f in files:
                if f.endswith(SUFFIX) and not f.startswith(".") and not (rel and f == os.path.basename(rel) + SUFFIX):
                    found[os.path.join(rel, f)] = "file"
        return found

    def synced(self, stored):
        """The stored order over what is on disk: a node kept where its path says it is, one gone left out (what is
        under it on disk is gone with it, or comes back as new), one new last in its group, by name."""
        disk = self.on_disk()
        self.kinds = disk
        seen = set()

        def keep(nodes, parent):
            out = []
            for n in nodes:
                if not isinstance(n, dict) or not isinstance(n.get("id"), str):
                    continue
                nid = n["id"]
                if nid in disk and nid not in seen and os.path.dirname(nid) == parent:
                    seen.add(nid)
                    out.append({"id": nid, "children": keep(n.get("children") or [], nid)})
            return out

        nodes = keep(stored, "")
        for rel in sorted((r for r in disk if r not in seen), key=lambda r: (r.count("/"), r.casefold())):
            holder = self.find(os.path.dirname(rel), nodes)
            (holder[0]["children"] if holder else nodes).append({"id": rel, "children": []})
            seen.add(rel)
        return nodes

    def find(self, nid, nodes=None):
        """(node, the siblings it is among, its parent node or None), or None."""
        def walk(siblings, parent):
            for n in siblings:
                if n["id"] == nid:
                    return n, siblings, parent
                hit = walk(n["children"], n)
                if hit:
                    return hit
            return None
        return walk(self.nodes if nodes is None else nodes, None) if nid else None

    def node(self, nid):
        hit = self.find(nid)
        if not hit:
            raise StoryError(f"No {nid!r} in this story (story tree lists it).")
        return hit

    def kind(self, nid):
        return self.kinds.get(nid, "file")

    def doc(self, nid):
        """The file a node's text is in: a file's own, a group's note ("" for a group without one)."""
        if self.kind(nid) == "file":
            return nid
        note = note_of(nid)
        return note if (self.path / note).is_file() else ""

    def rows(self):
        """The tree in order, flat, as the window lists it: id, title, kind, depth, parent, how many items it holds,
        and doc, the file its text is in."""
        out = []

        def walk(nodes, depth, parent):
            for n in nodes:
                out.append({"id": n["id"], "title": title_of(n["id"]), "kind": self.kind(n["id"]), "depth": depth,
                            "parent": parent, "children": len(n["children"]), "doc": self.doc(n["id"])})
                walk(n["children"], depth + 1, n["id"])
        walk(self.nodes, 0, "")
        return out

    def save(self):
        def plain(nodes):
            return [dict({"id": n["id"]}, **({"children": plain(n["children"])} if n["children"] else {}))
                    for n in nodes]
        # Under the story's lock, over the file as it is now: what another command wrote since this one read it (a
        # draft's id given, drafts.py) is kept, and only what this one changed is its own (#4795)
        with locked(self.path):
            try:
                disk = json.loads((self.path / ORDER_FILE).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                disk = {}
            disk = disk if isinstance(disk, dict) else {}
            kept = {k: v for k, v in disk.items() if k not in ("version", "tree", "trashed")}
            for k in set(self.kept) | set(self.read_kept):
                if self.kept.get(k) != self.read_kept.get(k):
                    if k in self.kept:
                        kept[k] = self.kept[k]
                    else:
                        kept.pop(k, None)
            # A draft id is never given twice: the higher count stays, whoever wrote it
            counts = [c for c in (disk.get("drafts"), self.kept.get("drafts")) if isinstance(c, int)]
            if counts:
                kept["drafts"] = max(counts)
            self.kept, self.read_kept = kept, json.loads(json.dumps(kept))
            data = dict({"version": 1, "tree": plain(self.nodes)}, **self.kept)
            if self.trashed:
                data["trashed"] = dict(list(self.trashed.items())[-TRASHED_KEEP:])
            write_json(self.path / ORDER_FILE, data, ensure_ascii=False)

    # Paths ---------------------------------------------------------------------------------------------------------

    def taken(self, rel):
        """A name is taken as a file or as a group: "Day 1.md" and "Day 1/" can't both be."""
        base = rel[:-len(SUFFIX)] if rel.endswith(SUFFIX) else rel
        return any(os.path.lexists(self.path / p) for p in (base, base + SUFFIX))

    def free(self, folder, name, suffix=SUFFIX, keep=None):
        """folder/name + suffix, numbered when that is taken ("Scene 2.md"); keep counts as free (a rename's own)."""
        rel, n = os.path.join(folder, name + suffix), 2
        while self.taken(rel) and rel != keep:
            rel, n = os.path.join(folder, f"{name} {n}{suffix}"), n + 1
        return rel

    def holds(self, rel, text):
        """Whether the file is this text, byte for byte; one that can't be read isn't, so a new one is made beside it."""
        try:
            return (self.path / rel).read_bytes() == text.encode("utf-8")
        except OSError:
            return False

    def relabel(self, node, new):
        """A node's id, and those under it (their paths start with a group's), after its path changed on disk."""
        old = node["id"]
        def walk(n):
            kind = self.kinds.pop(n["id"], "file")
            n["id"] = new + n["id"][len(old):]
            self.kinds[n["id"]] = kind
            for c in n["children"]:
                walk(c)
        walk(node)
        import images      # here, not at the top: it imports this module
        images.follow(self, old, new)

    def group(self, node):
        """A file made a group, so something can go under it: "Day 1.md" becomes "Day 1/" with its text as the
        group's note, "Day 1/Day 1.md". A group stays as it is."""
        nid = node["id"]
        if self.kind(nid) == "group":
            return
        folder = nid[:-len(SUFFIX)]
        if os.path.lexists(self.path / folder):
            raise StoryError(f"{folder} is there already: rename one of them first.")
        (self.path / folder).mkdir()
        os.rename(self.path / nid, self.path / note_of(folder))
        self.kinds.pop(nid, None)
        self.kinds[folder] = "group"
        node["id"] = folder
        import images
        images.follow(self, nid, folder)

    # Changes -------------------------------------------------------------------------------------------------------

    def create(self, title, under=None, after=None, group=False, text="", once=False):
        """A new file titled so (a group with group): the last under `under` (a file there becomes a group), right
        after `after`, or last at the top. Its text is its heading, then text. once: a file made so already,
        with this very text, is the answer, not a second one: the window asks again after a reload, which ended the
        first before its answer (#5084)."""
        title = clean_name(title, "title")
        if under:
            parent = self.node(under)[0]
            self.group(parent)
            siblings, at, folder = parent["children"], len(parent["children"]), parent["id"]
        elif after:
            node, siblings, parent = self.node(after)
            at, folder = siblings.index(node) + 1, os.path.dirname(node["id"])
        else:
            siblings, at, folder = self.nodes, len(self.nodes), ""
        body = text.strip("\n")
        whole = f"# {title}\n\n" + (f"{body}\n" if body else "")
        if once and not group:
            for n in siblings:
                if self.kind(n["id"]) == "file" and re.fullmatch(re.escape(title) + r"( \d+)?", title_of(n["id"])) \
                        and self.holds(n["id"], whole):
                    return n["id"]
        if group:
            rel = self.free(folder, title, "")
            (self.path / rel).mkdir()
            doc, kind = note_of(rel), "group"
        else:
            rel = self.free(folder, title)
            doc, kind = rel, "file"
        with open(self.path / doc, "x", encoding="utf-8") as f:
            f.write(whole)
        self.kinds[rel] = kind
        siblings.insert(at, {"id": rel, "children": []})
        self.save()
        return rel

    def note(self, nid):
        """A group's own text made, for writing in it: its heading."""
        if self.kind(self.node(nid)[0]["id"]) != "group":
            return nid
        doc = note_of(nid)
        if not (self.path / doc).exists():
            (self.path / doc).write_text(f"# {title_of(nid)}\n\n", encoding="utf-8")
        return doc

    def rename(self, nid, title):
        """A new name for a file or group (a group's note with it), and its heading when it named it so."""
        node = self.node(nid)[0]
        title = clean_name(title, "title")
        old_title = title_of(nid)
        is_group = self.kind(nid) == "group"
        rel = self.free(os.path.dirname(nid), title, "" if is_group else SUFFIX, keep=nid)
        if rel != nid:
            os.rename(self.path / nid, self.path / rel)
            if is_group and (self.path / rel / (old_title + SUFFIX)).exists():
                os.rename(self.path / rel / (old_title + SUFFIX), self.path / note_of(rel))
            self.relabel(node, rel)
        doc = self.path / (note_of(rel) if is_group else rel)
        if doc.is_file():
            text = doc.read_text(encoding="utf-8")
            first, sep, rest = text.partition("\n")
            if first.strip() == f"# {old_title}":
                doc.write_text(f"# {title}{sep}{rest}", encoding="utf-8")
        self.save()
        return rel

    def move(self, nid, how=None, under=None, index=None):
        """up, down (among its siblings), in (the last under the one above it, which becomes a group if it is a
        file), out (right after its group); or under a node ("" the top) at index (the end without one). Its file
        or folder moves to its new group's folder."""
        node, siblings, parent = self.node(nid)
        i = siblings.index(node)
        if how in ("up", "down"):
            j = i - 1 if how == "up" else i + 1
            if 0 <= j < len(siblings):
                siblings[i], siblings[j] = siblings[j], siblings[i]
                self.save()
            return nid
        if how == "in":
            if i == 0:
                return nid
            target, at = siblings[i - 1], None
        elif how == "out":
            if parent is None:
                return nid
            grand = self.find(parent["id"])
            target, at = grand[2], grand[1].index(parent) + 1
        elif under is not None:
            target, at = (self.node(under)[0] if under else None), index
            if target is not None and (target is node or self.within(target["id"], node)):
                raise StoryError("It can't go under itself or under something in it.")
        else:
            raise StoryError("Move it how? --up, --down, --in, --out or --under ID.")
        folder = "" if target is None else (target["id"] if self.kind(target["id"]) == "group"
                                            else target["id"][:-len(SUFFIX)])
        new = os.path.join(folder, os.path.basename(nid))
        if new != nid and self.taken(new):
            raise StoryError(f"{new} is there already: rename one of them first.")
        if target is not None:
            self.group(target)
        siblings.remove(node)
        into = target["children"] if target is not None else self.nodes
        if target is parent and at is not None and at > i:
            at -= 1           # the same list, one shorter now
        into.insert(len(into) if at is None else max(0, min(at, len(into))), node)
        if new != nid:
            os.rename(self.path / nid, self.path / new)
            self.relabel(node, new)
        self.save()
        return node["id"]

    def within(self, nid, node):
        return any(n["id"] == nid or self.within(nid, n) for n in node["children"])

    def trash(self, nid):
        """The file or group, with all in it, to the trash (`nightdrive files trash`, which Files and restore() put
        back). The answer has the trash's names, how many files went, and the place it had, for restore()."""
        node, siblings, parent = self.node(nid)
        files = sum(1 for _ in (self.path / nid).rglob("*" + SUFFIX)) if self.kind(nid) == "group" else 1
        # Its pictures beside it go with it, and come back with it (images.py)
        import images
        pictures = [str(self.path / p) for p in images.own(self, nid)]
        answer = nightdrive("trash", "--json", "--", str(self.path / nid), *pictures)
        i = siblings.index(node)
        del siblings[i]
        self.kinds.pop(nid, None)
        if node["children"]:
            self.trashed.pop(nid, None)
            self.trashed[nid] = [{"id": c["id"], "children": c["children"]} for c in node["children"]]
        self.save()
        return {"names": answer.get("names", []), "files": files, "under": parent["id"] if parent else "", "index": i}

    def restore(self, nid, names, under, index):
        """trash()'s undo: back from the trash, and in the place it had."""
        nightdrive("restore", "--", *names)
        stored = self.stored()
        # What was under it, in its order: put back into the stored tree before it is read against the disk
        inside = self.trashed.pop(nid, [])

        def put(nodes, parent):
            if parent == under:
                nodes.append({"id": nid, "children": inside})
                return True
            return any(put(n.get("children") or [], n.get("id")) for n in nodes if isinstance(n, dict))
        put(stored, "")
        self.nodes = self.synced(stored)
        if self.find(nid) and (not under or self.find(under)):
            return self.move(nid, under=under, index=index)
        return nid


def nightdrive(*args):
    """`nightdrive files …` of this checkout, without the MCP server's variables: they would hold it to the folders
    Access gives Claude's file tools (as Notes' trash, #1863)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NIGHTDRIVE_MCP")}
    done = subprocess.run([str(NIGHTDRIVE), "files", *args], capture_output=True, text=True, env=env)
    if done.returncode != 0:
        raise StoryError(done.stderr.strip().split("\n")[-1] or "The trash didn't answer.")
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {}
