#!/usr/bin/env python3
"""Mail's Settings beside the signature (#6270): Mail itself, offscreen in a throwaway home with made-up accounts
(signature_settings_test.py's). General's rows change settings.json, and Sorting lists the rules of the account on show,
where ⌫ or ⏎ ends the one the keys are on. Run it with `.github/ci/check.py --test`."""
import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/mail/app"))
import appkeys  # noqa: E402
import waituntil  # noqa: E402
from signature_settings_test import STUBS, fill  # noqa: E402

RULES = [{"account": "one", "folder": "Work", "sender": "news@example.com"},
         {"account": "one", "folder": "Offers", "domain": "example.net"},
         {"account": "two", "folder": "Work", "sender": "other@example.com"}]
NONE = "No rules yet. Drag a message to one of your folders to make one."


@unittest.skipUnless(appkeys.available() and shutil.which("notmuch"), "needs Quickshell (qs) and notmuch")
class RulesSettings(unittest.TestCase):
    def settings(self, *accounts, rules=()):
        def write(home, env):
            fill(*accounts)(home, env)
            (home / ".config/nightmail/rules.json").write_text(json.dumps({"rules": list(rules)}))
        app = appkeys.App("plugins/mail/app", write, STUBS)
        self.addCleanup(app.close)
        app.until(lambda s: "Hi" in s["texts"])
        app.call("mail", "openSettings")
        app.until(lambda s: "Open messages in" in s["texts"])
        return app

    def kept(self, app, name, what, value):
        def now():
            try:
                return what(json.loads((app.home / ".config/nightmail" / name).read_text()))
            except (OSError, ValueError):       # not written yet
                return None
        waituntil.until(lambda: now() == value, f"{name}: {value!r}", said=lambda: f"{now()!r} {app.output()}")

    def test_general(self):
        app = self.settings("one")
        app.press("Right", "Down", "Right", "Right", "Down", "Right")
        self.kept(app, "settings.json", lambda s: [s.get(k) for k in ("composeFloats", "view", "claudeReads")], [False, 2, "thread"])

    def test_rules(self):
        app = self.settings("one", "two", rules=RULES)
        app.press("3")
        s = app.until(lambda s: "Everyone at example.net" in s["texts"])
        self.assertIn("news@example.com", s["texts"])
        self.assertNotIn("other@example.com", s["texts"], "another account's")
        app.press("Down", "BackSpace")
        self.kept(app, "rules.json", lambda r: [x.get("sender") or x["domain"] for x in r["rules"]], ["example.net", "other@example.com"])
        app.until(lambda s: "news@example.com" not in s["texts"])
        app.press("Return")         # the keys are on the one left
        self.assertIn(NONE, app.until(lambda s: NONE in s["texts"])["texts"])
        self.kept(app, "rules.json", lambda r: [x.get("sender") for x in r["rules"]], ["other@example.com"])

    def test_the_next_rule(self):
        """The keys go to the rule after the one removed, stay on theirs as another goes, and end none from the sidebar"""
        def names(app):
            return [x["sender"][0] for x in json.loads((app.home / ".config/nightmail/rules.json").read_text())["rules"]]
        rules = [{"account": "one", "folder": "Work", "sender": f"{x}@example.com"} for x in "abcdef"]
        app = self.settings("one", rules=rules)
        app.press("3")
        app.until(lambda s: "f@example.com" in s["texts"])
        app.press("Down", "Down", "BackSpace")
        app.until(lambda s: "c@example.com" not in s["texts"])
        app.press("BackSpace")
        app.until(lambda s: "d@example.com" not in s["texts"])
        self.assertEqual(names(app), ["a", "b", "e", "f"])
        new = app.home / ".config/nightmail/new"        # as the sync writes it, whole at once
        new.write_text(json.dumps({"rules": [r for r in rules if r["sender"][0] in "bef"]}))
        new.replace(new.with_name("rules.json"))
        app.until(lambda s: "a@example.com" not in s["texts"])
        app.press("Tab", "BackSpace", "Tab", "Return")
        app.until(lambda s: "e@example.com" not in s["texts"])
        self.assertEqual(names(app), ["b", "f"])


if __name__ == "__main__":
    unittest.main()
