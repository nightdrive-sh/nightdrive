"""HTTP for Reader: a GET with a timeout, a size limit, gzip, and the feed's ETag / Last-Modified, so a feed that hasn't
changed costs the server (and us) only a 304.

Only the public web: a feed's links and pictures, and every redirect on the way, are refused when they lead to this
machine or the local network (a router's page, a service on 127.0.0.1), checked on the connection's own address, so a
name that resolves once to a public address and then to a local one gets no further. A feed the user added on the
local network themselves is theirs to read, with what it points at (get's local=True: is_local of the feed's address).
"""
import errno
import functools
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import urllib.error
import urllib.request
import zlib
from urllib.parse import urlsplit

TIMEOUT = 20                    # seconds for a server to answer a read
DEADLINE = 45                   # seconds for the whole request: a server dripping a byte at a time is cut off then
UA = "Mozilla/5.0 (X11; Linux) NightdriveReader/0.1 (+https://nightdrive.sh)"
PAGE_LIMIT = 4 * 1024 * 1024    # a feed or a page bigger than this is cut


class Error(Exception):
    pass


class Unreachable(Error):
    """No answer at all: no network, the name not found, the connection refused or timed out. Every feed failing so
    is Reader offline (offline.py), not each feed's error."""


class NotModified(Exception):
    pass


def public(ip):
    """Whether an address is on the internet: not this machine, the local network, link-local, CGNAT (Tailscale's
    100.64/10) or multicast."""
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a.is_global and not a.is_multicast


def _addresses(host):
    try:
        return {i[4][0] for i in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        return set()


def is_local(url):
    """Whether url's host is on this machine or the local network (a feed the user chose there): every address it has.
    A name only claims it: get's pin then checks the server it reaches is there too."""
    ips = _addresses(urlsplit(url).hostname or "")
    return bool(ips) and not any(public(ip) for ip in ips)


def _check(url, local):
    # Only the web: a feed's link may say file:// (or ftp:, data:), and urlopen would read the user's own files for it
    if not re.match(r"https?://", url, re.I):
        raise Error("Not a web address")
    if not local and is_local(url):
        raise Error("A local address")


class _Request:
    """One get's sockets, checked as they connect and cut when the deadline passes."""

    def __init__(self, local, pin):
        self.local, self.pin, self.socks, self.late = local, pin, [], False
        # Through a proxy the socket's address is the proxy's: then the names are checked (_check), not the socket.
        # Only a connection to the proxy itself: no_proxy's hosts ("no") are reached directly, and checked.
        self.proxies = {urlsplit(v).hostname for k, v in urllib.request.getproxies().items() if k != "no"}

    def connect(self, address, *args, **kw):
        if self.late:           # a redirect followed after the deadline: no new connection
            raise Error("Too slow")
        sock = socket.create_connection(address, *args, **kw)
        # A second handle on the same connection: TLS takes the first one over (wrap_socket detaches it), and cutting
        # that would do nothing
        self.socks.append(sock.dup())
        if self.late:           # made while the deadline passed: cut() didn't see it
            sock.close()
            raise Error("Too slow")
        if address[0] not in self.proxies:
            peer = sock.getpeername()[0]
            if not self.local and not public(peer):
                sock.close()
                raise Error("A local address")
            if self.pin and public(peer):
                sock.close()
                raise Error("Not on the local network")
        return sock

    def cut(self):
        self.late = True
        for sock in self.socks:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def close(self):
        for sock in self.socks:
            sock.close()


def _conn(cls, req, host, **kw):
    c = cls(host, **kw)
    c._create_connection = req.connect     # http.client's own hook: before TLS and before a proxy's tunnel
    return c


class _HTTP(urllib.request.HTTPHandler):
    def __init__(self, req):
        super().__init__()
        self.req = req

    def http_open(self, r):
        return self.do_open(functools.partial(_conn, http.client.HTTPConnection, self.req), r)


class _HTTPS(urllib.request.HTTPSHandler):
    def __init__(self, req):
        super().__init__()
        self.req = req

    def https_open(self, r):
        return self.do_open(functools.partial(_conn, http.client.HTTPSConnection, self.req), r,
                            context=self._context)


class _Redirect(urllib.request.HTTPRedirectHandler):
    """A redirect goes only where the first address could: the web (not ftp:, which urllib follows), and not in."""

    def __init__(self, req):
        super().__init__()
        self.req = req

    def redirect_request(self, r, fp, code, msg, headers, newurl):
        _check(newurl, self.req.local)
        return super().redirect_request(r, fp, code, msg, headers, newurl)


def get(url, limit=PAGE_LIMIT, etag="", modified="", referer="", accept="*/*", local=False, pin=False):
    """(body bytes, final url, headers dict). Raises NotModified on a 304, Error on anything else that fails.
    local: the address may be on this machine or the local network (a feed the user added there), redirects too.
    pin: the server must be there (a feed taken as local by is_local): a public feed whose name only says it is local
    (its DNS, one answer then another) is refused, so it can't open the local network to its own links."""
    _check(url, local)
    h = {"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip, deflate"}
    if etag:
        h["If-None-Match"] = etag
    if modified:
        h["If-Modified-Since"] = modified
    if referer:
        h["Referer"] = referer
    rq = _Request(local, pin)
    opener = urllib.request.build_opener(_HTTP(rq), _HTTPS(rq), _Redirect(rq))
    timer = threading.Timer(DEADLINE, rq.cut)
    timer.daemon = True
    timer.start()
    try:
        with opener.open(urllib.request.Request(url, headers=h), timeout=TIMEOUT) as r:
            data = r.read(limit + 1)
            headers = {k.lower(): v for k, v in r.headers.items()}
            final = r.geturl()
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 304:
            raise NotModified()
        raise Error("HTTP %d" % e.code)
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
        # HTTPException: a server's broken reply (no status line, a header too long) fails this feed, not the fetch
        if rq.late:
            raise Error("Too slow")
        why = str(getattr(e, "reason", e)) or type(e).__name__
        raise (Unreachable if unreachable(e) else Error)(why)
    finally:
        timer.cancel()
        timer.join()            # a cut under way ends before its sockets are closed
        rq.close()
    if rq.late:                 # cut off: what came may be only a part
        raise Error("Too slow")
    enc = headers.get("content-encoding", "")
    if enc == "gzip" or data[:2] == b"\x1f\x8b":
        data = unpack(data, zlib.MAX_WBITS | 16, limit)
    elif enc == "deflate":
        data = unpack(data, zlib.MAX_WBITS, limit) or unpack(data, -zlib.MAX_WBITS, limit)
    return data[:limit], final, headers


def stream(url, headers=None, local=False):
    """An open reply, for the caller to read piece by piece and close: an episode, which takes an hour (Podcasts). Held
    to the same addresses as get, with a time limit on each read but none on the whole. Raises Error, as get does."""
    _check(url, local)
    rq = _Request(local, False)
    opener = urllib.request.build_opener(_HTTP(rq), _HTTPS(rq), _Redirect(rq))
    try:
        return opener.open(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", **(headers or {})}),
                           timeout=TIMEOUT)
    except urllib.error.HTTPError as e:
        e.close()
        raise Error("HTTP %d" % e.code)
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
        raise (Unreachable if unreachable(e) else Error)(str(getattr(e, "reason", e)) or type(e).__name__)


def unreachable(e):
    """Whether a failure is the network's: the name not found, no route, the connection refused or timed out. Not a
    certificate refused, a connection reset or a broken reply: those are the server's, and its feed's error."""
    r = getattr(e, "reason", e)
    if isinstance(r, ssl.SSLError):
        return False
    if isinstance(r, (socket.gaierror, TimeoutError, ConnectionRefusedError)):
        return True
    return isinstance(r, OSError) and r.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN)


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
