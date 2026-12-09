#!/usr/bin/env python3
"""WAV files as Recorder writes them (pw-record: 48 kHz mono, 16-bit PCM), read and joined without ffmpeg.

    read(path) -> Info        its format and where its sound is: offset and length in bytes
    duration(path) -> float   seconds, 0.0 for a file that can't be read
    join(pieces, out)         the pieces' sound one after another in one file (all of one format)

Why not ffmpeg's concat: a piece whose pw-record was killed (a crash, a power cut) has a header that still says 0 bytes
or a size from before; read() takes its length from the file's size then, so join() keeps all of it, which is what
"(recovered)" is for. Joining is a copy, so a long recording costs no more than its size on disk.

Past 4 GiB (about 12.4 hours) a RIFF header's 32-bit sizes can't hold the length: such a file's sizes say 0xFFFFFFFF,
as libsndfile (pw-record) writes them too, and ffmpeg and read() take its sound to the end of the file.
"""

import errno
import os

import struct
from collections import namedtuple
from pathlib import Path

Info = namedtuple("Info", "rate channels bits offset length")
COPY_BLOCK = 1 << 20   # bytes copied at a time: a long recording is never read into memory whole
RIFF_MAX = 0xFFFFFFFF  # the largest size a RIFF header holds; a file past it says this ("to the end of the file")


class WavError(Exception):
    pass


class NoSound(WavError):
    """join() had nothing to write: no piece has sound. Any other WavError is a recording that couldn't be saved."""


def read(path):
    """The fmt chunk and the data chunk's place. A data chunk whose size runs past the end of the file (or is 0, as
    a header written at the start and never finished) is taken to the end of the file, and so is one past 4 GiB,
    whose 32-bit size is RIFF_MAX or wrapped round."""
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as f:
        head = f.read(12)
        if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            raise WavError(f"{path.name} isn't a WAV file.")
        fmt = None
        pos = 12
        while pos + 8 <= size:
            f.seek(pos)
            chunk_id, chunk_size = struct.unpack("<4sI", f.read(8))
            if chunk_id == b"fmt ":
                tag, channels, rate, _, _, bits = struct.unpack("<HHIIHH", f.read(16))
                if tag not in (1, 0xFFFE):   # PCM, or WAVE_FORMAT_EXTENSIBLE (still PCM from pw-record)
                    raise WavError(f"{path.name} isn't PCM sound.")
                fmt = (rate, channels, bits)
            elif chunk_id == b"data":
                if fmt is None:
                    raise WavError(f"{path.name} has no format before its sound.")
                offset = pos + 8
                rest = size - offset
                length = chunk_size if 0 < chunk_size <= rest and rest < RIFF_MAX else rest
                frame = fmt[1] * fmt[2] // 8
                return Info(*fmt, offset, length - length % frame if frame else length)
            pos += 8 + chunk_size + (chunk_size & 1)
    raise WavError(f"{path.name} has no sound in it.")


def seconds(info):
    frame = info.channels * info.bits // 8
    return info.length / (info.rate * frame) if info.rate and frame else 0.0


def duration(path):
    try:
        return seconds(read(path))
    except (OSError, WavError, struct.error):
        return 0.0


def header(rate, channels, bits, length):
    """A plain 44-byte PCM header for length bytes of sound; past 4 GiB its sizes are RIFF_MAX."""
    frame = channels * bits // 8
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", min(36 + length, RIFF_MAX), b"WAVE", b"fmt ", 16, 1, channels,
                       rate, rate * frame, frame, bits, b"data", min(length, RIFF_MAX))


def data_ranges(fd, start, end):
    """The parts of [start, end) of a file that hold data, skipping its holes (SEEK_DATA): a hole reads as zeros, so
    leaving it a hole in the copy is the same sound, and a test's sparse 4 GiB piece costs no disk or memory."""
    pos = start
    while pos < end:
        try:
            pos = min(os.lseek(fd, pos, os.SEEK_DATA), end)
        except OSError as e:
            if e.errno == errno.ENXIO:   # only a hole is left
                return
            yield pos, end               # a file system without SEEK_DATA: all of it
            return
        if pos >= end:
            return
        try:
            hole = min(os.lseek(fd, pos, os.SEEK_HOLE), end)
        except OSError:
            hole = end
        yield pos, hole
        pos = hole


def copy(r, w, start, length, at):
    """length bytes of r from start, written into w at at (holes left as holes). Read with pread on r's descriptor,
    whose offset data_ranges moves: a buffered read after its lseek would take bytes from the wrong place."""
    fd = r.fileno()
    for lo, hi in data_ranges(fd, start, start + length):
        w.seek(at + lo - start)
        pos = lo
        while pos < hi:
            block = os.pread(fd, min(COPY_BLOCK, hi - pos), pos)
            if not block:
                return     # the piece got shorter meanwhile: the rest stays zeros (silence)
            w.write(block)
            pos += len(block)


def join(pieces, out):
    """Writes out (a new file) from the pieces in order, and returns its Info. Empty or unreadable pieces are left
    out; if no piece has sound, nothing is written and WavError says so."""
    infos = []
    for p in pieces:
        try:
            info = read(p)
        except (OSError, WavError, struct.error):
            continue
        if info.length:
            infos.append((Path(p), info))
    if not infos:
        raise NoSound("The recording has no sound in it.")
    rate, channels, bits = infos[0][1][:3]
    if any(i[:3] != (rate, channels, bits) for _, i in infos):
        raise WavError("The pieces of the recording aren't of one format.")
    total = sum(i.length for _, i in infos)
    out = Path(out)
    tmp = out.with_name(out.name + ".part")
    try:
        with tmp.open("wb") as w:
            w.write(header(rate, channels, bits, total))
            at = 44
            for p, info in infos:
                with p.open("rb", buffering=0) as r:
                    copy(r, w, info.offset, info.length, at)
                at += info.length
            w.truncate(at)   # its full length, a hole at the end too
        tmp.replace(out)
    except BaseException:
        tmp.unlink(missing_ok=True)   # never a half-written .part left beside the recordings
        raise
    return Info(rate, channels, bits, 44, total)
