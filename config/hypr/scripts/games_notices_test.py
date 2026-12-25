#!/usr/bin/env python3
"""Steam's notices before a game (games_notices.py, #5940): `.github/ci/check.py --test config/hypr/scripts/games_notices_test.py`.
A made-up localconfig.vdf, log and list of windows in a throwaway folder; no Steam starts and no key is sent."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import games_library  # noqa: E402
import games_notices as notices  # noqa: E402

HEAD = '"UserLocalConfigStore"\n{\n\t"friends"\n\t{\n\t\t"PersonaName"\t\t"J\\"{ä"\n\t}\n'
WEB = '\t"WebStorage"\n\t{\n\t\t"Other"\t\t"[{\\"a\\":1}]"\n'
SEEN = ('\t\t"Deck_ConfiguratorInterstitialsVersionSeen_GamepadRecommended"\t\t"1"\n'
        '\t\t"Deck_ConfiguratorInterstitialsCheckbox_GamepadRecommended"\t\t"0"\n'
        '\t\t"Deck_ConfiguratorInterstitialApps_GamepadRecommended"\t\t"[1566200]"\n')
END = '\t}\n\t"streaming"\n\t{\n\t}\n}\n'


class Choice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.file = os.path.join(self.root, "userdata/7/config/localconfig.vdf")
        os.makedirs(os.path.dirname(self.file))

    def write(self, text):
        with open(self.file, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(self.file, 0o640)

    def read(self):
        with open(self.file, encoding="utf-8", newline="") as f:
            return f.read()

    def test_only_the_checkbox_changes(self):
        self.write(HEAD + WEB + SEEN + END)
        self.assertTrue(notices.skip_recommended(lambda: False, self.root))
        self.assertEqual(self.read(), (HEAD + WEB + SEEN + END).replace('Recommended"\t\t"0"', 'Recommended"\t\t"1"'))
        self.assertEqual(os.stat(self.file).st_mode & 0o777, 0o640)
        self.assertEqual(os.listdir(os.path.dirname(self.file)), ["localconfig.vdf"])

    def test_never_shown_yet(self):
        for eol in ("\n", "\r\n"):
            text = (HEAD + WEB + END).replace("\n", eol)
            self.write(text)
            self.assertTrue(notices.skip_recommended(lambda: False, self.root))
            web = games_library.parse_vdf(self.read())["UserLocalConfigStore"]["WebStorage"]
            self.assertEqual([web.get(k) for k in (notices.CHECKBOX, *notices.OTHERS)], ["1", "1", "[]"])
            self.assertEqual(self.read().count("\n"), self.read().count(eol))
            self.assertEqual(web["Other"], '[{\\"a\\":1}]')

    def test_left_alone(self):
        whole = HEAD + WEB + SEEN + END
        self.write(whole)
        self.assertFalse(notices.skip_recommended(lambda: True, self.root), "Steam runs: asked again later")
        self.assertEqual(self.read(), whole)
        came = iter((False, True))
        self.assertFalse(notices.skip_recommended(lambda: next(came), self.root), "Steam started meanwhile")
        self.assertEqual(self.read(), whole)
        for text in (HEAD + "}\n", "", whole.replace('Recommended"\t\t"0"', 'Recommended"\t\t"1"')):
            self.write(text)
            self.assertTrue(notices.skip_recommended(lambda: False, self.root))
            self.assertEqual(self.read(), text)

    def test_written_by_steam_meanwhile(self):
        self.write(HEAD + WEB + SEEN + END)

        def steam():
            self.write(HEAD + WEB + SEEN.replace("1566200", "1566200,42") + END)
            return False
        self.assertFalse(notices.skip_recommended(steam, self.root))
        self.assertIn('[1566200,42]"', self.read())
        self.assertIn('Recommended"\t\t"0"', self.read())


class Log(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log = os.path.join(tmp.name, "logs/console_log.txt")
        os.makedirs(os.path.dirname(self.log))
        self.now = 0.0
        self.say("waiting for user response to ShowInterstitials", app=1)
        self.waiting = notices.Waiting(tmp.name, lambda: self.now)

    def say(self, what, app=42, action=3):
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(f'[2026-12-25 12:12:07] GameAction [AppID {app}, ActionID {action}] : LaunchApp {what} ""\n')

    def after(self, seconds):
        self.now += seconds
        return self.waiting.read()

    def test_a_start_held_and_answered(self):
        self.assertEqual(self.after(9), "", "the old run's doesn't count")
        self.say("waiting for user response to ShowInterstitials")
        self.assertEqual((self.after(0), self.after(1), self.after(1)), ("", "", "42"))
        self.say("changed task to CreatingProcess", app=7)
        self.assertEqual(self.after(1), "42", "another start's steps don't answer it")
        self.say('continues with user response "ShowInterstitials"')
        self.assertEqual(self.after(5), "")

    def test_what_passes_or_isnt_one(self):
        self.say("waiting for user response to ShowInterstitials")
        self.say('continues with user response "ShowInterstitials"')
        self.say("waiting for user response to ShowEula")
        self.assertEqual((self.after(0), self.after(5)), ("", ""))

    def test_gone_with_steam_or_with_time(self):
        self.say("waiting for user response to ShowInterstitials")
        self.assertEqual((self.after(0), self.after(5)), ("", "42"))
        with open(self.log, "a", encoding="utf-8") as f:
            f.write("[2026-12-25 12:20:00] Client version: 1\n")
        self.assertEqual(self.after(1), "")
        self.say("waiting for user response to ShowInterstitials", action=1)
        self.assertEqual((self.after(0), self.after(5), self.after(notices.GIVEN_UP)), ("", "42", ""))


class Answer(unittest.TestCase):
    def keys(self, yes, clients):
        did = []

        def ask(*args):
            did.append(args[-1])
            return json.dumps(clients)
        return notices.answer(yes, ask), did[1:]

    def test_the_newest_of_steams_windows(self):
        clients = [{"address": "0xa", "class": "steam", "title": "Steam", "focusHistoryID": 3},
                   {"address": "0xb", "class": "steam", "title": "Tape to Tape", "focusHistoryID": 1},
                   {"address": "0xc", "class": "firefox", "title": "steam", "focusHistoryID": 0}]
        for yes, key in ((True, "Return"), (False, "Escape")):
            ok, did = self.keys(yes, clients)
            self.assertTrue(ok)
            self.assertEqual(len(did), 2)
            self.assertTrue(all("address:0xb" in d for d in did))
            self.assertIn(f'key = "{key}"', did[1])

    def test_none_of_steams(self):
        self.assertEqual(self.keys(True, [{"address": "0xc", "class": "firefox", "title": "steam"}]), (False, []))
        self.assertEqual(notices.answer(True, lambda *a: ""), False)


if __name__ == "__main__":
    unittest.main()
