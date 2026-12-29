"""Where a photo from iCloud goes in the library, as the earlier ones there are (icloud-photos, #5853): iCloud/YEAR/MONTH by when it was
taken, IMG_1.HEIC, a Live Photo's video beside it as IMG_1.mov, and as edited on the phone IMG_1_edited.heic and .mov"""
import base64
import datetime
import hashlib
import os
import re
import unicodedata

TOP = "iCloud"
ENDS = {"public.jpeg": ".jpeg", "public.heic": ".heic", "public.heif": ".heif", "public.png": ".png", "public.jpeg-xl": ".jxl", "public.tiff": ".tiff",
        "com.compuserve.gif": ".gif", "org.webmproject.webp": ".webp", "com.apple.quicktime-movie": ".mov", "public.mpeg-4": ".mp4",
        "com.apple.m4v-video": ".m4v", "com.adobe.raw-image": ".dng", "com.canon.cr2-raw-image": ".cr2", "com.canon.cr3-raw-image": ".cr3",
        "com.canon.crw-raw-image": ".crw", "com.sony.arw-raw-image": ".arw", "com.fuji.raw-image": ".raf", "com.panasonic.rw2-raw-image": ".rw2",
        "com.nikon.raw-image": ".nef", "com.nikon.nrw-raw-image": ".nrw", "com.pentax.raw-image": ".pef", "com.olympus.raw-image": ".orf",
        "com.olympus.or-raw-image": ".orf"}
EDITED = "_edited"


def taken(photo):
    """When it was taken, s since 1970; when it was added where iCloud doesn't know"""
    ms = photo["taken"] if isinstance(photo["taken"], (int, float)) else photo["added"]
    return int(ms // 1000)


def folder(photo):
    """By the clock where it was taken, as the photo's own EXIF has it: a New Year's Eve abroad isn't next year's"""
    offset = photo["zone_offset"]
    zone = datetime.timezone(datetime.timedelta(seconds=offset)) if isinstance(offset, int) and abs(offset) < 86400 else None
    at = datetime.datetime.fromtimestamp(0, datetime.timezone.utc) + datetime.timedelta(seconds=taken(photo))
    return f"{TOP}/{at.astimezone(zone):%Y/%m}"


def split(photo):
    """Its name in iCloud as (stem, ending), fit for a file here and in Photos Cloud (cloud/local.unfit): others can name a photo in the Shared
    Library, and what they write isn't to lead anywhere"""
    name = re.sub(r"[/:\x00-\x1f\x7f\u201b]", "_", unicodedata.normalize("NFC", photo["name"])).encode("utf-8", "replace").decode()
    stem, end = os.path.splitext(name)
    if not re.fullmatch(r"\.\w{1,10}", end):
        stem, end = name, ENDS.get(photo["parts"].get("original", {}).get("type"), "")
    while len(os.fsencode(stem)) > 150:
        stem = stem[:-1]
    return stem.strip().lstrip(".") or short(photo), end


def short(photo):
    return re.sub(r"[^0-9A-Za-z]", "", photo["id"])[:8].upper() or "PHOTO"


def tail(photo, part, again=0):
    """What follows the stem in a part's name; again: how many edits of the photo came before this one, which stay"""
    if part == "original":
        return split(photo)[1]
    more = f"_{again + 1}" if again else ""
    end = ENDS.get(photo["parts"][part]["type"], ".mov" if part.endswith("live") else ".bin")
    if part == "raw" and end == split(photo)[1].lower():
        return "_raw" + end
    return (EDITED + more if part.startswith("edited") else "") + end


def stems(photo):
    """The names it may have, the first of them that is free: its own, then with the beginning of its id"""
    stem = split(photo)[0]
    if not stem.lower().endswith(EDITED):       # it would be taken for another photo's edited one
        yield stem
    yield f"{stem}_{short(photo)}"
    for n in range(2, 1000):
        yield f"{stem}_{short(photo)}_{n}"


def checksum(path):
    """iCloud's fileChecksum of a file: 0x01 and the SHA-1 of two salts and the contents (#6222)"""
    h = hashlib.sha1(b"com.apple.XattrObjectSalt\0com.apple.DataObjectSalt\0", usedforsecurity=False)
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return base64.b64encode(b"\x01" + h.digest()).decode()


def countable(text):
    """Whether iCloud's checksum is of the kind counted here"""
    try:
        raw = base64.b64decode(text, validate=True)
    except ValueError:
        return False
    return len(raw) == 21 and raw[0] == 1
