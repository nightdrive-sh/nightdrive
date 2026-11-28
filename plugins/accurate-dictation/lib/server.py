"""server.py: Accurate Dictation's server (nightdrive-accurate-dictation.service, README.md). Voxtype runs the plugin's
whisper-cli for each dictation, which sends the recording here over a unix socket:

  POST /transcribe   body: the WAV. Answers whisper-cli's own JSON ({"transcription": [{"text": …}]}, what Voxtype
                     reads) with route (parakeet, whisper, parakeet-fallback) and the seconds each model took; 503 when
                     no text is fit to type, and whisper-cli then falls back to Voxtype's int8 Parakeet.
  POST /hold         a dictation has started (`dictate start`): no idle shutdown while it is recording.
  POST /release      its key is up (`dictate stop`): the idle time counts from now, even if Voxtype sends nothing.
  GET /status        {"parakeet": true, "whisper": bool}: whether whisper-server answers.

Parakeet and Whisper hear the dictation side by side, so a Finnish one takes about Whisper's own time (~1.3 s) and an
English one Parakeet's (~0.5 s): its answer doesn't wait for Whisper. The words are never logged, only the route and
times.

The models (~4.5 GB of memory) are loaded only around dictation: `dictate start` starts this server when the key goes
down, so they load (~1 s) while you speak, and it exits IDLE_SECS after the last dictation, whisper-server with it
(BindsTo=). The socket appears once both models are ready: whisper-cli waits for it, so a short dictation isn't typed
by the fallback just because it ended before they were loaded."""

import concurrent.futures
import http.server
import json
import os
import signal
import socketserver
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import route  # noqa: E402
import whisper  # noqa: E402
from parakeet import Parakeet  # noqa: E402

# Whisper on the GPU takes ~0.2 s per second of speech; a minute (Voxtype's longest) ~12 s. Longer than this, and
# Parakeet's text (or the int8 fallback) is typed instead.
WHISPER_TIMEOUT = 20
MAX_BODY = 8 * 1024 * 1024   # a minute of 16 kHz mono is ~2 MB
# Unloaded this long after the last dictation: dictations close together (a sentence, a pause, the next) don't each
# load the models again, and the memory is free soon after
IDLE_SECS = 30
HOLD_SECS = 65     # a recording's longest: Voxtype's max_duration_secs (60) and a margin
WHISPER_WAIT = 5   # at start, how long the socket waits for whisper-server's model before opening without it


def socket_path():
    run = os.environ.get("XDG_RUNTIME_DIR")
    if not run:
        sys.exit("No XDG_RUNTIME_DIR")
    return os.environ.get("NIGHTDRIVE_DICTATION_SOCK") or f"{run}/nightdrive/dictation.sock"


class Idle:
    """When the last request ended, how many are going on, and whether a dictation is recording (hold): the server
    shuts down after IDLE_SECS of none of them. It starts held: what starts it is a dictation that has just begun."""

    def __init__(self):
        self.lock = threading.Lock()
        self.busy = 0
        self.last = time.monotonic()
        self.held_until = self.last + HOLD_SECS

    def hold(self):
        with self.lock:
            self.held_until = time.monotonic() + HOLD_SECS

    def release(self):
        with self.lock:
            self.held_until = min(self.held_until, time.monotonic())

    def __enter__(self):
        with self.lock:
            self.busy += 1

    def __exit__(self, *_):
        with self.lock:
            self.busy -= 1
            self.last = self.held_until = time.monotonic()   # its recording has ended: no hold left

    def idle_for(self):
        with self.lock:
            now = time.monotonic()
            return 0 if self.busy or now < self.held_until else now - max(self.last, self.held_until)

    def watch(self, server):
        while self.idle_for() < IDLE_SECS:
            time.sleep(1)
        print(f"idle for {IDLE_SECS}s: unloading", file=sys.stderr, flush=True)
        server.shutdown()


class Handler(http.server.BaseHTTPRequestHandler):
    parakeet = None
    pool = None
    idle = Idle()

    def _send(self, status, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/status":
            return self._send(404, {"error": "not found"})
        self._send(200, {"parakeet": True, "whisper": whisper.ready()})

    def do_POST(self):
        if self.path in ("/hold", "/release"):
            if self.path == "/hold":
                self.idle.hold()
            else:
                self.idle.release()
            return self._send(200, {"ok": True})
        with self.idle:
            self._post()

    def _post(self):
        if self.path != "/transcribe":
            return self._send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= MAX_BODY:
            return self._send(400, {"error": "a WAV body is needed"})
        wav = self.rfile.read(n)
        t0 = time.monotonic()
        timed = {}

        def ask_whisper():
            s = time.monotonic()
            text = whisper.transcribe(wav, WHISPER_TIMEOUT)
            timed["whisper"] = round(time.monotonic() - s, 2)
            return text

        future = self.pool.submit(ask_whisper)
        try:
            p_text = self.parakeet.transcribe(wav)
        except Exception as e:   # a bad WAV, or the model failed: whisper-cli falls back
            print(f"parakeet failed: {e}", file=sys.stderr, flush=True)
            return self._send(503, {"error": "parakeet failed"})
        timed["parakeet"] = round(time.monotonic() - t0, 2)
        w_text = None
        if route.needs_whisper(p_text):
            try:
                w_text = future.result(timeout=WHISPER_TIMEOUT + 1)
            except concurrent.futures.TimeoutError:
                w_text = None
        text, via = route.choose(p_text, w_text)
        secs = round(time.monotonic() - t0, 2)
        print(f"{via} {secs}s (parakeet {timed['parakeet']}s, whisper {timed.get('whisper', '-')}s)",
              file=sys.stderr, flush=True)
        if text is None:
            return self._send(503, {"error": "no text fit to type", "route": via})
        self._send(200, {"transcription": [{"text": text}], "route": via, "secs": secs, **{f"{k}_secs": v
                                                                                          for k, v in timed.items()}})

    def log_message(self, *args):
        pass   # one line per dictation above, never the request line


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main():
    path = socket_path()
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    t = time.monotonic()
    Handler.parakeet = Parakeet()
    # whisper-server takes one at a time anyway; more threads only keep a stale request (an English dictation's, whose
    # Whisper text isn't needed) from holding a new one back in this pool
    Handler.pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    print(f"parakeet loaded in {time.monotonic() - t:.1f}s", file=sys.stderr, flush=True)
    # whisper-server loads in ~0.5 s, started beside this one; a dictation sent before it is ready would get
    # Parakeet's Finnish
    while not whisper.ready() and time.monotonic() - t < WHISPER_WAIT:
        time.sleep(0.05)
    print(f"ready in {time.monotonic() - t:.1f}s (whisper {'up' if whisper.ready() else 'not up'})",
          file=sys.stderr, flush=True)
    if os.path.exists(path):
        os.unlink(path)
    old = os.umask(0o077)   # the socket is the user's own
    server = Server(path, Handler)
    os.umask(old)
    print(f"listening on {path}", file=sys.stderr, flush=True)
    # systemd stops it with SIGTERM, which would skip the finally below and leave the socket: whisper-cli would then
    # find a socket nobody listens on (it falls back, but a new server must not look ready before it is)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    Handler.idle = Idle()   # counted from now: loading isn't idle time
    threading.Thread(target=Handler.idle.watch, args=(server,), daemon=True).start()
    try:
        server.serve_forever()
    finally:
        os.unlink(path)


if __name__ == "__main__":
    main()
