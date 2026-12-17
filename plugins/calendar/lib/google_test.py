#!/usr/bin/env python3
"""A Google account's calendars (#4068): `.github/ci/check.py --test plugins/calendar/lib/google_test.py`.

sources.py's [google NAME] and its vdirsyncer pair (none without a token, so the timer never opens a browser),
calendars.py's names and read-only calendars, google.py's sign-in address and token copies, and google_move.py taking
an ICS calendar into the account. Everything is a temporary folder; the keyring is stood in for, never asked.
"""

import base64
import hashlib
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import calendars  # noqa: E402
import colors  # noqa: E402
import google  # noqa: E402
import google_move  # noqa: E402
import remind  # noqa: E402
import sources  # noqa: E402
import sync_signals  # noqa: E402

GROUP = "abc123@group.calendar.google.com"
ICS_URL = f"https://calendar.google.com/calendar/ical/{urllib.parse.quote(GROUP)}/private-x/basic.ics"
CONF = f"""# mine
[google work]
address = me@example.com
client-id = 1-x.apps.googleusercontent.com
client-secret-cmd = echo s3

[ics home]
name = Home
color = #4F8FE6
url-cmd = echo {ICS_URL}

[ics other]
name = Other
url-cmd = echo https://calendar.google.com/calendar/ical/someone%40example.org/private-y/basic.ics
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.root = root
        saved = {(sources, "DATA_DIR"): root / "data", (sources, "CALENDARS"): root / "config/calendars.conf",
                 (sources, "CONFIG_DIR"): root / "config", (sources, "VDIRSYNCER_CONFIG"): root / "config/vdirsyncer",
                 (sources, "STATE_DIR"): root / "state", (colors, "COLORS"): root / "config/colors.json",
                 (remind, "SEEN"): root / "state/reminded.json",
                 (remind, "SNOOZED"): root / "state/snoozed.json",
                 (sync_signals, "SNAPSHOT"): root / "state/before-sync.json",
                 (google_move, "forget"): lambda ics: self.forgot.append(ics),
                 (sources.contacts, "ACCOUNTS"): root / "none.conf"}
        self.saved = [(m, n, getattr(m, n)) for m, n in saved]
        for (m, n), v in saved.items():
            setattr(m, n, v)
        self.forgot = []
        self.env = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = str(root / "run")
        (root / "config").mkdir()
        (root / "state").mkdir()
        sources.CALENDARS.write_text(CONF)

    def tearDown(self):
        for m, n, v in self.saved:
            setattr(m, n, v)
        if self.env is None:
            os.environ.pop("XDG_RUNTIME_DIR", None)
        else:
            os.environ["XDG_RUNTIME_DIR"] = self.env
        self.tmp.cleanup()

    def folder(self, path, displayname=None):
        p = sources.DATA_DIR / path
        p.mkdir(parents=True)
        if displayname:
            (p / "displayname").write_text(displayname)
        (p / "e.ics").write_text("BEGIN:VCALENDAR\nEND:VCALENDAR\n")
        return p


class SourcesTest(Base):
    def test_google_section(self):
        s = next(s for s in sources.sources() if s["name"] == "work")
        self.assertEqual((s["kind"], s["google"], s["user"], s["client_id"]),
                         ("caldav", True, "me@example.com", "1-x.apps.googleusercontent.com"))

    def test_pair_only_when_signed_in(self):
        self.assertEqual(sources.write(), [])      # no token: no pair, no browser from the timer
        token = sources.google_token("work")
        token.parent.mkdir(parents=True)
        token.write_text("{}")
        self.assertEqual([s["name"] for s in sources.write()], ["work"])
        text = sources.VDIRSYNCER_CONFIG.read_text()
        self.assertIn('type = "google_calendar"', text)
        self.assertIn(f'token_file = "{token}"', text)
        self.assertIn('client_secret.fetch = ["command", "sh", "-c", "echo s3"]', text)
        self.assertNotIn("s3\n", text.replace('"echo s3"', ""))

    def test_missing_client(self):
        sources.CALENDARS.write_text("[google work]\naddress = me@example.com\n")
        with self.assertRaises(SystemExit):
            sources.sources()


class CalendarsTest(Base):
    def test_names_and_read_only(self):
        sources.CALENDARS.write_text(CONF.replace("echo s3\n", "echo s3\nname me@example.com = Work\n"))
        self.folder("work/me@example.com", "me@example.com")
        self.folder("work/fi.finnish#holiday@group.v.calendar.google.com", "Holidays")
        self.folder("work/default")                 # an ICS calendar's of the same name: not the account's
        found = {c["id"]: c for c in calendars.calendars() if c["source"] == "work"}
        self.assertEqual(sorted(found), ["work/fi.finnish#holiday@group.v.calendar.google.com", "work/me@example.com"])
        self.assertEqual((found["work/me@example.com"]["name"], found["work/me@example.com"]["read_only"]),
                         ("Work", False))
        self.assertTrue(found["work/fi.finnish#holiday@group.v.calendar.google.com"]["read_only"])


class MoveTest(Base):
    def test_ics_into_account(self):
        self.folder("home/default")
        self.folder(f"work/{GROUP}", "Koti")
        self.folder("other/default")
        colors.save({"home/default": "#7ae2de"})
        remind.SEEN.write_text(json.dumps({"home/default|u1|2026-12-01|x": "end", "acc/a|u2": "end"}))
        sync_signals.SNAPSHOT.write_text(json.dumps({"events": {"home/default/e.ics": [1], "acc/a/f.ics": [2]}}))
        moved = google_move.move("work")
        self.assertEqual(moved, [("Home", f"work/{GROUP}")])
        conf = sources.CALENDARS.read_text()
        self.assertNotIn("[ics home]", conf)
        self.assertIn("[ics other]", conf)          # not one of the account's: stays
        self.assertIn("= Home\n\n[ics other]", conf)  # sections stay apart by their blank line
        self.assertIn("# mine", conf)               # the user's comments stay
        self.assertIn(f"client-secret-cmd = echo s3\nname {GROUP} = Home\n", conf)
        self.assertEqual(colors.chosen(), {f"work/{GROUP}": "#7ae2de"})
        self.assertEqual(json.loads(remind.SEEN.read_text()),
                         {f"work/{GROUP}|u1|2026-12-01|x": "end", "acc/a|u2": "end"})
        self.assertEqual(json.loads(sync_signals.SNAPSHOT.read_text()), {"events": {"acc/a/f.ics": [2]}})
        self.assertFalse((sources.DATA_DIR / "home").exists())
        self.assertEqual(self.forgot, ["home"])
        home = next(c for c in calendars.calendars() if c["id"] == f"work/{GROUP}")
        self.assertEqual((home["name"], home["read_only"]), ("Home", False))

    def test_conf_colour_when_none_picked(self):
        self.folder(f"work/{GROUP}", "Koti")
        google_move.move("work")
        self.assertEqual(colors.chosen(), {f"work/{GROUP}": "#4f8fe6"})

    def test_nothing_synced_yet(self):
        with self.assertRaises(SystemExit):
            google_move.move("work")
        self.assertIn("[ics home]", sources.CALENDARS.read_text())

    def test_calendar_id(self):
        self.assertEqual(google_move.ics_calendar_id(ICS_URL), GROUP)
        self.assertEqual(google_move.ics_calendar_id("https://example.com/cal.ics"), "")


class SignInTest(Base):
    def test_auth_url(self):
        verifier, challenge = google.pkce()
        digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(challenge, digest)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(
            google.auth_url("cid", "http://127.0.0.1:5", challenge, "st", "me@example.com")).query)
        self.assertEqual({k: v[0] for k, v in q.items() if k != "code_challenge"}, {
            "client_id": "cid", "redirect_uri": "http://127.0.0.1:5", "response_type": "code",
            "scope": google.SCOPE, "access_type": "offline", "prompt": "consent", "code_challenge_method": "S256",
            "state": "st", "login_hint": "me@example.com"})

    def test_tokens_and_save(self):
        kept = {"work": {"refresh_token": "r1", "access_token": "a1"}}
        saved = (google, "keyring_get"), (google, "keyring_put")
        old = [getattr(m, n) for m, n in saved]
        google.keyring_get = lambda name: kept.get(name)
        google.keyring_put = lambda name, token: kept.__setitem__(name, token)
        try:
            self.assertEqual(google.tokens(["work", "nobody"]), 1)   # nobody isn't signed in
            path = google.sources.google_token("work")
            self.assertEqual(json.loads(path.read_text()), kept["work"])
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            # vdirsyncer refreshed the access token: it goes back, and the next copy leaves the fresher file alone
            path.write_text(json.dumps({"refresh_token": "r1", "access_token": "a2"}))
            google.save(["work"])
            self.assertEqual(kept["work"]["access_token"], "a2")
            kept["work"] = {"refresh_token": "r1", "access_token": "a1"}
            google.tokens(["work"])
            self.assertEqual(json.loads(path.read_text())["access_token"], "a2")
        finally:
            for (m, n), v in zip(saved, old):
                setattr(m, n, v)


if __name__ == "__main__":
    unittest.main()
