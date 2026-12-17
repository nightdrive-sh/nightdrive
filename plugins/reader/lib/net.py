"""HTTP for Reader: a GET with a timeout, a size limit, gzip, and the feed's ETag / Last-Modified, so a feed that hasn't
changed costs the server (and us) only a 304."""
import gzip
import re
import urllib.error
import urllib.request
import zlib

TIMEOUT = 20                    # seconds for a server to answer
UA = "Mozilla/5.0 (X11; Linux) NightdriveReader/0.1 (+https://nightdrive.sh)"
PAGE_LIMIT = 4 * 1024 * 1024    # a feed or a page bigger than this is cut


class Error(Exception):
    pass


class NotModified(Exception):
    pass


def get(url, limit=PAGE_LIMIT, etag="", modified="", referer="", accept="*/*"):
    """(body bytes, final url, headers dict). Raises NotModified on a 304, Error on anything else that fails."""
    h = {"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip, deflate"}
    if etag:
        h["If-None-Match"] = etag
    if modified:
        h["If-Modified-Since"] = modified
    if referer:
        h["Referer"] = referer
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(limit + 1)
            headers = {k.lower(): v for k, v in r.headers.items()}
            final = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code == 304:
            raise NotModified()
        raise Error("HTTP %d" % e.code)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Error(str(getattr(e, "reason", e)))
    enc = headers.get("content-encoding", "")
    try:
        if enc == "gzip" or data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        elif enc == "deflate":
            data = zlib.decompress(data)
    except (OSError, zlib.error, EOFError):
        pass
    return data[:limit], final, headers


def text(data, headers):
    """A page's bytes as text, in the charset it names (header or <meta>), UTF-8 otherwise."""
    cs = ""
    m = re.search(r"charset=([\w-]+)", headers.get("content-type", ""), re.I)
    if m:
        cs = m.group(1)
    else:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:4096], re.I)
        if m:
            cs = m.group(1).decode("ascii", "ignore")
    try:
        return data.decode(cs or "utf-8", "replace")
    except LookupError:
        return data.decode("utf-8", "replace")
