"""Signing in to iCloud and the session (lib/icloud/apple.py, session.py, remote.py): apple.py runs as it does, over a made-up icloudpd"""
import contextlib
import io
import json
import os
import shutil
import signal
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icloud_apple_case as apple  # noqa: E402
from icloud import auto, clock, cmds, conf, install, remote, session  # noqa: E402
from icloud_case import Case  # noqa: E402

REAL = remote.ICloud
PASSWORD = "correct horse"


class Signing(Case):
    def setUp(self):
        super().setUp()
        self.apple = apple.Scenario(self.home / "apple")
        for patch in (mock.patch.object(remote, "ICloud", REAL), mock.patch.object(remote, "command", lambda: apple.command("stub", self.apple.path))):
            patch.start()
            self.addCleanup(patch.stop)
        self.how()

    def how(self, **more):
        self.apple.set(**{"password": PASSWORD, "code": "123456", "phones": [7], **more})

    def signin(self, *lines, password=PASSWORD, ok=True):
        """photos icloud signin --stdin, as the window does it: (what it asked for, how it ended)"""
        given = "".join(json.dumps(line) + "\n" for line in ({"account": "me@example.com", "password": password}, *lines))
        with mock.patch.object(sys, "stdin", io.StringIO(given)):
            code, out, err = self.command("signin", "--stdin")
        self.assertEqual(code == 0, ok, out + err)
        self.assertNotIn(password, out + err)
        *asked, end = [json.loads(line) for line in out.splitlines()]
        return [a["ask"] for a in asked], end

    def kept(self):
        return sorted(p.name for p in session.top().rglob("*") if p.is_file())


class SignIn(Signing):
    def test_the_password_and_a_code(self):
        asked, end = self.signin({"code": "123 456"})
        self.assertEqual(asked, [{"what": "code", "phones": [{"id": 7, "number": "** 7"}], "sent": True, "sms": None, "wrong": False}])
        self.assertEqual(end, {"account": "me@example.com", "libraries": [{"shared": False}, {"shared": True}], "error": None})
        # Apple's page first, as a browser does (#6222), and the password once
        self.assertEqual(self.apple.asked()[:4], ["get authorize/signin", "signin", "push", "code 123456"])
        self.assertEqual(self.photos("status")["signed"], "yes")

    def test_nobody_else_reads_the_session_nor_does_a_backup_take_it(self):
        os.umask(0o022)
        self.signin({"code": "123456"})
        self.assertEqual(self.kept(), ["CACHEDIR.TAG", "account", "me.session"])
        self.assertTrue((session.top() / "CACHEDIR.TAG").read_text().startswith("Signature: 8a477f597d28d172789f06886806bc55"))
        for p in (session.top(), session.folder(), *session.folder().iterdir()):
            self.assertEqual(p.stat().st_mode & 0o077, 0, p)

    def test_the_password_is_saved_nowhere(self):
        self.signin({"code": "123456"})
        for p in self.home.rglob("*"):
            if p.is_file() and p != self.apple.path:
                self.assertNotIn(PASSWORD.encode(), p.read_bytes(), p)

    def test_a_wrong_password_is_tried_once(self):
        _, end = self.signin(password="not this one", ok=False)
        self.assertEqual(end["error"]["kind"], "password")
        self.assertEqual(self.apple.asked(), ["get authorize/signin", "signin"])
        self.assertEqual(self.kept(), ["CACHEDIR.TAG"])
        self.assertNotIn("me@example.com", end["error"]["text"])

    def test_a_refused_one_says_to_wait(self):
        self.how(init="400")
        self.assertEqual(self.signin(ok=False)[1]["error"]["kind"], "refused")
        self.assertEqual(self.apple.asked().count("signin"), 1)
        self.how(refused="403", password="other")
        self.assertIn("iforgot.apple.com", self.signin(ok=False)[1]["error"]["text"])

    def test_a_text_message_and_a_wrong_code(self):
        asked, _ = self.signin({"sms": 7}, {"code": "000000"}, {"code": "123456"})
        self.assertEqual([(a["sms"], a["wrong"]) for a in asked], [(None, False), (7, False), (7, True)])
        self.assertEqual(self.apple.asked()[2:6], ["push", "sms 7", "code 000000 by 7", "code 123456 by 7"])

    def test_a_text_message_that_isnt_sent_and_back_to_the_devices(self):
        self.how(no_sms=True)
        asked, _ = self.signin({"sms": 7}, {"code": "123456"})
        self.assertEqual([(a["sent"], a["sms"]) for a in asked], [(True, None), (False, None)])
        self.assertEqual(self.apple.asked()[2:5], ["push", "sms 7", "code 123456"])
        self.how()
        self.apple.clear()
        asked, _ = self.signin({"sms": 7}, {"sms": None}, {"code": "123456"})
        self.assertEqual([a["sms"] for a in asked], [None, 7, None])
        self.assertEqual(self.apple.asked()[2:6], ["push", "sms 7", "push", "code 123456"])

    def test_wrong_codes_and_giving_up_keep_the_session_there_was(self):
        self.signin({"code": "123456"})
        (session.folder() / "me.session").write_text("the good one")
        _, end = self.signin({"code": "1"}, {"code": "abcdef"}, {"code": "000000"}, {"code": "123456"}, ok=False)
        self.assertEqual(end["error"]["kind"], "refused")
        self.assertEqual(self.signin(ok=False)[1]["error"]["kind"], "signin")       # the window closed at the code
        self.assertEqual((session.folder() / "me.session").read_text(), "the good one")
        self.assertEqual(self.kept(), ["CACHEDIR.TAG", "account", "me.session"])

    def test_accounts_it_cant_sign_in_to(self):
        self.how(phones=[], keys={"challenge": "x"})
        self.assertIn("security keys", self.signin(ok=False)[1]["error"]["text"])
        self.how(old=True)
        self.assertEqual(self.signin(ok=False)[1]["error"]["kind"], "refused")

    def test_signed_in_but_the_photos_cant_be_read(self):
        self.how(zones="ACCESS_DENIED")
        _, end = self.signin({"code": "123456"}, ok=False)
        self.assertEqual((end["account"], end["error"]["kind"]), ("me@example.com", "denied"))
        self.assertEqual(self.photos("status")["signed"], "yes")

    def test_the_old_trouble_is_over(self):
        self.begin(auto_=True)
        auto.after({"photos": 0}, session.Stop("signin", "x"), [], True)
        self.assertEqual(self.photos("status")["signed"], "expired")
        self.signin({"code": "123456"})
        self.assertEqual(self.photos("status")["signed"], "yes")

    def test_not_while_a_fetch_goes_on(self):
        with session.locked():
            self.assertEqual(self.signin(ok=False)[1]["error"]["kind"], "busy")

    def test_in_a_terminal(self):
        given = iter(["me@example.com", "1", "123456"])
        with mock.patch("builtins.input", lambda *_: next(given)), mock.patch("getpass.getpass", lambda *_: PASSWORD), \
                mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)):
            code, out, err = self.command("signin")
        self.assertEqual(code, 0, err)
        self.assertIn("sms 7", self.apple.asked())
        self.assertIn("photos icloud setup", out)

    def test_a_password_nobody_types_holds_up_no_fetch(self):
        def typed(*_):
            with session.locked():
                return PASSWORD
        given = iter(["me@example.com", "123456"])
        with mock.patch("builtins.input", lambda *_: next(given)), mock.patch("getpass.getpass", typed), \
                mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)):
            self.assertEqual(self.command("signin")[0], 0)

    def test_a_code_that_never_comes_ends_it(self):
        given = iter(["me@example.com"])

        def typed(*_):
            for line in given:
                return line
            threading.Event().wait(60)
        with mock.patch("builtins.input", typed), mock.patch("getpass.getpass", lambda *_: PASSWORD), mock.patch.object(cmds, "WAIT", 1), \
                mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)):
            code, _, err = self.command("signin")
        self.assertEqual(code, 1)
        self.assertIn("no code came", err)
        self.assertEqual(self.kept(), ["CACHEDIR.TAG"])

    def test_one_the_window_gives_up_leaves_nothing(self):
        """Ended while Apple's code is waited for: as any that fails, and the session there was stays"""
        self.signin({"code": "123456"})
        lines = iter([json.dumps({"account": "me@example.com", "password": PASSWORD}) + "\n"])

        def readline():
            for line in lines:
                return line
            os.kill(os.getpid(), signal.SIGTERM)
            threading.Event().wait(60)
        was = signal.getsignal(signal.SIGTERM)
        with mock.patch.object(sys, "stdin", mock.Mock(readline=readline)):
            code, out, _ = self.command("signin", "--stdin")
        self.assertEqual((code, json.loads(out.splitlines()[-1])["error"]["kind"]), (1, "signin"))
        self.assertEqual(self.kept(), ["CACHEDIR.TAG", "account", "me.session"])
        self.assertIs(signal.getsignal(signal.SIGTERM), was)
        with session.locked():
            pass

    def test_without_a_terminal_it_doesnt_wait(self):
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            self.assertEqual(self.command("signin")[0], 1)


class Session(Signing):
    """A fetch with the session there is"""

    def setUp(self):
        super().setUp()
        self.begin(auto_=True)
        (session.folder() / "me.session").write_text("x")

    def open(self):
        with session.locked() as lock, remote.ICloud(session.folder(), lock) as icloud:
            return icloud.open()

    def fails(self):
        with self.assertRaises(session.Stop) as e:
            self.open()
        self.assertNotIn("me@example.com", str(e.exception))
        return e.exception.kind

    def test_opens_without_a_question(self):
        self.assertEqual(self.open(), [{"zone": "PrimarySync", "shared": False, "ready": True}, {"zone": "SharedSync-1", "shared": True, "ready": True}])
        self.assertEqual(self.apple.asked()[0], "validate")

    def test_an_expired_one_never_signs_in(self):
        for code in ("421", "450", "401"):
            self.how(validate=code)
            self.assertEqual(self.fails(), "signin")
        self.how(trusted=False)
        self.assertEqual(self.fails(), "signin")
        (session.folder() / "me.session").unlink()
        self.assertEqual(self.fails(), "signin")
        self.assertEqual(set(self.apple.asked()), {"validate"})         # no password, no code, no message to a phone

    def test_apples_trouble_isnt_an_expired_session(self):
        for code in ("500", "502", "429"):
            self.how(validate=code)
            self.assertEqual(self.fails(), "apple")
        self.assertEqual(set(self.apple.asked()), {"validate"})

    def test_errors_in_the_middle(self):
        for code, kind in (("421", "signin"), ("ACCESS_DENIED", "denied"), ("BAD_REQUEST", "apple")):
            self.how(page=code)
            with session.locked() as lock, remote.ICloud(session.folder(), lock) as icloud:
                with contextlib.suppress(session.Stop):
                    icloud.open()
                with self.assertRaises(session.Stop) as e:
                    icloud.page("PrimarySync", 0)
            self.assertEqual(e.exception.kind, kind)
            self.assertNotIn("me@example.com", str(e.exception))

    def test_asked_to_slow_down_it_asks_for_no_more_photos(self):
        self.begin()
        now = clock.now() * 1000
        # An address grown old says nothing of the next one: each is asked for twice. shared: before any photo
        for how, asked in (({"file": "429"}, 1), ({"status": 429}, 1), ({"shared": "429"}, 0), ({"file": "410"}, 6)):
            slower = "429" in map(str, how.values())
            self.how(**how, photos=[{"id": f"P{i}", "name": f"IMG_{i}.JPG", "added": now, "data": "x"} for i in range(3)])
            self.apple.clear()
            got = self.photos("fetch", ok=not slower)
            self.assertEqual(self.apple.asked().count("file"), asked)
            self.assertEqual((got["error"] or {}).get("text"), "iCloud asks to slow down." if slower else None)

    def test_the_timers_fetch_tells_of_it_once(self):
        self.how(validate="421")
        for _ in range(3):
            self.auto()
        self.assertEqual([topic for topic, _ in self.said], ["signin"])
        self.assertEqual(self.apple.asked(), ["validate"])

    def test_the_lock_is_held_until_apple_py_has_ended(self):
        with session.locked() as lock:
            talk = remote.ICloud(session.folder(), lock)
            talk.open()
        try:
            with self.assertRaises(session.Stop), session.locked():
                pass
        finally:
            talk.__exit__()
        with session.locked():
            pass

    def test_apple_py_ending_in_the_middle(self):
        with session.locked() as lock, remote.ICloud(session.folder(), lock) as icloud:
            threading.Timer(0, icloud.process.kill).start()
            icloud.process.wait()
            with self.assertRaises(session.Stop) as e:
                icloud.open()
        self.assertEqual(e.exception.kind, "failed")

    def test_signing_out(self):
        self.photos("signout")
        self.assertEqual(self.kept(), ["CACHEDIR.TAG"])
        self.assertEqual(self.photos("fetch", ok=False)["error"]["kind"], "signin")

    def test_signing_out_whatever_else_is_broken(self):
        conf.file().write_text("{oops")
        left = session.top() / "new-killed"
        left.mkdir()
        (left / "me.session").write_text("a session too")
        self.command("signout", "--program")
        self.assertEqual(self.kept(), ["CACHEDIR.TAG"])

    def saved(self):
        return (session.folder() / "me.session").read_text()

    def test_what_a_fetch_renews_is_saved(self):
        self.how(writes='{"new": 1}')
        self.photos("fetch")
        self.assertEqual(self.saved(), '{"new": 1}')
        self.assertEqual(self.kept(), ["CACHEDIR.TAG", "account", "me.session"])

    def test_a_session_emptied_or_cut_short_leaves_the_one_there_was(self):
        for halfway in ("", '{"new": '):
            self.how(writes=halfway)
            self.photos("fetch")
            self.assertEqual(self.saved(), "x")
        self.how(writes='{"new": 1}', validate="500")           # nor is one kept that Apple gave an error with
        self.photos("fetch", ok=False)
        self.assertEqual(self.saved(), "x")

    def test_a_disk_with_no_room_for_it(self):
        self.how(writes='{"new": 1}')
        with mock.patch.object(session.os, "fsync", side_effect=OSError(28, "No space left on device")), \
                session.locked() as lock, session.reading(lock) as icloud:
            icloud.open()
        self.assertEqual(self.saved(), "x")
        self.assertEqual(self.kept(), ["CACHEDIR.TAG", "account", "me.session"])


class Install(unittest.TestCase):
    """install.py's own steps, without the package index"""

    def setUp(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        patch = mock.patch.dict(os.environ, {"XDG_DATA_HOME": home})
        patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def make(command):
        if "venv" in command:
            (Path(command[-1]) / "bin").mkdir()

    def test_the_old_one_stays_until_the_new_is_whole(self):
        with mock.patch.object(install, "_run", self.make):
            install.ensure()
        self.assertTrue(install.ready())
        (install.folder() / "made").write_text("3.9 other versions")
        self.assertFalse(install.ready())
        with mock.patch.object(install, "_run", side_effect=session.Stop("install", "no network")), self.assertRaises(session.Stop):
            install.ensure()
        self.assertTrue(install.folder().exists())
        with mock.patch.object(install, "_run", self.make):
            install.ensure()
        self.assertTrue(install.ready())
        self.assertEqual([p.name for p in install.folder().parent.iterdir()], ["icloud"])
        with mock.patch.object(install, "_run", side_effect=AssertionError("made again")):
            install.ensure()
        install.remove()
        self.assertFalse(install.folder().exists())

    def test_what_a_killed_install_left_goes(self):
        left = install.folder().parent / ".icloud-killed"
        for act in (install.ensure, install.remove):
            left.mkdir(parents=True)
            with mock.patch.object(install, "_run", self.make):
                act()
            self.assertFalse(left.exists())

    def test_why_it_couldnt_be_made(self):
        with self.assertRaises(session.Stop) as e:
            install._run([sys.executable, "-c", "import sys; sys.exit('ERROR: no such version')"])
        self.assertIn("no such version", str(e.exception))

    def test_every_package_is_pinned_by_its_hash(self):
        lines = [line for line in install.REQUIREMENTS.read_text().splitlines() if line and not line.startswith("#")]
        self.assertGreater(len(lines), 5)
        for line in lines:
            self.assertRegex(line, r"^[a-z0-9-]+==[0-9.]+ --hash=sha256:[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
