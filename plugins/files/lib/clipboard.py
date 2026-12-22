#!/usr/bin/env python3
"""Files on the desktop's clipboard, offered as several types at once (#3304): `clipboard.py copy|cut PATH…`,
or `clipboard.py copy|cut --paths-from -` with the paths on stdin, separated by NUL (Clip.qml: 20 000 paths in argv
pass ARG_MAX and the helper never started, leaving the clipboard as it was, #4722). It exits once the clipboard is
taken (0) or not (1, why on stderr), and goes on in the background answering pastes, in a session of its own
from the start (detach), so that Files closing doesn't stop it.

y / ⌘C and x / ⌘X in Files put the paths here. wl-copy offers one type a time, and one type can't serve everyone who
pastes: a file browser wants the files, a terminal or a text field wants the paths as text, so the one who pastes picks
the type it understands, as with Finder and Nautilus:
- x-special/gnome-copied-files: Nautilus's own, which says copy or cut; Files reads it first too (Clip.qml)
- text/uri-list: the files as file:// URLs, for other file browsers, browsers and chats
- text/plain (and the X names XWayland asks by): the paths as text, one a line (text_of below says why)

It speaks the Wayland wire protocol itself, as a data-control client (config/hypr/scripts/wl_clipboard.py), with Python's
standard library only: no new package for one helper.
Like wl-copy it stays in the background, answering whoever pastes, until something else takes the clipboard. Without
data-control (a compositor that has neither) it falls back to wl-copy with text/uri-list, as before."""

import itertools
import os
import signal
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config" / "hypr" / "scripts"))
from wl_clipboard import Wayland, data_control, read_string, take  # noqa: E402

TEXT_TYPES = ["text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "STRING", "TEXT"]


def uri(path):
    return "file://" + quote(os.fsencode(path))     # bytes: a name that isn't UTF-8 has its own %XX (#4721)


def text_of(paths):
    """The paths as text: one a line, as they are, with no newline after the last.

    One a line rather than quoted and side by side (as a drop on a terminal gives them) because that reads the same
    everywhere it is pasted: in a text field or a mail no quotes or backslashes are left over, and Claude Code takes a
    pasted line as one path, spaces and all, so a name with spaces needs nothing done to it, and several files are a
    list it reads one by one. Nothing after the last line, so a paste at a shell's prompt doesn't run it: the user
    sees the paths and adds what they need (a shell would need quotes around a name with spaces, which is theirs to
    add for the command they write)."""
    return "\n".join(paths)


def payloads(paths, cut=False):
    """Each type on offer and what it holds, in the order offered (the files first, as Nautilus does)."""
    uris = [uri(p) for p in paths]
    out = {
        "x-special/gnome-copied-files": ("cut" if cut else "copy") + "\n" + "\n".join(uris),
        "text/uri-list": "\r\n".join(uris) + "\r\n",
    }
    for t in TEXT_TYPES:
        out[t] = text_of(paths)
    # surrogateescape: the text of a name that isn't UTF-8 is its own bytes, the path a shell needs
    return {k: v.encode("utf-8", "surrogateescape") for k, v in out.items()}


def offer(data):
    """Takes the clipboard with these types. Returns what serve() needs, or None without data-control."""
    wl = Wayland()
    got = data_control(wl)
    if not got:
        return None
    manager, device = got
    source = take(wl, manager, device, data)
    early = []                  # a paste may come before the roundtrip ends (a clipboard manager's): serve() answers it
    wl.roundtrip(lambda *e: early.append(e))
    return wl, source, device, early


def serve(wl, source, device, early, data):
    """Answers each paste until the clipboard is taken by someone else."""
    for obj, op, body in itertools.chain(early, wl.events()):
        if obj == source and op == 0:                          # source.send(mime, fd)
            mime, _ = read_string(body, 0)
            fd = wl.fds.pop(0)
            try:
                os.write(fd, data.get(mime, b""))
            except OSError:
                pass                                           # the reader went away
            finally:
                os.close(fd)
        elif (obj == source and op == 1) or (obj == device and op == 2):   # cancelled, or the device finished
            return
        elif obj == 1 and op == 0:
            return


def detach():
    """In a session of its own at once, the first process waiting only for word that the clipboard is taken: Files
    kills its helper when its last window closes, and one closed right after c, while thousands of paths were still
    being read, left the old clipboard there (#4722). The first process exits 0 once taken, 1 if not (also when the
    child dies before saying), so the window says Copied only then. Returns the pipe's end to tell(), in the child."""
    r, w = os.pipe()
    # A newer c / x stops this one (ClipCopier.stop): passed on, so that it doesn't take the clipboard after it. Set
    # before the fork, so that none comes between; one before the child is known kills it as soon as it is.
    child = [0, False]

    def on_term(*_):
        if child[0]:
            os.kill(child[0], signal.SIGTERM)
        else:
            child[1] = True
    signal.signal(signal.SIGTERM, on_term)
    child[0] = os.fork()
    if not child[0]:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
    elif child[1]:
        os.kill(child[0], signal.SIGTERM)
    if child[0]:
        os.close(w)
        word = os.read(r, 1)
        os._exit(0 if word == b"1" else 1)
    os.close(r)
    os.setsid()
    return w


def tell(w, taken):
    """The word to the first process, then out of every folder and pipe, as wl-copy goes: the clipboard holds no
    folder busy and the window's pipes close"""
    if w is None:
        return
    os.write(w, b"1" if taken else b"0")
    os.close(w)
    os.chdir("/")
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)


def paths_from(stream):
    """NUL-separated paths, as Clip.qml writes them ("%XX" a byte: Format.wire); empty ones (a trailing NUL) dropped"""
    return [os.fsdecode(unquote_to_bytes(b)) for b in stream.read().split(b"\0") if b]


def fallback(uris):
    """wl-copy with the uri-list on its stdin: as one argument, 20 000 paths pass the kernel's 128 KiB a string.
    wl-copy forks to serve and its first process exits once it has the clipboard, as this one does."""
    try:
        return subprocess.run(["wl-copy", "--type", "text/uri-list"], input=uris, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode
    except OSError as e:
        print("clipboard.py: wl-copy: %s" % e, file=sys.stderr)
        return 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Options only before "--": after it a name may start with a dash
    opts, paths = (argv[:argv.index("--")], argv[argv.index("--") + 1:]) if "--" in argv else (argv, [])
    foreground = "--foreground" in opts
    from_stdin = opts[-2:] == ["--paths-from", "-"]
    opts = [a for a in (opts[:-2] if from_stdin else opts) if a != "--foreground"]
    paths = opts[1:] + paths
    if from_stdin:
        paths += paths_from(sys.stdin.buffer)
    if not opts or opts[0] not in ("copy", "cut") or not paths:
        print("usage: clipboard.py copy|cut [--foreground] [--paths-from - | [--] PATH…]", file=sys.stderr)
        return 2
    paths = [os.path.abspath(p) for p in paths]
    w = None if foreground else detach()
    data = payloads(paths, opts[0] == "cut")
    try:
        taken = offer(data)
    except (OSError, RuntimeError, ConnectionError) as e:
        print("clipboard.py: %s" % e, file=sys.stderr)
        taken = None
    if not taken:
        code = fallback(data["text/uri-list"])
        tell(w, code == 0)
        return code
    tell(w, True)
    try:
        serve(*taken, data)
    except (OSError, ConnectionError):
        pass
    return 0

if __name__ == "__main__":
    sys.exit(main())
