"""filed_signal.py: mail.filed's data from a sorted message, and at most EACH_MAX a run."""
import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filed_signal  # noqa: E402
import signal_emit  # noqa: E402


class FiledTest(unittest.TestCase):
    def test_data(self):
        d = filed_signal.data("work", "Newsletters", "abc@x", "Matti Meikäläinen <matti@example.com>", "Viikko\n48")
        self.assertEqual(d, {"from": "matti@example.com", "name": "Matti Meikäläinen", "subject": "Viikko 48",
                             "folder": "Newsletters", "account": "work", "id": "abc@x"})

    def test_capped(self):
        with mock.patch.object(signal_emit, "send") as send:
            filed_signal.send([("a", "F", str(i), "x@y", "s") for i in range(signal_emit.EACH_MAX + 5)])
        self.assertEqual(send.call_count, signal_emit.EACH_MAX)
        self.assertEqual(send.call_args_list[0].args[0], "mail.filed")


if __name__ == "__main__":
    unittest.main()
