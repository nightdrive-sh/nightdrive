"""A video of a part of the screen, written by wf-recorder: its command line, its start, and what its file says. The
user's recordings and Claude's (screen-record) and testwin's (testwin_record.py) share it.
"""
import os
import subprocess
import time

# The encoding keeps up with 30 pictures a second at any size, with 60 to about 2560x1440 (3024x1964 on an M2 Max: 45 with
# OpenH264, 32 with x264). It has to: what still waits for it when the recording stops, wf-recorder leaves out
FPS, FPS_LARGE = 60, 30
LARGE = 2560 * 1440
MAX_PIXELS = 4096 * 2304    # OpenH264's largest picture (level 5.2), and the largest many players decode: a 5K display is scaled
BITS_PER_PIXEL = 0.1        # OpenH264 has no constant quality, so its bitrate follows the size (3024x1964 at 30: 18 Mbit/s)
MIN_BITRATE = 4_000_000
START_S = 10                # it opens the file once the first frame has come, on a large display after half a second
OPENED = "Output #0"        # what it says then; before that it may still end: no such codec, a region too small
NO_CODEC = "Failed to find the given codec"
MVHD = 40                   # bytes of the box that tells the length, in its longer form, up to and with the length


def command(codec, where, pixels, path, audio=(), fps=None):
    """-D: every frame, not only the changed ones, or a still end would be missing from the video. The colours are
    converted and marked as BT.709: wf-recorder's own are unmarked BT.601, which browsers show with the reds off."""
    fps = fps or (FPS if pixels <= LARGE else FPS_LARGE)
    # Only leaves pictures out: the fps filter would also fill the gaps of a busy machine with copies, more to encode.
    # The 3 ms: a frame that comes a little early is still the next one
    thin = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,1/{fps}-0.003)'"
    size = min(1, (MAX_PIXELS / pixels) ** 0.5)
    even = "scale=" + ":".join(f"trunc({side}*{size:.5f}/2)*2" for side in ("iw", "ih")) if size < 1 else \
           "crop=trunc(iw/2)*2:trunc(ih/2)*2"      # H.264's 4:2:0 has no odd sizes
    quality = {"libx264": ["preset=veryfast", "crf=20"],
               "libopenh264": [f"b={max(MIN_BITRATE, round(min(pixels, MAX_PIXELS) * fps * BITS_PER_PIXEL))}"]}[codec]
    params = quality + ["colorspace=bt709", "color_primaries=bt709", "color_trc=bt709", "color_range=tv"]
    return ["wf-recorder", "-D", "-c", codec, *where, *audio,
            "-F", f"{thin},{even},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            *[a for p in params for a in ("-p", p)], "-f", path]


def start(where, pixels, path, log, audio=(), fps=None, before=(), **popen):
    """The running wf-recorder (under the command before, if any), with the first codec it has; None when none works (log
    says why)."""
    for codec in ("libx264", "libopenh264"):
        log.seek(0)
        log.truncate()
        p = subprocess.Popen([*before, *command(codec, where, pixels, path, audio, fps)], stdin=subprocess.DEVNULL,
                             stdout=log, stderr=log, **popen)
        end = time.monotonic() + START_S
        while p.poll() is None and time.monotonic() < end:
            if OPENED in said(log):
                return p
            time.sleep(0.03)
        if p.poll() is None:   # no frame came
            p.kill()
            p.wait()
        if NO_CODEC not in said(log):
            break
    return None


def said(log):
    """What it has printed. pread: the running wf-recorder writes at the file position it shares with this process."""
    return os.pread(log.fileno(), 1 << 20, 0).decode(errors="replace")


def seconds(path):
    """The video's length, None when the file has no index (moov), which is written last: without it (a full disk, a
    crash) no player opens it. 0 when the index doesn't tell the length."""
    try:
        with open(path, "rb") as f:
            while len(head := f.read(8)) == 8:
                size, kind = int.from_bytes(head[:4]), head[4:]
                if kind == b"moov":
                    return header_length(f.read(MVHD))
                past = 8
                if size == 1:   # over 4 GiB: the size is the 8 bytes after
                    size, past = int.from_bytes(f.read(8)), 16
                if size < past:
                    return None
                f.seek(size - past, os.SEEK_CUR)
    except OSError:
        pass
    return None


def header_length(box):
    """The length from moov's first box, mvhd: its times are 4 bytes each, or 8 in version 1."""
    if box[4:8] != b"mvhd" or len(box) < MVHD:
        return 0
    at, size = (28, 8) if box[8] == 1 else (20, 4)      # the scale (4 bytes) and the length, after two dates
    scale = int.from_bytes(box[at:at + 4])
    return int.from_bytes(box[at + 4:at + 4 + size]) / scale if scale else 0


def why(log):
    """wf-recorder's last words, for a recording that failed."""
    lines = [line for line in said(log).splitlines() if line.strip()]
    return lines[-1] if lines else "wf-recorder ended without a file"
