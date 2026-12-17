#!/usr/bin/env python3
"""Attachments of a message being read: open one, or save it.

    parts.py open MSGID PART NAME    copies the part to ~/.cache/nightmail/parts/ and prints {"path": ...} to open
    parts.py save MSGID PART NAME    copies it to the downloads folder and prints {"path": ...}
    parts.py save-all MSGID PART NAME [PART NAME …]
                                     the same for each, all or none, and prints {"paths": [...]}
    parts.py save|save-all --to DIR MSGID …
                                     the same into DIR instead (the chip menu's Save to…, #4307)
    parts.py prune [PATH …]          removes what open, a drag or a forward left in ~/.cache/nightmail/parts/ over a day
                                     ago, but for the files PATH (the writing window's) and the outbox's still attach
    parts.py show PATH [PATH …]      the folder they are in, with them picked, in the file manager (Show in folder)
    parts.py html MSGID              writes the message's HTML for the browser, with nothing that loads from the network,
                                     to $XDG_RUNTIME_DIR/nightmail/ and prints {"path": ...} to open. With remote images
                                     in it, a bar at the top links to a second page that loads them.

PART is notmuch's part number (`notmuch show --format=json` lists them), NAME the attachment's file name.
Failures are {"error": "..."}.
"""

import base64
import email
import email.policy
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import ids
import newfile

PARTS = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "nightmail", "parts")
# How long a message's copied attachments stay in PARTS: they are there to be opened, dragged out or attached to a
# forward, and each of those writes them again, but they are the mail's files in plain sight. Mail clears what is
# older than a day a few minutes after it starts and daily after (shell.qml), except what a message still attaches:
# the writing window's (it may be open over days, and over a reload), and a send that failed, kept in the outbox
PRUNE_AGE = 24 * 3600
# The outbox's jobs (outgoing.py BOX): a failed send waits there with its attachments' paths, and comes back after a restart
OUTBOX = os.path.expanduser("~/.local/state/nightdrive/mail-outbox")
# The HTML pages: in memory (tmpfs), the user's alone, gone at logout. Never in /tmp, where another user could make
# the folder first and read the mail.
PAGES = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "nightmail")

# First in the page: the browser loads nothing but what is in the file, so no remote image or font tells the sender
# the message was opened. Pictures sent with the message are in the file (data: URIs); links still open when clicked.
HEAD = """<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:{images}; style-src 'unsafe-inline'; font-src data:; form-action 'none'">
<meta http-equiv="x-dns-prefetch-control" content="off">
<meta name="referrer" content="no-referrer">
"""
# Remote images, which the sender may use to see that the message was opened: on the blocked page only this bar says
# so, and links to the page that loads them (images only: scripts and the rest stay out there too)
REMOTE = re.compile(r"""(\b(src|srcset|background)\s*=\s*["']?\s*|url\(\s*["']?\s*)(https?:)?//""", re.I)
BAR = """<div style="all: initial; display: block; padding: 9px 16px; background: #2a2631; color: #e8e4ee;
 font: 14px/1.4 system-ui, sans-serif; text-align: center">Remote images are blocked, so the sender
 can't tell you opened this. <a href="{href}" style="all: initial; color: #c9a7f0; font: inherit; font-weight: 600;
 cursor: pointer; text-decoration: underline">Load images</a></div>
"""


def downloads():
    try:
        d = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        d = ""
    return d if d and d != os.path.expanduser("~") else os.path.expanduser("~/Downloads")


def write(msgid, part, name):
    """A part copied where it can be opened from (the cache, by the message), to open it."""
    name = newfile.clean_name(name)
    folder = os.path.join(PARTS, hashlib.sha1(msgid.encode()).hexdigest()[:12])
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "wb") as fh:
        fh.write(raw(msgid, part))
    return path


def strings(v):
    """Every string in a JSON value."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from strings(x)


def attached(extra=()):
    """The folders in PARTS a message still attaches from: extra's paths and those of the outbox's jobs."""
    paths = list(extra)
    try:
        jobs = [e.path for e in os.scandir(OUTBOX) if e.name.endswith(".json")]
    except OSError:
        jobs = []
    for job in jobs:
        try:
            with open(job, encoding="utf-8") as fh:
                paths += strings(json.load(fh))
        except (OSError, ValueError):
            continue
    root = os.path.realpath(PARTS) + os.sep
    return {os.path.realpath(p)[len(root):].split(os.sep)[0] for p in paths
            if os.path.realpath(p).startswith(root)}


def prune(age, keep=(), now=None):
    """Removes the messages' folders in PARTS last written over age seconds ago, but those a message still attaches
    from (attached(keep)); returns how many."""
    now = time.time() if now is None else now
    held = attached(keep)
    gone = 0
    try:
        entries = list(os.scandir(PARTS))
    except OSError:
        return 0
    for e in entries:
        if e.name in held:
            continue
        try:
            folder = e.is_dir(follow_symlinks=False)
            # A folder's newest file decides: a part written again today keeps its message's folder
            times = [e.stat(follow_symlinks=False).st_mtime]
            if folder:
                times += [f.stat(follow_symlinks=False).st_mtime for f in os.scandir(e.path)]
            if now - max(times) < age:
                continue
            if folder:
                shutil.rmtree(e.path)
            else:
                os.unlink(e.path)
            gone += 1
        except OSError:
            continue
    return gone


def save(msgid, pairs, folder=None):
    """Parts ([part, name, part, name …]) saved in the downloads folder without asking (#3627), or in folder (Save
    to…): never over a file there, a name taken gets " (2)" (newfile), and all or none. Returns their paths."""
    folder = folder or downloads()
    os.makedirs(folder, exist_ok=True)
    files = [(newfile.clean_name(pairs[i + 1]), raw(msgid, pairs[i])) for i in range(0, len(pairs) - 1, 2)]
    return [str(p) for p in newfile.write_all(folder, files)]


def show(paths):
    """Show in folder: the file manager that holds org.freedesktop.FileManager1 (Files, or Nautilus) opens the folder
    they are in with them picked. Without one, the folder opens in what the desktop opens folders with."""
    uris = "[" + ", ".join("'" + Path(p).resolve().as_uri().replace("'", "%27") + "'" for p in paths) + "]"
    try:
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1",
                        "--object-path", "/org/freedesktop/FileManager1",
                        "--method", "org.freedesktop.FileManager1.ShowItems", uris, ""],
                       capture_output=True, check=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        subprocess.Popen(["xdg-open", str(Path(paths[0]).parent)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def raw(msgid, part=None):
    args = (["notmuch", "show", "--format=raw"] + (["--part=" + part] if part else [])
            + ["--query=sexp", ids.message(msgid)])
    return subprocess.run(args, capture_output=True, check=True).stdout


def cleaned(msg):
    """A message's HTML with nothing in it that loads by itself or takes the page's head over, and the top it goes
    under: (top, title, text), for page() and for Claude's PDF (save.py). top is the sender's doctype and the opening
    of our own head, title one from the subject when the HTML has none."""
    body = msg.get_body(preferencelist=("html",))
    if body is None:
        raise ValueError("This message has no HTML version")
    text = body.get_content()
    # Pictures sent with the HTML (multipart/related), by Content-ID, as data: URIs
    pics = {}
    for part in msg.walk():
        cid = part.get("Content-ID")
        if cid and not part.is_multipart():
            data = part.get_payload(decode=True) or b""
            pics[cid.strip().strip("<>")] = f"data:{part.get_content_type()};base64,{base64.b64encode(data).decode()}"
    text = re.sub(r"cid:([^\"'\s)>]+)", lambda m: pics.get(urllib.parse.unquote(m.group(1)), m.group(0)), text, flags=re.I)
    # What could still reach out, or take the page's head over: scripts, frames, linked files, the sender's own meta
    # tags (a refresh, which no policy stops, a policy, a charset) and a base for relative links. Again until nothing
    # changes: a tag split by another (<me<meta>ta http-equiv=refresh …>) forms once the inner one goes.
    while True:
        was = text
        text = re.sub(r"<script\b.*?</script\s*>", "", text, flags=re.I | re.S)
        text = re.sub(r"<(script|link|meta|base|i?frame|object|embed)\b[^>]*>", "", text, flags=re.I)
        if text == was:
            break
    title = ""
    if not re.search(r"<title\b[^>]*>\s*[^<\s]", text, re.I):
        title = f"<title>{html.escape(msg.get('Subject', '') or '(no subject)')}</title>\n"
    # Our head before anything of the sender's: after their doctype, a comment or <textarea> of theirs could swallow it
    # (<!--><textarea><!-- --><!doctype html></textarea>) and leave the policy as text. Their doctype moves up to the
    # top, so the page keeps the mode it was laid out for, and any others go. The bar opens the body: the sender's
    # <html>, <head> and <body> after it only add their attributes.
    doctype = re.search(r"<!doctype\b[^<>]*>", text, re.I)
    text = re.sub(r"<!doctype\b[^>]*>", "", text, flags=re.I)
    top = (doctype.group(0) if doctype else "") + "\n<html><head>\n"
    return top, title, text


def page(msgid):
    msg = email.message_from_bytes(raw(msgid), policy=email.policy.default)
    top, title, text = cleaned(msg)
    stem = hashlib.sha1(msgid.encode()).hexdigest()[:12]
    os.makedirs(PAGES, mode=0o700, exist_ok=True)

    def write(name, images, bar):
        page = top + HEAD.format(images=images) + title + "</head><body>\n" + bar + text
        path = os.path.join(PAGES, name)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(page)
        return path

    bar = ""
    if REMOTE.search(text):
        write(stem + "-images.html", " https: http:", "")
        bar = BAR.format(href=stem + "-images.html")
    return write(stem + ".html", "", bar)


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    # save and save-all take --to DIR before the message: the folder Save to… picked
    folder = None
    if len(argv) > 3 and argv[1] in ("save", "save-all") and argv[2] == "--to":
        folder = os.path.expanduser(argv[3])
        del argv[2:4]
    if argv[1] == "prune":
        print(json.dumps({"removed": prune(PRUNE_AGE, argv[2:])}))
        return
    cmd, msgid = argv[1], argv[2]
    if cmd == "html":
        print(json.dumps({"path": page(msgid)}))
    elif cmd == "save-all":
        print(json.dumps({"paths": save(msgid, argv[3:], folder)}))
    elif cmd == "save":
        print(json.dumps({"path": save(msgid, argv[3:5], folder)[0]}))
    elif cmd == "show":
        show(argv[2:])
        print(json.dumps({"shown": len(argv) - 2}))
    else:
        print(json.dumps({"path": write(msgid, argv[3], argv[4])}))


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, OSError, ValueError, LookupError) as e:
        print(json.dumps({"error": str(e)}))
