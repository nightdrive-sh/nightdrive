"""Which paths Files' own Claude may read (files_chat.py, #5154), by the rules every file tool of Claude's keeps
(config/hypr/scripts/files_rules.py: the folders Claude can use, home, hidden, hard links) and two of its own:

- What the user selected (and the folder open in the window) counts as given with the message, as an attachment is:
  those very paths may be read for that message also outside the folders Claude can use, never through a link, and
  nothing beside them. Nothing there is proposed to change (chat_offer.py keeps to the rules alone).
- Keys and passwords are never read, selected or not: by name (SECRET_NAMES, SECRET_ENDS) and by what a text starts
  with (SECRET_TEXT). Nor anything hidden, whatever the window shows.

files_rules dies with its line on stderr; here that line is a ChatError, which Claude reads."""

import contextlib
import io
import os
import sys
from pathlib import Path

from files_chat import ChatError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config" / "hypr" / "scripts"))
import files_rules  # noqa: E402  (after the path above)

SECRET_NAMES = {".env", ".netrc", ".pgpass", "credentials", "credentials.json", "secrets.json", "secrets.yaml",
                "secrets.yml", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "known_hosts", "authorized_keys",
                "shadow", "passwd", "keyring", "login.keyring", "token", "token.json", ".htpasswd"}
SECRET_ENDS = (".pem", ".key", ".p12", ".pfx", ".kdbx", ".kdb", ".keychain", ".keystore", ".jks", ".gpg", ".pgp",
               ".asc", ".ovpn", ".ppk", ".age", ".keyring", ".env", ".secret", ".secrets")
SECRET_WORDS = ("password", "passwd", "secret", "private_key", "privatekey", "credential", "api_key", "apikey",
                "salasana")
SECRET_TEXT = (b"-----BEGIN", b"PuTTY-User-Key-File", b"openssh-key-v1", b"AGE-SECRET-KEY")


def rule(do, *args, **kw):
    """A files_rules check: its result, or its refusal as a ChatError"""
    said = io.StringIO()
    try:
        with contextlib.redirect_stderr(said):
            return do(*args, **kw)
    except SystemExit:
        raise ChatError(said.getvalue().strip() or "That path isn't Claude's to use.") from None


def secret(path):
    """Whether a name says key or password (.env, id_ed25519, a .pem, passwords.txt): never read"""
    name = path.name.lower()
    if name in SECRET_NAMES or name.startswith(".env") or name.endswith(SECRET_ENDS):
        return True
    return any(w in name.replace("-", "_").replace(" ", "_") for w in SECRET_WORDS)


def secret_text(head):
    return any(mark in head[:4096] for mark in SECRET_TEXT)


def hidden(path):
    return any(part.startswith(".") for part in Path(path).parts)


def absolute(arg):
    p = Path(str(arg or "")).expanduser()
    return p if p.is_absolute() else files_rules.HOME / p


def given(show):
    """The paths that came with the message: selected, in Quick Look, and the open folder (for its list)"""
    return {*show.get("selected", []), *([show["look"]] if show.get("look") else [])}


def lies_within(path, folders):
    """In a folder Claude can use by where it lies (its folder resolved) and where it points"""
    if folders is None:
        return True
    where = path.parent.resolve() / path.name
    return files_rules.within(where, folders) and files_rules.within(path.resolve(), folders)


def readable(arg, show):
    """(path, how): a file Claude may read, how 'folders' or 'selected'; ChatError otherwise. Checked in this order so a
    refusal doesn't tell whether something exists outside the folders"""
    p = absolute(arg)
    if hidden(p) or hidden(p.resolve()):
        raise ChatError(f"{arg} is hidden (settings, keys, the trash): Claude never reads it.")
    if secret(p) or secret(p.resolve()):
        raise ChatError(f"{p.name} looks like a key or a password: Claude never reads it, also when selected.")
    folders = files_rules.claude_folders()
    if lies_within(p, folders) and files_rules.inside_home(p.parent.resolve() / p.name):
        how = "folders"
        if folders is not None:
            rule(files_rules.one_name, p.resolve(), str(arg))
    elif str(p) in given(show) and p.resolve() == p:
        how = "selected"
    else:
        if folders is not None and str(p) in given(show):
            raise ChatError(f"{arg} is a link: what you selected outside the folders Claude can use is read only as it is.")
        rule(files_rules.refuse_outside, str(arg), folders or [])
        raise ChatError("Outside the folders Claude can use.")
    if not os.path.lexists(p):
        raise ChatError(f"{arg} doesn't exist.")
    return p, how


def listable(arg, show):
    """(folder, how): a folder whose names Claude may list. Outside the folders only the open one or a selected one"""
    p = absolute(arg or show.get("folder") or files_rules.HOME)
    if hidden(p) or hidden(p.resolve()):
        raise ChatError(f"{arg} is hidden: Claude never lists it.")
    folders = files_rules.claude_folders()
    if lies_within(p, folders) and files_rules.inside_home(p.parent.resolve() / p.name) or (folders is not None and p.resolve() in folders):
        how = "folders"
    elif str(p) in {show.get("folder", ""), *show.get("selected", [])} and p.resolve() == p:
        how = "selected"
    else:
        rule(files_rules.refuse_outside, str(arg or p), folders or [])
        raise ChatError("Outside the folders Claude can use.")
    if not p.is_dir():
        raise ChatError(f"{arg or p} isn't a folder.")
    return p, how


def allowed_folders():
    """The folders Claude can use, as ~ paths; None: any (your own use, the tests without Access)"""
    folders = files_rules.claude_folders()
    if folders is None:
        return None
    return [files_rules.shown(f) if f != files_rules.HOME else "~" for f in folders]
