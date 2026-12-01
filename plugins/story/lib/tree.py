"""A story's tree: its files and folders in the order the user gave them, a file under another where it belongs there
(a dialogue under its scene), kept in the project's .story.json rather than in the file names. A node is
{"id": its path in the project, "children": [...]}; a folder's id is its folder ("Characters"), a file's its file
("Characters/Jack.md").

The disk decides what there is: the tree is read against the folder each time, so a file made, renamed or removed
elsewhere (Files, Claude) shows as it is. One gone leaves the tree, the files under it taking its place; one new comes
last in its folder. The tree decides the order and the nesting.

A file lives in the folder of its nearest folder above it in the tree (the project's own for none): nesting a file
under another changes nothing on disk, and moving one into or out of a folder moves its file, with the files under it."""

import json
import os
import subprocess
from pathlib import Path

from projects import ORDER_FILE, StoryError, clean_name

SUFFIX = ".md"
NIGHTDRIVE = Path(__file__).resolve().parents[3] / "bin/nightdrive"   # this checkout's, for its files trash


def hidden(rel):
    return any(part.startswith(".") for part in Path(rel).parts)


class Tree:
    def __init__(self, path):
        self.path = Path(path)
        self.nodes = self.synced(self.stored())

    # Reading -----------------------------------------------------------------------------------------------------

    def stored(self):
        try:
            data = json.loads((self.path / ORDER_FILE).read_text(encoding="utf-8"))
            tree = data.get("tree", []) if isinstance(data, dict) else []
            return tree if isinstance(tree, list) else []
        except (OSError, ValueError):
            return []

    def on_disk(self):
        """Every folder and Markdown file in the project, but hidden ones, by id."""
        found = {}
        for dirpath, dirs, files in os.walk(self.path):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=str.casefold)
            rel = Path(dirpath).relative_to(self.path)
            for d in dirs:
                found[str(rel / d) if str(rel) != "." else d] = "folder"
            for f in files:
                if f.endswith(SUFFIX) and not f.startswith("."):
                    found[str(rel / f) if str(rel) != "." else f] = "file"
        return found

    def synced(self, stored):
        disk = self.on_disk()
        seen = set()

        def keep(nodes):
            out = []
            for n in nodes:
                if not isinstance(n, dict) or not isinstance(n.get("id"), str):
                    continue
                kids = keep(n.get("children") or [])
                if n["id"] in disk and n["id"] not in seen:
                    seen.add(n["id"])
                    out.append({"id": n["id"], "children": kids})
                else:
                    out.extend(kids)       # gone: the files under it take its place
            return out

        nodes = keep(stored)
        # What isn't in the tree yet comes last in its folder's node (the top for the project's own), by name
        for rel in sorted((r for r in disk if r not in seen), key=lambda r: (r.count("/"), r.casefold())):
            parent = os.path.dirname(rel)
            node = {"id": rel, "children": []}
            holder = self.find(parent, nodes)
            (holder[0]["children"] if holder else nodes).append(node)
            seen.add(rel)
        self.kinds = disk
        return nodes

    def find(self, nid, nodes=None):
        """(node, siblings it is in, parent node or None), or None."""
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

    def rows(self):
        """The tree in order, flat, as the window lists it: id, title, kind, depth, parent, children's count."""
        out = []

        def walk(nodes, depth, parent):
            for n in nodes:
                out.append({"id": n["id"], "title": title_of(n["id"]), "kind": self.kind(n["id"]), "depth": depth,
                            "parent": parent, "children": len(n["children"])})
                walk(n["children"], depth + 1, n["id"])
        walk(self.nodes, 0, "")
        return out

    def save(self):
        def plain(nodes):
            return [dict({"id": n["id"]}, **({"children": plain(n["children"])} if n["children"] else {}))
                    for n in nodes]
        tmp = self.path / (ORDER_FILE + ".tmp")
        tmp.write_text(json.dumps({"version": 1, "tree": plain(self.nodes)}, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8")
        os.replace(tmp, self.path / ORDER_FILE)

    # Where files live ----------------------------------------------------------------------------------------------

    def folder_for(self, parent):
        """The folder (an id, "" the project's) a file directly under parent lives in."""
        if parent is None:
            return ""
        if self.kind(parent["id"]) == "folder":
            return parent["id"]
        return os.path.dirname(parent["id"])

    def parent_of(self, node):
        hit = self.find(node["id"])
        return hit[2] if hit else None

    def free(self, folder, name, suffix=SUFFIX, keep=None):
        """folder/name + suffix, numbered when that is taken ("Scene 2.md"); keep counts as free (a rename's own)."""
        rel, n = os.path.join(folder, name + suffix), 2
        while os.path.lexists(self.path / rel) and rel != keep:
            rel, n = os.path.join(folder, f"{name} {n}{suffix}"), n + 1
        return rel

    # Changes -------------------------------------------------------------------------------------------------------

    def create(self, title, under=None, after=None, text=None):
        """A new file titled so: the last under `under`, or right after `after` beside it, or last at the top."""
        title = clean_name(title, "title")
        if under:
            parent = self.node(under)[0]
            siblings, at = parent["children"], len(parent["children"])
        elif after:
            node, siblings, parent = self.node(after)
            at = siblings.index(node) + 1
        else:
            parent, siblings, at = None, self.nodes, len(self.nodes)
        rel = self.free(self.folder_for(parent), title)
        body = f"# {title}\n\n" if text is None else text
        with open(self.path / rel, "x", encoding="utf-8") as f:
            f.write(body)
        self.kinds[rel] = "file"
        siblings.insert(at, {"id": rel, "children": []})
        self.save()
        return rel

    def rename(self, nid, title):
        """A new name for a file or folder, its heading too when the file's first line named it so."""
        node = self.node(nid)[0]
        title = clean_name(title, "title")
        old_title = title_of(nid)
        folder = os.path.dirname(nid)
        is_folder = self.kind(nid) == "folder"
        rel = self.free(folder, title, "" if is_folder else SUFFIX, keep=nid)
        if rel != nid:
            os.rename(self.path / nid, self.path / rel)
            self.relabel(node, nid, rel)
        if not is_folder:
            p = self.path / rel
            text = p.read_text(encoding="utf-8")
            first, sep, rest = text.partition("\n")
            if first.strip() == f"# {old_title}":
                p.write_text(f"# {title}{sep}{rest}", encoding="utf-8")
        self.save()
        return rel

    def relabel(self, node, old, new):
        """A node's id from old to new, and a folder's nodes under it with it (their files moved with the folder)."""
        kind = self.kinds.pop(node["id"], "file")
        node["id"] = new
        self.kinds[new] = kind
        if kind == "folder":
            def walk(nodes):
                for n in nodes:
                    if n["id"].startswith(old + "/"):
                        k = self.kinds.pop(n["id"], "file")
                        n["id"] = new + n["id"][len(old):]
                        self.kinds[n["id"]] = k
                    walk(n["children"])
            walk(node["children"])

    def move(self, nid, how=None, under=None, index=None):
        """up, down (among its siblings), in (the last under the one above it), out (right after its parent); or
        under a node ("" the top) at index (the end without one). Its file follows its new folder."""
        node, siblings, parent = self.node(nid)
        i = siblings.index(node)
        if how == "up" or how == "down":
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
            target = grand[2]
            at = grand[1].index(parent) + 1
        elif under is not None:
            target = self.node(under)[0] if under else None
            at = index
            if target is not None and (target is node or self.within(target["id"], node)):
                raise StoryError("A file can't go under itself or one under it.")
        else:
            raise StoryError("Move it how? --up, --down, --in, --out or --under ID.")
        moves = self.relocations(node, self.folder_for(target))
        for _, new in moves:
            if os.path.lexists(self.path / new):
                raise StoryError(f"{new} is there already: rename one of them first.")
        siblings.remove(node)
        into = target["children"] if target is not None else self.nodes
        if target is not None and target is parent and at is not None and at > i:
            at -= 1           # the same list, one shorter now
        into.insert(len(into) if at is None else max(0, min(at, len(into))), node)
        for old_node, new in moves:
            (self.path / new).parent.mkdir(parents=True, exist_ok=True)
            old = old_node["id"]
            os.rename(self.path / old, self.path / new)
            self.relabel(old_node, old, new)
        self.save()
        return node["id"]

    def within(self, nid, node):
        return any(n["id"] == nid or self.within(nid, n) for n in node["children"])

    def relocations(self, node, folder):
        """The (node, new id) moves that put node in folder: a file's own nodes under it live beside it, so they go
        too; a folder takes what is in it along."""
        new = os.path.join(folder, os.path.basename(node["id"]))
        if new == node["id"]:
            return []
        moves = [(node, new)]
        if self.kind(node["id"]) != "folder":
            for child in node["children"]:
                moves += self.relocations(child, folder)
        return moves

    def trash(self, nid):
        """The file to the trash (`nightdrive files trash`, which Files and restore() put back), the files under it
        taking its place. A folder only when nothing is in it. The answer has the trash's names and the place it
        had, for restore()."""
        node, siblings, parent = self.node(nid)
        if self.kind(nid) == "folder" and any(self.path.joinpath(nid).iterdir()):
            raise StoryError(f"{nid} isn't empty: move or trash what is in it first.")
        answer = nightdrive("trash", "--json", "--", str(self.path / nid))
        i = siblings.index(node)
        siblings[i:i + 1] = node["children"]
        self.kinds.pop(nid, None)
        self.save()
        return {"names": answer.get("names", []), "under": parent["id"] if parent else "", "index": i}

    def restore(self, nid, names, under, index):
        """trash()'s undo: the file back from the trash, and in the place it had (the files that were under it stay
        where they went)."""
        nightdrive("restore", "--", *names)
        self.nodes = self.synced(self.stored())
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


def title_of(nid):
    name = os.path.basename(nid)
    return name[:-len(SUFFIX)] if name.endswith(SUFFIX) else name
