"""Recorder's signals on Nightdrive's signal bus (docs/signals.md, Dashboard #3760, #3771): recording.done when a
recording is saved, or comes back after a crash, so a rule can act on it ("when the recording is saved, send it to my
phone"); recording.started and recording.paused from capture.py's commands, recording.transcribed when its transcript
is written. The catalogue entries are in ../signals.json.

Sending never waits and never fails the save: one datagram to the bus's emit socket, and with no bus nothing is sent.
kind is "audio": the topic is the desktop's, and a screen recorder would send it too, with kind "screen".
"""

import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/signals"))
import signal_send  # noqa: E402

SRC = "recorder"


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    return signal_send.send(SRC, topic, data, key)


def done(rec, recovered=False, transcribing=False, source="computer"):
    """recording.done for one saved recording (recordings.brief's dict); source: "phone" for one made in Companion and
    taken in here (incoming.py)."""
    return send("recording.done", {"path": rec["path"], "name": rec["name"], "seconds": rec["duration"],
                                   "kind": "audio", "recovered": recovered, "transcribing": bool(transcribing),
                                   "from": source})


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
