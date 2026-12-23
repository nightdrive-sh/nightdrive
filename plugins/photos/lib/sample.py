"""A made-up library, for the tests and for trying the window out (testwin --fill, PHOTOS_DIR):

    sample.py DIR [COUNT] [--size WxH | --scenes]

A few drawn pictures, each photo one of them under its own EXIF (date, turn, camera) and so with a fingerprint of its
own: thousands are written in a second. Spread over ten years, in folders, Screenshots and Wallpapers."""
import argparse
import datetime
import os
import random
import struct
from pathlib import Path

CAMERAS = (("Apple", "iPhone 15"), ("Canon", "Canon EOS R6"), ("FUJIFILM", "X100V"), ("", ""))
FOLDERS = ("", "", "", "Norway", "Norway/Lofoten", "Garden", "Family")


def _entries(items, start):
    """An IFD at offset start of a big-endian TIFF: [(tag, type, value)], a string or a number"""
    head, data = struct.pack(">H", len(items)), b""
    after = start + 2 + 12 * len(items) + 4
    for tag, kind, value in items:
        if kind == 2:
            raw = value.encode() + b"\0"
            inline = raw.ljust(4, b"\0") if len(raw) <= 4 else struct.pack(">I", after + len(data))
            head += struct.pack(">HHI", tag, 2, len(raw)) + inline
            data += raw + b"\0" * (len(raw) % 2) if len(raw) > 4 else b""
        else:
            head += struct.pack(">HHI", tag, kind, 1) + (struct.pack(">HH", value, 0) if kind == 3
                                                         else struct.pack(">I", value))
    return head + struct.pack(">I", 0) + data


def exif(taken=None, turn=1, make="", model=""):
    """A JPEG's APP1 segment; taken as EXIF has it, "2026:12:22 14:03:11" """
    ifd0 = [(0x010F, 2, make)] * bool(make) + [(0x0110, 2, model)] * bool(model) + [(0x0112, 3, turn)]
    if taken:
        size = len(_entries([*ifd0, (0x8769, 4, 0)], 8))
        first = _entries([*ifd0, (0x8769, 4, 8 + size)], 8)
        body = first + _entries([(0x9003, 2, taken)], 8 + size)
    else:
        body = _entries(ifd0, 8)
    raw = b"Exif\0\0MM" + struct.pack(">HI", 42, 8) + body
    return b"\xff\xe1" + struct.pack(">H", len(raw) + 2) + raw


def picture(w, h, color=0x4080C0FF, kind="jpeg"):
    """A picture's bytes: a colour, its top left corner white, so a turn shows"""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, kind == "png", 8, w, h)
    pb.fill(color)
    corner = pb.new_subpixbuf(0, 0, max(1, w // 4), max(1, h // 4))
    corner.fill(0xFFFFFFFF)
    return bytes(pb.save_to_bufferv(kind, [], [])[1])


def with_exif(jpeg, **tags):
    return jpeg[:2] + exif(**tags) + jpeg[2:]


def library(top, count=3000, size=(800, 600), seed=5744):
    """Writes the library; the same for the same seed. Returns the photos' paths in it"""
    rnd, top = random.Random(seed), Path(top)
    w, h = size
    looks = [picture(*s, rnd.randrange(1 << 24) << 8 | 0xFF)
             for s in ((w, h), (h, w), (w, w), (w, h * 3 // 4), (w * 2, h // 2)) for _ in range(4)]
    shot = picture(w, h * 9 // 16 or 1, 0x202030FF, "png")
    out, day0 = [], datetime.datetime(2016, 1, 1)
    for i in range(count):
        t = day0 + datetime.timedelta(seconds=rnd.randrange(int(3650 * 86400)))
        if i % 12 == 0:
            file, data = f"{'Wallpapers' if i % 48 == 0 else 'Screenshots'}/shot-{i:05}.png", shot + str(i).encode()
        else:
            folder, (make, model) = rnd.choice(FOLDERS), rnd.choice(CAMERAS)
            file = f"{folder}/IMG_{i:05}.jpg".lstrip("/")
            data = with_exif(rnd.choice(looks), taken=t.strftime("%Y:%m:%d %H:%M:%S") if i % 10 else None,
                             turn=6 if i % 7 == 0 else 1, make=make, model=model) + str(i).encode()
        p = top / file
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        os.utime(p, (t.timestamp(), t.timestamp()))
        out.append(file)
    (top / "Empty").mkdir(exist_ok=True)
    return out


def scenes(top, count=1200, seed=5745):
    """A library to look at: drawn landscapes (scenes.py) of trips and of days between them, up to today"""
    import scenes as drawn
    rnd, top = random.Random(seed), Path(top)
    looks = [drawn.scene(i) for i in range(60)]
    day, out = datetime.datetime.now().replace(hour=9, minute=0, second=0), []
    while len(out) < count:
        folder, days, most = rnd.choice(((None, 1, 6), (None, 1, 3), ("Garden", 1, 8), ("Family", 1, 14), ("Norway", 6, 26),
                                         ("Norway/Lofoten", 4, 30), ("Lapland", 5, 22)))
        make, model = rnd.choice(CAMERAS[:3])
        for _ in range(days):
            t = day
            for _ in range(rnd.randint(1, most)):
                t += datetime.timedelta(minutes=rnd.uniform(.3, 40))
                out.append((f"{folder or ''}/IMG_{9999 - len(out):04}.jpg".lstrip("/"), t, make, model))
            day -= datetime.timedelta(days=1)
        day -= datetime.timedelta(days=rnd.choice((1, 2, 4, 9, 20)))
    for i in range(40):
        out.append((f"{'Screenshots' if i % 5 else 'Wallpapers'}/shot-{i:02}.jpg", day + datetime.timedelta(days=i * 9), "", ""))
    for i, (file, t, make, model) in enumerate(out):
        p = top / file
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(with_exif(rnd.choice(looks), taken=t.strftime("%Y:%m:%d %H:%M:%S"), make=make, model=model) + str(i).encode())
        os.utime(p, (t.timestamp(), t.timestamp()))
    return [f for f, *_ in out]


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("dir")
    a.add_argument("count", type=int, nargs="?", default=3000)
    a.add_argument("--size", default="800x600")
    a.add_argument("--scenes", action="store_true", help="drawn landscapes, of trips and days up to today")
    o = a.parse_args()
    if os.path.isdir(o.dir) and os.listdir(o.dir):      # its IMG_0001.jpg would go over a real one's
        a.error(f"{o.dir} isn't empty: a sample library is made in a folder of its own")
    made = scenes(o.dir, o.count) if o.scenes else library(o.dir, o.count, tuple(map(int, o.size.split("x"))))
    print(len(made), "photos in", o.dir)
