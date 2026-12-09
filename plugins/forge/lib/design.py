"""A template of the user's own, designed with Claude (#4626): its folder in the library's Templates.

    template.scad   what Forge shows and prints: always one that passed the check (design_check.py), or the user's own hand
    draft.scad      what Claude writes; once it passes, it is the template
    versions/       every template it has been, 1.scad the first. Going back to one adds it as the latest, so nothing is lost
    asked.txt       what the user asked for, its name until there is a template
    check.png       the last check's picture
    .chat           its conversation's id (design_chat.key): another template later in a folder of the same name
                    doesn't take up this one's conversation (#4789)
    .lock           what keep, accept, back and rename hold while they read a version and write the next
"""
import contextlib
import fcntl
import os
import re
import tempfile
import uuid

import library
import templates
from templates import FILE, TemplateError

DRAFT, VERSIONS, PICTURE = "draft.scad", "versions", "check.png"
NAME_MOST = 40              # letters of what was asked that its name until then takes
KEPT = 50                   # versions
CHAT, LOCK = ".chat", ".lock"
_held = {}                  # the folders this process holds the lock of: how many times, so accept within back doesn't wait for itself


def folder(name):
    path = os.path.join(templates.own_folder(), name)
    if not name or name.startswith(".") or "/" in name or not os.path.isdir(path):
        raise TemplateError("no such template of your own: %s" % name)
    return path


def text(path):
    """What is in a file, or None."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def write(path, content):
    """Whole or not at all: the window reads it as soon as it changes."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


@contextlib.contextmanager
def locked(name):
    """Its versions and template to itself: a `design check` while the window renames wrote the same N.scad twice (#4789)"""
    path = folder(name)
    if _held.get(path):
        _held[path] += 1
        try:
            yield path
        finally:
            _held[path] -= 1
        return
    with open(os.path.join(path, LOCK), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _held[path] = 1
        try:
            yield path
        finally:
            _held.pop(path, None)


def body(content):
    """What it is, without its name (line 1): a rename doesn't make it another version to go back to (#4789)"""
    return content.partition("\n")[2] if content and content.startswith("// ") else content


def named(content, name):
    """`content` called `name`, when it has a name line"""
    return "// %s\n%s" % (name, body(content)) if content and content.startswith("// ") else content


def chat_id(path):
    """Its conversation's id, or "" for one begun before there was one (its conversation then goes by its folder alone)"""
    return (text(os.path.join(path, CHAT)) or "").strip()


def short(asked):
    """What was asked as a name: its first line, cut between words."""
    line = " ".join((asked.strip().splitlines() or [""])[0].split())
    line = line[:1].upper() + line[1:]
    if len(line) <= NAME_MOST:
        return line.rstrip(".,:;")
    return line[:NAME_MOST + 1].rsplit(" ", 1)[0][:NAME_MOST].rstrip(".,:;") + "…"


def new(asked="", source=None):
    """Its id. `source`: the template it begins as a copy of, which stays as it is."""
    begun = templates.find(source) if source else None
    name = begun["name"] if begun else short(asked) or "New"
    os.makedirs(templates.own_folder(), exist_ok=True)
    # Never a name of Forge's own: the copy would hide it
    taken = {t["id"] for t in templates.all_templates()}
    n, base = 1, library.slug(name) if not begun else "my-" + begun["id"].removeprefix("my-")
    while True:
        found = base if n == 1 else "%s-%d" % (base, n)
        if found not in taken:
            try:
                os.mkdir(os.path.join(templates.own_folder(), found))
                break
            except FileExistsError:
                pass
        n += 1
    path = folder(found)
    write(os.path.join(path, CHAT), uuid.uuid4().hex + "\n")      # a new conversation, though an old one had its folder's name
    write(os.path.join(path, templates.ASKED), name + "\n")
    if begun:
        write(os.path.join(path, DRAFT), templates.source(begun))
        accept(found)
    return found


def versions(name):
    """[(number, its file)], the first one first."""
    path = os.path.join(folder(name), VERSIONS)
    found = [(int(m[1]), os.path.join(path, n)) for n in (os.listdir(path) if os.path.isdir(path) else []) if (m := re.fullmatch(r"(\d+)\.scad", n))]
    return sorted(found)


def keep(name, content):
    """Its latest version, unless it is that already."""
    with locked(name) as here:
        path, before = os.path.join(here, VERSIONS), versions(name)
        if before and text(before[-1][1]) == content:
            return
        os.makedirs(path, exist_ok=True)
        write(os.path.join(path, "%d.scad" % (before[-1][0] + 1 if before else 1)), content)
        for _, old in before[:max(0, len(before) + 1 - KEPT)]:
            os.unlink(old)


def accept(name, content=None, asked=None):
    """The draft, as it was checked (`content`), is the template. One changed by hand meanwhile is kept as a version.
    asked: asked.txt as it was when the check began; renamed since (rename writes it), the new name stays (#4789)."""
    with locked(name) as path:
        content = text(os.path.join(path, DRAFT)) if content is None else content
        now = text(os.path.join(path, templates.ASKED))
        if asked is not None and now and now != asked:
            content = named(content, now.strip())
        was = text(os.path.join(path, FILE))
        if was is not None:
            keep(name, was)
        keep(name, content)
        if was != content:
            write(os.path.join(path, FILE), content)


def now_version(name):
    """The number of the latest version that is the template as it is, its name aside, or None"""
    now = body(text(os.path.join(folder(name), FILE)))
    return max((n for n, path in versions(name) if body(text(path)) == now), default=None)


def fresh(name):
    """Before Claude goes on: a template changed by hand since is what it goes on from."""
    with locked(name) as path:
        template, draft = os.path.join(path, FILE), os.path.join(path, DRAFT)
        now = text(template)
        if now is not None and now != text(draft) and (not os.path.exists(draft) or os.path.getmtime(template) > os.path.getmtime(draft)):
            write(draft, now)


def back(name, number=None):
    """To a version, the one before this by default: one that differs in more than its name. It keeps the name it has
    now, as a rename is the user's and not a change to the model. Returns its number."""
    with locked(name) as path:
        all_of = versions(name)
        now = text(os.path.join(path, FILE))
        if number is None:
            earlier = [n for n, file in all_of if body(text(file)) != body(now)]
            if not earlier:
                raise TemplateError("there is no version before this one")
            number = earlier[-1]
        found = dict(all_of).get(number)
        if not found:
            raise TemplateError("no version %s (there are %s)" % (number, ", ".join(str(n) for n, _ in all_of) or "none"))
        content = text(found)
        if now and now.startswith("// "):
            content = named(content, now.partition("\n")[0][3:])
        write(os.path.join(path, DRAFT), content)
        accept(name, content)
        return number


def rename(name, new_name):
    """Its name is its file's first line. The folder stays: Claude's conversation is in it. Returns what it was called."""
    new_name = " ".join(new_name.split())
    if not new_name:
        raise TemplateError("a template needs a name")
    with locked(name) as path:
        was = next(t["name"] for t in templates.own_templates() if t["id"] == name)
        write(os.path.join(path, templates.ASKED), new_name + "\n")
        fresh(name)
        for file in (FILE, DRAFT):          # the draft last: one Claude is in the middle of stays the newer one (fresh)
            content = text(os.path.join(path, file))
            if content and content.startswith("// "):
                write(os.path.join(path, file), named(content, new_name))
        return was


def trash(name):
    """To the desktop's trash, its versions with it. Returns its name there, for library.restore."""
    return library.trash_folder(folder(name))
