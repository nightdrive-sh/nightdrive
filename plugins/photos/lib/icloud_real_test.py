"""apple.py with the real icloudpd over a made-up Apple (icloud_real_apple.py): what the made-up library of icloud_signin_test.py can't tell,
whether icloudpd still does what apple.py takes for given. For a new version in requirements.txt, by hand, as CI has no icloudpd:

  mkdir .icloudpd-try && XDG_DATA_HOME=$PWD/.icloudpd-try python3 -I -c "import sys; sys.path.insert(0, 'plugins/photos/lib')
  from icloud import install; install.ensure()"
  PHOTOS_ICLOUDPD=$PWD/.icloudpd-try/nightdrive/photos/icloud/bin/python3 .github/ci/check.py --test plugins/photos/lib/icloud_real_test.py"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from icloud import remote, session  # noqa: E402
from icloud_signin_test import Signing  # noqa: E402

PYTHON = os.environ.get("PHOTOS_ICLOUDPD")
SIGN_IN = ["GET /appleauth/auth/authorize/signin", "POST /appleauth/auth/signin/init", "POST /appleauth/auth/signin/complete"]


@unittest.skipUnless(PYTHON, "needs icloudpd: PHOTOS_ICLOUDPD, see the first lines")
class Real(Signing):
    def setUp(self):
        super().setUp()
        command = [PYTHON, "-I", str(Path(__file__).resolve().parent / "icloud_real_apple.py"), str(self.apple.path)]
        patch = mock.patch.object(remote, "command", lambda: command)
        patch.start()
        self.addCleanup(patch.stop)
        self.how(photos=[["IMG_1.HEIC", {"original": "still", "live": "moves", "edited": "turned", "edited_live": "moves, turned", "small": "small"}]])
        self.begin()

    def signins(self):
        return [a for a in self.apple.asked() if "/signin/" in a]

    def test_signing_in_and_fetching(self):
        _, end = self.signin({"code": "000000"}, {"code": "123456"})
        self.assertIsNone(end["error"])
        self.assertEqual(self.apple.asked()[:3], SIGN_IN)
        self.assertEqual(len(self.signins()), 2)
        self.apple.clear()
        self.assertEqual(self.photos("fetch")["photos"], 1)
        self.assertEqual(self.tree(), {f"iCloud/2027/01/IMG_1{e}": d for e, d in (
            (".HEIC", b"still"), (".mov", b"moves"), ("_edited.heic", b"turned"), ("_edited.mov", b"moves, turned"))})
        self.assertEqual(self.signins(), [])
        self.assertIn("list CPLAssetAndMasterByAddedDate 0 200", self.apple.asked())
        for p in session.folder().iterdir():
            self.assertEqual(p.stat().st_mode & 0o077, 0, p)
            self.assertNotIn(b"correct horse", p.read_bytes())

    def test_a_failed_sign_in_isnt_tried_again(self):
        """icloudpd #1586"""
        _, end = self.signin(password="not this one", ok=False)
        self.assertEqual(end["error"]["kind"], "password")
        self.assertEqual(self.apple.asked(), SIGN_IN)

    def test_the_first_refusal_that_a_new_key_gets_past(self):
        """icloudpd #1499: init is asked twice, before anything of the password has gone"""
        self.how(first=True, photos=[])
        self.signin({"code": "123456"})
        self.assertEqual([a.rsplit("/", 1)[1] for a in self.signins()], ["init", "init", "complete"])

    def test_an_expired_session_and_apples_trouble(self):
        self.signin({"code": "123456"})
        for how, kind in (({"expired": True}, "signin"), ({"trouble": 500}, "apple"), ({"trouble": 502}, "apple"), ({"trouble": 503}, "network")):
            self.how(**how)
            self.apple.clear()
            self.assertEqual(self.photos("fetch", ok=False)["error"]["kind"], kind, how)
            self.assertEqual(self.apple.asked(), ["POST /setup/ws/1/validate"])


if __name__ == "__main__":
    unittest.main()
