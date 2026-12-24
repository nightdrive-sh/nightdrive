"""Keep on this computer: the photos that free.py never removes. In a file of its own beside the record, as that can be lost and
made again from the cloud, which doesn't know this:

  ~/.local/state/nightdrive/photos/keep-CLOUD.json    {"Norway/a.jpg": its sha256, "" until it has been sent}

A photo is known by its path or by its bytes, so one that is moved or edited stays kept (follow); in doubt it is."""
import json
import os

import index
import library

from . import Stop, conf, local, state


def file(cloud):
    return conf.states() / f"keep-{cloud}.json"


def load(cloud):
    """{path: sha256}. A file that can't be read isn't one that keeps nothing"""
    try:
        got = json.loads(file(cloud).read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Stop("state", f"What is to be kept on this computer can't be read: {file(cloud)}: {e}") from None
    if not (isinstance(got, dict) and all(isinstance(v, str) for v in got.values())):
        raise Stop("state", f"{file(cloud)} isn't a list of photos.")
    return got


class Kept:
    def __init__(self, cloud):
        self.cloud, self.paths = cloud, load(cloud)
        self.sums = {s for s in self.paths.values() if s}

    def has(self, path, sha=""):
        return path in self.paths or bool(sha) and sha in self.sums

    def follow(self, rows):
        """The list after the library: a kept photo's new place, and its bytes after an edit"""
        now = dict(self.paths)
        for p, r in rows.items():
            if self.has(p, r.sha256) and r.sha256:
                now[p] = r.sha256
        # One that has left its place and is at another now
        there = {r.sha256 for p, r in rows.items() if p in now}
        now = {p: s for p, s in now.items() if p in rows or not s or s not in there}
        self.save(now)

    def save(self, now):
        if now != self.paths:
            conf.write(file(self.cloud), now)
            self.paths, self.sums = now, {s for s in now.values() if s}


# The list changes under Photos' own lock for changes, which free.py has when it asks it: none is lost to another's, and a
# photo kept while a run removes others is


def follow(cloud, st):
    with index.lock("change"):
        kept = Kept(cloud)
        kept.follow(st.rows())
    return kept


def _sum(root, row, path):
    """The photo's checksum as it is now, which isn't on record yet when it is new or edited: moved before it is sent, it is
    known by nothing else"""
    try:
        if row and (not row.here or local.stat(os.stat(os.path.join(root, path))) == (row.size, row.mtime, row.ctime)):
            return row.sha256 or ""
        return local.digest(root, path).sums["sha256"]
    except OSError:
        return row and row.sha256 or ""


def change(cloud, st, root, paths, on):
    """Photos on the list, or off it"""
    sums = {p: _sum(root, st.at(p), p) for p in paths}
    with index.lock("change"):
        kept = Kept(cloud)
        kept.follow(st.rows())
        now = dict(kept.paths)
        for p in paths:
            if on:
                now[p] = sums[p]
            else:                   # the same photo elsewhere too, or its bytes would keep this one
                shas = {now.pop(p, ""), sums[p]}
                now = {q: s for q, s in now.items() if not s or s not in shas}
        kept.save(now)


def away(cloud):
    """The places of those kept that aren't here all the same, and that the cloud has as they were sent"""
    kept = load(cloud)
    if not kept:
        return []
    with state.beside(cloud) as st:
        with st.at_once():
            rows, wants = st.rows(), st.wants()
    # One moved since is on the list by the place it had, until an upload has followed (Kept.follow)
    places = {p: wants.get(p, p) for p, r in rows.items() if not r.here and r.state == "verified"}
    return [to for p, to in places.items() if to and (p in kept or to in kept) and not library.in_trash(to)]


def paths(root):
    """The kept photos' places, for what only shows them"""
    try:
        got = conf.get(root)
        return load(got["id"]) if got and not got.get("reads") else {}
    except Stop:
        return {}
