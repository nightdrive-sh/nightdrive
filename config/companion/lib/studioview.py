"""The Studio view's songs (#5328, protocol.md › Studio): every computer's songs as Studio exported them for the Hub
(plugins/studio/app/songsync.py), from the folder the Hub syncs, ~/.local/share/nightdrive/studio-hub/<host>/NAME.m4a
with NAME.json beside it. So a computer lists the songs of the others too, once the Hub brought them.

    GET /api/studio                  {"songs": [{id, name, host, seconds, changed, url}], "hosts": n}, newest first
    GET /api/studio/HOST/NAME.m4a    the song, in byte ranges for the page's <audio> (media.py)

A song is listed by its NAME.json and only with its .m4a there: songsync writes the .m4a first and deletes the .json
first, so a half-made or half-deleted one isn't. Names come from the Hub's folder, which any of the person's devices
writes: a path is taken only as one host folder and one file in it, never a link out of the folder.
"""
import json
import os
from pathlib import Path
from urllib.parse import quote, unquote


# The demo's songs (`companion serve --demo`, the website's pictures): made up, with nothing to play
DEMO = [("Night drive", 154.0, 2 * 3600), ("Rain on the roof", 96.5, 26 * 3600), ("Bassline sketch", 31.2, 3 * 86400),
        ("First song", 20.0, 9 * 86400)]


def demo(now):
    return {"songs": [{"id": "desk/" + n, "name": n, "host": "desk", "seconds": s, "changed": int(now - ago),
                       "url": "/api/studio/desk/" + quote(n + ".m4a", safe="")} for n, s, ago in DEMO], "hosts": 1}


def root():
    return Path(os.environ.get("STUDIO_HUB_DIR") or Path.home() / ".local/share/nightdrive/studio-hub")


def _plain(name):
    return bool(name) and not name.startswith(".") and "/" not in name and "\0" not in name


def songs(folder=None):
    folder = Path(folder) if folder else root()
    out, hosts = [], set()
    try:
        host_dirs = [d for d in folder.iterdir() if _plain(d.name) and d.is_dir() and not d.is_symlink()]
    except OSError:
        host_dirs = []
    for d in host_dirs:
        try:
            metas = [p for p in d.iterdir() if p.suffix == ".json" and _plain(p.name)]
        except OSError:
            continue
        for p in metas:
            m4a = p.with_suffix(".m4a")
            if not m4a.is_file() or m4a.is_symlink():
                continue
            try:
                meta = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
            if not isinstance(meta, dict):
                meta = {}
            seconds = meta.get("seconds")
            changed = meta.get("changed")
            hosts.add(d.name)
            out.append({
                "id": d.name + "/" + p.stem,
                "name": str(meta.get("name") or p.stem),
                "host": d.name,
                "seconds": seconds if isinstance(seconds, (int, float)) else None,
                "changed": changed if isinstance(changed, (int, float)) else int(m4a.stat().st_mtime),
                "url": "/api/studio/%s/%s" % (quote(d.name, safe=""), quote(m4a.name, safe="")),
            })
    out.sort(key=lambda s: (-s["changed"], s["name"].lower()))
    return {"songs": out, "hosts": len(hosts)}


def file(parts, folder=None):
    """The .m4a a /api/studio/HOST/NAME.m4a asks for, or None."""
    if len(parts) != 2:
        return None
    host, name = unquote(parts[0]), unquote(parts[1])
    if not (_plain(host) and _plain(name) and name.endswith(".m4a")):
        return None
    folder = Path(folder) if folder else root()
    path = folder / host / name
    try:
        real, base = path.resolve(strict=True), folder.resolve(strict=True)
    except OSError:
        return None
    if real.parent.parent != base or not real.is_file():
        return None
    return str(real)
