#!/usr/bin/env python3
"""A window of Mail's closed while something dragged out of it is on the pointer (#6348): it, and Mail, go once the drag is
over. The app itself, offscreen (writing_app.py), where no pointer drags: the drag is one put in the kit's AppDrags; a
real one is Files' drag_close_sandbox_test.py. Run it with `.github/ci/check.py --test`."""

import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from acting_test import Base  # noqa: E402

BEGAN = "AppDrags.began(win); 0"
ENDED = "Qt.callLater(() => AppDrags.ended(win)); 0"      # after the answer: Mail may quit on it


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class DragClose(Base):
    def setUp(self):
        super().setUp()
        self.inbox("ab")

    def test_mail_ends_after_the_drag(self):
        self.m.js(BEGAN)
        self.m.js("writer.quit(false); 0")
        self.m.until("!win.visible")
        time.sleep(1)
        self.assertFalse(self.m.js("win.visible"))          # still there to answer
        self.m.js(ENDED)
        self.m.ended()

    def test_a_drag_over_with_the_window_open(self):
        self.m.js(BEGAN)
        self.m.js(ENDED)
        self.m.until("!AppDrags.on")
        time.sleep(1)
        self.assertTrue(self.m.js("win.visible"))


if __name__ == "__main__":
    unittest.main()
