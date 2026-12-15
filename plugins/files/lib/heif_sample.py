"""A HEIC made for the tests, as an iPhone's is laid out: one HEVC picture (encoded by ffmpeg's libx265) in a HEIF
box, with its turn as an irot property and, optionally, an EXIF orientation as well (an iPhone writes both, for the same
turn: a reader must apply one, not both). No tool here writes HEIC (ImageMagick has no HEIF, libheif no HEVC encoder),
so the boxes are written by hand: ftyp, meta (hdlr, pitm, iinf, iloc, iprp with hvcC, ispe, irot), mdat.

    heif_sample.py OUT.heic [--rotate 90] [--exif 6] [--size WxH] [--taken 'YYYY:MM:DD HH:MM:SS']

The picture is a test card that tells its own way up: its top half red, the bottom blue, a white block top left.
"""
import argparse, shutil, struct, subprocess, sys, tempfile
from pathlib import Path


def box(kind, *parts):
    body = b"".join(parts)
    return struct.pack(">I", 8 + len(body)) + kind + body


def full(kind, version, flags, *parts):
    return box(kind, struct.pack(">I", (version << 24) | flags), *parts)


def _nals(stream):
    """The Annex B stream's NAL units, without their start codes"""
    out, i = [], 0
    starts = []
    while True:
        j = stream.find(b"\x00\x00\x01", i)
        if j < 0:
            break
        starts.append(j + 3)
        i = j + 3
    for k, s in enumerate(starts):
        end = starts[k + 1] - 3 if k + 1 < len(starts) else len(stream)
        out.append(stream[s:end].rstrip(b"\x00"))
    return out


def _unescape(nal):
    return nal.replace(b"\x00\x00\x03", b"\x00\x00")


def hvcc(vps, sps, pps):
    """The decoder configuration: profile, tier and level from the SPS, then the three parameter sets"""
    raw = _unescape(sps)
    ptl = raw[3:15]   # after the 2-byte NAL header and one byte of ids: profile (1), compat (4), constraints (6), level
    head = bytes([1]) + ptl + struct.pack(">HBBBBHB", 0xF000, 0xFC, 0xFD, 0xF8, 0xF8, 0, 0x0F)
    arrays = b""
    for nal in (vps, sps, pps):
        arrays += bytes([0x80 | ((nal[0] >> 1) & 0x3F)]) + struct.pack(">HH", 1, len(nal)) + nal
    return box(b"hvcC", head, bytes([3]), arrays)


def exif(orientation, taken=None):
    """A TIFF header after the 4-byte offset HEIF's Exif item starts with: IFD0 with Orientation and, given taken
    ("YYYY:MM:DD HH:MM:SS"), a pointer to an Exif IFD with DateTimeOriginal, where an iPhone keeps it"""
    entries = [struct.pack(">HHIHH", 0x0112, 3, 1, orientation or 1, 0)]
    if taken:
        entries.append(struct.pack(">HHII", 0x8769, 4, 1, 8 + 2 + 12 * 2 + 4))
    tiff = b"MM" + struct.pack(">HI", 42, 8) + struct.pack(">H", len(entries)) + b"".join(entries) + struct.pack(">I", 0)
    if taken:
        sub_end = len(tiff) + 2 + 12 + 4
        tiff += struct.pack(">H", 1) + struct.pack(">HHII", 0x9003, 2, 20, sub_end) + struct.pack(">I", 0)
        tiff += taken.encode()[:19].ljust(19, b"0") + b"\0"
    return struct.pack(">I", 0) + tiff


def card(w, h):
    """The test card as raw RGB: top half red, bottom half blue, a white block in the top-left corner"""
    red, blue, white = b"\xe0\x20\x20", b"\x20\x20\xe0", b"\xff\xff\xff"
    corner = white * (w // 4) + red * (w - w // 4)
    return corner * (h // 4) + red * w * (h // 2 - h // 4) + blue * w * (h - h // 2)


def make(out, w=320, h=240, rotate=0, orientation=None, taken=None):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is missing")
    with tempfile.TemporaryDirectory() as tmp:
        hevc = Path(tmp) / "pic.hevc"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                        "-i", "-", "-frames:v", "1", "-c:v", "libx265", "-pix_fmt", "yuv420p",
                        "-x265-params", "log-level=error:keyint=1", "-f", "hevc", str(hevc)],
                       input=card(w, h), check=True, capture_output=True)
        nals = _nals(hevc.read_bytes())
    kinds = {(n[0] >> 1) & 0x3F: n for n in nals}
    vps, sps, pps = kinds[32], kinds[33], kinds[34]
    slices = b"".join(struct.pack(">I", len(n)) + n for n in nals if ((n[0] >> 1) & 0x3F) < 32)
    ex = exif(orientation, taken) if orientation or taken else b""

    props = [hvcc(vps, sps, pps), full(b"ispe", 0, 0, struct.pack(">II", w, h))]
    if rotate:
        props.append(box(b"irot", bytes([(rotate // 90) & 3])))   # anticlockwise, in quarter turns
    assoc = bytes([0x81, 0x02] + ([0x83] if rotate else []))      # hvcC and irot essential, ispe not
    ipma = full(b"ipma", 0, 0, struct.pack(">IHB", 1, 1, len(assoc)), assoc)
    iprp = box(b"iprp", box(b"ipco", *props), ipma)

    infes = [full(b"infe", 2, 0, struct.pack(">HH", 1, 0), b"hvc1", b"\0")]
    if ex:
        infes.append(full(b"infe", 2, 0, struct.pack(">HH", 2, 0), b"Exif", b"\0"))
    iinf = full(b"iinf", 0, 0, struct.pack(">H", len(infes)), *infes)
    iref = full(b"iref", 0, 0, box(b"cdsc", struct.pack(">HHH", 2, 1, 1))) if ex else b""
    hdlr = full(b"hdlr", 0, 0, struct.pack(">I", 0), b"pict", bytes(12), b"\0")
    pitm = full(b"pitm", 0, 0, struct.pack(">H", 1))
    ftyp = box(b"ftyp", b"heic", struct.pack(">I", 0), b"mif1heic")

    def build(base):
        items = [(1, base, len(slices))] + ([(2, base + len(slices), len(ex))] if ex else [])
        iloc = full(b"iloc", 0, 0, bytes([0x44, 0x00]), struct.pack(">H", len(items)),
                    *[struct.pack(">HHHII", i, 0, 1, off, n) for i, off, n in items])
        return full(b"meta", 0, 0, hdlr, pitm, iloc, iinf, iref, iprp)

    meta = build(0)
    base = len(ftyp) + len(meta) + 8           # the data starts after mdat's own header
    meta = build(base)
    Path(out).write_bytes(ftyp + meta + box(b"mdat", slices, ex))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("out")
    a.add_argument("--rotate", type=int, default=0)
    a.add_argument("--exif", type=int)
    a.add_argument("--size", default="320x240")
    a.add_argument("--taken", help="EXIF DateTimeOriginal, YYYY:MM:DD HH:MM:SS")
    o = a.parse_args()
    w, h = map(int, o.size.split("x"))
    make(o.out, w, h, o.rotate, o.exif, o.taken)
    sys.exit(0)
