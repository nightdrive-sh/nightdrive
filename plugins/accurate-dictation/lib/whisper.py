"""whisper.py: asks whisper.cpp's whisper-server (nightdrive-whisper-server.service: large-v3-turbo on the GPU,
Vulkan) for a dictation's text, in Finnish, over its unix socket. Standard library only.

The vocabulary prompt (names Whisper would otherwise spell as it hears them) is PROMPT, or your own in
~/.config/voxtype/whisper-prompt (not in the repo): one line, names separated by commas. #3814: it took Finnish 1–2
points down and key terms from 30 to 34 of 54."""

import http.client
import json
import os
import socket
import uuid

PROMPT = ("Nightdrive, Hyprland, Claude, Claude Code, Quickshell, Waybar, Omarchy, Ghostty, Fedora, Asahi, GitHub, "
          "Parakeet, Voxtype, macOS, iPhone, Wi-Fi, JSON, MCP, SSH.")
PROMPT_FILE = os.path.expanduser("~/.config/voxtype/whisper-prompt")
LANGUAGE = "fi"


def socket_path():
    run = os.environ.get("XDG_RUNTIME_DIR", "")
    return os.environ.get("NIGHTDRIVE_WHISPER_SOCK") or (run and f"{run}/nightdrive/whisper.sock")


def prompt():
    try:
        with open(PROMPT_FILE, encoding="utf-8") as f:
            own = f.read().strip()
        return own or PROMPT
    except OSError:
        return PROMPT


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


def _multipart(wav, fields):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                 f'Content-Type: audio/wav\r\n\r\n'.encode() + wav + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe(wav, timeout):
    """Whisper's text for WAV bytes (16 kHz mono, as Voxtype records), or None when the server isn't there, fails or
    takes longer than timeout seconds."""
    path = socket_path()
    if not path or not os.path.exists(path):
        return None
    body, ctype = _multipart(wav, {"language": LANGUAGE, "prompt": prompt(), "response_format": "json",
                                   "temperature": "0.0", "no_timestamps": "true"})
    conn = _UnixConnection(path, timeout)
    try:
        conn.request("POST", "/inference", body, {"Content-Type": ctype})
        r = conn.getresponse()
        data = r.read()
        if r.status != 200:
            return None
        return json.loads(data).get("text", "").strip()
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        conn.close()


def ready():
    """True when the server answers on its socket (its model is loaded once it listens)."""
    path = socket_path()
    if not path or not os.path.exists(path):
        return False
    conn = _UnixConnection(path, 2)
    try:
        conn.request("GET", "/")
        conn.getresponse().read()
        return True
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()
