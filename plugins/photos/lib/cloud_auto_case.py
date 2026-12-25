"""For the tests of Photos Cloud's uploads by themselves (cloud_auto*_test.py): `photos cloud` in this process, with a time, a network
and messages of the test's own"""
import contextlib
import io
import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import photos  # noqa: E402
from cloud import auto, conf, state, tell  # noqa: E402
from cloud_case import Case  # noqa: E402

T = 1_800_000_000


class Auto(Case):
    def setUp(self):
        super().setUp()
        self.said = []
        self.now = T
        for patch in (mock.patch.object(tell, "emit", lambda topic, data: self.said.append((topic.rpartition(".")[2], data))),
                      mock.patch.object(auto, "now", lambda: self.now),
                      mock.patch.object(auto, "_online", lambda: self.online), mock.patch.object(auto, "_metered", lambda: self.metered)):
            patch.start()
            self.addCleanup(patch.stop)
        self.online, self.metered = True, False

    def begin(self, remote_=None):
        self.add("a.jpg")
        self.set_up(remote_)
        self.id = conf.get(str(self.top))["id"]

    def command(self, *args):
        """photos cloud … in this process, where the time and the network are the test's"""
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = photos.main(["cloud", *args])
        self.assertSafe()
        return code, out.buffer.getvalue().decode(), err.getvalue()

    def auto(self):
        code, out, _ = self.command("upload", "--auto")
        self.assertEqual((code, out), (0, ""))
        return set(self.cloud())

    def only_there(self, *files):
        with state.beside(self.id) as st:
            for f in files:
                st.db.execute("UPDATE photos SET here = 0 WHERE path = ?", (os.fsencode(f),))
                (self.top / f).unlink()
