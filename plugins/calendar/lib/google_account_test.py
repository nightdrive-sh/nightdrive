#!/usr/bin/env python3
"""The Google accounts' state, removal and sign-in (#4081): `.github/ci/check.py --test plugins/calendar/lib/google_account_test.py`.

google_account.py's status (the keyring's, and Google's answer to a refresh), remove (the section, the keyring entries,
the folders and state, an ICS calendar of the same name left alone), and google.py's login end to end against its own
loopback: a stand-in browser brings the code back, and the exchange is stood in for. Everything is a temporary folder;
the keyring and Google are stood in for, never asked.
"""

import io
import json
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import colors  # noqa: E402
import google  # noqa: E402
import google_account  # noqa: E402
import google_move  # noqa: E402
import remind  # noqa: E402
import sources  # noqa: E402
import sync_signals  # noqa: E402
from google_test import Base  # noqa: E402

TWO = """# mine
[google work]
address = me@example.com
client-id = 1-x.apps.googleusercontent.com
client-secret-cmd = echo s3

[google old]
address = old@example.com
client-id = 2-y.apps.googleusercontent.com
client-secret-cmd = echo s4
name old@example.com = Old

[ics family]
name = Family
url-cmd = echo https://example.com/f.ics
"""


class Stubs(Base):
    """The keyring as a dict, and every secret-tool and Google call recorded instead of made"""

    def setUp(self):
        super().setUp()
        sources.CALENDARS.write_text(TWO)
        self.kept = {"work": {"refresh_token": "r1", "access_token": "a1"}}
        self.cleared, self.posted = [], []
        stubs = {(google, "keyring_get"): lambda name: self.kept.get(name),
                 (google, "keyring_put"): lambda name, token: self.kept.__setitem__(name, token),
                 (google, "logout"): lambda name: self.kept.pop(name, None),
                 (google_account.subprocess, "run"): self.fake_run,
                 (google_account.urllib.request, "urlopen"): self.fake_urlopen}
        self.stubbed = [(m, n, getattr(m, n)) for m, n in stubs]
        for (m, n), v in stubs.items():
            setattr(m, n, v)
        self.answer = None      # what Google says to a refresh: None is 200, else an HTTPError's JSON

    def tearDown(self):
        for m, n, v in self.stubbed:
            setattr(m, n, v)
        super().tearDown()

    def fake_run(self, cmd, **kw):
        if cmd[:2] == ["secret-tool", "clear"]:
            self.cleared.append(cmd[2:])
        out = cmd[2][5:] if cmd[:2] == ["sh", "-c"] and cmd[2].startswith("echo ") else ""
        return type("Done", (), {"returncode": 0, "stdout": out + "\n", "stderr": ""})()

    def fake_urlopen(self, req, timeout=None):
        self.posted.append((req.full_url, urllib.parse.parse_qs(req.data.decode())))
        if self.answer:
            raise urllib.error.HTTPError(req.full_url, 400, "Bad", {}, io.BytesIO(json.dumps(self.answer).encode()))
        return io.BytesIO(b"{}")


class StatusTest(Stubs):
    def test_keyring_only(self):
        self.folder("work/me@example.com")
        self.folder("work/default")             # an ICS calendar's of the same name: not one of the account's
        rows = google_account.status()
        self.assertEqual([(r["name"], r["address"], r["state"], r["calendars"]) for r in rows],
                         [("work", "me@example.com", "signed_in", 1), ("old", "old@example.com", "signed_out", 0)])
        self.assertEqual(self.posted, [])        # no --check: Google isn't asked

    def test_check_asks_google(self):
        rows = google_account.status(check=True)
        self.assertEqual(rows[0]["state"], "signed_in")
        url, body = self.posted[0]
        self.assertEqual((url, body["grant_type"], body["refresh_token"], body["client_secret"]),
                         (google.TOKEN_URL, ["refresh_token"], ["r1"], ["s3"]))
        self.assertEqual(len(self.posted), 1)   # old has no token: nothing to ask

    def test_signed_out_by_google(self):
        self.answer = {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
        self.assertEqual(google_account.status(check=True)[0]["state"], "expired")

    def test_other_error_isnt_expired(self):
        self.answer = {"error": "invalid_client"}
        row = google_account.status(check=True)[0]
        self.assertEqual((row["state"], row["problem"]), ("unknown", "invalid_client"))


class RemoveTest(Stubs):
    def test_remove(self):
        self.kept["old"] = {"refresh_token": "r2"}
        self.folder("old/old@example.com")
        self.folder("old/default")              # an ICS calendar named old too: its folder stays
        (sources.STATUS_DIR / "old").mkdir(parents=True)
        colors.save({"old/old@example.com": "#7ae2de", "old/default": "#4f8fe6", "work/me@example.com": "#83d998"})
        remind.SEEN.write_text(json.dumps({"old/old@example.com|u1": "end", "work/me@example.com|u2": "end",
                                           "old/default|u3": "end"}))      # the ICS calendar's reminder stays given
        sync_signals.SNAPSHOT.write_text(json.dumps(
            {"events": {"old/old@example.com/a.ics": [1], "old/default/b.ics": [2]}}))
        google_account.remove("old")
        conf = sources.CALENDARS.read_text()
        self.assertNotIn("[google old]", conf)
        self.assertIn("client-secret-cmd = echo s3\n\n[ics family]", conf)   # the rest as it was, blank line kept
        self.assertIn("# mine", conf)
        self.assertNotIn("old", self.kept)
        self.assertIn(["service", google.KEYRING_SERVICE, "google-client", "old"], self.cleared)
        self.assertEqual(self.posted[0][0], google_account.REVOKE_URL)
        self.assertEqual(self.posted[0][1]["token"], ["r2"])
        self.assertFalse((sources.DATA_DIR / "old/old@example.com").exists())
        self.assertTrue((sources.DATA_DIR / "old/default").exists())
        self.assertFalse((sources.STATUS_DIR / "old").exists())
        self.assertEqual(colors.chosen(), {"old/default": "#4f8fe6", "work/me@example.com": "#83d998"})
        self.assertEqual(json.loads(remind.SEEN.read_text()), {"work/me@example.com|u2": "end", "old/default|u3": "end"})
        self.assertEqual(json.loads(sync_signals.SNAPSHOT.read_text()),
                         {"events": {"old/default/b.ics": [2]}})

    def test_no_such_account(self):
        with self.assertRaises(SystemExit):
            google_account.remove("nobody")
        self.assertEqual(sources.CALENDARS.read_text(), TWO)


class LoginTest(Stubs):
    """login() end to end: its loopback server, the state check and the token kept, with a browser that answers"""

    def browse(self, answer):
        def popen(cmd, **kw):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(cmd[1]).query)
            self.asked = q
            reply = dict(answer, state=answer.get("state", q["state"][0]))
            url = q["redirect_uri"][0] + "/?" + urllib.parse.urlencode(reply)
            threading.Thread(target=lambda: urllib.request.urlopen(url, timeout=5).read(), daemon=True).start()
        return popen

    def login(self, answer):
        old = google.subprocess.Popen, google.exchange
        google.subprocess.Popen = self.browse(answer)
        google.exchange = lambda cid, secret, code, redirect, verifier: {"refresh_token": "new-" + code, "cid": cid}
        google.urllib.request.urlopen = self.stubbed[-1][2]   # the browser's request is real, to the loopback
        try:
            google.login("old")
        finally:
            google.subprocess.Popen, google.exchange = old

    def test_signed_in(self):
        sys.stdout, out = io.StringIO(), sys.stdout
        try:
            self.login({"code": "c1"})
        finally:
            sys.stdout = out
        self.assertEqual(self.kept["old"], {"refresh_token": "new-c1", "cid": "2-y.apps.googleusercontent.com"})
        self.assertEqual(self.asked["login_hint"], ["old@example.com"])

    def test_refused(self):
        with self.assertRaises(SystemExit) as e:
            self.login({"error": "admin_policy_enforced"})
        self.assertIn("Workspace admin", str(e.exception))
        self.assertNotIn("old", self.kept)

    def test_someone_elses_answer(self):
        with self.assertRaises(SystemExit):
            self.login({"code": "c1", "state": "not-ours"})
        self.assertNotIn("old", self.kept)


if __name__ == "__main__":
    unittest.main()
