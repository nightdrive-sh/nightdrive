#!/usr/bin/env python3
"""story's commands on the stories (bin/story runs them): the projects (projects.py), a project's tree (tree.py), and
reading and writing its files, as the window's editor saves them (MarkdownSaver: write --md5 --expect).

    story.py projects [--json]
    story.py new NAME [--json]
    story.py [-p PROJECT] tree [--json]
    story.py [-p PROJECT] create TITLE [--under ID | --after ID] [--group] [--md5 MD5] [--json]
                              with --md5 the text on stdin under its heading, only if it is that text, whole,
                              and once: asked again, the file that has it is the answer
    story.py [-p PROJECT] note ID [--json]                  a group's own text, made to write in
    story.py [-p PROJECT] rename ID TITLE [--json]
    story.py [-p PROJECT] move ID (--up | --down | --in | --out | --under ID [--index N]) [--json]
    story.py [-p PROJECT] trash ID [--json]
    story.py [-p PROJECT] restore ID NAME… [--under ID] [--index N] [--json]     trash's undo
    story.py [-p PROJECT] read ID [--json]
    story.py [-p PROJECT] write ID [--md5 MD5] [--expect MD5] [--empty] [--json]  the text on stdin
    story.py [-p PROJECT] pick [ID] [--json]
    story.py [-p PROJECT] drafts [--json]                  Claude's drafts in the story (drafts.py)
    story.py [-p PROJECT] draft ID [--title T] [--after-line N] [--json]     a new draft in file ID, its text on stdin
    story.py [-p PROJECT] draft --replace DRAFT [--json]    a draft's text replaced by stdin
    story.py [-p PROJECT] images [ID] [--add FILE… | --remove IMAGE | --move IMAGE --to N] [--json]     images.py
    story.py [-p PROJECT] chat ACTION [OPTION…] [-- TEXT…]    the story's Claude: tasks chat's (chat.py)
    story.py prefs [--claude shown|hidden] [--json]          the window's choices

PROJECT is the window's last one by default. ID is a file's or group's path in the project, as tree gives it."""

import argparse
import hashlib
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chat  # noqa: E402
import drafts  # noqa: E402
import images  # noqa: E402
import projects  # noqa: E402
from projects import Conflict, StoryError  # noqa: E402
from tree import Tree, title_of  # noqa: E402

TEXT_MAX = 2_000_000      # characters: a story's file, not a book's worth at once


def digest(text):
    """The MD5 of a text as the window has it (Qt.md5 of the string: its UTF-8)."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def project(args):
    name = args.project or projects.current()
    if not name:
        raise StoryError("No stories yet: story new NAME makes one.")
    return name, projects.project_path(name)


def file_path(root, nid):
    """A file's path in the project, never outside it (no "..", no link out)."""
    p = (root / nid).resolve()
    if not nid or not p.is_relative_to(root.resolve()) or not p.is_file():
        raise StoryError(f"No file {nid!r} in this story.")
    return p


def brief(name, root, nid, text=None):
    p = root / nid
    out = {"project": name, "id": nid, "title": title_of(nid), "path": str(p)}
    if text is not None:
        out["md5"] = digest(text)
    return out


def write(root, nid, text, expect=None, md5=None):
    """The file's whole text replaced, from the window's editor: only the text that arrived whole (md5), only over the
    text the editor started from (expect: else Conflict, exit 3) or this text itself (a save asked again after a reload
    of the window, which the first had written before its answer was heard), through a hidden file beside it and one rename."""
    if md5 is not None and digest(text) != md5:
        raise StoryError(f"{nid} wasn't saved: the text didn't arrive whole, so the file was left as it was.")
    target = file_path(root, nid)
    if expect is not None and digest(target.read_bytes().decode("utf-8", "replace")) not in (expect, digest(text)):
        raise Conflict(f"{nid} was saved elsewhere since you began writing: your text wasn't written over it.")
    fd, tmp = tempfile.mkstemp(prefix=".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(tmp, target.stat().st_mode & 0o7777)
        os.replace(tmp, target)
    except BaseException:
        os.unlink(tmp)
        raise


def stdin_text():
    if sys.stdin.isatty():
        return ""
    text = sys.stdin.buffer.read(4 * TEXT_MAX + 1).decode("utf-8", "replace")
    if len(text) > TEXT_MAX:
        raise StoryError(f"The text is longer than {TEXT_MAX} characters: nothing was written.")
    return text


def draft(name, root, args):
    """A new draft in a file, or a draft's text replaced: the file written whole, as the window's saves are"""
    given = stdin_text()
    if args.replace:
        if args.id:
            raise StoryError("draft --replace takes the draft's id alone: it finds its file.")
        nid = drafts.find(root, args.replace)["file"]
        did = args.replace
        text = drafts.replaced(file_path(root, nid).read_text(encoding="utf-8"), did, given)
    else:
        if not args.id:
            raise StoryError("draft ID: the file to write the draft in (its id, as tree gives it).")
        nid = args.id
        old = file_path(root, nid).read_text(encoding="utf-8")
        drafts.body(given)                       # its text checked before an id is spent on it
        did = drafts.next_id(root)
        text = drafts.added(old, did, args.title, given, args.after_line)
    write(root, nid, text)
    if not args.replace:
        # A card in the story's conversation when its Claude wrote it (#5471): a draft replaced is the same draft
        chat.claude_chat.added_here(chat.key(root), [(did, drafts.clean_title(args.title) or did)])
    d = next(p for p in drafts.parts(text) if p["id"] == did)
    out = dict(brief(name, root, nid, text), draft=did, line=d["open"] + 1)
    return out, f"{'Replaced' if args.replace else 'Wrote'} draft {did} in {nid}, line {d['open'] + 1}"


def print_tree(rows):
    for r in rows:
        print("  " * r["depth"] + (r["title"] + "/" if r["kind"] == "group" else r["title"]))


def parser():
    p = argparse.ArgumentParser(prog="story", add_help=False)
    p.add_argument("-p", "--project")
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("projects", "tree"):
        sub.add_parser(name).add_argument("--json", action="store_true")
    s = sub.add_parser("new"); s.add_argument("name"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("create"); s.add_argument("title"); s.add_argument("--json", action="store_true")
    s.add_argument("--group", action="store_true"); s.add_argument("--md5")
    g = s.add_mutually_exclusive_group(); g.add_argument("--under"); g.add_argument("--after")
    s = sub.add_parser("rename"); s.add_argument("id"); s.add_argument("title"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("move"); s.add_argument("id"); s.add_argument("--json", action="store_true")
    g = s.add_mutually_exclusive_group(required=True)
    for how in ("up", "down", "in", "out"):
        g.add_argument("--" + how, dest="how", action="store_const", const=how)
    g.add_argument("--under")
    s.add_argument("--index", type=int)
    s = sub.add_parser("restore"); s.add_argument("id"); s.add_argument("names", nargs="+")
    s.add_argument("--under", default=""); s.add_argument("--index", type=int); s.add_argument("--json", action="store_true")
    for name in ("trash", "read", "note"):
        s = sub.add_parser(name); s.add_argument("id"); s.add_argument("--json", action="store_true")
    s = sub.add_parser("write"); s.add_argument("id"); s.add_argument("--json", action="store_true")
    s.add_argument("--md5"); s.add_argument("--expect"); s.add_argument("--empty", action="store_true")
    s = sub.add_parser("pick"); s.add_argument("id", nargs="?"); s.add_argument("--json", action="store_true")
    sub.add_parser("drafts").add_argument("--json", action="store_true")
    s = sub.add_parser("images"); s.add_argument("id", nargs="?"); s.add_argument("--json", action="store_true")
    g = s.add_mutually_exclusive_group(); g.add_argument("--add", nargs="+"); g.add_argument("--remove")
    g.add_argument("--move"); s.add_argument("--to", type=int)
    s = sub.add_parser("draft"); s.add_argument("id", nargs="?"); s.add_argument("--json", action="store_true")
    s.add_argument("--title", default=""); s.add_argument("--after-line", type=int); s.add_argument("--replace")
    # The story's Claude (chat.py): what follows the action is tasks chat's
    s = sub.add_parser("chat"); s.add_argument("action"); s.add_argument("rest", nargs=argparse.REMAINDER)
    s.set_defaults(json=False)
    s = sub.add_parser("prefs"); s.add_argument("--json", action="store_true")
    s.add_argument("--claude", choices=("shown", "hidden"))
    return p


def run(args):
    """The command's answer (JSON's), and its words for a terminal."""
    if args.command == "projects":
        rows = projects.list_projects()
        return rows, "\n".join(("* " if r["current"] else "  ") + r["name"] for r in rows) or "No stories yet."
    if args.command == "new":
        made = projects.new_project(args.name)
        chat.guide(made["name"], made["path"])
        return made, f"Made {projects.home(made['path'])}"
    if args.command == "prefs":
        prefs = projects.prefs(claude=args.claude)
        return prefs, "\n".join(f"{k}: {v}" for k, v in prefs.items())
    if args.command == "chat" and args.action == "can":       # with no story yet, too
        can = chat.claude_chat.can("Story")
        return can, json.dumps(can)
    # A picture pasted or a file dropped into its Claude's field (#5810): any file, as Claude has Read here
    if args.command == "chat" and args.action in chat.claude_chat.PASTES:
        chat.paste(args.action, args.rest)
    name, root = project(args)
    if args.command == "chat":
        chat.run(name, root, args.action, args.rest)
    if args.command == "pick":
        return projects.pick(name, args.id), f"Story: {name}"
    if args.command == "read":
        text = file_path(root, args.id).read_text(encoding="utf-8", errors="replace")
        return dict(brief(name, root, args.id, text), text=text), text
    if args.command == "write":
        # The whole file replaced by what comes on stdin: nothing (a terminal, an empty pipe) would leave it empty, so an
        # empty text is written only as the window's (--md5 says it came whole) or asked for with --empty (#4795)
        if sys.stdin.isatty():
            raise StoryError(f"write {args.id}: the file's new text goes on stdin (story -p NAME write ID < file).")
        text = stdin_text()
        if not text.strip() and args.md5 is None and not args.empty:
            raise StoryError(f"write {args.id}: no text came, so the file was left as it was (--empty to empty it).")
        write(root, args.id, text, args.expect, args.md5)
        return brief(name, root, args.id, text), f"Saved {args.id}"
    if args.command == "drafts":
        found = drafts.in_story(root)
        return found, "\n".join(f"{d['id']}  {d['file']}:{d['line']}  {d['title']}".rstrip() for d in found) or "No drafts."
    if args.command == "draft":
        return draft(name, root, args)
    # The tree read, changed and written back under the story's lock: a move, a trash or a picture added by another
    # command at the same moment isn't written over with what this one read before it (#4795)
    with projects.locked(root):
        return tree_command(name, root, args)


def tree_command(name, root, args):
    tree = Tree(root)
    if args.command == "tree":
        rows = tree.rows()
        return {"project": name, "path": str(root), "rows": rows}, rows
    if args.command == "images":
        return images.run(tree, args)
    if args.command == "create":
        # stdin only with --md5 (the window's text kept aside): create is run without one elsewhere, and would wait for it
        text = stdin_text() if args.md5 else ""
        if args.md5 and digest(text) != args.md5:
            raise StoryError(f"{args.title} wasn't made: its text didn't arrive whole.")
        nid = tree.create(args.title, args.under, args.after, args.group, text, once=bool(args.md5))
        doc = tree.doc(nid)
        return dict(brief(name, root, nid, (root / doc).read_text(encoding="utf-8")), doc=doc), f"Made {nid}"
    if args.command == "note":
        doc = tree.note(args.id)
        return dict(brief(name, root, args.id), doc=doc), f"Write in {doc}"
    if args.command == "rename":
        nid = tree.rename(args.id, args.title)
        return dict(brief(name, root, nid), old_id=args.id, doc=tree.doc(nid)), f"Renamed to {nid}"
    if args.command == "move":
        nid = tree.move(args.id, args.how, args.under, args.index)
        return dict(brief(name, root, nid), old_id=args.id, doc=tree.doc(nid)), f"Moved {args.id}" + (f" to {nid}" if nid != args.id else "")
    if args.command == "trash":
        r = tree.trash(args.id)
        return dict(r, project=name, id=args.id, title=title_of(args.id)), f"Moved {args.id} to the trash"
    if args.command == "restore":
        nid = tree.restore(args.id, args.names, args.under, args.index)
        return brief(name, root, nid), f"Put {nid} back"
    raise StoryError(f"Unknown command {args.command}")


def main(argv):
    try:
        args = parser().parse_args(argv)
    except SystemExit:
        return 2
    try:
        result, words = run(args)
    except Conflict as e:
        print(e, file=sys.stderr)
        return 3
    except (StoryError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    elif isinstance(words, list):
        print_tree(words)
    elif words:
        print(words)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
