"""Files dropped on Reader, copied into the library (books.library_dir()): its EPUBs and PDFs, a folder's with its
subfolders. The originals stay where they were.

A folder keeps its name and its subfolders under the library's, as the library sorts books from magazines by their
folders' names (books._kind). A name the library already has gets " 2" (" 3" …), never written over; a file with the
same bytes as one already in it is skipped and named as the one it is. Other files are left out, counted.
"""
import filecmp
import os
import shutil
import tempfile

import books

FORMATS = (".epub", ".pdf")


def _wanted(name):
    return not name.startswith(".") and name.lower().endswith(FORMATS)


def _inside(path, root):
    """True when path is root or under it."""
    try:
        return os.path.commonpath([os.path.realpath(path), os.path.realpath(root)]) == os.path.realpath(root)
    except ValueError:
        return False


def collect(paths, root):
    """[(source, the path under the library it goes to)], and how many files were left out (not an EPUB or PDF).
    Gathered before anything is copied, so a folder that holds the library doesn't take in its own copies."""
    todo, ignored = [], 0
    for p in paths:
        p = os.path.abspath(p)
        if os.path.isdir(p):
            # A hidden folder's name loses its dot: the library doesn't look in hidden folders
            base = os.path.basename(p.rstrip(os.sep)).lstrip(".") or "Books"
            for dirpath, dirs, files in os.walk(p):
                # The library inside a dropped folder (~/Documents) is already in it; hidden folders aren't books
                dirs[:] = sorted(x for x in dirs if not x.startswith(".") and not _inside(os.path.join(dirpath, x), root))
                rel = os.path.relpath(dirpath, p)
                for name in sorted(files):
                    if _wanted(name) and os.path.isfile(os.path.join(dirpath, name)):
                        todo.append((os.path.join(dirpath, name), os.path.normpath(os.path.join(root, base, rel, name))))
                    elif not name.startswith("."):
                        ignored += 1
        elif os.path.isfile(p) and _wanted(os.path.basename(p)):
            todo.append((p, os.path.join(root, os.path.basename(p))))
        else:
            ignored += 1
    return todo, ignored


def _same_file(src, root, sizes):
    """The library's file with src's bytes, or None. sizes: { size: [paths] } of the library, read once."""
    size = os.path.getsize(src)
    for other in sizes.get(size, []):
        try:
            if filecmp.cmp(src, other, shallow=False):
                return other
        except OSError:
            continue
    return None


def _library_sizes(root):
    sizes = {}
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for name in files:
            if _wanted(name):
                path = os.path.join(dirpath, name)
                try:
                    sizes.setdefault(os.path.getsize(path), []).append(path)
                except OSError:
                    pass
    return sizes


def free_name(path):
    """path, or "Name 2.epub", "Name 3.epub" … the first the folder doesn't have."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists("%s %d%s" % (stem, n, ext)):
        n += 1
    return "%s %d%s" % (stem, n, ext)


def add(paths):
    """{ dir, added: [{ id, path, name }], same: [{ id, path, name }], failed: [{ name, error }], ignored }.
    same: dropped files the library already had (by their bytes), with the library's copy, so one dropped can open."""
    root = books.library_dir()
    todo, ignored = collect(paths, root)
    sizes = _library_sizes(root) if todo else {}
    added, same, failed = [], [], []
    for src, dest in todo:
        name = os.path.basename(src)
        tmp = None
        try:
            have = _same_file(src, root, sizes)
            if have:
                same.append({"id": books.book_id(have), "path": have, "name": name})
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            # Copied under a hidden name of its own and then linked to a free name: the library's scan never lists
            # half a file, and a name another writer took meanwhile isn't written over (link fails where rename wouldn't)
            fd, tmp = tempfile.mkstemp(prefix=".", suffix=".part", dir=os.path.dirname(dest))
            os.close(fd)
            shutil.copyfile(src, tmp)
            shutil.copystat(src, tmp)
            while True:
                dest = free_name(dest)
                try:
                    os.link(tmp, dest)
                    break
                except FileExistsError:
                    continue
            os.remove(tmp)
            tmp = None
            # Its time is now, so the library's newest-first puts it at the top
            os.utime(dest)
            sizes.setdefault(os.path.getsize(dest), []).append(dest)
            added.append({"id": books.book_id(dest), "path": dest, "name": name})
        except OSError as e:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
            failed.append({"name": name, "error": e.strerror or str(e)})
    return {"dir": root, "added": added, "same": same, "failed": failed, "ignored": ignored}
