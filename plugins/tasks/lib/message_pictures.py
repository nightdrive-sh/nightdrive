#!/usr/bin/env python3
"""The pictures a message names ("[Image: /…/pasted-….png]", kit/ClaudePasted.js) given to Claude with it, as image
parts of the message (#5528).

A task's Claude reads a pasted picture by its path. An app's conversation with only a few tools (--only-tools: Forge's
beside the models) has no Read, and one held to its folder (--sandbox: Forge's design) would be asked for a file
outside it, so turn.py gives those theirs with the message: the words as they were (the thread shows the line as a
thumbnail), then each picture. One Claude can't be given (gone, not a picture, too big even made smaller) stays only a
line, never a failed turn.

Kept to the standard library, as turn.py; a picture over the API's size, or of a type it doesn't take (BMP, SVG), is
made a JPEG with ImageMagick when it is there.
"""

import base64
import re
import shutil
import subprocess
from pathlib import Path

MARK = re.compile(r"^\[Image: (/[^\]\n]+)\]$", re.M)
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
OTHER = {".bmp", ".svg"}             # pictures paste.py keeps that the API doesn't take: converted
MAX_BYTES = 3_750_000                # the API's 5 MB is for the base64, 4/3 of the bytes
MOST = 20                            # pictures in one message; more stay lines
EDGE = "2000x2000>"                  # a big one made smaller: more than Claude sees of it anyway


def wanted(spec):
    """Whether this conversation can't read a picture by its path"""
    return bool(spec.get("only") or spec.get("sandbox"))


def smaller(path):
    """The picture as a JPEG small enough to give, None without ImageMagick or when it fails"""
    magick = shutil.which("magick")
    if not magick:
        return None
    try:
        # [0]: a GIF's or a many-page file's first frame
        p = subprocess.run([magick, str(path) + "[0]", "-auto-orient", "-resize", EDGE, "-quality", "85", "jpeg:-"],
                           capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 and 0 < len(p.stdout) <= MAX_BYTES else None


def part(path):
    """An image part for the file, None when it can't be one"""
    f = Path(path)
    suffix = f.suffix.lower()
    if suffix not in TYPES and suffix not in OTHER:
        return None
    try:
        if not f.is_file():
            return None
        size = f.stat().st_size
        data, media = (f.read_bytes(), TYPES[suffix]) if suffix in TYPES and size <= MAX_BYTES else (smaller(f), "image/jpeg")
    except OSError:
        return None
    if not data:
        return None
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": base64.b64encode(data).decode()}}


def content(prompt):
    """The message's content: its words alone when it names no picture that can be given, else a text part with
    them and an image part for each"""
    paths = MARK.findall(prompt or "")[:MOST]
    parts = [p for p in (part(x) for x in paths) if p]
    return [{"type": "text", "text": prompt}, *parts] if parts else prompt
