"""HTTP for Reader: a GET with a timeout, a size limit, gzip, and the feed's ETag / Last-Modified, so a feed that hasn't
changed costs the server (and us) only a 304."""
import http.client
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
    # Only the web: a feed's link may say file:// (or ftp:, data:), and urlopen would read the user's own files for it
    if not re.match(r"https?://", url, re.I):
        raise Error("Not a web address")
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
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
        # HTTPException: a server's broken reply (no status line, a header too long) fails this feed, not the fetch
        raise Error(str(getattr(e, "reason", e)) or type(e).__name__)
    enc = headers.get("content-encoding", "")
    if enc == "gzip" or data[:2] == b"\x1f\x8b":
        data = unpack(data, zlib.MAX_WBITS | 16, limit)
    elif enc == "deflate":
        data = unpack(data, zlib.MAX_WBITS, limit) or unpack(data, -zlib.MAX_WBITS, limit)
    return data[:limit], final, headers


def unpack(data, wbits, limit):
    """Compressed bytes unpacked to at most limit + 1 bytes: a small reply can unpack to gigabytes. The bytes as they
    came when they don't unpack (b"" for deflate, which is tried raw next)."""
    try:
        return zlib.decompressobj(wbits).decompress(data, limit + 1)
    except zlib.error:
        return b"" if wbits == zlib.MAX_WBITS else data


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
