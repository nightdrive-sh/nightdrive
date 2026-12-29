#!/usr/bin/env python3
"""Recordings made on the phone or tablet with Companion (#5511), taken into Recorder: each waits as AAC in INCOMING,
DEVICE/NAME.m4a (the Hub's `recorder-in` collection brings it, config/hub/lib/recorder_in_rule.py, or Companion's server
puts it there when there is no Hub), and becomes NAME.wav in the recordings' folder, as Recorder writes its own (48 kHz
mono 16-bit), then transcribed when Settings › Transcribe new recordings automatically is on.

    incoming.py import [--json]           take in every recording waiting (what the Hub's sync starts after a pull)
    incoming.py put [--json] DEVICE NAME SIZE   one of SIZE bytes from stdin (Companion's POST /api/recorder/upload),
                                          then import; a body cut short is refused, never taken in part

--json gives {imported: [recordings.brief + transcribing], had: [names], elsewhere: [{name, host}], failed: [{name,
error}]}. put fails (exit 1) when its own recording couldn't be taken in, whatever else the import did.

- The m4a is removed once its WAV is in place: on the Hub that deletion tells the phone its recording was taken.
- The WAV keeps the phone's name ("2026-12-20 09.14 iPhone"), which no computer's recording has, so the phone finds
  its transcript by it. One of that name there already is the same recording, taken in by another computer and synced
  here: nothing is made twice.
- With a Hub, one computer takes it in (#5515): it claims the recording there first (config/hub/lib/recorder_claim.py),
  and one another computer claimed is left for that one's deletion to remove (`elsewhere`). A Hub that can't be asked
  leaves it waiting, except put's own, which came here and nowhere else. The WAV is bitexact anyway (no metadata):
  two computers that took one in all the same (a claim taken over from one that stopped) most likely make one file.
- One that can't be converted (a cut-off file) stays, and is tried again at the next import.
"""

import fcntl
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import recordings
import settings
import signal_emit
import transcribe
import voxtype

STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "recorder"
INCOMING = Path(os.environ.get("RECORDER_INCOMING") or STATE / "incoming")
LOCK = STATE / "incoming.lock"     # one import at a time: the Hub's sync and Companion's upload may start one each
FFMPEG = os.environ.get("RECORDER_FFMPEG", "ffmpeg")
MAX_BYTES = 512 * 1024 * 1024      # an upload's most: some 17 hours of the phone's AAC
CLAIM_PY = Path(__file__).resolve().parents[3] / "config/hub/lib/recorder_claim.py"
CLAIM_ELSEWHERE = 3                # its exit when another computer has the recording


class IncomingError(Exception):
    pass


def part_name(part, what):
    """A device's folder or a recording's name as the phone gave it: one plain file name, or refused."""
    part = str(part)
    if not part or part != part.strip() or part.startswith(".") or "/" in part or "\\" in part \
            or any(ord(c) < 32 for c in part) or len(part) > 160:
        raise IncomingError(f"Not a {what} name: {part[:80]!r}")
    return part


def waiting():
    """[(device, path)] of every m4a in INCOMING, oldest first; hidden ones (a sync's or an upload's half) left out."""
    out = []
    if INCOMING.is_dir():
        for dev in INCOMING.iterdir():
            if dev.is_dir() and not dev.name.startswith("."):
                out += [(dev.name, p) for p in dev.glob("*.m4a") if not p.name.startswith(".") and p.is_file()]
    return sorted(out, key=lambda d: d[1].stat().st_mtime)


class Elsewhere(Exception):
    """Another computer claimed it on the Hub: its WAV comes through the Hub, and its deletion removes the m4a."""


def claim(device, name, own):
    """Whether this computer takes it in (recorder_claim.py, a process of its own: the Hub's modules and ours share
    names). Raises Elsewhere, or IncomingError when the Hub can't be asked and it isn't put's own."""
    if not CLAIM_PY.is_file():
        return                     # a checkout without the Hub's client: no Hub to share it with
    try:
        done = subprocess.run([sys.executable, "-I", str(CLAIM_PY), device, name], capture_output=True, text=True,
                              timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        done = subprocess.CompletedProcess([], 1, "", str(e))
    if done.returncode == CLAIM_ELSEWHERE:
        raise Elsewhere(done.stdout.strip() or "another computer")
    if done.returncode != 0 and not own:
        why = done.stderr.strip().splitlines()
        raise IncomingError(why[-1] if why else "The Hub couldn't say whether another computer takes it in.")


def convert(src, tmp):
    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-vn", "-map_metadata",
           "-1", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", "-bitexact", "-fflags", "+bitexact", "-f", "wav",
           str(tmp)]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except FileNotFoundError:
        raise IncomingError("Taking in the phone's recordings needs ffmpeg: sudo dnf install ffmpeg-free") from None
    if done.returncode != 0:
        tmp.unlink(missing_ok=True)
        why = done.stderr.strip().splitlines()
        raise IncomingError("ffmpeg couldn't read it" + (f": {why[-1]}" if why else "."))


def take(src, folder, own=False):
    """One m4a into folder/NAME.wav. Returns (recording's brief, True) when made here, (name, False) when it was
    there already. Raises Elsewhere when another computer takes it in."""
    name = recordings.clean_name(src.stem)
    dest = folder / (name + ".wav")
    if dest.exists():
        src.unlink(missing_ok=True)
        return name, False
    if shutil.which(FFMPEG) is None:
        # Before the claim: one claimed here and never converted would keep a computer with ffmpeg from it
        raise IncomingError("Taking in the phone's recordings needs ffmpeg: sudo dnf install ffmpeg-free")
    claim(src.parent.name, src.stem, own)
    # Hidden while it is written: Recorder's list and the Hub's sync skip a name starting with a dot
    tmp = folder / ("." + name + ".wav.part")
    convert(src, tmp)
    try:
        os.link(tmp, dest)       # never over a file: one put there meanwhile (the Hub) is the same recording
        made = True
    except FileExistsError:
        made = False
    except OSError:              # a disk without hard links (exFAT)
        made = not dest.exists()
        if made:
            os.replace(tmp, dest)
    tmp.unlink(missing_ok=True)
    try:
        os.utime(dest, (src.stat().st_mtime,) * 2)      # the list's time: when the phone saved it
    except OSError:
        pass
    src.unlink(missing_ok=True)
    return (recordings.brief(dest), True) if made else (name, False)


def transcribe_new(rec):
    conf = settings.get()
    if not conf["transcribe_on_save"] or voxtype.missing(conf["model"]):
        return None
    try:
        return transcribe.start(rec["name"])
    except (transcribe.TranscribeError, recordings.RecordingError, OSError):
        return None      # the recording is in: Transcribe in the window tries again, and says why


def import_all(own=None):
    """own: put's (device, name), taken in even when the Hub can't be asked."""
    folder = settings.recordings_dir()
    out = {"imported": [], "had": [], "elsewhere": [], "failed": []}
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = waiting()
        if items:
            folder.mkdir(parents=True, exist_ok=True)
        for dev, src in items:
            try:
                got, made = take(src, folder, own == (dev, src.stem))
            except Elsewhere as e:
                out["elsewhere"].append({"name": src.stem, "device": dev, "host": str(e)})
                continue
            except (IncomingError, recordings.RecordingError, OSError) as e:
                out["failed"].append({"name": src.stem, "device": dev, "error": str(e)})
                continue
            if not made:
                out["had"].append(got)
                continue
            got["transcribing"] = bool(transcribe_new(got))
            signal_emit.done(got, transcribing=got["transcribing"], source="phone")
            out["imported"].append(got)
        for dev in {d for d, _ in items}:
            try:
                (INCOMING / dev).rmdir()    # emptied: the phone's folder comes again with its next one
            except OSError:
                pass
    return out


def put(device, name, size, stream):
    """Companion's upload with no Hub: the bytes into INCOMING/DEVICE/NAME.m4a whole (exactly size of them, else
    nothing is kept), then the import."""
    device, name = part_name(device, "device"), part_name(name, "recording")
    if not str(size).isdigit() or not 0 < int(size) <= MAX_BYTES:
        raise IncomingError("That recording's size isn't one to take in.")
    size_wanted = int(size)
    recordings.clean_name(name)      # a name Recorder takes
    folder = INCOMING / device
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (name + ".m4a")
    tmp = folder / ("." + name + ".m4a.part")
    size = 0
    with open(tmp, "wb") as f:
        while chunk := stream.read(1 << 20):
            size += len(chunk)
            if size > MAX_BYTES:
                f.close()
                tmp.unlink(missing_ok=True)
                raise IncomingError("That recording is too big to take in.")
            f.write(chunk)
    if size != size_wanted:
        tmp.unlink(missing_ok=True)
        raise IncomingError("The recording came only in part: send it again.")
    os.replace(tmp, dest)
    out = import_all(own=(device, name))
    mine = [f for f in out["failed"] if f["device"] == device and f["name"] == name]
    if mine:
        raise IncomingError(f"Recorder couldn't take it in: {mine[0]['error']}")
    return out


def text(out):
    lines = [f"Took in {r['name']}" + (" (transcribing)" if r["transcribing"] else "") for r in out["imported"]]
    lines += [f"Had already: {n}" for n in out["had"]]
    lines += [f"{e['host']} takes in {e['name']}" for e in out["elsewhere"]]
    lines += [f"Couldn't take in {f['name']}: {f['error']}" for f in out["failed"]]
    return "\n".join(lines) or "Nothing waiting."


def main(argv):
    as_json, args, names = recordings.split_args(argv)
    args += names
    try:
        if args == ["import"]:
            out = import_all()
        elif len(args) == 4 and args[0] == "put":
            out = put(args[1], args[2], args[3], sys.stdin.buffer)
        else:
            print(__doc__.split("\n\n")[1], file=sys.stderr)
            return 2
    except (IncomingError, recordings.RecordingError) as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(out) if as_json else text(out))
    return 1 if out["failed"] and not out["imported"] and not out["had"] and not out["elsewhere"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
