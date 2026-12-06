#!/usr/bin/env python3
"""Steam's appinfo.vdf reader (#4452): `.github/ci/check.py --test config/hypr/scripts/steam_appinfo_test.py`. A small
v29 file (and a v28 one) built here: a game, a tool and a DLC with numbers among their keys; a file of another version,
cut short, empty or missing gives {}. build() is used by games_library_test too."""

import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import steam_appinfo as sa  # noqa: E402


def build(apps, version=29):
    """appinfo.vdf's bytes for apps, {appid: nested dict of str / int (int32) / ("u64", n)}, under appinfo."""
    table = []

    def key(k):
        if version == 28:
            return k.encode() + b"\0"
        if k not in table:
            table.append(k)
        return struct.pack("<I", table.index(k))

    def kv(d):
        out = b""
        for k, v in d.items():
            if isinstance(v, dict):
                out += b"\x00" + key(k) + kv(v)
            elif isinstance(v, str):
                out += b"\x01" + key(k) + v.encode() + b"\0"
            elif isinstance(v, tuple):
                out += b"\x07" + key(k) + struct.pack("<Q", v[1])
            else:
                out += b"\x02" + key(k) + struct.pack("<i", v)
        return out + b"\x08"

    body = b""
    for appid, info in apps.items():
        data = kv({"appinfo": info})
        rest = struct.pack("<IIQ20sI20s", 2, 1700000000, 0, b"\0" * 20, 7, b"\0" * 20) + data
        body += struct.pack("<II", int(appid), len(rest)) + rest
    body += struct.pack("<I", 0)
    if version == 28:
        return struct.pack("<II", sa.V28, 1) + body
    strings = struct.pack("<I", len(table)) + b"".join(s.encode() + b"\0" for s in table)
    return struct.pack("<IIQ", sa.V29, 1, 16 + len(body)) + body + strings


APPS = {
    "620": {"appid": 620, "common": {"name": "Portal 2", "type": "Game", "gameid": ("u64", 620),
                                     "associations": {"0": {"type": "developer", "name": "Valve"}}}},
    "1493710": {"appid": 1493710, "common": {"name": "Proton Experimental", "type": "Tool"}},
    "323180": {"appid": 323180, "common": {"name": "Portal 2 - Soundtrack", "type": "DLC"}, "extended": {"x": "y"}},
    "5": {"appid": 5, "config": {"installdir": "nothing"}},   # no common: left out
}
WANT = {"620": {"name": "Portal 2", "type": "game"}, "1493710": {"name": "Proton Experimental", "type": "tool"},
        "323180": {"name": "Portal 2 - Soundtrack", "type": "dlc"}}


class Parse(unittest.TestCase):
    def test_v29(self):
        self.assertEqual(sa.parse(build(APPS)), WANT)

    def test_v28_inline_keys(self):
        self.assertEqual(sa.parse(build(APPS, version=28)), WANT)

    def test_other_version(self):
        data = bytearray(build(APPS))
        data[0:4] = struct.pack("<I", 0x07564427)
        self.assertEqual(sa.parse(bytes(data)), {})

    def test_cut_short(self):
        data = build(APPS)
        for n in (0, 3, 12, 40, len(data) // 2):
            self.assertEqual(sa.parse(data[:n]), {}, n)

    def test_unknown_value_type(self):
        # Keys in the table: appinfo 0, common 1, name 2: name's string type byte made 9
        data = build({"620": {"common": {"name": "Portal 2", "type": "Game"}}})
        data = data.replace(b"\x01\x02\0\0\0Portal", b"\x09\x02\0\0\0Portal")
        self.assertIn(b"\x09\x02\0\0\0Portal", data)
        self.assertEqual(sa.parse(data), {})

    def test_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "appinfo.vdf")
            with open(path, "wb") as f:
                f.write(build(APPS))
            self.assertEqual(sa.read(path), WANT)
            self.assertEqual(sa.read(os.path.join(d, "missing.vdf")), {})


if __name__ == "__main__":
    unittest.main()
