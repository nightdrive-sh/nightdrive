"""Steam's appinfo.vdf (appcache/appinfo.vdf), read for the name and type of every app it knows (#4452).

Games uses it to tell the games in the library (appcache/librarycache/<appid>/) from tools, demos and soundtracks, and
to name the ones that aren't installed, which have no appmanifest. Only what is needed is read: common.name and
common.type. A file it can't read, or of a version it doesn't know, gives {}: Games then lists only what is installed.

The format (binary, little-endian), as Steam writes it since 2023 (v29, magic 0x07564429; v28, 0x07564428, is the same
without the string table):
  header   magic u32, universe u32, and in v29 the string table's offset u64
  per app  appid u32 (0 ends the list), size u32 (of the rest of the entry), info state u32, last updated u32,
           access token u64, SHA-1 20 bytes, change number u32, binary SHA-1 20 bytes, then binary KeyValues
  KeyValues  a type byte, a key (v29: u32 index into the string table; v28: a NUL-terminated string), a value:
           0 a nested block up to its end byte 8, 1 a NUL-terminated string, 2/4/6 an int32, 3 a float32, 7/10 a
           64-bit int; 8 (or 11) ends the block
  strings  (v29, at the offset) count u32, then that many NUL-terminated strings"""

import struct

V28, V29 = 0x07564428, 0x07564429
# appid, size, info state, last updated, access token, SHA-1, change number, binary SHA-1
ENTRY = struct.Struct("<IIIIQ20sI20s")
# Bytes after the size field that come before the KeyValues
ENTRY_REST = ENTRY.size - 8
# Fixed-size values by type byte
FIXED = {2: 4, 3: 4, 4: 4, 6: 4, 7: 8, 10: 8}
ENDS = (8, 11)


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


def parse(data):
    """appinfo.vdf's bytes as {appid (str): {"name", "type"}}, type lower-cased ("game", "tool", "dlc" …); {} for a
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
            common = kv.get("appinfo", {}).get("common", {})
            if isinstance(common, dict):
                name, kind = common.get("name"), common.get("type")
                if isinstance(name, str) and isinstance(kind, str):
                    out[str(appid)] = {"name": name, "type": kind.lower()}
            pos = end
        raise _Bad("no end marker")
    except (_Bad, struct.error, IndexError, RecursionError):
        return {}


def read(path):
    """appinfo.vdf at path, as parse() gives it; {} when it can't be read."""
    try:
        with open(path, "rb") as f:
            return parse(f.read())
    except OSError:
        return {}
