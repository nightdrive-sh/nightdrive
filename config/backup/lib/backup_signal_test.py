"""backup_signal.py: which run tells what (#3773)."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backup_signal as bs  # noqa: E402


class SignalTest(unittest.TestCase):
    def test_done(self):
        st = {"state": "ok", "summary": {"data_added": 1200, "total_files_processed": 30, "total_duration": 4.6}}
        self.assertEqual(bs.signal(st, False), ("backup.done", {"size": 1200, "files": 30, "unreadable": 0,
                                                                "seconds": 5}))

    def test_failed_only_as_the_run_counts_it(self):
        self.assertEqual(bs.signal({"state": "error", "error": "restic: wrong password"}, True),
                         ("backup.failed", {"state": "error", "error": "restic: wrong password"}))
        self.assertEqual(bs.signal({"state": "offline", "error": "host down"}, True)[0], "backup.failed")   # stale
        self.assertIsNone(bs.signal({"state": "offline", "error": "host down"}, False))      # only waiting
        self.assertIsNone(bs.signal({"state": "ok", "skipped": "not due"}, False))

    def test_no_command_is_quiet(self):
        os.environ["NIGHTDRIVE_SIGNALS"] = "/nonexistent/signals"
        bs.send({"state": "error", "error": "x"}, True)       # nothing raised


if __name__ == "__main__":
    unittest.main()
