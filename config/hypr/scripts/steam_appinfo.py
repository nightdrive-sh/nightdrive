"""Steam's appinfo (appcache/appinfo.vdf, or since 12/2026 the files of appcache/appinfo/), read for the name and type
of every app it knows (#4452).

Two things more for a game's settings (games_settings.py, #6044): the systems a game is made for (common.oslist), and
the Proton versions Steam knows, each with the name it is chosen by, from the entry that lists them (TOOLS_APP).

Games uses it to tell the games in the library (appcache/librarycache/<appid>/) from tools, demos and soundtracks, and
to name the ones that aren't installed, which have no appmanifest. Only what is needed is read. A file it can't read, or of a version it doesn't know, gives {}: Games then says it can't read the library.

The one file's format (binary, little-endian), as Steam wrote it from 2023 (v29, magic 0x07564429; v28, 0x07564428, is
the same without the string table):
  header   magic u32, universe u32, and in v29 the string table's offset u64
  per app  appid u32 (0 ends the list), size u32 (of the rest of the entry), info state u32, last updated u32,
           access token u64, SHA-1 20 bytes, change number u32, binary SHA-1 20 bytes, then binary KeyValues
  KeyValues  a type byte, a key (v29: u32 index into the string table; v28: a NUL-terminated string), a value:
           0 a nested block up to its end byte 8, 1 a NUL-terminated string, 2/4/6 an int32, 3 a float32, 7/10 a
           64-bit int; 8 (or 11) ends the block
  strings  (v29, at the offset) count u32, then that many NUL-terminated strings

Steam's update of 12/2026 split it into appcache/appinfo/appinfo_00.vdf … appinfo_ff.vdf (v2a, magic 0x0756442A;
#5685), each with its own share of the apps and a string table of its own. One without apps is only its header, or isn't there at all: Steam wrote all 256 where it split an
old file, but only those it needed where it began afresh (35 of them missing on one computer, the same that were empty on
another; #6044), so a missing one tells nothing:
  header   11 u32: magic, universe, this file's number, how many files, apps, the index's size, strings, their size,
           the data's size, CRC-32 of the index and strings, CRC-32 of the header before it
  index    per app 80 bytes: appid u32, its place in the data u32, its size u32, then what isn't needed here
  strings  NUL-terminated, one after another
  data     per app a SHA-1 (20 bytes) of what follows, then binary KeyValues as in v29"""

import glob
import os
import struct

V28, V29, V2A = 0x07564428, 0x07564429, 0x0756442A
# appid, size, info state, last updated, access token, SHA-1, change number, binary SHA-1
ENTRY = struct.Struct("<IIIIQ20sI20s")
# Bytes after the size field that come before the KeyValues
ENTRY_REST = ENTRY.size - 8
# One of the split files: its header, an app's line in the index (appid, place, size), and the SHA-1 before its data
PART = struct.Struct("<11I")
PART_ENTRY = struct.Struct("<III68x")
SHA1 = 20
# Fixed-size values by type byte
FIXED = {2: 4, 3: 4, 4: 4, 6: 4, 7: 8, 10: 8}
ENDS = (8, 11)
TOOLS_APP = "891390"    # "SteamPlay 2.0 Manifests": extended.compat_tools


class _Bad(Exception):
    """The file isn't what it should be: the whole read gives {}."""


def _cstr(data, pos):
    end = data.find(b"\0", pos)
    if end < 0:
        raise _Bad("unterminated string")
    return data[pos:end].decode("utf-8", "replace"), end + 1


def _strings(data, offset):
    if offset + 4 > len(data):
        raise _Bad("string table past the end")
    (count,) = struct.unpack_from("<I", data, offset)
    pos, out = offset + 4, []
    for _ in range(count):
        s, pos = _cstr(data, pos)
        out.append(s)
    return out


def _kv(data, pos, end, table):
    """One block of binary KeyValues from pos, as a dict (numbers kept as ints/floats); returns it and where it ended."""
    out = {}
    while pos < end:
        kind = data[pos]
        pos += 1
        if kind in ENDS:
            return out, pos
        if table is not None:
            if pos + 4 > end:
                raise _Bad("key past the entry")
            (i,) = struct.unpack_from("<I", data, pos)
            if i >= len(table):
                raise _Bad("key not in the string table")
            key, pos = table[i], pos + 4
        else:
            key, pos = _cstr(data, pos)
        if kind == 0:
            out[key], pos = _kv(data, pos, end, table)
        elif kind == 1:
            out[key], pos = _cstr(data, pos)
        elif kind in FIXED:
            n = FIXED[kind]
            if pos + n > end:
                raise _Bad("value past the entry")
            out[key] = struct.unpack_from({2: "<i", 3: "<f", 4: "<i", 6: "<i", 7: "<Q", 10: "<q"}[kind], data, pos)[0]
            pos += n
        else:
            raise _Bad(f"unknown type {kind}")
    raise _Bad("block without an end")


def _tools(extended):
    """{the name it is chosen by: {"appid", "name", "aliases"}} of the tools that run Windows games."""
    tools = extended.get("compat_tools") if isinstance(extended, dict) else None
    return {key: {"appid": str(t.get("appid", "")), "name": t.get("display_name") or key,
                  "aliases": [a for a in str(t.get("aliases", "")).split(",") if a]}
            for key, t in (tools.items() if isinstance(tools, dict) else ())
            if isinstance(t, dict) and t.get("from_oslist") == "windows"}


def _app(out, appid, kv):
    """Adds the app's name and type to out, when it has both, with what a game's settings need."""
    info = kv.get("appinfo")
    common = info.get("common") if isinstance(info, dict) else None
    if isinstance(common, dict):
        name, kind = common.get("name"), common.get("type")
        if isinstance(name, str) and isinstance(kind, str):
            app = out[str(appid)] = {"name": name, "type": kind.lower()}
            if isinstance(common.get("oslist"), str):
                app["os"] = common["oslist"]
            if str(appid) == TOOLS_APP:
                app["tools"] = _tools(info.get("extended"))


def parse(data):
    """appinfo.vdf's bytes as {appid (str): {"name", "type", "os"?, "tools"?}}, type lower-cased ("game", "tool", "dlc" …); {} for a
    file that isn't v28/v29 or is cut short."""
    try:
        if len(data) < 8:
            return {}
        magic, _universe = struct.unpack_from("<II", data, 0)
        if magic == V29:
            if len(data) < 16:
                return {}
            (offset,) = struct.unpack_from("<Q", data, 8)
            table, pos = _strings(data, offset), 16
        elif magic == V28:
            table, pos, offset = None, 8, len(data)
        else:
            return {}
        out = {}
        while pos + 4 <= offset:
            (appid,) = struct.unpack_from("<I", data, pos)
            if appid == 0:
                return out
            if pos + ENTRY.size > offset:
                raise _Bad("entry header past the end")
            _, size = struct.unpack_from("<II", data, pos)
            start, end = pos + ENTRY.size, pos + 8 + size
            if size < ENTRY_REST or end > offset:
                raise _Bad("entry past the end")
            kv, _ = _kv(data, start, end, table)
            _app(out, appid, kv)
            pos = end
        raise _Bad("no end marker")
    except (_Bad, struct.error, IndexError, RecursionError):
        return {}


def parse_part(data):
    """One of the split files' bytes, as parse() gives them, or None when it isn't one (an empty one gives {})."""
    try:
        magic, _, _, _, count, index, nstrings, strings, size, _, _ = PART.unpack_from(data, 0)
        base = PART.size + index + strings
        if magic != V2A or index != count * PART_ENTRY.size or len(data) != base + size:
            return None
        table, pos = [], PART.size + index
        for _ in range(nstrings):
            text, pos = _cstr(data, pos)
            table.append(text)
        out = {}
        for i in range(count):
            appid, place, length = PART_ENTRY.unpack_from(data, PART.size + i * PART_ENTRY.size)
            if place + length > size:
                raise _Bad("app past the end")
            kv, _ = _kv(data, base + place + SHA1, base + place + length, table)
            _app(out, appid, kv)
        return out
    except (_Bad, struct.error, IndexError, RecursionError):
        return None


def files(cache):
    """The files that hold the appinfo in Steam's appcache folder: the split ones, or the one of older Steam. When both
    are there (Steam went from one to the other), the ones written last. [] for none."""
    one = os.path.join(cache, "appinfo.vdf")
    split = sorted(glob.glob(os.path.join(cache, "appinfo", "appinfo_*.vdf")))

    def written(paths):
        try:
            return max(os.stat(p).st_mtime_ns for p in paths)
        except (OSError, ValueError):
            return -1
    return max([split, [one]], key=written) if split or os.path.isfile(one) else []


def read(paths):
    """The apps of files()' paths together, as parse() gives them; {} when any of them can't be read, as a
    library with some games missing would look whole."""
    out = {}
    for path in paths:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return {}
        part = data[:4] == struct.pack("<I", V2A)
        apps = parse_part(data) if part else parse(data)
        if apps is None or not (apps or part):   # a split file may have no apps, the one file always has some
            return {}
        out.update(apps)
    return out
