#!/usr/bin/env python3
"""What was read out of a file, kept on disk for as long as the file stays the same (#5776): reading each task, transcript
or run again took most of a list's or a poll's time. A cache is a JSON object, {key: [the file's stamp, what was found]}.
heads.py and run_ends.py go through all their files each time and write their own; work.last_lines and
uncommitted.touched ask about one file at a time (Kept). A cache that is missing, broken or can't be written makes it
slower, never wrong."""

import atexit
import json
import os

import store


def read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def stamp(st):
    """What tells a file is still the same, from its stat: a file replaced (store.write) has a new inode"""
    return [st.st_ino, st.st_mtime_ns, st.st_size]


class Kept:
    """{file: [mtime_ns, size, *found]} at path: read once a process, written once as it ends. most: the entries kept,
    the oldest go; width: how many values find() gives, so an entry of an older format is found again."""

    def __init__(self, path, most, width):
        self.path, self.most, self.width = path, most, width
        self.entries, self.changed = None, False

    def of(self, file, find):
        """What find() gives of the file, a list of width values, kept while the file is the same. None when the file
        has gone or find() gives None, which isn't kept"""
        try:
            st = os.stat(file)
        except OSError:
            return None
        if self.entries is None:
            self.entries = read(self.path)
        now, hit = [st.st_mtime_ns, st.st_size], self.entries.get(file)
        if isinstance(hit, list) and len(hit) == 2 + self.width and hit[:2] == now:
            return hit[2:]
        found = find()
        if found is None:
            return None
        self.entries[file] = now + found
        if not self.changed:
            self.changed = True
            atexit.register(self.save)
        return found

    def save(self):
        try:
            store.write(self.path, json.dumps(dict(list(self.entries.items())[-self.most:])))
        except OSError:
            pass
