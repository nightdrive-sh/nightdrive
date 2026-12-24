"""Plays one episode for the window (app/Player.qml, #5740): `play.py EPISODE SECONDS` from there to its end, through
ffmpeg into PipeWire. A pause or a seek is the window killing it and starting another. On stdout, a JSON line at a time:

    {"secs": 1834.2}    its real length, once ffmpeg knows it (a feed's may be missing, or without the ads)
    {"at": 312.4}       how far it is: from what ffmpeg has played, so a wait for the network doesn't count
    {"end": true}       heard to its end
    {"error": "…"}      it stopped before that

ffmpeg reads a downloaded file, or the relay (relay.py), and only sound files' formats: a playlist in an episode's place
could have it open other addresses. NIGHTDRIVE_PODCASTS_SILENT (the tests') plays at the same speed to nowhere.
"""
import ctypes
import json
import os
import re
import signal
import subprocess
import sys
import threading

import episodes
import media
import relay
import store

FORMATS = "mp3,aac,mov,mp4,m4a,3gp,3g2,mj2,ogg,flac,wav,matroska,webm"
BUFFER = 1.0        # s of sound in PipeWire's buffer: written by ffmpeg, not heard yet
PAD = 1.5           # s of silence after the sound: ffmpeg throws the buffer away as it ends (kit/AppAudio.qml, #3332)
NEAR = 20           # s from its end that still count as heard, when the file's end wasn't seen


def say(**line):
    print(json.dumps(line), flush=True)


def dies_with_us():
    """The window ends this with SIGKILL: ffmpeg, which would play on alone, then goes too."""
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)      # PR_SET_PDEATHSIG


def command(source, start, title):
    file = not source.startswith("http://")
    args = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info", "-nostats", "-progress", "pipe:1",
            "-stats_period", "0.25", "-protocol_whitelist", "file" if file else "http,tcp", "-format_whitelist", FORMATS]
    if os.environ.get("NIGHTDRIVE_PODCASTS_SILENT"):
        args += ["-re"]
        out = ["-f", "null", "-"]
    else:
        out = ["-f", "pulse", "-buffer_duration", str(int(BUFFER * 1000)), "-name", "Podcasts", "-stream_name", title, "default"]
    # -ss before -i, and fastseek: ffmpeg asks for the file from there on (within a second in an MP3, by its index or its
    # bitrate). Without them an hour would be read first
    return args + ["-fflags", "+fastseek", "-ss", "%.2f" % start, "-i", "file:" + source if file else source, "-map", "0:a:0",
                   "-af", "apad=pad_dur=%s" % PAD] + out


def play(ep, start):
    snap = episodes.find(ep)
    file, net = media.path(snap["id"]), None
    if not file.is_file():
        net = relay.Relay(snap["id"], snap["url"])
    p = subprocess.Popen(command(net.address if net else str(file), start, snap["title"]), stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                         preexec_fn=dies_with_us)
    heard = {"secs": 0.0, "last": ""}

    def words():
        for line in p.stderr:
            m = re.match(r"\s*Duration: (\d+):(\d\d):(\d\d\.\d+)", line)
            if m and not heard["secs"]:
                heard["secs"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
                say(secs=round(heard["secs"], 1))
            elif line.strip():
                heard["last"] = line.strip()
    reader = threading.Thread(target=words, daemon=True)
    reader.start()
    at = start
    for line in p.stdout:
        key, _, value = line.strip().partition("=")
        if key == "out_time_us" and value.lstrip("-").isdigit():
            now = start + max(0.0, int(value) / 1e6 - BUFFER)
            now = min(now, heard["secs"]) if heard["secs"] else now
            if now > at:
                at = now
                say(at=round(at, 2))
    code = p.wait()
    reader.join(2)
    left = heard["secs"] - start
    if code == 0 and left > 2 and at - start < PAD - BUFFER + 0.5:      # the silence after it alone says PAD - BUFFER
        # Read to its end and not a second heard: a file whose index comes last, from a server that gives it only from the
        # start. Taken as heard, Up Next would run through its episodes in seconds
        raise store.Error("its server gives it only whole: download it to play it" if net else "there is no sound in it")
    if code == 0 and heard["secs"] - at > max(NEAR, heard["secs"] / 2):     # half: a guessed length (an MP3's) can be far off
        raise store.Error("it broke off long before its end")
    if code == 0 and (not net or net.whole or heard["secs"] and at >= heard["secs"] - NEAR):
        return say(end=True)
    if net and net.error:
        raise store.Error(net.error)
    raise store.Error("the connection was lost" if code == 0 else heard["last"].rpartition(": ")[2] or "ffmpeg failed")


def main():
    try:
        play(sys.argv[1], max(0.0, float(sys.argv[2])))
    except (store.Error, OSError) as e:
        say(error=str(e))
        sys.exit(1)
    # The relay's threads may wait for a server yet
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
