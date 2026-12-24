"""The podcasts' covers for the window (#5740), kept in ~/.cache/nightdrive/podcasts/covers. Fetched here, not by the
window itself: a feed's picture address is held to the public web as its episodes are (web.py)."""
import hashlib
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import known as memory
import media
import store
import web

LIMIT = 12 * 1024 * 1024        # bytes: Apple asks for 3000 × 3000
AGAIN = 6 * 3600                # s before one that failed is asked for again
TOGETHER = 6
KINDS = (b"\xff\xd8\xff", b"\x89PNG\r\n", b"GIF8", b"RIFF")     # what Qt shows of itself; an SVG can name other files


def path(url):
    return media.cache() / "covers" / hashlib.sha256(url.encode()).hexdigest()[:32]


def known(url):
    """Its file, "" when it has none and needn't be asked for now, None when it isn't here yet."""
    p = path(url)
    try:
        st = p.stat()
    except OSError:
        return None
    if st.st_size:
        return str(p)
    return "" if time.time() - st.st_mtime < AGAIN else None


def local_ones():
    """The pictures of the feeds the user added on their local network, which may be there too."""
    out = set()
    for pid in store.ids("subs"):
        sub, feed = store.read("subs/%s.json" % pid), store.read("feeds/%s.json" % pid) or {}
        if sub and memory.is_local(pid):
            out |= {feed.get("image"), sub.get("image")} | {e.get("image") for e in feed.get("episodes") or []}
    return out


def fetch(url, local=False):
    """Its file, "" when there is none to show, or None when nothing answered: it is to be asked for again."""
    data = b""
    try:
        data = web.net.get(url, limit=LIMIT, local=local)[0]
    except web.net.Unreachable:
        return None
    except web.net.Error:
        pass
    if len(data) >= LIMIT or not data.startswith(KINDS):
        data = b""
    p = path(url)
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".tmp-")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, p)
    return str(p) if data else ""


def get(urls, tell):
    """tell(url, file, "" or None as fetch gives it) for each, as it is known."""
    todo = []
    for url in dict.fromkeys(urls):
        p = known(url)
        if p is None:
            todo.append(url)
        else:
            tell(url, p)
    if not todo:
        return
    near = local_ones()
    with ThreadPoolExecutor(TOGETHER) as pool:
        for url, p in zip(todo, pool.map(lambda u: fetch(u, u in near), todo)):
            tell(url, p)
