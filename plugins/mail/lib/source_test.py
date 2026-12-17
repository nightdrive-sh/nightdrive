#!/usr/bin/env python3
"""A message's source (source.py, #5077): View Source's header block and body as the file has them, a long message
shown in part, Save .eml never over a file, and mail_thread's headers: true (browse.py). Each test builds a throwaway
notmuch database. Needs notmuch."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import source  # noqa: E402

FIRST = ("Received: from mx.b.c by mx.x.y; Thu, 29 Oct 2026 10:00:01 +0200\n"
         "Authentication-Results: mx.x.y; dkim=pass header.d=b.c; spf=pass smtp.mailfrom=b.c\n"
         "From: Maija <maija@b.c>\nTo: Me <me@x.y>\nSubject: =?utf-8?q?Hei_/_moi?=\nMessage-ID: <m1@b.c>\n"
         "List-Id: <news.b.c>\nX-Mailer: Test\nDate: Thu, 29 Oct 2026 10:00:00 +0200\n\nHello\n\nSecond paragraph\n")
REPLY = ("From: Me <me@x.y>\r\nTo: Maija <maija@b.c>\r\nSubject: Re: Hei\r\nMessage-ID: <m2@x.y>\r\n"
         "In-Reply-To: <m1@b.c>\r\nDate: Fri, 30 Oct 2026 10:00:00 +0200\r\n\r\nThanks\r\n")


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class Source(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="nightmail-source-"))
        self.addCleanup(shutil.rmtree, self.dir)
        root = self.dir / "mail"
        for i, (mid, text) in enumerate([("m1@b.c", FIRST), ("m2@x.y", REPLY)]):
            folder = root / "acc" / "INBOX"
            for sub in ("cur", "new", "tmp"):
                (folder / sub).mkdir(parents=True, exist_ok=True)
            (folder / "cur" / f"{i}:2,S").write_bytes(text.encode())
        (self.dir / "notmuch").write_text(f"[database]\npath={root}\n[new]\ntags=inbox;\n")
        self.env = {**os.environ, "NOTMUCH_CONFIG": str(self.dir / "notmuch"), "XDG_CONFIG_HOME": str(self.dir / "config"),
                    "XDG_CACHE_HOME": str(self.dir / "cache")}
        self.env.pop("NOTMUCH_PROFILE", None)
        subprocess.run(["notmuch", "new", "--quiet"], env=self.env, check=True, capture_output=True)

    def lib(self, script, *args):
        return subprocess.run([sys.executable, str(HERE / script), *args], env=self.env, capture_output=True, text=True)

    def show(self, ident):
        return json.loads(self.lib("source.py", "show", ident).stdout)

    def thread_id(self):
        return "thread:" + subprocess.run(["notmuch", "search", "--output=threads", "id:m1@b.c"], env=self.env,
                                          capture_output=True, text=True).stdout.strip().removeprefix("thread:")

    def test_headers_then_body_as_the_file_has_them(self):
        r = self.show("m1@b.c")
        self.assertTrue(r["headers"].startswith("Received: from mx.b.c"))
        self.assertIn("dkim=pass", r["headers"])
        self.assertIn("Subject: =?utf-8?q?Hei_/_moi?=", r["headers"])   # not decoded: the source as it came
        self.assertNotIn("Hello", r["headers"])
        self.assertEqual(r["body"], "Hello\n\nSecond paragraph\n")
        self.assertEqual((r["size"], r["cut"]), (len(FIRST), 0))

    def test_crlf_shows_as_lines(self):
        r = self.show("m2@x.y")
        self.assertNotIn("\r", r["headers"] + r["body"])
        self.assertTrue(r["headers"].endswith("+0200"))
        self.assertEqual(r["body"], "Thanks\n")

    def test_a_thread_means_its_newest(self):
        self.assertEqual(self.show(self.thread_id())["id"], "m2@x.y")

    def test_a_query_is_refused(self):
        self.assertIn("error", self.show("tag:inbox"))

    def test_a_long_message_in_part(self):
        data = FIRST.encode() + b"x" * (source.SHOW_BYTES + 500)
        head, body = source.split(data[:source.SHOW_BYTES])
        self.assertTrue(head.endswith(b"+0200"))
        path = next((self.dir / "mail/acc/INBOX/cur").glob("0:*"))
        path.write_bytes(data)
        r = self.show("m1@b.c")
        self.assertEqual(r["cut"], len(data) - source.SHOW_BYTES)
        self.assertEqual(r["size"], len(data))

    def test_save_eml_whole_and_never_over(self):
        to = self.dir / "picked"
        first = json.loads(self.lib("source.py", "save", "--to", str(to), "m1@b.c").stdout)["path"]
        second = json.loads(self.lib("source.py", "save", "--to", str(to), "m1@b.c").stdout)["path"]
        self.assertEqual(Path(first).name, "Hei - moi.eml")       # the decoded subject, its slash a word's
        self.assertEqual(Path(second).name, "Hei - moi (2).eml")
        self.assertEqual(Path(first).read_bytes(), FIRST.encode())

    def test_mail_thread_headers(self):
        plain = json.loads(self.lib("browse.py", "thread", self.thread_id()).stdout)
        self.assertNotIn("headers", plain["messages"][0])
        r = json.loads(self.lib("browse.py", "thread", "--headers", self.thread_id()).stdout)
        first, reply = r["messages"]
        self.assertIn("Authentication-Results: mx.x.y; dkim=pass", first["headers"])
        self.assertIn("List-Id: <news.b.c>", first["headers"])
        self.assertNotIn("Second paragraph", first["headers"])
        self.assertIn("In-Reply-To: <m1@b.c>", reply["headers"])

    def test_an_odd_message_id(self):
        # A bulk mailer's Message-ID without an @, with a * in it: its source still shows, and nothing else does
        (self.dir / "mail/acc/INBOX/cur/9:2,S").write_text(FIRST.replace("<m1@b.c>", "<2026.AB*CD.mailer>"))
        subprocess.run(["notmuch", "new", "--quiet"], env=self.env, check=True, capture_output=True)
        r = self.show("2026.AB*CD.mailer")
        self.assertEqual(r.get("id"), "2026.AB*CD.mailer", r)
        self.assertIn("error", self.show("2026.AB*"))

    def test_mail_thread_headers_when_the_file_moved(self):
        # mbsync renamed the file between notmuch's answer and the read: that message says so, the thread still comes
        import browse
        missing = str(self.dir / "gone")
        old = (source.file_of, os.environ.get("NOTMUCH_CONFIG"))
        source.file_of = lambda mid: missing
        os.environ["NOTMUCH_CONFIG"] = self.env["NOTMUCH_CONFIG"]
        try:
            r = browse.thread("m1@b.c", raw_headers=True)
        finally:
            source.file_of = old[0]
            if old[1] is None:
                os.environ.pop("NOTMUCH_CONFIG")
            else:
                os.environ["NOTMUCH_CONFIG"] = old[1]
        self.assertEqual(r["messages"][0]["headers"], "")
        self.assertIn("gone", r["messages"][0]["headers_missing"])

    def test_mail_thread_headers_cut_oldest_first(self):
        long_head = "X-Long: " + "y" * (source.HEADERS_MAX + 100) + "\n"
        path = next((self.dir / "mail/acc/INBOX/cur").glob("0:*"))
        path.write_text(long_head + FIRST)
        r = json.loads(self.lib("browse.py", "thread", "--headers", "m1@b.c").stdout)
        msg = r["messages"][0]
        self.assertEqual(len(msg["headers"]), source.HEADERS_MAX)
        self.assertGreater(msg["headers_cut"], 0)


if __name__ == "__main__":
    unittest.main()
