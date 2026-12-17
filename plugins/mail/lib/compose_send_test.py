#!/usr/bin/env python3
"""Sending and saving as the writing window does it (#4710): compose.send against a fake SMTP server, and draft, drop
and attachments against a throwaway notmuch database. Run it with `.github/ci/check.py --test` (a throwaway home).

Each case once failed: a completed address with an empty Cc was "No recipient"; a message the server had taken was
"Not sent" (Try again sent it twice) when Sent, the draft or QUIT failed after; notmuch new's 75 (a sync renaming
files) failed a save that was kept; a draft renamed by a sync stayed in Drafts after sending; a refused recipient was
silent; attachments of one name replaced each other and an attached message became an empty file; a long message
couldn't go as an argument; a line break in a subject and an unknown charset ended in a traceback."""

import json
import os
import shutil
import smtplib
import subprocess
import sys
import tempfile
import unittest
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compose  # noqa: E402

REAL_RUN = subprocess.run


class FakeSMTP:
    """smtplib.SMTP_SSL as a server answers it: refuse holds addresses it says 550 to, quit_code QUIT's answer."""
    refuse = set()
    quit_code = 221
    got = []

    def __init__(self, host, port, timeout=None, context=None):
        assert host == "127.0.0.1"      # never a real server

    def __enter__(self):
        return self

    def __exit__(self, *exc):           # as smtplib's: QUIT, and its answer other than 221 raised
        self.quit()

    def login(self, user, password):
        pass

    def send_message(self, msg, to_addrs):
        bad = {a: (550, b"5.1.1 No such user") for a in to_addrs if a in self.refuse}
        if len(bad) == len(to_addrs):
            raise smtplib.SMTPRecipientsRefused(bad)
        FakeSMTP.got.append((msg.as_bytes(), [a for a in to_addrs if a not in bad]))
        return bad

    def quit(self):
        if self.quit_code != 221:
            raise smtplib.SMTPResponseException(self.quit_code, b"4.4.2 Timeout")

    def close(self):
        pass


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="nightmail-send-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.root = self.dir / "mail"
        (self.root / "acc" / "INBOX" / "new").mkdir(parents=True)
        for sub in ("cur", "new", "tmp"):
            (self.root / "acc" / "INBOX" / sub).mkdir(exist_ok=True)
        (self.dir / "notmuch").write_text(f"[database]\npath={self.root}\n[new]\ntags=inbox;unread;\n")
        conf = self.dir / "account.conf"
        conf.write_text("[account acc]\nname = Me\naddress = me@example.org\nsmtp = 127.0.0.1:465\n"
                        "password-cmd = echo x\nsent = acc/Sent\ndrafts = acc/Drafts\n")
        # XDG_RUNTIME_DIR without a bus: no signal leaves the test (#3816)
        env = {"NOTMUCH_CONFIG": str(self.dir / "notmuch"), "XDG_RUNTIME_DIR": str(self.dir), "HOME": str(self.dir)}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(compose, "CONFIG", str(conf)),
                  mock.patch.object(compose, "PARTS", str(self.dir / "parts")),
                  mock.patch.object(compose.smtplib, "SMTP_SSL", FakeSMTP)):
            p.start()
            self.addCleanup(p.stop)
        REAL_RUN(["notmuch", "new", "--quiet", "--no-hooks"], check=True, capture_output=True)
        FakeSMTP.refuse, FakeSMTP.quit_code, FakeSMTP.got = set(), 221, []
        import signal_emit
        self.failed = []
        for name in ("sent", "send_failed"):
            p = mock.patch.object(signal_emit, name, (lambda n: lambda *a: self.failed.append(n))(name))
            p.start()
            self.addCleanup(p.stop)

    def in_folder(self, folder):
        return sorted(p for p in (self.root / "acc" / folder).glob("*/*") if p.is_file())

    def saved(self, **f):
        r = compose.draft(dict({"account": "acc", "to": "a@example.com", "subject": "Hi", "body": "Hello"}, **f))
        self.assertTrue(r.get("ok"), r)
        return r["id"]

    def send(self, **f):
        return compose.send(dict({"account": "acc", "to": "a@example.com", "subject": "Hi", "body": "Hello"}, **f))


class Recipients(Base):
    def test_completed_address_and_empty_cc(self):
        """What the window's completion leaves (`Name <addr>, `) beside an empty Cc: strict getaddresses read none."""
        r = self.send(to="Liisa <liisa@example.com>, ", cc="")
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(FakeSMTP.got[0][1], ["liisa@example.com"])

    def test_semicolons(self):
        r = self.send(to="a@example.com; b@example.com", cc="")
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(FakeSMTP.got[0][1], ["a@example.com", "b@example.com"])

    def test_unreadable_is_named(self):
        r = self.send(to="a@example.com b@example.com", cc="")
        self.assertIn("Not an address: a@example.com b@example.com", r.get("error", ""))
        self.assertEqual(FakeSMTP.got, [])

    def test_some_refused(self):
        """The server took it for the others: ok, and the warning names who didn't get it."""
        FakeSMTP.refuse = {"bad@example.com"}
        r = self.send(to="a@example.com, bad@example.com")
        self.assertTrue(r.get("ok"), r)
        self.assertIn("bad@example.com", r.get("warning", ""))
        self.assertEqual(r.get("refused"), ["bad@example.com"])


class AfterItWent(Base):
    """Once the server has the message, the answer is ok: "Not sent" would have Try again send it twice."""

    def went(self, r):
        self.assertTrue(r.get("ok"), r)
        self.assertNotIn("error", r)
        self.assertEqual(len(FakeSMTP.got), 1)
        self.assertNotIn("send_failed", self.failed)

    def test_no_copy_in_sent(self):
        def fail(*a, **k):
            raise subprocess.CalledProcessError(1, ["notmuch", "insert"], stderr="disk full")
        with mock.patch.object(compose, "file_in", fail):
            r = self.send()
        self.went(r)
        self.assertIn("Sent", r.get("warning", ""))

    def test_quit_answer(self):
        FakeSMTP.quit_code = 421
        r = self.send()
        self.went(r)
        self.assertEqual(len(self.in_folder("Sent")), 1)

    def test_notmuch_new_75(self):
        """notmuch new ends with 75 when mbsync renames a file while it scans: the draft goes all the same."""
        draft_id = self.saved()

        def run(cmd, *a, **k):
            done = REAL_RUN(cmd, *a, **{**k, "check": False})
            if cmd[:2] == ["notmuch", "new"]:
                if k.get("check"):
                    raise subprocess.CalledProcessError(75, cmd)
                return subprocess.CompletedProcess(cmd, 75, done.stdout, done.stderr)
            return done
        with mock.patch.object(compose.subprocess, "run", run):
            r = self.send(draft_id=draft_id)
        self.went(r)
        self.assertNotIn("warning", r)
        self.assertEqual(self.in_folder("Drafts"), [])

    def test_draft_renamed_by_a_sync(self):
        """mbsync gives the draft its UID (,U=7) while it is being sent: the renamed file still goes."""
        draft_id = self.saved()
        [path] = self.in_folder("Drafts")
        path.rename(path.with_name(path.name.replace(":2,", ",U=7:2,") if ":2," in path.name else path.name + ",U=7"))
        r = self.send(draft_id=draft_id)
        self.went(r)
        self.assertEqual(self.in_folder("Drafts"), [])


class Drafts(Base):
    def test_save_with_notmuch_new_75(self):
        """The new copy is kept: an error would leave the window on a copy that is gone, and stop its autosave."""
        first = self.saved()

        def run(cmd, *a, **k):
            done = REAL_RUN(cmd, *a, **{**k, "check": False})
            if cmd[:2] == ["notmuch", "new"]:
                if k.get("check"):
                    raise subprocess.CalledProcessError(75, cmd)
                return subprocess.CompletedProcess(cmd, 75, done.stdout, done.stderr)
            return done
        with mock.patch.object(compose.subprocess, "run", run):
            r = compose.draft({"account": "acc", "to": "a@example.com", "subject": "Hi", "body": "More", "draft_id": first})
        self.assertTrue(r.get("ok"), r)
        self.assertNotEqual(r["id"], first)
        self.assertEqual(len(self.in_folder("Drafts")), 1)

    def test_drop_a_file_gone_meanwhile(self):
        """A sync moved it away between the listing and the removal: it is gone already, which is no failure."""
        first = self.saved()
        remove = os.remove

        def raced(path):
            remove(path)
            remove(path)
        with mock.patch.object(compose.os, "remove", raced):
            compose.drop(first)
        self.assertEqual(self.in_folder("Drafts"), [])

    def test_line_break_in_headers(self):
        r = compose.draft({"account": "acc", "to": "a@example.com,\nb@example.com", "subject": "Two\r\nlines", "body": "x"})
        self.assertTrue(r.get("ok"), r)
        msg = message_from_bytes(self.in_folder("Drafts")[0].read_bytes(), policy=policy.default)
        self.assertEqual(str(msg["Subject"]), "Two lines")

    def test_long_message_on_stdin(self):
        """600 kB: past one argument's limit (32 pages), so the window gives it on stdin."""
        f = {"account": "acc", "to": "a@example.com", "subject": "Long", "body": "x" * 600_000}
        (self.dir / "cfg" / "nightmail").mkdir(parents=True)     # compose.py's own: XDG_CONFIG_HOME/nightmail
        shutil.copy(compose.CONFIG, self.dir / "cfg" / "nightmail" / "account.conf")
        out = REAL_RUN([sys.executable, str(HERE / "compose.py"), "draft"], input=json.dumps(f), text=True,
                       capture_output=True, env=dict(os.environ, XDG_CONFIG_HOME=str(self.dir / "cfg")))
        self.assertTrue(json.loads(out.stdout).get("ok"), out.stdout + out.stderr)
        self.assertGreater(self.in_folder("Drafts")[0].stat().st_size, 600_000)


class Unreadable(Base):
    """An attached file deleted since, or a folder (#4711): the message is saved all the same, and says what it lacks."""

    def test_saved_without_it(self):
        r = compose.draft({"account": "acc", "to": "a@example.com", "body": "Text", "attachments": [str(self.dir)]})
        self.assertTrue(r.get("ok"), r)
        self.assertIn(self.dir.name, r["warning"])

    def test_taken_from_the_earlier_copy(self):
        f = self.dir / "notes.txt"
        f.write_text("KEEP")
        first = self.saved(attachments=[str(f)])
        f.unlink()
        r = compose.draft({"account": "acc", "to": "a@example.com", "body": "More", "attachments": [str(f)], "draft_id": first})
        self.assertNotIn("warning", r)
        self.assertEqual([Path(p).read_text() for p in compose.resume(r["id"])["attachments"]], ["KEEP"])

    def test_not_sent(self):
        r = self.send(attachments=[str(self.dir / "gone.txt")])
        self.assertIn("gone.txt", r["error"])
        self.assertEqual(FakeSMTP.got, [])


class Attachments(Base):
    def insert(self, msg):
        REAL_RUN(["notmuch", "insert", "--folder=acc/INBOX"], input=msg.as_bytes(), check=True)
        return msg["Message-ID"].strip("<>")

    def test_same_name_twice(self):
        a, b = self.dir / "one", self.dir / "two"
        a.mkdir(), b.mkdir()
        (a / "notes.txt").write_text("FIRST")
        (b / "notes.txt").write_text("SECOND")
        draft_id = self.saved(attachments=[str(a / "notes.txt"), str(b / "notes.txt")])
        paths = compose.resume(draft_id)["attachments"]
        self.assertEqual([Path(p).read_text() for p in paths], ["FIRST", "SECOND"])
        self.assertEqual([Path(p).name for p in paths], ["notes.txt", "notes (2).txt"])

    def test_attached_message(self):
        inner = EmailMessage()
        inner["From"], inner["Subject"] = "x@example.com", "Inner"
        inner.set_content("Inside")
        outer = EmailMessage()
        outer["From"], outer["To"], outer["Subject"] = "x@example.com", "me@example.org", "Outer"
        outer["Message-ID"] = "<outer@example.com>"
        outer.set_content("See attached")
        outer.add_attachment(inner, filename="inner.eml")
        [path] = compose.forward(self.insert(outer))["attachments"]
        got = message_from_bytes(Path(path).read_bytes(), policy=policy.default)
        self.assertEqual(str(got["Subject"]), "Inner")
        self.assertEqual(got.get_content().strip(), "Inside")

    def test_every_text_part(self):
        # Apple Mail's text, picture, text: the forward and the reply's quote both went only to the picture (#4923)
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = "x@example.com", "me@example.org", "Photo"
        msg["Message-ID"] = "<photo@example.com>"
        msg["Date"] = "Wed, 09 Dec 2026 10:00:00 +0200"
        msg.set_content("Before the picture")
        msg.add_attachment(b"\x89PNG", maintype="image", subtype="png", filename="photo.png", disposition="inline")
        msg.add_attachment("After the picture", subtype="plain", disposition="inline")
        msgid = self.insert(msg)
        self.assertIn("Before the picture\n\nAfter the picture", compose.forward(msgid)["body"])
        self.assertIn("> Before the picture\n>\n> After the picture", compose.reply(msgid, False)["body"])

    def test_names_a_folder_cant_take(self):
        outer = EmailMessage()
        outer["From"], outer["To"], outer["Subject"] = "x@example.com", "me@example.org", "Names"
        outer["Message-ID"] = "<names@example.com>"
        outer.set_content("x")
        outer.add_attachment(b"dots", maintype="application", subtype="octet-stream", filename="..")
        outer.add_attachment(b"long", maintype="text", subtype="plain", filename="n" * 300 + ".txt")
        paths = compose.forward(self.insert(outer))["attachments"]
        self.assertEqual([Path(p).read_bytes() for p in paths], [b"dots", b"long"])
        self.assertTrue(all(Path(p).parent == Path(paths[0]).parent for p in paths))

    def test_unknown_charset(self):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = "x@example.com", "me@example.org", "Odd"
        msg["Message-ID"] = "<odd@example.com>"
        msg.set_content("Hei Jari")
        msg.replace_header("Content-Type", "text/plain; charset=x-unknown")
        self.assertIn("Hei Jari", compose.forward(self.insert(msg))["body"])


class Failure(unittest.TestCase):
    """A file error says what failed: a draft's save isn't "Sending failed" (#4715)."""

    def test_words(self):
        self.assertEqual(compose.failure(OSError("disk full"), "Saving"), "Saving failed: disk full")
        self.assertEqual(compose.failure(OSError("disk full"), None), "disk full")
        self.assertEqual(compose.failure(OSError("refused")), "Sending failed: refused")
        self.assertTrue(compose.failure(smtplib.SMTPException("no"), "Saving").startswith("Sending failed"))

    def test_answered_draft(self):
        def save():
            raise OSError("read-only file system")
        self.assertEqual(compose.answered(save, "Saving"), {"error": "Saving failed: read-only file system"})


if __name__ == "__main__":
    unittest.main()
