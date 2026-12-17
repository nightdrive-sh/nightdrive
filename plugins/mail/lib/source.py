#!/usr/bin/env python3
"""A message's whole source, as its file has it (#5077): Mail's View Source (⌘⌥U, app/SourcePanel.qml) shows it, and
Claude's mail_thread with headers: true gives each message's header block (browse.py).

    source.py show ID              {id, subject, headers, body, size, cut}: the header block, then the body
    source.py save [--to DIR] ID   {path}: the whole message as Subject.eml in the downloads folder (or DIR)

ID is a message's id, or a thread's (thread:…), which means its newest message. The file is the one mbsync fetched,
byte for byte as the server has it: nothing is decoded but the bytes to text (UTF-8, a bad byte as �), and line
ends are shown as \\n. A long message is shown only in part (SHOW_BYTES, a mail with big attachments runs to
megabytes, which the window's text view lays out slowly): cut says how many bytes were left out, and Save .eml writes
the whole file. Nothing here changes the mail. Failures are {error} with exit status 0, as Mail's other scripts.
"""

import json
import os
import subprocess
import sys

import ids
import newfile
import parts

SHOW_BYTES = 256 * 1024     # of a message read into the window
HEADERS_MAX = 32_000        # characters of one message's header block for Claude (a Received chain can run long)


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def message_id(ident):
    """A message's id: as given, or a thread's newest message's."""
    if ident.startswith("thread:"):
        ids.one(ident)
        found = notmuch("search", "--output=messages", "--sort=newest-first", "--limit=1", "--exclude=false",
                        "--query=sexp", ids.term(ident)).split()
        if not found:
            raise LookupError(f"No thread {ident}")
        return found[0].removeprefix("id:")
    ids.exact(ident)    # quoted whatever it holds: a bulk mailer's id may lack an @ or have a * (never a query)
    return ident


def file_of(mid):
    """The message's file: the first of its copies (in INBOX and Archive, say) that is still there."""
    for path in notmuch("search", "--output=files", "--exclude=false", "--query=sexp", ids.message(mid)).splitlines():
        if os.path.isfile(path):
            return path
    raise LookupError(f"The message {mid} has no file (it may have moved: try again after the next sync)")


def text(data):
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def split(data):
    """(headers, body) as bytes: the header block ends at the first empty line. A message without one is all header."""
    ends = [(data.find(e), e) for e in (b"\r\n\r\n", b"\n\n") if data.find(e) >= 0]
    if not ends:
        return data, b""
    at, end = min(ends)
    return data[:at], data[at + len(end):]


def read(path, limit):
    with open(path, "rb") as fh:
        return fh.read(limit)


def show(ident):
    mid = message_id(ident)
    path = file_of(mid)
    size = os.path.getsize(path)
    data = read(path, SHOW_BYTES)
    head, body = split(data)
    headers = text(head)
    subject = ""
    for line in headers.split("\n"):
        if line.lower().startswith("subject:"):
            subject = line[8:].strip()
            break
    return {"id": mid, "subject": subject, "headers": headers, "body": text(body),
            "size": size, "cut": max(0, size - len(data))}


def headers(mid):
    """The header block of a message, for Claude (browse.py): (text, characters left out)."""
    with open(file_of(mid), "rb") as fh:
        head, _ = split(fh.read(HEADERS_MAX * 4))
    block = text(head)
    return block[:HEADERS_MAX], max(0, len(block) - HEADERS_MAX)


def subject_of(path):
    """The decoded subject, for the saved file's name."""
    import email
    import email.policy
    with open(path, "rb") as fh:
        head, _ = split(fh.read(SHOW_BYTES))
    try:
        return str(email.message_from_bytes(head + b"\n\n", policy=email.policy.default).get("Subject") or "")
    except Exception:       # a stranger's header that won't parse still saves, as "message.eml"
        return ""


def save(ident, folder=None):
    """The whole message, as it is, into the downloads folder (or folder) as Subject.eml: never over a file there."""
    path = file_of(message_id(ident))
    folder = folder or parts.downloads()
    os.makedirs(folder, exist_ok=True)
    name = newfile.clean_name(subject_of(path), fallback="message", title=True)
    with open(path, "rb") as fh:
        data = fh.read()
    return str(newfile.write_all(folder, [(name + ".eml", data)])[0])


def main(argv):
    if len(argv) >= 2 and argv[0] == "show":
        return show(argv[1])
    if argv and argv[0] == "save":
        folder = None
        if len(argv) > 2 and argv[1] == "--to":
            folder = os.path.expanduser(argv[2])
            argv = argv[:1] + argv[3:]
        if len(argv) == 2:
            return {"path": save(argv[1], folder)}
    raise ValueError("usage: source.py show ID | save [--to DIR] ID")


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except (subprocess.CalledProcessError, OSError, ValueError, LookupError) as e:
        msg = (e.stderr or "").strip() if isinstance(e, subprocess.CalledProcessError) else str(e)
        print(json.dumps({"error": msg or str(e)}))
