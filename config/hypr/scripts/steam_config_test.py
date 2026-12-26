#!/usr/bin/env python3
"""Changing Steam's settings files (steam_config.py, #6044): `.github/ci/check.py --test
config/hypr/scripts/steam_config_test.py`. Made-up files in a throwaway folder."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import games_library  # noqa: E402
import steam_config as sc  # noqa: E402

TEXT = ('"Store"\n{\n\t"Software"\n\t{\n\t\t"valve"\n\t\t{\n\t\t\t"apps"\n\t\t\t{\n\t\t\t\t"620"\n\t\t\t\t{\n'
        '\t\t\t\t\t"LastPlayed"\t\t"5"\n\t\t\t\t\t"LaunchOptions"\t\t"A=\\"x {y}\\" %command%"\n\t\t\t\t}\n'
        '\t\t\t\t"7"\n\t\t\t\t{\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n\t"Other"\t\t"C:\\\\x"\n}\n')
APPS = ["Store", "Software", "Valve", "Apps"]


class Edit(unittest.TestCase):
    def at(self, text, *path):
        return sc.get(games_library.parse_vdf(text), [*APPS, *path])

    def test_a_value(self):
        new = sc.edited(TEXT, [([*APPS, "620", "LaunchOptions"], 'B="1\\2"')])
        self.assertEqual(new, TEXT.replace('A=\\"x {y}\\" %command%', 'B=\\"1\\\\2\\"'))
        self.assertEqual(sc.unescape(self.at(new, "620", "LaunchOptions")), 'B="1\\2"')

    def test_new_ones_and_away_again(self):
        for path in (["7", "LaunchOptions"], ["9", "LaunchOptions"], ["9", "deep", "er"]):
            for text in (TEXT, TEXT.replace("\n", "\r\n")):
                new = sc.edited(text, [([*APPS, *path], "-x")])
                self.assertEqual(self.at(new, *path), "-x")
                self.assertEqual(new.count("\n"), new.count("\r\n") or new.count("\n"))
                first = path if path[0] == "7" else path[:1]
                self.assertEqual(sc.edited(new, [([*APPS, *first], None)]), text)

    def test_as_steam_writes_it(self):
        new = sc.edited(TEXT, [([*APPS, "9", "name"], "proton"), ([*APPS, "9", "config"], "")])
        self.assertIn('\t\t\t\t"9"\n\t\t\t\t{\n\t\t\t\t\t"name"\t\t"proton"\n\t\t\t\t\t"config"\t\t""\n\t\t\t\t}\n', new)

    def test_not_there_already(self):
        self.assertEqual(sc.edited(TEXT, [([*APPS, "9"], None), ([*APPS, "7", "x"], None)]), TEXT)

    def test_unknown_files(self):
        for text, path in ((TEXT[:-2], [*APPS, "7", "x"]), ("", [*APPS, "x"]), (TEXT, ["Else", "x"]),
                           (TEXT, [*APPS, "620"]), (TEXT, ["Store", "Other", "x"]), (TEXT + "}", [*APPS, "x"])):
            with self.assertRaises(sc.Unknown):
                sc.edited(text, [(path, "1")])


class Write(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "config.vdf")
        self.put("one")

    def put(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, end=""):
        with open(self.path + end, encoding="utf-8") as f:
            return f.read()

    def test_copies(self):
        os.chmod(self.path, 0o755)
        self.assertFalse(sc.write(self.path, lambda t: t, lambda: False))
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["config.vdf"])
        for text in ("two", "three"):
            self.assertTrue(sc.write(self.path, lambda t, text=text: text, lambda: False))
        self.assertEqual((self.read(), self.read(sc.FIRST), self.read(sc.LAST)), ("three", "one", "two"))
        self.assertEqual([os.stat(self.path + e).st_mode & 0o777 for e in ("", sc.FIRST, sc.LAST)], [0o755, 0o600, 0o600])
        self.assertEqual(len(os.listdir(os.path.dirname(self.path))), 3)

    def test_never_while_steam_runs(self):
        for answers in ([True], [False, True]):
            left = iter(answers)
            with self.assertRaises(sc.Busy):
                sc.write(self.path, lambda t: "two", lambda left=left: next(left))
            self.assertEqual(self.read(), "one")

    def test_nor_when_it_has_just_written(self):
        def runs():
            self.put("steam's")
            return False
        with self.assertRaises(sc.Busy):
            sc.write(self.path, lambda t: "two", runs)
        self.assertEqual(self.read(), "steam's")


if __name__ == "__main__":
    unittest.main()
