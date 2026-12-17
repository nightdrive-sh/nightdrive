#!/usr/bin/env python3
"""Your own folders: an account's folders besides Mail's six (INBOX, Sent, Drafts, Archive, Spam, Trash). Each sorts
by sender: mail dragged into it brings that sender's later mail there too (sorting.py, rules.py, classify.py). They
are real IMAP folders, so a phone sees them.

    folders.py list                    {"folders": {ACCOUNT: ["Offers", …]}}, by name
    folders.py create ACCOUNT NAME     {"folder": NAME, "channel": the mbsync channel added (isync.py), or null}
    folders.py delete ACCOUNT NAME     its mail back to the inbox, its rules gone, then the folder here, on the server
                                       and its channel: {"moved": N, "rules": [removed], "server": true|false}. Only
                                       once every message is back (folder_delete.py): else an error, nothing deleted
    folders.py rename ACCOUNT OLD NEW  on the server, here (its mail and sync state along), its channel and its rules:
                                       {"folder": NEW, "was": OLD, "rules": N, "server": true|false, "channel": name|null}

A folder is a maildir at ~/Mail/<account>/<NAME>, at the top: nested ones (Work/2025) aren't Mail's to show, as
move.py moves only between an account's top folders. Failures print {"error": "..."} with exit status 1.
"""

import base64
import fcntl
import imaplib
import json
import os
import subprocess
import sys
import unicodedata

import compose
import isync
import rules

MAILS = {"inbox", "sent", "drafts", "archive", "spam", "trash"}
HERE = os.path.dirname(os.path.abspath(__file__))
NIGHTMAIL = os.path.join(os.path.dirname(HERE), "bin", "nightmail")
# The sync's lock (bin/nightmail fetch): a folder isn't taken away while mbsync is at it
FETCH_LOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "nightdrive", "mail-fetch.lock")
NAME_MAX = 60


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def maildirs():
    """{account id: its folder under ~/Mail}"""
    return {k: a["maildir"] for k, a in compose.accounts().items() if a.get("maildir")}


def own(path):
    """The own folders in an account's folder, by name."""
    try:
        names = os.listdir(path)
    except OSError:
        return []
    return sorted((n for n in names if not n.startswith(".") and n.lower() not in MAILS and
                   os.path.isdir(os.path.join(path, n, "cur"))), key=str.lower)


def listing(root):
    return {acc: own(os.path.join(root, m)) for acc, m in maildirs().items()}


def checked(name, existing):
    """A new (or renamed) folder's name, trimmed; ValueError for one that can't be: empty, Mail's own, taken, or with a character
    IMAP or a path gives a meaning to."""
    name = unicodedata.normalize("NFC", name.strip())
    if not name:
        raise ValueError("A folder needs a name")
    if len(name) > NAME_MAX:
        raise ValueError(f"At most {NAME_MAX} characters")
    if name.lower() in MAILS:
        raise ValueError(f"{name} is one of Mail's own folders")
    if name.startswith((".", "-")) or any(ch in name for ch in '/\\*%"&') or any(unicodedata.category(ch)[0] == "C" for ch in name):
        raise ValueError("A name can't start with . or - or hold / \\ * % \" &")
    if name.lower() in (n.lower() for n in existing):
        raise ValueError(f"There is a folder {name} already")
    return name


def create(account, name, root):
    m = maildirs().get(account)
    if not m:
        raise ValueError(f"No account {account}")
    base = os.path.join(root, m)
    name = checked(name, own(base))
    for sub in ("cur", "new", "tmp"):
        os.makedirs(os.path.join(base, name, sub), exist_ok=True)
    return {"folder": name, "channel": isync.ensure(m, name, root=root)}


def utf7(name):
    """A mailbox name in IMAP's modified UTF-7 (RFC 3501 5.1.3): imaplib takes only ASCII, and a server reads Löydöt as
    L&APY-yd&APY-t (#4713)."""
    out, run = [], []

    def flush():
        if run:
            b64 = base64.b64encode("".join(run).encode("utf-16-be")).decode().rstrip("=").replace("/", ",")
            out.append(f"&{b64}-")
            run.clear()
    for ch in name:
        if " " <= ch <= "~":
            flush()
            out.append("&-" if ch == "&" else ch)
        else:
            run.append(ch)
    flush()
    return "".join(out)


def quoted(box):
    box = utf7(box)
    return '"' + box.replace("\\", "\\\\").replace('"', '\\"') + '"'


def connect(account):
    """An IMAP connection with the account's login as mbsync's."""
    from push import Watch          # its connection: the certificate checked, the password from PassCmd
    return Watch(account, None).connect()


def logout(imap):
    try:
        imap.logout()
    except (OSError, imaplib.IMAP4.error):
        pass


def exists(imap, box):
    typ, found = imap.list('""', quoted(box))
    return typ == "OK" and bool([f for f in found if f])


def server_delete_box(box, account):
    """Deletes the folder on the server (IMAP DELETE). True if it went, False if there was none; an error raises."""
    imap = connect(account)
    try:
        if not exists(imap, box):
            return False
        typ, said = imap.delete(quoted(box))
        if typ != "OK":
            raise RuntimeError(f"The server didn't delete {box}: {said[0].decode(errors='replace') if said else typ}")
        return True
    finally:
        logout(imap)


def server_rename(m, old, new, root):
    """Renames the folder on the server (IMAP RENAME). True if it was renamed, False if the server has none yet (not
    synced: the next sync makes it by its new name); an error raises, also for a NEW there already. Runbox, Gmail and
    iCloud keep a renamed folder's UIDVALIDITY, so mbsync's state, which goes along with the maildir, stays good."""
    box, account = isync.far_box(m, old, root=root)
    if not box or not account:
        return False
    imap = connect(account)
    try:
        if not exists(imap, box):
            return False
        if new.lower() != old.lower() and exists(imap, new):
            raise ValueError(f"There is a folder {new} on the server already")
        typ, said = imap.rename(quoted(box), quoted(new))
        if typ != "OK":
            raise RuntimeError(f"The server didn't rename {box}: {said[0].decode(errors='replace') if said else typ}")
        return True
    finally:
        logout(imap)


def delete(account, name, root):
    import folder_delete            # beside: it uses this file's server and folder helpers
    return folder_delete.delete(account, name, root)


def rename(account, old, new, root):
    m = maildirs().get(account)
    names = own(os.path.join(root, m)) if m else []
    if old not in names:
        raise ValueError(f"No folder {old} in {account}")
    new = checked(new, [n for n in names if n != old])
    if new == old:
        return {"folder": old, "was": old, "rules": 0, "server": False, "channel": None}
    isync.check_rename(m, old, root=root)
    os.makedirs(os.path.dirname(FETCH_LOCK), exist_ok=True)
    with open(FETCH_LOCK, "a") as lock:
        # No sync in between: mbsync would find the folder gone on one side and make it again
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            on_server = server_rename(m, old, new, root)
        except (OSError, imaplib.IMAP4.error) as e:
            raise RuntimeError(f"The server couldn't be reached: {e or type(e).__name__}. Nothing was renamed.")
        try:
            # The maildir whole, with .mbsyncstate and .uidvalidity: the same mail, the same sync state
            os.rename(os.path.join(root, m, old), os.path.join(root, m, new))
        except OSError:
            if on_server:
                server_rename(m, new, old, root)
            raise
        channel = isync.rename(m, old, new, root=root)
        moved = rules.rename_folder(account, old, new)
        notmuch("new", "--quiet", "--no-hooks")
    return {"folder": new, "was": old, "rules": moved, "server": on_server, "channel": channel}


def main():
    args = sys.argv[1:]
    root = isync.mail_root()
    if args[:1] == ["list"]:
        print(json.dumps({"folders": listing(root)}, ensure_ascii=False))
    elif args[:1] == ["create"] and len(args) == 3:
        print(json.dumps(create(args[1], args[2], root), ensure_ascii=False))
    elif args[:1] == ["rename"] and len(args) == 4:
        print(json.dumps(rename(args[1], args[2], args[3], root), ensure_ascii=False))
    elif args[:1] == ["delete"] and len(args) == 3:
        print(json.dumps(delete(args[1], args[2], root), ensure_ascii=False))
    else:
        sys.exit(__doc__.split("\n\n")[1])


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(json.dumps({"error": f"{os.path.basename(e.cmd[0])} failed: {(e.stderr or '').strip() or e.returncode}"}))
        sys.exit(1)
    except (ValueError, RuntimeError, OSError) as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)
    except SystemExit as e:
        if not str(e).startswith("{"):      # compose.accounts()'s error is JSON already; usage isn't
            raise
        print(e)
        sys.exit(1)
