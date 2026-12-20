#!/usr/bin/env python3
"""The pictures a message names ("[Image: /…/pasted-….png]", kit/ClaudePasted.js) given to Claude with it, as image
parts of the message (#5528).

A task's Claude reads a pasted picture by its path. An app's conversation with only a few tools (--only-tools: Forge's
beside the models) has no Read, and one held to its folder (--sandbox: Forge's design) would be asked for a file
outside it, so turn.py gives those theirs with the message: the words as they were (the thread shows the line as a
thumbnail), then each picture. One Claude can't be given (gone, not a picture, too big) stays only a line, never a
failed turn.

What the API refuses stays in the session and fails every later turn of it (a resumed turn sends the history again),
so nothing goes as it came: its type is read from its bytes, not its name (a JPEG saved as .png), and ImageMagick makes
each a JPEG at most EDGE on a side, read with the coder its bytes name, so a file can't have it run another one. An SVG
isn't rendered at all: it may draw local files into the picture. Without ImageMagick a picture goes as it is, when its
bytes are one of the API's types and small enough. A message's pictures stop at TOTAL bytes.

Kept to the standard library, as turn.py.
"""

import base64
import re
import shutil
import subprocess
from pathlib import Path

MARK = re.compile(r"^\[Image: (/[^\]\n]+)\]$", re.M)
# The bytes a picture begins with: its type, and ImageMagick's coder for it
SNIFF = ((b"\x89PNG\r\n\x1a\n", "image/png", "png"), (b"\xff\xd8\xff", "image/jpeg", "jpeg"),
         (b"GIF87a", "image/gif", "gif"), (b"GIF89a", "image/gif", "gif"), (b"BM", "image/bmp", "bmp"))
API = {"image/png", "image/jpeg", "image/gif", "image/webp"}
MAX_BYTES = 3_750_000                # the API's 5 MB is for the base64, 4/3 of the bytes
READ_MAX = 50 * 1024 * 1024          # a file bigger than paste.py keeps isn't read
TOTAL = 12_000_000                   # a message's pictures in all, well under a request's 32 MB
MOST = 10                            # pictures in one message; more stay lines
EDGE = "2000x2000>"                  # the most Claude takes of many pictures in one request


def wanted(spec):
    """Whether this conversation can't read a picture by its path"""
    return bool(spec.get("only") or spec.get("sandbox"))


def sniff(head):
    """(media type, coder) by the file's first bytes, None when it is no picture the API or ImageMagick here takes"""
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp", "webp"
    return next(((media, coder) for magic, media, coder in SNIFF if head.startswith(magic)), None)


def smaller(path, coder):
    """The picture as a JPEG at most EDGE on a side, None without ImageMagick or when it fails"""
    magick = shutil.which("magick")
    if not magick:
        return None
    try:
        # coder: the one its bytes name, whatever its name says; [0]: a GIF's first frame
        p = subprocess.run([magick, f"{coder}:{path}[0]", "-auto-orient", "-resize", EDGE, "-background", "white",
                            "-flatten", "-quality", "85", "jpeg:-"], capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 and 0 < len(p.stdout) <= MAX_BYTES else None


def part(path):
    """An image part for the file, None when it can't be one"""
    f = Path(path)
    try:
        if not f.is_file() or f.stat().st_size > READ_MAX:
            return None
        with f.open("rb") as fh:
            kind = sniff(fh.read(16))
        if not kind:
            return None
        media, coder = kind
        data = smaller(f, coder) if shutil.which("magick") else None
        if data:
            media = "image/jpeg"
        elif shutil.which("magick") or media not in API or f.stat().st_size > MAX_BYTES:
            return None                     # ImageMagick couldn't read it: the API wouldn't either
        else:
            data = f.read_bytes()
    except OSError:
        return None
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": base64.b64encode(data).decode()}}


def content(prompt):
    """The message's content: its words alone when it names no picture that can be given, else a text part with
    them and an image part for each, up to TOTAL bytes"""
    parts, size = [], 0
    for path in MARK.findall(prompt or "")[:MOST]:
        p = part(path)
        if not p:
            continue
        size += len(p["source"]["data"])
        if size > TOTAL:
            break
        parts.append(p)
    return [{"type": "text", "text": prompt}, *parts] if parts else prompt
