"""An episode's address read for ffmpeg (play.py, #5740): a web server on 127.0.0.1 for the one player beside it, which asks
the podcast's server for the same piece through the guarded HTTP (web.stream). So an address in a feed can't make ffmpeg read
this machine or the local network, by a redirect or a changing name either.

It also goes on from where it was when the server lets go, as many do of a listener who reads at the speed of speech, and
knows whether the file was read to its end (`whole`): ffmpeg ends the same way when it was cut off, and half an episode
must not count as heard."""
import http.client
import http.server
import re
import secrets
import threading
import time

import media
import store

PIECE = 64 * 1024
WAITS = (0, 1, 2, 4, 8, 8)      # s before each new try after a break


class Relay:
    def __init__(self, ep, url):
        self.ep, self.url, self.final = ep, url, ""     # final: where its redirects led, the same file for each piece
        self.whole, self.error, self.turn, me = False, "", 0, self
        self.path = "/" + secrets.token_urlsafe(24)     # another program on this machine can't guess it

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == me.path:
                    me.serve(self)
                else:
                    self.send_error(404)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.address = "http://127.0.0.1:%d%s" % (self.server.server_address[1], self.path)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def open(self, at):
        """(the reply from byte at on, the file's size or 0, whether the server gives pieces)"""
        headers = {"Range": "bytes=%d-" % at}
        try:
            r = media.reply(self.ep, self.final or self.url, headers)
        except store.Error:
            if not self.final:
                raise
            self.final = ""         # a signed address runs out: the feed's own again
            r = media.reply(self.ep, self.url, headers)
        self.final = r.geturl()
        m = re.match(r"bytes (\d+)-\d*/(\d+|\*)", r.headers.get("Content-Range") or "") if r.status == 206 else None
        if m and int(m.group(1)) == at:
            return r, int(m.group(2)) if m.group(2) != "*" else 0, True
        for left in range(at, 0, -PIECE):       # it gives only the whole file: up to at is read and dropped
            r.read(min(PIECE, left))
        return r, int(r.headers.get("Content-Length") or 0), False

    def serve(self, h):
        m = re.match(r"bytes=(\d+)-(\d*)$", h.headers.get("Range") or "")
        at, last = (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
        # whole is the last piece's alone: ffmpeg looks at a file's end first (an MP4's index, an MP3's tag)
        self.whole, self.error, self.turn = False, "", self.turn + 1
        try:
            r, size, pieces = self.open(at)
        except store.Error as e:
            self.error = str(e)
            return h.send_error(502)
        end = min(last + 1, size) if last and size else size
        h.send_response(206 if m and size else 200)
        h.send_header("Content-Type", r.headers.get("Content-Type") or "application/octet-stream")
        if pieces:
            h.send_header("Accept-Ranges", "bytes")
        if size:
            h.send_header("Content-Length", str(end - at))
            if m:
                h.send_header("Content-Range", "bytes %d-%d/%d" % (at, end - 1, size))
        h.end_headers()
        self.pump(h, r, at, end, self.turn)

    def pump(self, h, r, at, end, turn):
        """The bytes from at to end (0: until the server ends), through as many replies as it takes."""
        fails = 0
        while True:
            try:
                data = r.read(min(PIECE, end - at) if end else PIECE)
            except (OSError, http.client.HTTPException):
                data = None
            if data:
                fails = 0
                at += len(data)
                try:
                    h.wfile.write(data)
                except OSError:         # ffmpeg went elsewhere in the file, or ended
                    return r.close()
            elif data == b"" and not end or end and at >= end:
                self.whole = turn == self.turn
                return r.close()
            else:
                r.close()
                while True:
                    if fails == len(WAITS):
                        return
                    time.sleep(WAITS[fails])
                    fails += 1
                    try:
                        r = self.open(at)[0]
                        self.error = ""
                        break
                    except store.Error as e:
                        self.error = str(e)
