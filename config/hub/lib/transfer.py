"""Big files to and from the Hub without holding them in memory, and going on where a break left them (#3400).

A recording is hundreds of megabytes: one request for it may take minutes, and a laptop closing its lid would start
it over every time. So (protocol.md › Big files):

- upload(): sent in pieces of PIECE bytes. The Hub keeps an unfinished upload and finds it again by its path and hash,
  so the next sync after a break asks it for the bytes it has and sends only the rest; this computer keeps nothing.
  A Hub from before uploads (its Info without `uploads`) gets a file up to WHOLE_MAX as one write, and a bigger one
  stays here, said in the status (`too_large`), until the Hub is updated.
- download(): read as it comes into a partial file in the state folder (state_dir/partial/<collection>/<hash>), which
  the next sync goes on with (Range: bytes=K-) when the Hub's content is still the same. A Hub that answers the whole
  file instead (one from before Range) starts it over. The hash is checked before the file is put in place.

The sync (sync_big.py) takes this way for a file over BIG and the usual one, in memory, for the rest.
"""
import os
import time

import client as hubclient
import manifest as mf
import settings

# Bytes: a file over this goes in pieces and is read as it comes. A test sets it small (NIGHTDRIVE_HUB_BIG)
BIG = int(os.environ.get("NIGHTDRIVE_HUB_BIG") or 16 << 20)
WHOLE_MAX = 64 << 20        # the most a Hub takes in one write (protocol.md › Write a file)
PIECE = 8 << 20             # the most sent in one piece; the Hub's own `chunk` when that is less
READ = 1 << 16
PARTIAL_DAYS = 7            # a partial download not gone on with in a week is dropped (the Hub's uploads too)
REWINDS = 3                 # times an upload may go back to an earlier byte the Hub says it has (its 409 offset)


class Changed(Exception):
    """The file changed while it was being sent: the next sync sends it as it is then."""


def partial_dir(collection):
    return settings.state_dir() / "partial" / collection


def upload(hub, collection, path, full, base, hash_):
    """Sends the file at `full` as `path` on `base`; answers as hub.put does (Conflict on 409, its state without
    content). Changed when the file isn't `hash_` any more."""
    size = os.path.getsize(full)
    if not hub.chunk:
        if size > WHOLE_MAX:
            raise hubclient.HubError(413, "too_large", "Over 64 MiB: the Hub takes it once it is updated (uploads)")
        with open(full, "rb") as f:
            data = f.read()
        if mf.data_hash(data) != hash_:
            raise Changed(path)
        return hub.put(collection, path, data, base, hash_)
    for _ in range(2):
        try:
            return _upload(hub, collection, path, full, base, hash_, size)
        except hubclient.UploadGone:
            continue        # gone meanwhile (a week unfinished): once more from the start
    raise hubclient.HubError(404, "not_found", "The Hub lost the upload twice")


def _upload(hub, collection, path, full, base, hash_, size):
    up = hub.upload_start(collection, path, hash_, size)
    piece = max(1, min(PIECE, up.get("chunk") or PIECE, hub.chunk))
    received = _received(up.get("received"), size)
    rewinds = 0
    with open(full, "rb") as f:
        while received < size:
            f.seek(received)
            data = f.read(min(piece, size - received))
            if not data:
                raise Changed(path)     # shorter than it was: changed since the scan
            sent = received
            received = _received(hub.upload_piece(up["upload"], sent, data), size)
            if received != sent + len(data):
                # Not the end of the piece sent: a 409 telling the bytes the Hub has. Gone on from there a few times;
                # a Hub that kept answering so (going back, or a byte forward per piece) would have this loop for
                # ever (#5622)
                rewinds += 1
                if rewinds > REWINDS:
                    raise hubclient.protocol_error("The Hub's upload of %s doesn't go forward" % path)
    try:
        return hub.upload_commit(up["upload"], base)
    except hubclient.HubError as e:
        if e.status == 400 and e.code == "bad_request":
            # The bytes the Hub has aren't hash_ (the file changed while it was sent): the Hub dropped the upload
            raise Changed(path)
        raise       # path_clash and the rest: the sync says it in the status, not tried as a change (#4685)


def _received(n, size):
    """The Hub's `received`, which must be a byte of the file: past its size or not a count, the protocol has none."""
    if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= size:
        raise hubclient.protocol_error("The Hub says it has %.40r bytes of an upload of %d" % (n, size))
    return n


def download(hub, collection, path, expect, size=None):
    """Reads path into its partial file, going on from what an earlier sync got of the same content. Returns (State
    without body, partial file's path); the file is the Hub's content now, checked against its hash. State version 0
    or deleted: nothing there any more (no file). size: the listed size of content `expect`, which a read of that
    content may not go past (a Hub's body without end would fill the disk, #5622)."""
    folder = partial_dir(collection)
    folder.mkdir(parents=True, exist_ok=True)
    part = _partial(folder, expect)
    for _ in range(2):
        have = part.stat().st_size if part.exists() else 0
        status, hdrs, resp = hub.open_read(collection, path, have)
        st = hubclient.State.from_answer(hdrs, b"")
        if status in (404, 410) or (status == 416 and not have):
            _drain(hub, resp)
            return (hubclient.State(0) if status == 404 else st), None
        if status == 416 or (status == 206 and st.hash != expect):
            # The partial file is longer than the Hub's, or of another content: from the start
            _drain(hub, resp)
            part.unlink(missing_ok=True)
            continue
        if status not in (200, 206):
            data = resp.read()
            raise hub._error(status, data)
        if st.hash != expect:
            part = _partial(folder, st.hash)    # changed since the list: the Hub's content now, under its own name
        if hdrs.get("Content-Length") is None:
            # Read to the connection's end, it could be without end and fill the disk: the protocol's every body has
            # one (protocol.md › Requests). With one, http.client reads no further (#5622)
            hub.close()     # its body left unread: no use for the next request
            raise hubclient.protocol_error("The Hub's read of %s has no Content-Length" % path)
        limit = size if size is not None and st.hash == expect else None
        try:
            _receive(hub, resp, part, append=status == 206, limit=limit)
        except hubclient.HubError:
            part.unlink(missing_ok=True)
            raise
        if mf.file_hash(part) != st.hash:
            part.unlink(missing_ok=True)
            # This file's trouble, not the Hub's being away: it waits and the rest goes on (trouble.py)
            raise OSError("came in damaged: it is fetched again next time")
        return st, part
    raise hubclient.HubError(416, "range", "The Hub refused the rest of %s twice" % path)


def _partial(folder, hash_):
    """The partial file of content hash_: named by the hash, which must be one (a Hub's "../../.bashrc" would have
    a 206 append to that file), and checked to be in the partial folder (#4347)."""
    part = folder / hubclient.checked_hash(hash_)
    real = os.path.realpath(folder)
    if os.path.dirname(os.path.realpath(part)) != real:
        raise hubclient.protocol_error("A partial file outside its folder: %s" % part)
    return part


def _receive(hub, resp, part, append, limit=None):
    with open(part, "ab" if append else "wb") as f:
        try:
            while True:
                data = resp.read(READ)
                if not data:
                    break
                f.write(data)
                if limit is not None and f.tell() > limit:
                    hub.close()     # the rest left unread
                    raise hubclient.protocol_error("The Hub sent more of %s than its size" % part.name)
        except (OSError, hubclient.http.client.HTTPException) as e:
            hub.close()     # the connection is half way through an answer: no use for the next request
            raise hubclient.Offline("The download broke off (%d bytes kept, the next sync goes on): %s"
                                    % (f.tell(), e))
    if resp.length:         # http.client counts down what Content-Length promised: left over means it broke off
        hub.close()
        raise hubclient.Offline("The download broke off: the next sync goes on")


def _drain(hub, resp):
    try:
        resp.read()
    except (OSError, hubclient.http.client.HTTPException):
        hub.close()


def tidy(collection, days=PARTIAL_DAYS):
    """Drops partial downloads no sync has gone on with for `days`: their content is long gone from the Hub's list."""
    folder = partial_dir(collection)
    if not folder.is_dir():
        return
    old = time.time() - days * 86400
    for p in folder.iterdir():
        try:
            if p.stat().st_mtime < old:
                p.unlink()
        except OSError:
            pass
