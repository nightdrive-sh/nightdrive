"""What wakes the service (watches.py): the settings' files and a sleep, and what happens when the kernel has none to give"""
import contextlib
import errno
import io
import os
import select
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import mapping  # noqa: E402
import watches  # noqa: E402

nds = mapping.ndsettings


class SettingsTest(unittest.TestCase):
    def told(self, s, wait=5):
        got = bool(select.select([s], [], [], wait)[0])
        s.read()
        return got

    def test_the_shared_file_this_machines_own_and_its_name(self):
        os.makedirs(watches.SYNC, exist_ok=True)
        s = watches.Settings()
        self.addCleanup(s.close)
        nds.update(mapping.AREA, {"a.knob1": "x"})
        self.assertTrue(self.told(s))
        here = os.path.dirname(nds.here_path(mapping.AREA))
        os.makedirs(here)
        self.assertTrue(self.told(s), "its folder came")
        while self.told(s, 0):
            pass
        with open(os.path.join(here, "controllers.json"), "w") as f:
            f.write("{}")
        self.assertTrue(self.told(s), "and is followed from then on")
        while self.told(s, 0):
            pass
        with open(os.path.join(watches.SYNC, "machine"), "w") as f:
            f.write("other")
        self.assertTrue(self.told(s), "a join's new name picks another folder")

    def test_no_inotify(self):
        libc = mock.Mock()
        libc.inotify_init1.return_value = -1
        with mock.patch.object(watches.ctypes, "CDLL", return_value=libc), contextlib.redirect_stderr(io.StringIO()) as err:
            s = watches.Settings()
        self.assertIn("aren't followed", err.getvalue())
        self.assertEqual(s.fd, -1)
        s.close()


@unittest.skipUnless(hasattr(os, "timerfd_create"), "Python 3.13's timerfd")
class ResumeTest(unittest.TestCase):
    def test_a_sleep_is_told_from_a_clock_set(self):
        r = watches.Resume()
        self.addCleanup(r.close)
        self.assertFalse(select.select([r.fd], [], [], 0)[0])
        self.assertFalse(r.read(), "only the clock")
        r.asleep -= 60
        self.assertTrue(r.read())
        self.assertFalse(r.read())

    def test_the_clock_set_again_as_it_is_armed(self):
        r = watches.Resume()
        self.addCleanup(r.close)
        r.asleep -= 60
        with mock.patch.object(watches.os, "timerfd_settime", side_effect=[OSError(errno.ECANCELED, "set"), None]) as settime:
            self.assertTrue(r.read())
        self.assertEqual(settime.call_count, 2)


if __name__ == "__main__":
    unittest.main()
