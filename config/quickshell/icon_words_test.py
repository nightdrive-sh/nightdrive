#!/usr/bin/env python3
"""icon-words.json, the icon pickers' search words (#4814), matches the font: each of Icons.qml's glyphs once, under
Lucide's own name, built from the same lucide-static version. A font update that didn't run
fonts/build-icon-words.py fails here."""

import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
spec = importlib.util.spec_from_file_location("build_icon_words", os.path.join(ROOT, "fonts", "build-icon-words.py"))
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "Icons.qml"), encoding="utf-8") as f:
            cls.by, cls.version = build.font_icons(f.read())
        with open(os.path.join(HERE, "icon-words.json"), encoding="utf-8") as f:
            cls.data = json.load(f)

    def test_each_glyph_once(self):
        names = [i[0] for i in self.data["icons"]]
        self.assertEqual(len(names), len(set(names)))
        codes = {}
        for code, ns in self.by.items():
            for n in ns:
                codes[n] = code
        self.assertTrue(all(n in codes for n in names), [n for n in names if n not in codes][:5])
        self.assertEqual(sorted(codes[n] for n in names), sorted(self.by))

    def test_same_version_as_the_font(self):
        self.assertEqual(self.data["lucide"], self.version)

    def test_an_alias_is_a_word_of_the_canonical_name(self):
        by_code = {code: ns for code, ns in {1: ["album", "square-bookmark"], 2: ["trash-2"]}.items()}
        got = build.build(by_code, {"square-bookmark": ["Photo", "book"]}, "9.9.9")
        self.assertEqual(got["icons"], [["square-bookmark", "album photo book"], ["trash-2", ""]])

    def test_the_offered_icons_are_there(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "plugins", "tasks", "lib"))
        import look
        names = {i[0] for i in self.data["icons"]}
        self.assertEqual([n for n in look.ICONS if n not in names], [])


if __name__ == "__main__":
    unittest.main()
