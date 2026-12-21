"""The Hub's requests (~/Projects/nightdrive-hub/docs/protocol.md), as a small client on the standard library.

One connection is kept for a whole sync (the Hub speaks HTTP/1.1): over Tailscale each new one is a TLS handshake.
A connection the Hub or a proxy closed meanwhile is opened again once. Errors come in three kinds the sync treats
differently:
- Offline: the Hub can't be reached (no network, the Hub machine asleep, the Hub stopped behind tailscale serve).
  Normal for a laptop: the changes wait.
- ServerChanged: another Hub answers at the URL than the one this computer joined (protocol.md › Info).
- HubError: the Hub answered with an error; `code` is the protocol's (`bad_name`, `path_clash`…).
"""
import hashlib
import http.client
import io
import json
import re
import socket
import ssl
from urllib.parse import quote, urlsplit

TIMEOUT = 30        # seconds a send or a read may wait: a big file goes in pieces, read as it comes (transfer.py)
# The most a connection's kernel send buffer holds (Linux doubles it). The last write of a body returns once its bytes
# are in that buffer, and the answer's one TIMEOUT then covers sending them: left to grow (tcp_wmem, 4 MiB), the tail
# of an upload would need ~1.1 Mbit/s up. 1 MiB lets a 0.6 Mbit/s uplink finish in time and still fills a fast one (#4677)
SEND_BUFFER = 1024 * 1024
PROTOCOL = 1
# A proxy's answers when the server behind it is down: tailscale serve answers 502 while the Hub is stopped
GATEWAY_DOWN = (502, 503, 504)
# A file's hash as the protocol has it (protocol.md › Terms). The client names partial files by it and compares it, so
# anything else from the Hub ("../../.bashrc") is refused before it reaches a path (#4347)
HASH = re.compile(r"[0-9a-f]{64}")
DIGITS = re.compile(r"[0-9]+")      # a Content-Length: str.isdigit() takes "²" too, which int() refuses
# The most an answer read into memory may be: a whole write's limit (protocol.md › Write a file), so a read of a file
# the sync holds in memory, and far more than any JSON answer. A hostile or broken Hub's longer one (a Content-Length
# of gigabytes, or a body without end) is refused, not read until memory runs out (#5622)
MAX_BODY = 64 << 20


class Offline(Exception):
    pass


class ServerChanged(Exception):
    pass


class HubError(Exception):
    def __init__(self, status, code, message):
        super().__init__("%s (%d %s)" % (message, status, code))
        self.status, self.code = status, code


def protocol_error(message):
    """An answer the protocol doesn't allow (a hostile or broken Hub): the sync stops, nothing is written."""
    return HubError(200, "protocol", message)


def answer(data):
    """An answer's JSON object. Anything else (a proxy's page, half an answer) is an error like the Hub's others."""
    try:
        d = json.loads(data or b"{}")
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise protocol_error("Not a Hub's answer")
    return d


def checked_hash(h):
    if not isinstance(h, str) or not HASH.fullmatch(h):
        raise protocol_error("The Hub sent %.80r as a hash" % (h,))
    return h


def checked_changes(changes):
    """A changes page's rows, each with a path and, unless deleted, a hash of the protocol's form."""
    for c in changes:
        if not isinstance(c, dict) or not isinstance(c.get("path"), str) or not isinstance(c.get("version"), int):
            raise protocol_error("The Hub sent a change without a path or version")
        if not c.get("deleted"):
            checked_hash(c.get("hash"))
        if c.get("replaced_lost") is not None:
            checked_hash(c["replaced_lost"])
    return changes


def checked_listed(change, state):
    """The state a read gave of a listed change (not deleted since): its version can't be older than the list's, and
    the same version has the same content. A read with another hash at the listed version would be agreed as that
    version and its content pushed back as this computer's edit (#5622): the Hub's error, nothing agreed. A newer
    version is a write since the list was made, its own hash checked with its body."""
    if state.version < change["version"] or (state.version == change["version"] and state.hash != change["hash"]):
        raise protocol_error("The Hub's %s isn't the version or content it listed" % change["path"])
    return state


class State:
    """A file's state on the Hub as a read or a 409 gives it: version 0 = no such file. `damaged`: a 409's version
    whose content the Hub has lost (Hub-Damaged, #4916): no body, nothing to merge with."""

    def __init__(self, version, hash_=None, deleted=False, body=b"", damaged=False):
        self.version, self.hash, self.deleted, self.body = version, hash_, deleted, body
        self.damaged = damaged

    @classmethod
    def from_answer(cls, headers, body):
        h = headers.get("Hub-Hash")
        return cls(int(headers.get("Hub-Version") or 0), None if h is None else checked_hash(h),
                   headers.get("Hub-Deleted") == "1", body, headers.get("Hub-Damaged") == "1")

    def verified(self):
        """Itself, once its content is what its hash says: a file's content with its state (a read, a write's 409),
        which the sync writes into the app's folder."""
        if not (self.deleted or self.version == 0 or self.damaged) and \
                (self.hash is None or hashlib.sha256(self.body).hexdigest() != self.hash):
            raise protocol_error("The Hub's content doesn't match its hash")
        return self


class UploadGone(Exception):
    """The Hub doesn't know the upload (finished, or gone after a week unfinished): start it again."""


class Conflict(Exception):
    """A 409: the write or deletion's base wasn't the Hub's version. `state` is the Hub's file now."""

    def __init__(self, state):
        super().__init__("conflict")
        self.state = state


def file_url(collection, path, kind="files"):
    # Segment by segment, as protocol.md › Requests says: a "/" in a name can't occur, every other character is
    # escaped, so "My note.md" and "#1.ics" reach the Hub as they are
    return "/v1/c/%s/%s/%s" % (quote(collection, safe=""), kind, "/".join(quote(s, safe="") for s in path.split("/")))


class _SmallSendBuffer:
    """A connection whose send buffer stays at SEND_BUFFER, so an upload's tail can cross in the answer's timeout."""
    def connect(self):
        super().connect()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SEND_BUFFER)


class _HTTP(_SmallSendBuffer, http.client.HTTPConnection):
    pass


class _HTTPS(_SmallSendBuffer, http.client.HTTPSConnection):
    pass


class Client:
    def __init__(self, url, server=None, timeout=TIMEOUT):
        u = urlsplit(url.rstrip("/"))
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError("A Hub's address is http(s)://HOST[:PORT], e.g. https://hub.tailnet.ts.net")
        self.scheme, self.host, self.port, self.prefix = u.scheme, u.hostname, u.port, u.path
        self.server = server        # the id every answer must carry; None until info() has told it
        self.timeout = timeout      # longer than its wait for a waiting changes request (live.py)
        self.conn = None
        self.chunk = None           # info() tells whether the Hub takes uploads in pieces

    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    def _connect(self):
        if self.scheme == "https":
            return _HTTPS(self.host, self.port, timeout=self.timeout, context=ssl.create_default_context())
        return _HTTP(self.host, self.port, timeout=self.timeout)

    def request(self, method, url, body=None, headers=None):
        """(status, headers, body). Opens the connection again once when a kept one has gone stale."""
        status, hdrs, resp = self.open(method, url, body, headers)
        length = hdrs.get("Content-Length")
        if length is not None and (not DIGITS.fullmatch(length) or int(length) > MAX_BODY):
            self.close()        # its body left unread: the connection is no use for the next request
            raise protocol_error("The Hub's answer is over %d MiB (%.20s bytes)" % (MAX_BODY >> 20, length))
        try:
            data = resp.read(MAX_BODY + 1)      # no Content-Length (read to the end): never more than the cap
        except (OSError, http.client.HTTPException) as e:
            self.close()
            raise Offline("The answer from the Hub broke off: %s" % e)
        if len(data) > MAX_BODY:
            self.close()
            raise protocol_error("The Hub's answer is over %d MiB" % (MAX_BODY >> 20))
        if length is not None and len(data) != int(length):
            # read(n) returns what came when the connection ends early, where read() raised IncompleteRead
            self.close()
            raise Offline("The answer from the Hub broke off (%d of %s bytes)" % (len(data), length))
        if hdrs.get("Connection", "").lower() == "close":
            self.close()
        return status, hdrs, data

    def open(self, method, url, body=None, headers=None):
        """(status, headers, response) with the body not read yet, for a big file read as it comes (transfer.py):
        the caller reads it all, or closes the client."""
        for attempt in (0, 1):
            if self.conn is None:
                self.conn = self._connect()
            try:
                if hasattr(body, "seek"):
                    body.seek(0)        # sent again on a fresh connection: from its start
                self.conn.request(method, self.prefix + url, body=body, headers=headers or {})
                resp = self.conn.getresponse()
                hdrs = {k.title(): v for k, v in resp.getheaders()}
                break
            except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError,
                    http.client.CannotSendRequest) as e:
                self.close()
                if attempt:
                    raise Offline("The Hub closed the connection: %s" % e)
            except (OSError, http.client.HTTPException) as e:
                # Refused, no route, a name that doesn't resolve, a timeout, a TLS failure: all "can't reach it now"
                self.close()
                raise Offline("Can't reach the Hub at %s: %s" % (self.host, e))
        server = hdrs.get("Hub-Server")
        if resp.status in GATEWAY_DOWN and not server:
            # Every answer of a Hub's has Hub-Server, so this one is the proxy's: the Hub is down, not broken
            self.close()
            raise Offline("The Hub at %s isn't running (%d from the proxy in front of it)" % (self.host, resp.status))
        if self.server and server and server != self.server:
            self.close()
            raise ServerChanged("Another Hub answers at this address (%s, not %s)" % (server, self.server))
        return resp.status, hdrs, resp

    def _json(self, method, url, body=None, headers=None, ok=(200,)):
        status, hdrs, data = self.request(method, url, body, headers)
        if status in ok:
            return answer(data)
        raise self._error(status, data)

    @staticmethod
    def _error(status, data):
        try:
            d = json.loads(data)
            return HubError(status, d.get("error", "?"), d.get("message", ""))
        except (ValueError, AttributeError):        # no JSON, or no object
            return HubError(status, "?", "Not a Hub's answer")

    # The requests

    def info(self):
        d = self._json("GET", "/v1/info")
        if d.get("protocol") != PROTOCOL or not d.get("server"):
            raise HubError(200, "protocol", "Not a Nightdrive Hub of protocol %d" % PROTOCOL)
        # The most it takes in one piece of an upload, or None: a Hub from before big files (protocol.md › Big files)
        self.chunk = (d.get("uploads") or {}).get("chunk")
        return d

    def collections(self):
        """{collection: its newest version} of the collections the Hub has."""
        return {c["name"]: c["version"] for c in self._json("GET", "/v1/collections")["collections"]}

    def changes(self, collection, since, damaged=None):
        """Every change after `since`, page by page: yields (changes, cursor) per page. `damaged`, a dict, gets the
        Hub's live files whose content it lost ({path: {"path", "version", "hash", "size"}}, protocol.md › Changes):
        each answer lists them all, whatever `since`."""
        while True:
            d = self._json("GET", "/v1/c/%s/changes?since=%d" % (quote(collection, safe=""), since))
            if damaged is not None:
                for c in checked_changes(d.get("damaged") or []):
                    damaged[c["path"]] = c
            yield checked_changes(d["changes"]), d["cursor"]
            since = d["cursor"]
            if not d.get("more"):
                return

    def wait_changes(self, collection, since, wait):
        """One page of changes after `since`, the Hub holding the request up to `wait` seconds until there are some
        (protocol.md › Changes, wait): {"changes", "cursor", "more"}. A Hub from before wait answers at once."""
        d = self._json("GET", "/v1/c/%s/changes?since=%d&wait=%d" % (quote(collection, safe=""), since, wait))
        checked_changes(d.get("changes") or [])
        return d

    def get(self, collection, path):
        """State of a file with its content; version 0 when the Hub never had it."""
        status, hdrs, data = self.request("GET", file_url(collection, path))
        if status in (200, 410):
            return State.from_answer(hdrs, data).verified()
        if status == 404:
            return State(0)
        raise self._error(status, data)

    def put(self, collection, path, body, base, hash_):
        """{"version", "hash", "changed"}; Conflict with the Hub's state on 409."""
        # As in upload_piece: a file-like body goes out in small writes, each with a timeout of its own. Sent as
        # bytes, a file just under transfer.BIG (16 MiB) would have to go in TIMEOUT seconds in all, never on a slow
        # uplink, and its Offline would stop the rest of the sync behind it (#4677)
        status, hdrs, data = self.request("PUT", "%s?base=%d" % (file_url(collection, path), base),
                                          io.BytesIO(body), {"Hub-Hash": hash_, "Content-Length": str(len(body)),
                                                             "Content-Type": "application/octet-stream"})
        if status == 409:
            raise Conflict(State.from_answer(hdrs, data).verified())
        if status != 200:
            raise self._error(status, data)
        return answer(data)

    def delete(self, collection, path, base):
        """{"version", "changed"}; Conflict on 409; None when the Hub has no such file (404)."""
        status, hdrs, data = self.request("DELETE", "%s?base=%d" % (file_url(collection, path), base))
        if status == 409:
            raise Conflict(State.from_answer(hdrs, data).verified())
        if status == 404:
            return None
        if status != 200:
            raise self._error(status, data)
        return answer(data)

    # Big files in pieces (protocol.md › Big files); transfer.py puts them together

    def upload_start(self, collection, path, hash_, size):
        """{"upload", "received", "size", "chunk"}: a new upload, or the unfinished one of this path and hash."""
        return self._json("POST", file_url(collection, path, "uploads"), b"",
                          {"Hub-Hash": hash_, "Hub-Size": str(size)})

    def upload_piece(self, upload, offset, data):
        """The bytes the Hub has of the upload after this piece; on 409 (offset) the bytes it had, to go on from.
        UploadGone when the Hub doesn't know the upload (finished, or gone after a week)."""
        # A file-like body goes out in small writes, each with the timeout of its own: sent as bytes, a piece of
        # 8 MiB would have to go in TIMEOUT seconds in all, too short for a slow uplink
        status, hdrs, data = self.request("PUT", "/v1/uploads/%s?offset=%d" % (quote(upload, safe=""), offset),
                                          io.BytesIO(data), {"Content-Length": str(len(data)),
                                                             "Content-Type": "application/octet-stream"})
        if status in (200, 409):
            d = answer(data)
            if "received" in d:
                return d["received"]
        if status == 404:
            raise UploadGone(upload)
        raise self._error(status, data)

    def upload_commit(self, upload, base):
        """As put(): {"version", "hash", "changed"}, or Conflict with the Hub's state (headers only: no content)."""
        status, hdrs, data = self.request("POST", "/v1/uploads/%s/commit?base=%d" % (quote(upload, safe=""), base),
                                          b"")
        if status == 409:
            raise Conflict(State.from_answer(hdrs, b""))
        if status == 404:
            raise UploadGone(upload)
        if status != 200:
            raise self._error(status, data)
        return answer(data)

    def open_read(self, collection, path, offset=0):
        """(status, headers, response) of a read from byte `offset` on (Range), its body to read as it comes."""
        headers = {"Range": "bytes=%d-" % offset} if offset else {}
        return self.open("GET", file_url(collection, path), None, headers)
