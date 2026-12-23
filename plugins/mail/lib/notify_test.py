#!/usr/bin/env python3
"""How notify.py starts a message's notification: python3 notify_test.py. It runs in the mail sync's oneshot service
(notmuch's post-new hook), which systemd stops with what is left in its cgroup when it ends. A systemd-run left running
as a child could be stopped before it had made the notification's unit (#3326: Tasks lost 5 of 10 that way). So
systemd-run is waited for, and only without one does the notification get a process of its own."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

# CI runs the tests with python3 -I, which leaves the script's own folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# The bus's own code fills the template and makes the notification
SIGNALS = Path(__file__).resolve().parents[3] / "config" / "signals"
sys.path.append(str(SIGNALS))

import actions  # noqa: E402
import detached  # noqa: E402
import notify  # noqa: E402
import rules_defaults  # noqa: E402


class Detached(unittest.TestCase):
    def detached(self, which="/usr/bin/systemd-run", run=None, env=None):
        run = run or mock.Mock(return_value=subprocess.CompletedProcess([], 0))
        env = {"XDG_RUNTIME_DIR": "/run/user/1000", **(env or {})}
        with mock.patch.object(detached.shutil, "which", return_value=which), \
                mock.patch.object(detached.subprocess, "run", run), \
                mock.patch.object(detached.subprocess, "Popen") as popen, \
                mock.patch.dict(notify.os.environ, env, clear=True):
            notify.detached("wait", "msg@example.com")
        return run, popen

    def test_waits_for_systemd_run(self):
        run, popen = self.detached(env={"NOTMUCH_CONFIG": "/x/notmuch"})
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], ["systemd-run", "--user"])
        self.assertIn("--setenv=NOTMUCH_CONFIG=/x/notmuch", cmd)
        self.assertEqual(cmd[-2:], ["wait", "msg@example.com"])
        self.assertIn("timeout", run.call_args.kwargs)
        popen.assert_not_called()

    def test_without_a_user_manager(self):
        _, popen = self.detached(run=mock.Mock(return_value=subprocess.CompletedProcess([], 1)))
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0][0], sys.executable)

    def test_without_systemd_run(self):
        run, popen = self.detached(which=None)
        run.assert_not_called()
        popen.assert_called_once()

    def test_slow_systemd_run_shows_it_once(self):
        _, popen = self.detached(run=mock.Mock(side_effect=subprocess.TimeoutExpired("systemd-run", 20)))
        popen.assert_not_called()


class OnTheBus(unittest.TestCase):
    """A message announced one by one is mail.inbox, and the bus shows its notification (#3777): Mail shows its own
    only when no bus took it, and many at once unless default:mail.inbox is muted."""

    def announce(self, n, bus=True, muted=False):
        threads = json.dumps([{"thread": f"t{i}"} for i in range(n)])

        def notmuch(*args):
            if args[0] == "count":
                return "0"
            if args[0] == "search" and "--output=summary" in args:
                return threads
            if args[0] == "search" and "--output=threads" in args:
                return "thread:t0"
            if args[0] == "search":
                return "id:m-" + args[-1].split()[0]
            return json.dumps([[{"headers": {"From": "Matti Meik\u00e4l\u00e4inen <matti@example.com>", "Subject": ""}}]])
        with mock.patch.object(notify, "notmuch", notmuch), mock.patch.object(notify, "detached") as detached, \
                mock.patch.object(notify.signal_emit, "send", return_value=bus) as send, \
                mock.patch.object(notify.signal_emit, "muted", return_value=muted):
            notify.announce()
        return send, [c.args[0] for c in detached.call_args_list]

    def test_one_by_one_is_the_bus_own(self):
        send, shown = self.announce(2)
        self.assertEqual(shown, [])
        topic, data = send.call_args.args
        self.assertEqual(topic, "mail.inbox")
        self.assertEqual((data["name"], data["from"], data["subject"], data["thread"]),
                         ("Matti Meik\u00e4l\u00e4inen", "matti@example.com", "(no subject)", "thread:t0"))

    def test_no_bus_shows_its_own(self):
        self.assertEqual(self.announce(2, bus=False)[1], ["wait", "wait"])

    def test_many_unless_muted(self):
        self.assertEqual(self.announce(4)[1], ["many"])
        self.assertEqual(self.announce(4, muted=True)[1], [])


class ClearedByAReply(unittest.TestCase):
    """A message put off with the card's Later leaves the quick tasks when you reply in its thread: its notification
    says so in x-nightdrive-clear. Mail's real template is read, as the hint once sat in mail.send.failed's (#4519)."""
    CLEAR = {"topic": "mail.sent", "match": {"thread": "thread:t0"}}
    HINT = "string:x-nightdrive-clear:"

    def clear_of(self, argv):
        hints = [a.removeprefix("--hint=") for a in argv]
        return [json.loads(h.removeprefix(self.HINT)) for h in hints if h.startswith(self.HINT)]

    def template_argv(self, topic, data):
        entries = json.loads((Path(__file__).resolve().parent.parent / "signals.json").read_text())["signals"]
        rule = rules_defaults.rule_of(next(e for e in entries if e["name"] == topic))
        return actions.notify_of(actions.filled(rule["do"][0], {"t": topic, "data": data}))

    def test_the_bus_notification(self):
        data = notify.inbox_data("m1@x", {"From": "Matti <matti@example.com>", "Subject": "Lunch?"}, "thread:t0")
        self.assertEqual(self.clear_of(self.template_argv("mail.inbox", data)), [self.CLEAR])

    def wait_argv(self, thread):
        def notmuch(*args):
            return thread if args[0] == "search" else json.dumps([[{"headers": {"From": "Matti <m@x>", "Subject": "Hi"}}]])
        run = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=""))
        with mock.patch.object(notify, "notmuch", notmuch), mock.patch.object(notify.subprocess, "run", run):
            notify.wait("m1@x")
        return run.call_args.args[0]

    def test_mails_own_notification(self):
        self.assertEqual(self.clear_of(self.wait_argv("thread:t0\n")), [self.CLEAR])
        self.assertEqual(self.clear_of(self.wait_argv("")), [])     # no thread to match: no hint


if __name__ == "__main__":
    unittest.main()
