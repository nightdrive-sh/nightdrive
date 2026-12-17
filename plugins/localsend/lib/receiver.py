"""The receiver (localsend run, the service): answers the multicast discovery and takes sends over HTTPS (server.py).
A send needs the code shown on the screen (codes.py); files go to Downloads, a text shows in a notification."""
import hashlib
import json
import os
import re
import secrets
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.request

import received_signal
from codes import Codes
from common import (GROUP, PORT, certificate, clean, client_context, close_notification, follow, human, info, notify,
                    port_of, remember)

SESSION_IDLE = 300           # seconds without an upload before a session is dropped (the sender went away)
REJOIN = 30                  # seconds between multicast re-joins: a Wi-Fi reconnect drops the membership
ANNOUNCE_EVERY = 600         # seconds between own announcements (also sent at start)
EXPIRE_EVERY = 30            # seconds between checks for an idle session, so its Receiving notification goes in time
TEXT_MAX = 64 * 1024         # bytes of a text copied (UTF-8): stdin has no limit, but a text this long is a mistake
PREVIEW_MAX = 200            # characters of a text shown in the notification (its body is visible to every local user)
UMASK = os.umask(0)          # read once at import (single-threaded then): a received file gets the usual mode, not
os.umask(UMASK)              # mkstemp's 0600


class TooBig(ValueError):
    """An upload longer than the size its prepare-upload gave (server.py answers 413)."""


def downloads():
    try:
        d = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        d = ""
    return d if d and d != os.path.expanduser("~") else os.path.expanduser("~/Downloads")


def safe_path(root, name):
    """A file name from the sender inside root: a folder send has subfolders ("dir/file"), never "..", never absolute."""
    parts = [re.sub(r'[\x00-\x1f]', "", p).strip() for p in name.replace("\\", "/").split("/")]
    parts = [p for p in parts if p and p not in (".", "..")] or ["file"]
    return os.path.join(root, *parts)


def place(tmp, path):
    """Moves the finished upload tmp to path, or "name (2).ext" when something took that name meanwhile: never over an
    existing file (a hard link fails when the name exists; a file system without them gets a checked rename)."""
    while True:
        path = unique(path, ())
        try:
            os.link(tmp, path)
        except FileExistsError:
            continue
        except OSError:
            os.rename(tmp, path)
            return path
        os.remove(tmp)
        return path


def unique(path, taken):
    """path, or "name (2).ext" when it exists or another file of this send already has it."""
    base, ext = os.path.splitext(path)
    n = 1
    while os.path.lexists(path) or path in taken:   # lexists: a broken link is a name taken too
        n += 1
        path = f"{base} ({n}){ext}"
    return path


def size_of(f):
    """A file's size as the sender gave it, or None when it isn't a whole number ≥ 0."""
    try:
        n = int(f.get("size") or 0)
    except (TypeError, ValueError, OverflowError):   # OverflowError: 1e999 is JSON's infinity
        return None
    return n if n >= 0 else None


class Session:
    def __init__(self, sender, ip, files):
        self.id = secrets.token_hex(8)
        self.sender, self.ip = sender, ip
        self.files = files          # id → {"token", "path", "size", "sha256", "done"}
        self.touched = time.monotonic()
        self.nid = ""               # the Receiving notification

    def finished(self):
        return all(f["done"] for f in self.files.values())


class Receiver:
    def __init__(self):
        self.cert, self.key, self.fingerprint = certificate()
        self.dest = downloads()
        self.lock = threading.Lock()
        self.session = None     # the one transfer at a time (LocalSend's 409 for another)
        self.codes = Codes()

    # --- Discovery ---------------------------------------------------------------------------------------------
    def multicast(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        s.bind(("", PORT))
        mreq = struct.pack("4s4s", socket.inet_aton(GROUP), socket.inet_aton("0.0.0.0"))
        last = 0.0
        while True:
            # Re-join every round: after a Wi-Fi reconnect the old membership is gone (dropping a missing one fails)
            for opt in (socket.IP_DROP_MEMBERSHIP, socket.IP_ADD_MEMBERSHIP):
                try:
                    s.setsockopt(socket.IPPROTO_IP, opt, mreq)
                except OSError:
                    pass
            if time.monotonic() - last > ANNOUNCE_EVERY:
                last = time.monotonic()
                self.send_multicast(s, announce=True)
            if select.select([s], [], [], REJOIN)[0]:
                self.heard(s)

    def heard(self, s):
        """One packet. Anything on the LAN can send one, unauthenticated: whatever it holds (deeply nested JSON, a lone
        surrogate, a full disk under remember) is logged and dropped, never the end of the discovery thread (#4807)."""
        try:
            data, (ip, _) = s.recvfrom(65535)
            msg = json.loads(data)
            if not isinstance(msg, dict) or msg.get("fingerprint") == self.fingerprint:
                return
            remember(ip, msg, self.fingerprint)
            if msg.get("announce") or msg.get("announcement"):
                threading.Thread(target=self.reply, args=(s, ip, msg), daemon=True).start()
        except Exception as e:
            print(f"discovery packet dropped: {e!r:.200}", flush=True)

    def send_multicast(self, s, announce):
        d = info()
        d.update({"announce": announce, "announcement": announce})   # "announcement": LocalSend before 2.0
        try:
            s.sendto(json.dumps(d).encode(), (GROUP, PORT))
        except OSError:
            pass

    def reply(self, s, ip, msg):
        """An announcement from another device: introduce ourselves over HTTP(S), or by multicast when that fails.
        This sends only what the multicast announces anyway, so the certificate behind it isn't checked."""
        proto = msg.get("protocol") if msg.get("protocol") in ("http", "https") else "https"
        url = f"{proto}://{ip}:{port_of(msg.get('port'))}/api/localsend/v2/register"
        req = urllib.request.Request(url, json.dumps(info()).encode(), {"Content-Type": "application/json"})
        try:
            answer = json.loads(urllib.request.urlopen(req, timeout=3, context=client_context()).read(65536) or b"{}")
            if isinstance(answer, dict):
                remember(ip, dict(answer, port=msg.get("port"), protocol=proto), self.fingerprint)
        except Exception:
            self.send_multicast(s, announce=False)

    # --- Transfers ---------------------------------------------------------------------------------------------
    def current(self):
        """The session, or None once it has been idle too long (the sender went away mid-transfer). Takes the lock
        itself and ends an expired session outside it: end() takes it too, and a Lock isn't reentrant (#4807)."""
        with self.lock:
            s = self.session
            if not (s and time.monotonic() - s.touched > SESSION_IDLE):
                return s
            self.session = None
        self.finish(s, interrupted=True)
        return None

    def expire(self):
        """Ends an idle session by the clock, not only at the next request: its Receiving notification has no timeout."""
        while True:
            time.sleep(EXPIRE_EVERY)
            try:
                self.current()
            except Exception as e:
                print(f"expiring the session failed: {e!r}", flush=True)

    def prepare(self, ip, body, pin):
        """A send: (status, answer). Nothing happens before the sender has typed the code shown on the screen."""
        sender = body.get("info") if isinstance(body.get("info"), dict) else {}
        files = body.get("files")
        if not isinstance(files, dict) or not files or not all(isinstance(f, dict) for f in files.values()):
            return 400, None
        items = list(files.values())
        sizes = [size_of(f) for f in items]
        if None in sizes:
            return 400, None
        who = clean(sender.get("alias")) or ip

        s = self.current()
        if s and s.ip == ip:
            self.end(s, quiet=True)   # the same sender again: its last send failed on its side and was left open
        elif s:
            return 409, None

        # A text (LocalSend's "Text" / a shared link): one text file whose content is in the preview, nothing to upload
        text = items[0].get("preview") if len(items) == 1 and str(items[0].get("fileType", "")).startswith("text/") \
            else None
        names = [clean(os.path.basename(str(f.get("fileName") or "file")), 60) for f in items]
        total = sum(sizes)
        if text:
            what = f"{who} wants to send a text"
        else:
            what = f"{who} wants to send {names[0] if len(items) == 1 else f'{len(items)} files'} ({human(total)})"
        verdict = self.codes.check(ip, pin, what)
        if verdict != "ok":
            return {"ask": 401, "busy": 409, "wait": 429}[verdict], None
        room = shutil.disk_usage(self.dest if os.path.isdir(self.dest) else os.path.expanduser("~")).free
        if not text and total > room:
            notify(f"No room for {names[0] if len(items) == 1 else f'{len(items)} files'} from {who}",
                   f"{human(total)} doesn't fit in {os.path.basename(self.dest)}", urgency="normal")
            return 507, None

        if text:
            # Cut by bytes, not characters: a long non-Latin text is several bytes a character. The text may be a
            # password, and a command's arguments are readable by every local user (/proc/PID/cmdline): wl-copy gets it
            # on stdin, and the notification shows only its start.
            text = str(text).encode("utf-8", "replace")[:TEXT_MAX].decode("utf-8", "ignore")
            shown = text if len(text) <= PREVIEW_MAX else text[:PREVIEW_MAX - 1] + "…"
            p, _ = notify(f"Text from {who}", shown, actions=[("copy", "Copy")])
            follow(p, {"copy": lambda: subprocess.run(["wl-copy"], input=text.encode())})
            return 204, None
        taken, out = set(), {}
        for (fid, f), size in zip(files.items(), sizes):
            path = unique(safe_path(self.dest, str(f.get("fileName") or fid)), taken)
            taken.add(path)
            out[str(fid)] = {"token": secrets.token_hex(16), "path": path, "size": size,
                             "sha256": str(f.get("sha256") or "").lower(), "done": False}
        s = Session(who, ip, out)
        if self.current():
            return 409, None
        with self.lock:
            if self.session:
                return 409, None
            self.session = s
        # Shown until the files are in, then replaced by Received (end)
        _, s.nid = notify(f"Receiving from {who}",
                          ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else ""), timeout=0)
        return 200, {"sessionId": s.id, "files": {fid: f["token"] for fid, f in out.items()}}

    def upload(self, ip, q, length, chunks):
        """One file of the session. chunks(limit) yields the body and raises TooBig past limit bytes."""
        s = self.current()
        if not s or s.id != q.get("sessionId"):
            return 409 if s else 403
        f = s.files.get(q.get("fileId", ""))
        token = q.get("token", "").encode()
        if not f or not secrets.compare_digest(f["token"].encode(), token) or ip != s.ip or f["done"]:
            return 403
        if length is not None and length > f["size"]:
            return 413
        folder = os.path.dirname(f["path"])
        h = hashlib.sha256()
        try:
            os.makedirs(folder, exist_ok=True)
            # A temp file of this upload's own, removed only by it: a fixed "<name>.part" was also an older upload's
            # still stuck in its read (which removed the new one's when it failed) and another program's (yt-dlp)
            # Room for mkstemp's part within the 255 bytes of a name: cut by bytes, a non-Latin name is several each
            name = os.path.basename(f["path"]).encode()[:200].decode("utf-8", "ignore")
            fd, part = tempfile.mkstemp(prefix=f".{name}.", suffix=".part", dir=folder)
        except OSError as e:
            print(f"upload of {f['path']} failed: {e}", flush=True)
            return 500
        try:
            with os.fdopen(fd, "wb") as out:
                os.fchmod(out.fileno(), 0o666 & ~UMASK)
                for chunk in chunks(f["size"]):
                    out.write(chunk)
                    h.update(chunk)
                    s.touched = time.monotonic()
        except TooBig:
            print(f"upload of {f['path']} longer than its {f['size']} bytes", flush=True)
            self.remove(part)
            return 413
        except (OSError, ValueError) as e:
            print(f"upload of {f['path']} failed: {e}", flush=True)
            self.remove(part)
            return 500
        if f["sha256"] and h.hexdigest() != f["sha256"]:
            print(f"checksum mismatch: {f['path']}", flush=True)
            self.remove(part)
            return 422
        # Under the lock, so a session ending meanwhile (expired, cancelled, the sender started again) either counts
        # this file as received or never gets it: a link or rename is quick
        with self.lock:
            gone = self.session is not s
            if not gone:
                try:
                    f["path"] = place(part, f["path"])   # the name again: another file may have taken it meanwhile
                    f["done"] = True
                except OSError as e:
                    print(f"saving {f['path']} failed: {e}", flush=True)
        if gone or not f["done"]:
            self.remove(part)
            return 409 if gone else 500
        if s.finished():
            self.end(s)
        return 200

    def cancel(self, ip, q):
        self.codes.cancel(ip)
        with self.lock:
            s = self.session
        if s and s.id == q.get("sessionId") and s.ip == ip:
            self.end(s, interrupted=True)
        return 200

    def end(self, s, interrupted=False, quiet=False):
        with self.lock:
            if self.session is not s:
                return
            self.session = None
        self.finish(s, interrupted, quiet)

    def finish(self, s, interrupted=False, quiet=False):
        """The notification for a session already taken out. An unfinished upload removes its own temp file."""
        done = [f["path"] for f in s.files.values() if f["done"]]
        if quiet:
            close_notification(s.nid)
            return
        if interrupted:
            notify(f"Transfer from {s.sender} stopped",
                   f"{len(done)} of {len(s.files)} files received" if done else "Nothing was saved", urgency="normal",
                   replace=s.nid)
            return
        received = [f for f in s.files.values() if f["done"]]
        received_signal.told(s.sender, received, self.dest)
        if not received_signal.shows(s.sender, received, self.dest):   # muted, or a rule of the user's instead
            close_notification(s.nid)
            return
        if len(done) == 1:
            title, target = f"Received {os.path.basename(done[0])}", done[0]
        else:
            title, target = f"Received {len(done)} files", None
        p, _ = notify(title, f"From {s.sender} · {os.path.basename(self.dest)}",
                      actions=[("default", "Open"), ("show", "Show in Files")], replace=s.nid)
        show = (lambda: subprocess.Popen(["nautilus", "--select", done[0]])) if target else \
            (lambda: subprocess.Popen(["xdg-open", self.dest]))
        opener = (lambda: subprocess.Popen(["xdg-open", target])) if target else show
        follow(p, {"default": opener, "show": show})

    @staticmethod
    def remove(path):
        try:
            os.remove(path)
        except OSError:
            pass
