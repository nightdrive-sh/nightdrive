#!/usr/bin/env python3
"""Where an account's folder syncs in ~/.config/isyncrc, and a channel of its own for one of your own folders
(folders.py) on an account that syncs each folder by a channel (Gmail, iCloud), so it reaches the server too.

    isync.py config    the mbsync config to sync with (bin/nightmail fetch): isyncrc, or isyncrc and the folders' channels

An account whose channel takes every folder (`Patterns *`, `Create Both`: Runbox, Fastmail) needs nothing: mbsync
makes the new folder on the server and moves its mail there. Elsewhere Mail adds a channel after a marked comment, and
takes away only what it added, when the folder is deleted, or makes it again for the folder's new name.

Those channels go in a file of Mail's own, ~/.config/nightmail/isyncrc-folders, never in isyncrc (#3824): isyncrc is
yours, often kept in git, and each new folder would leave a change there. mbsync has no include and reads one file, so
config() joins the two into one under ~/.cache before each sync; a plain `mbsync -a` syncs only what isyncrc has.
Channels an earlier Mail appended to isyncrc are moved out on the next sync (migrate()).
"""

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from push import sections, unquote  # noqa: E402  (push.py reads the same file for its inbox watch)

CONFIG = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
PATH = os.path.join(CONFIG, "isyncrc")
FOLDERS = os.path.join(CONFIG, "nightmail", "isyncrc-folders")
# The two joined, for mbsync -c: rewritten before each sync, so nothing to keep
JOINED = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "nightmail", "mbsyncrc")
MARK = "# nightmail: your own folder "


def folders_of(path):
    """The folders' channels that go with an isyncrc: Mail's own file for the user's, one beside it for a test's."""
    return FOLDERS if path == PATH else path + "-folders"


def parts_of(path):
    """isyncrc's sections and then the folders' channels, as mbsync reads the joined file."""
    parts = sections(path)
    if os.path.exists(folders_of(path)):
        parts += sections(folders_of(path))
    return parts


def mail_root():
    import subprocess
    out = subprocess.run(["notmuch", "config", "get", "database.path"], capture_output=True, text=True).stdout.strip()
    return os.path.expanduser(out or "~/Mail")


def store_of(maildir, parts, root):
    """The MaildirStore whose Path is ~/Mail/<maildir>."""
    want = os.path.normpath(os.path.join(root, maildir))
    for kind, name, s in parts:
        if kind == "maildirstore" and os.path.normpath(os.path.expanduser(unquote(s.get("path", "")))) == want:
            return name
    return None


def side(value):
    """A channel's Far or Near (":store:box") as (store, box)."""
    store, _, box = unquote(value or "").strip(":").partition(":")
    return store, box


def channel_for(maildir, box, path=PATH, root=None):
    """The mbsync channel that syncs the account's folder box: "name" (a channel of that folder), "name:box" (a
    channel with Patterns * and Create Both or Far), or None (none does)."""
    if not os.path.exists(path):
        return None
    parts = parts_of(path)
    store = store_of(maildir, parts, root or mail_root())
    for kind, name, s in parts:
        if kind != "channel":
            continue
        near_store, near_box = side(s.get("near"))
        if near_store != store:
            continue
        if near_box == box:
            return name
        if not near_box and "*" in s.get("patterns", "").split() and \
                s.get("create", "").lower() in ("both", "far", "slave"):
            return f"{name}:{box}"
    return None


def inbox_far(maildir, parts, root):
    """The IMAPStore of the account's INBOX channel, and the IMAPAccount behind it."""
    store = store_of(maildir, parts, root)
    for kind, name, s in parts:
        if kind == "channel" and side(s.get("near"))[0] == store:
            far = side(s.get("far"))[0]
            account = next((st.get("account") for k, n, st in parts if k == "imapstore" and n == far), None)
            return store, far, account
    return store, None, None


def slug(box):
    return re.sub(r"[^a-z0-9]+", "-", box.lower()).strip("-") or "folder"


def ensure(maildir, box, path=PATH, root=None):
    """Makes the folder sync: a channel added for it when none takes it. The channel's name, or None (no isyncrc,
    or nothing to add to)."""
    if not os.path.exists(path):
        return None
    migrate(path)
    if channel_for(maildir, box, path, root):
        return None
    parts = parts_of(path)
    near, far, account = inbox_far(maildir, parts, root or mail_root())
    if not near or not far:
        return None
    names = {n for k, n, _ in parts if k == "channel"}
    name, n = f"{account or far}-{slug(box)}", 2
    while name in names:
        name, n = f"{account or far}-{slug(box)}-{n}", n + 1
    block = (f"\n{MARK}{maildir}/{box} (Mail added it; deleting the folder in Mail removes it)\n"
             f"Channel {name}\nFar \":{far}:{box}\"\nNear \":{near}:{box}\"\n"
             "Create Both\nExpunge Both\nSyncState *\n")
    folders = folders_of(path)
    os.makedirs(os.path.dirname(folders), exist_ok=True)
    with open(folders, "a", encoding="utf-8") as f:
        f.write(block)
    return name


def far_box(maildir, box, path=PATH, root=None):
    """The folder's name on the server, and the IMAPAccount's settings (for folders.py's delete there)."""
    if not os.path.exists(path):
        return None, None
    parts = parts_of(path)
    channel = channel_for(maildir, box, path, root)
    if not channel:
        return None, None
    name, _, patterned = channel.partition(":")
    s = next(s for k, n, s in parts if k == "channel" and n == name)
    far_store, far = side(s.get("far"))
    account = next((st.get("account") for k, n, st in parts if k == "imapstore" and n == far_store), None)
    settings = next((dict(st, name=n) for k, n, st in parts if k == "imapaccount" and n == account), None)
    return (patterned or far), settings


def cut(file, head):
    """Takes the block whose comment starts with head out of file: its lines (without the blank one before it), or
    None where it has none."""
    try:
        with open(file, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except OSError:
        return None
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith(head))
    except StopIteration:
        return None
    end = start + 1
    while end < len(lines) and lines[end].strip():
        end += 1
    block = lines[start:end]
    if start > 0 and not lines[start - 1].strip():
        start -= 1          # the blank line ensure() put before it
    with open(file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines[:start] + lines[end:]))
    return block


def migrate(path=PATH):
    """Moves the channels an earlier Mail appended to isyncrc into the folders' file, the rest of isyncrc as it was.
    How many moved."""
    moved = 0
    if not os.path.exists(path):
        return moved
    while (block := cut(path, MARK)) is not None:
        folders = folders_of(path)
        os.makedirs(os.path.dirname(folders), exist_ok=True)
        with open(folders, "a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(block) + "\n")
        moved += 1
    return moved


def remove(maildir, box, path=PATH):
    """Takes away the channel ensure() added for the folder, and nothing else. True if there was one."""
    migrate(path)
    return cut(folders_of(path), f"{MARK}{maildir}/{box} ") is not None


def marked(maildir, box, path=PATH):
    """True if the folder's channel is one ensure() added."""
    head = f"{MARK}{maildir}/{box} "
    migrate(path)
    try:
        with open(folders_of(path), encoding="utf-8") as f:
            return any(line.startswith(head) for line in f)
    except OSError:
        return False


def check_rename(maildir, box, path=PATH, root=None):
    """ValueError if a channel of your own in isyncrc syncs the folder: Mail changes only what it added, and the
    channel would bring the old name back."""
    channel = channel_for(maildir, box, path, root) if os.path.exists(path) else None
    if channel and ":" not in channel and not marked(maildir, box, path):
        raise ValueError(f"isyncrc's channel {channel} syncs {box}: rename it there")


def rename(maildir, old, new, path=PATH, root=None):
    """The channel ensure() added for the folder, made again for its new name (None where it had none: Patterns *
    takes the new name as it took the old). The new channel's name."""
    if not marked(maildir, old, path):
        return None
    remove(maildir, old, path)
    return ensure(maildir, new, path, root)


def config(path=PATH, joined=JOINED):
    """The file mbsync is to read: isyncrc itself while Mail has added no channel, else isyncrc and the channels
    joined, written whole and then put in place, so a sync running meanwhile reads one or the other."""
    migrate(path)
    try:
        with open(folders_of(path), encoding="utf-8") as f:
            extra = f.read()
    except OSError:
        extra = ""
    if not extra.strip():
        return path
    with open(path, encoding="utf-8") as f:
        text = f.read()
    os.makedirs(os.path.dirname(joined), exist_ok=True)
    tmp = f"{joined}.{os.getpid()}"
    # Only yours to read, as isyncrc's PassCmd and logins are in it
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"# Written by Nightdrive Mail before each sync: {path} and {folders_of(path)}. Edit those.\n\n")
        f.write(text if text.endswith("\n") else text + "\n")
        f.write(extra)
    os.replace(tmp, joined)
    return joined


if __name__ == "__main__":
    if sys.argv[1:] == ["config"]:
        print(config() if os.path.exists(PATH) else PATH)
    else:
        sys.exit(__doc__.split("\n\n")[1])
