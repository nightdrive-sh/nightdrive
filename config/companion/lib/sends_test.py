"""A message into a session goes once (sends.py, #6090), and the log says how it went without its words.

    .github/ci/check.py --test config/companion/lib/sends_test.py
"""
import contextlib
import io
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sends  # noqa: E402

MESSAGE = "message-one"


class Once(unittest.TestCase):
    def setUp(self):
        self.sends, self.typed, self.out = sends.Sends(), [], io.StringIO()
        out = contextlib.redirect_stdout(self.out)
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def type(self, again=None):
        self.typed.append("x")
        return "taken"

    def test_asked_again_it_isnt_typed_again(self):
        self.assertEqual([self.sends.once(MESSAGE, "0xab", self.type) for _ in range(2)], ["taken", "taken"])
        self.assertEqual(len(self.typed), 1)
        self.sends.once("another-one", "0xab", self.type)
        self.assertEqual(len(self.typed), 2)

    def test_asked_again_while_the_first_types(self):
        slow = lambda again: (time.sleep(0.2), self.type())[1]  # noqa: E731
        both = [threading.Thread(target=self.sends.once, args=(MESSAGE, "0xab", slow)) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        self.assertEqual(len(self.typed), 1)

    def test_a_failed_one_may_go_again(self):
        def fail(again):
            raise ValueError("Its input line has a draft in it: nothing was sent")
        with self.assertRaises(ValueError):
            self.sends.once(MESSAGE, "0xab", fail)
        self.assertIn("message to 0xab: not sent: Its input line has a draft", self.out.getvalue())
        self.assertEqual(self.sends.once(MESSAGE, "0xab", self.type), "taken")

    def test_one_that_may_have_gone_is_told_so(self):
        seen, unsure = [], sends.control.Unsure("The words didn't show in its input line")

        def fail(again):
            seen.append(again)
            raise unsure
        for _ in range(2):
            with self.assertRaises(sends.control.Unsure):
                self.sends.once(MESSAGE, "0xab", fail)
        self.assertEqual(seen, [None, unsure])

    def test_a_run_whose_answer_never_came(self):
        ses = mock.Mock()
        body = {"id": MESSAGE, "text": "my secret words", "submit": True}
        say = mock.Mock(side_effect=subprocess.TimeoutExpired(["tasks", "say", "my secret words"], 5))
        with mock.patch.object(sends.taskruns, "say", say):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "may have gone") as e:
                    self.sends.message(ses, "run-1", body)
                self.assertNotIn("secret", str(e.exception))
        say.assert_called_once()
        with mock.patch.object(sends.taskruns, "say", mock.Mock(side_effect=ValueError("odd: my secret words"))):
            with self.assertRaises(ValueError):
                self.sends.message(ses, "run-1", {**body, "id": "message-two"})
        self.assertNotIn("secret", self.out.getvalue())

    def test_not_while_it_asks(self):
        ses = mock.Mock()
        ses.run.return_value = ses.permission.return_value = ses.question.return_value = None
        ses.asking = {"0xab"}
        with mock.patch.object(sends.control, "type_text") as typed:
            with self.assertRaisesRegex(ValueError, "asks you something"):
                self.sends.message(ses, "0xab", {"text": "yes", "submit": True})
            typed.assert_not_called()

    def test_an_older_page_gives_no_id(self):
        for key in (None, "", 5, "x" * 99):
            self.sends.once(key, "0xab", self.type)
        self.assertEqual((len(self.typed), len(self.sends.known)), (4, 0))

    def test_the_log_never_has_the_words(self):
        def fail(again):
            raise subprocess.TimeoutExpired(["tasks", "say", "my secret words"], 5)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.sends.once(MESSAGE, "0xab", fail)
        self.assertIn("TimeoutExpired", self.out.getvalue())
        self.assertNotIn("secret", self.out.getvalue())

    def test_only_the_latest_are_kept(self):
        for i in range(sends.KEPT + 5):
            self.sends.once(f"message-{i}", "0xab", self.type)
        self.assertEqual(len(self.sends.known), sends.KEPT)


if __name__ == "__main__":
    unittest.main()
