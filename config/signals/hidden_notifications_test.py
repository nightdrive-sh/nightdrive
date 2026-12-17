"""signals_recent without the notifications Access keeps from Claude (hidden_notifications.py, #3769):
python3 hidden_notifications_test.py. Access › Notifications' hidden apps by name; Mail's own notifications by what a
stand-in for `nightmail blocked-notifications` says; what can't be told hides."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blocked_mail  # noqa: E402
import hidden_notifications  # noqa: E402


def note(app, summary, body=""):
    return {"t": "notification.received", "ts": 1795800000, "data": {"app": app, "summary": summary, "body": body}}


SIGNALS = [{"t": "wake", "data": {}},
           note("Slack", "Matti", "lunch?"),
           note("Signal", "Liisa", "the code is 4821"),
           note("Mail", "Bank", "Your statement"),
           note("Mail", "Matti", "Re: plans")]

FAKE = """#!/bin/sh
[ "$1" = blocked-notifications ] && [ "$NIGHTDRIVE_MCP" = 1 ] || exit 2
cat > "$(dirname "$0")/stdin"; printf '%s' "$NIGHTDRIVE_MCP_OPTIONS" > "$(dirname "$0")/options"
echo "$ANSWER"
"""


class Keep(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = os.path.join(self.dir, "nightmail")
        with open(self.fake, "w") as f:
            f.write(FAKE)
        os.chmod(self.fake, 0o755)

    def keep(self, options_from, answer="[true, false]"):
        env = {"ANSWER": answer}
        if options_from is not None:
            env["NIGHTDRIVE_MCP_OPTIONS_FROM"] = options_from
        with mock.patch.object(blocked_mail, "NIGHTMAIL", self.fake), mock.patch.dict(os.environ, env):
            if options_from is None:
                os.environ.pop("NIGHTDRIVE_MCP_OPTIONS_FROM", None)
            return [s["t"] + ":" + s["data"].get("summary", "") for s in hidden_notifications.keep(SIGNALS)]

    def test_hidden_apps_by_name(self):
        got = self.keep(json.dumps({"notifications": {"apps": ["signal"]}}))
        self.assertEqual(got, ["wake:", "notification.received:Matti", "notification.received:Bank",
                               "notification.received:Matti"])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "stdin")))   # nothing blocked in Mail: not asked

    def test_mail_says_which(self):
        got = self.keep(json.dumps({"notifications": {"apps": []}, "mail": {"blocked": ["bank.fi"]}}))
        self.assertEqual(got, ["wake:", "notification.received:Matti", "notification.received:Liisa",
                               "notification.received:Matti"])
        with open(os.path.join(self.dir, "stdin")) as f:
            rows = json.load(f)
        self.assertEqual([r["summary"] for r in rows], ["Bank", "Matti"])   # only Mail's, as notify.py shows them
        self.assertTrue(rows[0]["time"])
        with open(os.path.join(self.dir, "options")) as f:
            self.assertEqual(json.load(f), {"blocked": ["bank.fi"]})

    def test_mail_hidden_as_an_app_isnt_asked(self):
        got = self.keep(json.dumps({"notifications": {"apps": ["Mail"]}, "mail": {"blocked": ["bank.fi"]}}))
        self.assertEqual(len(got), 3)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "stdin")))

    def test_a_terminal_keeps_all(self):
        self.assertEqual(len(self.keep(None)), 5)        # --for-claude in a terminal: no lists

    def test_what_cant_be_told_hides(self):
        self.assertEqual(self.keep("not json"), ["wake:"])
        self.assertEqual(self.keep(json.dumps({"notifications": {"apps": True}})), ["wake:"])
        blocked = json.dumps({"mail": {"blocked": ["x.y"]}})
        self.assertEqual(self.keep(blocked, answer="oops"), ["wake:", "notification.received:Matti",
                                                             "notification.received:Liisa"])

    def test_no_notifications_untouched(self):
        signals = [{"t": "wake", "data": {}}]
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP_OPTIONS_FROM": "not json"}):
            self.assertIs(hidden_notifications.keep(signals), signals)


if __name__ == "__main__":
    unittest.main()
