#!/usr/bin/env python3
"""An account's IDLE watch outlives a failure it didn't expect (push.py, #4715): a ValueError ended its thread, and the
account's new mail waited for the 5-minute sync until the service restarted. And isyncrc is under $XDG_CONFIG_HOME."""

import importlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import push  # noqa: E402


class Stop(BaseException):
    """Ends the watch's loop for the test (BaseException: what the watch catches doesn't catch it)."""


class Watch(unittest.TestCase):
    def test_unexpected_failure_retries(self):
        calls = []

        def connect():
            calls.append(1)
            if len(calls) == 1:
                raise ValueError("a reply imaplib couldn't read")
            raise Stop

        watch = push.Watch({"name": "work", "host": "h", "user": "u", "inbox": "work-inbox"}, sync=None)
        with mock.patch.object(watch, "connect", connect), mock.patch.object(push.time, "sleep"), \
                mock.patch.object(push, "log"):
            with self.assertRaises(Stop):
                watch.run()
        self.assertEqual(len(calls), 2)


class Config(unittest.TestCase):
    def test_xdg_config_home(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/somewhere/config"}):
            self.assertEqual(importlib.reload(push).ISYNCRC, "/somewhere/config/isyncrc")
        importlib.reload(push)


if __name__ == "__main__":
    unittest.main()
