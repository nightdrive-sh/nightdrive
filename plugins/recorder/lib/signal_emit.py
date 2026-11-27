"""Recorder's signals on Nightdrive's signal bus (docs/signals.md, Dashboard #3760, #3771): recording.done when a
recording is saved, or comes back after a crash, so a rule can act on it ("when the recording is saved, send it to my
phone"); recording.started and recording.paused from capture.py's commands, recording.transcribed when its transcript
is written. The catalogue entries are in ../signals.json.

Sending never waits and never fails the save: one datagram to the bus's emit socket, and with no bus nothing is sent.
kind is "audio": the topic is the desktop's, and a screen recorder would send it too, with kind "screen".
"""

import json
import os
import socket
import time
import uuid

SRC = "recorder"


def socket_path():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(base, "nightdrive", "emit.sock")


def send(topic, data):
    """One event to the bus; False when it isn't running. The broker fills in what is missing (v, ts)."""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC, "data": data}
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(), socket_path())
        return True
    except OSError:
        return False
    finally:
        s.close()


def done(rec, recovered=False, transcribing=False):
    """recording.done for one saved recording (recordings.brief's dict)."""
    return send("recording.done", {"path": rec["path"], "name": rec["name"], "seconds": rec["duration"],
                                   "kind": "audio", "recovered": recovered, "transcribing": bool(transcribing)})


def started(name, resumed=False):
    """recording.started: a new recording began, or a paused one goes on (resumed)."""
    return send("recording.started", {"name": name, "resumed": bool(resumed)})


def paused(name, seconds):
    """recording.paused: the recording waits, seconds long so far; save or go on comes next."""
    return send("recording.paused", {"name": name, "seconds": round(seconds, 1)})


def transcribed(wav_path, transcript, model):
    """recording.transcribed: NAME.txt was written beside its WAV (never its text: a rule reads the file)."""
    return send("recording.transcribed", {"path": str(wav_path), "name": wav_path.stem, "transcript": str(transcript),
                                          "model": model})
