"""Nightdrive's own Sleep saves the sessions' snapshot before it asks logind to sleep (#6081): once logind tells of the
sleep, NetworkManager has the network down already (sleepwatch.py).

A Unix socket in the user's runtime folder that only this user's processes may use, as the dictation key's
(mic_socket.py): whoever connects gets one line once the snapshot is on the Hub, or at once when it can't get there.
hypr/scripts/power connects, waits SAVE_S at most and sleeps whatever the answer.
"""
import os
import socketserver
import threading

import access

SOCKET = os.path.join(access.RUNTIME, "nightdrive", "companion-sleep.sock")


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        answer = self.server.save()
        try:
            self.wfile.write((answer + "\n").encode())
        except OSError:         # it slept without waiting longer
            pass


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def verify_request(self, request, client_address):
        return access.peer_uid(request) == os.getuid()


def serve(save, path=SOCKET):
    """save(): writes the snapshot and says in a word how it went. Listens in a thread of its own, for the server's
    lifetime."""
    try:
        os.unlink(path)       # a server that died leaves it behind
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    old = os.umask(0o177)
    try:
        srv = _Server(path, _Handler)
    finally:
        os.umask(old)
    srv.save = save
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
