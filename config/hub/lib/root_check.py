"""Whether a collection's folder is still the one its manifest was made with, before a sync reads anything (#4674).

The manifest says which files this computer had; a file missing from the folder is a deletion made here. That only
holds while the folder is the same folder with the same disk under it:

- Recorder's folder changed in its settings (~/Recordings to ~/Audio): the new folder has none of the old files, and
  every one of them would go from the Hub and every other computer. A folder at another real path is another folder:
  the collection starts afresh with it (manifest.restart), which adds and merges only, so the new folder fills from
  the Hub and nothing is deleted anywhere.
- A disk not mounted whose mount point is an empty folder: the files are all "gone". A folder with none of the
  collection's files, where this computer had more than one, is held (Sync.run): nothing is fetched into it, which
  would land on the wrong disk and turn the rest into deletions next time, and nothing is deleted. Neither is it when
  the disk under the folder changed and the folder is empty, even with one file. `--allow-deletes` sends them, for a
  folder emptied on purpose. An app whose folder is its own (Tasks, Inbox: Rule.holds_emptied False) empties it
  itself, deleting its last list or message, and only the disk under it changed holds that.
- The same path on another disk with files in it (the folder copied to a new disk and mounted there): a fresh start
  too, as nothing says which of its differences are deletions.

A folder gone altogether stops the sync as before (MISSING). The place is the real path (links followed) and the mount
point it is under, not the device number: btrfs gives a subvolume a new one at each mount.
"""
import os

MISSING, EMPTY, MOVED = "missing", "empty", "moved"


def place(root):
    """{"path": the folder's real path, "mount": the mount point it is under}."""
    real = os.path.realpath(root)
    mount = real
    while not os.path.ismount(mount):
        up = os.path.dirname(mount)
        if up == mount:
            break
        mount = up
    return {"path": real, "mount": mount}


def has_files(root, accept):
    """Whether the folder holds any file the collection takes (manifest.scan's choice, without reading one). A folder
    it can't list counts as having files: what can't be read is never taken for deleted (manifest.Files)."""
    found = []

    def unlisted(e):
        if not isinstance(e, (FileNotFoundError, NotADirectoryError)):
            found.append(e)

    for d, dirs, files in os.walk(root, onerror=unlisted):
        if found:
            return True
        dirs[:] = [x for x in dirs if not x.startswith(".") and not os.path.islink(os.path.join(d, x))]
        for name in files:
            rel = os.path.relpath(os.path.join(d, name), root).replace(os.sep, "/")
            if not name.startswith(".") and accept(rel):
                return True
    return bool(found)


def check(root, accept, was, live, holds_emptied=True):
    """MISSING, EMPTY, MOVED or None (as before) for the folder `root`. was: its place when it last synced (None: not
    known yet, a manifest from before #4674); live: how many of the app's items (Rule.item) this computer and the Hub last agreed it has;
    holds_emptied: whether a folder emptied on the same disk is held (the app's Rule.holds_emptied)."""
    if not os.path.isdir(root):
        return MISSING if live else None
    now = place(root)
    if live and not has_files(root, accept):
        same_path = not was or was["path"] == now["path"]
        other_disk = was and was.get("mount") != now["mount"]
        if same_path and (other_disk or (live > 1 and holds_emptied)):
            return EMPTY
    if was and was != now:
        return MOVED
    return None
