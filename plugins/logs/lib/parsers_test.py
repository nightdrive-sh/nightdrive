#!/usr/bin/env python3
"""Tests for Logs' parsers on the fixtures in testdata/: Laravel with a trace (laravel.py), the journal's JSON
(journal.py), the bus's signals (signals_src.py), plain files (filelog.py) and what they share (entry.py). No journal,
no bus: only fixtures."""
import argparse
import datetime
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cli          # noqa: E402
import entry        # noqa: E402
import filelog      # noqa: E402
import journal      # noqa: E402
import signals_src  # noqa: E402


def fixture(name):
    with open(os.path.join(HERE, "testdata", name)) as f:
        return f.read()


def feed(parser, text):
    out = []
    for line in text.split("\n"):
        out += parser.push(line)
    return out + parser.flush()


class LaravelTest(unittest.TestCase):
    def setUp(self):
        self.rows = filelog.parse_text(fixture("laravel.log"), "laravel", "file:x")

    def test_it_is_told_from_its_first_lines(self):
        self.assertEqual(filelog.kind_of(os.path.join(HERE, "testdata", "laravel.log")), "laravel")
        self.assertEqual(filelog.kind_of(os.path.join(HERE, "testdata", "plain.log")), "plain")

    def test_an_exception_with_its_trace_is_one_row(self):
        e = self.rows[0]
        self.assertEqual((e["level"], e["message"]), ("error", r"Call to undefined method App\Foo::bar()"))
        self.assertTrue(e["trace"].startswith("[object] (BadMethodCallException"))
        self.assertIn("#1 {main}", e["trace"])
        self.assertEqual(e["data"], {"env": "local", "context": {"userId": 7}})
        self.assertEqual(e["time"][:19], "2026-12-05T10:00:00")

    def test_the_lines_before_the_first_header_are_left_out(self):
        self.assertEqual(len(self.rows), 6)
        self.assertNotIn("cut.php", " ".join(str(e["trace"]) for e in self.rows))

    def test_context_braces_and_monolog_1(self):
        info, warn, debug = self.rows[1:4]
        self.assertEqual((info["message"], info["data"]["context"]), ("Mail sent", {"to": "someone"}))
        self.assertEqual(info["data"]["env"], "production")
        self.assertEqual((warn["level"], warn["message"]), ("warning", "Message with a {brace} in it and no context"))
        self.assertEqual((debug["level"], debug["message"]), ("debug", "Monolog 1 style"))

    def test_an_offset_and_a_context_that_isnt_json(self):
        crit, bad = self.rows[4:6]
        self.assertEqual(crit["level"], "critical")
        self.assertEqual(crit["ts"], datetime.datetime(2026, 12, 5, 10, 0, 4, 123456,
                                                       tzinfo=datetime.timezone.utc).timestamp())
        self.assertEqual((bad["message"], bad["trace"]), ("Not JSON after all {oops", "  second line"))


class JournalTest(unittest.TestCase):
    def setUp(self):
        self.rows = feed(journal.Parser("journal:user"), fixture("journal.jsonl"))

    def test_rows_levels_and_units(self):
        self.assertEqual([e["level"] for e in self.rows], ["info", "error", "error", "warning", "critical"])
        self.assertEqual(self.rows[0]["data"], {"pid": "100", "identifier": "mbsync", "cursor": "c1"})
        # systemd's own line names the unit it is about, not init.scope
        self.assertEqual(self.rows[3]["unit"], "nightdrive-mail-sync.service")

    def test_a_traceback_folds_across_lines_of_its_unit_only(self):
        unrelated, tb = self.rows[1], self.rows[2]
        self.assertEqual(unrelated["unit"], "other.service")
        self.assertEqual(tb["message"], "ValueError: no account")
        self.assertEqual(tb["trace"].split("\n"), ["Traceback (most recent call last):",
                                                   '  File "/x/sync.py", line 4, in <module>',
                                                   "ValueError: no account"])

    def test_bytes_and_lines_of_one_message(self):
        e = self.rows[4]
        self.assertEqual((e["message"], e["trace"]), ("hi�", "two"))

    def test_argv(self):
        self.assertEqual(journal.argv("journal:x.service", 5, 1000.5, "info", "boom"),
                         ["journalctl", "-o", "json", "--no-pager", "-q", "-n", "5", "--user", "-u", "x.service",
                          "--since", "@1000", "-p", "0..6", "-g", "boom", "--case-sensitive=false"])
        # above info, -p would leave a traceback out (at info until folded): filtered after folding instead
        self.assertNotIn("-p", journal.argv("journal:x.service", level="error"))
        self.assertEqual(journal.argv("journal:user", after="c9", follow=True)[-3:], ["--after-cursor", "c9", "-f"])
        self.assertNotIn("--user", journal.argv("journal:system"))
        self.assertEqual(journal.argv("journal:system:sshd.service", follow=True)[-3:], ["-u", "sshd.service", "-f"])
        self.assertEqual(journal.scope("journal:user"), (False, None))

    def test_units_with_files_leave_transient_ones_out(self):
        loaded = journal.parse_units("● a.service loaded failed failed A\nb@one.service loaded active running B\n"
                                     "run-123.service loaded active running transient\n")
        self.assertEqual(journal.with_files(loaded, ["a.service", "b@.service"]), ["a.service", "b@one.service"])


def traceback_journal(path, infos=30):
    """A journal as journalctl -o json gives it: a service's Python traceback on stderr, every line at priority 6,
    among many info lines"""
    lines, t = [], 1796457600000000

    def add(msg, pid="7"):
        nonlocal t
        t += 1000
        lines.append(json.dumps({"__REALTIME_TIMESTAMP": str(t), "PRIORITY": "6", "_PID": pid, "MESSAGE": msg,
                                 "_SYSTEMD_USER_UNIT": "app.service", "__CURSOR": f"c{len(lines)}"}))
    add("starting")
    add("Traceback (most recent call last):")
    add('  File "/x/app.py", line 3, in <module>')
    add("KeyError: 'token'")
    for i in range(infos):
        add(f"tick {i}", pid="8")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


class JournalLevelTest(unittest.TestCase):
    """--level error (and logs_recent's level) shows a traceback that only folding makes an error (#4803)"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "journal.jsonl")
        traceback_journal(self.path)
        self.asked = []

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def make_argv(self, n, follow, after):
        # journalctl's -n as tail's: the last N lines
        self.asked.append((n, follow, after))
        return ["tail", "-n", str(n), self.path]

    def args(self, **kw):
        return argparse.Namespace(**{"source": "journal:app.service", "n": 1, "level": "error", "follow": False} | kw)

    def test_a_traceback_at_priority_6_is_an_error(self):
        rows = feed(journal.Parser("journal:app.service"), open(self.path).read())
        tb = [e for e in rows if entry.matches(e, "error")]
        self.assertEqual([(e["message"], e["level"]) for e in tb], [("KeyError: 'token'", "error")])

    def test_read_again_with_more_until_it_passes(self):
        with mock.patch.object(journal, "read_more", lambda n, filtered: 5 if filtered else n), \
                mock.patch.object(journal, "MORE", 4):
            rows, follow_with = cli.journal_rows(self.args(), lambda e: entry.matches(e, "error"), self.make_argv)
        self.assertEqual([e["message"] for e in rows if entry.matches(e, "error")], ["KeyError: 'token'"])
        self.assertEqual([n for n, _, _ in self.asked], [5, 20, 80])   # 80 > the journal's 34 lines: its start
        self.assertIsNone(follow_with)

    def test_following_goes_on_after_the_last_line_read(self):
        rows, (argv, _) = cli.journal_rows(self.args(follow=True), lambda e: entry.matches(e, "error"),
                                           self.make_argv)
        self.assertEqual(self.asked[-1], (0, True, "c33"))
        self.assertIn("KeyError: 'token'", [e["message"] for e in rows])

    def test_a_level_journalctl_can_filter_is_its_own(self):
        cli.journal_rows(self.args(level="info", follow=True), lambda e: True, self.make_argv)
        self.assertEqual(self.asked, [(1, True, None)])


class SignalsTest(unittest.TestCase):
    def setUp(self):
        self.rows = signals_src.from_recent(fixture("signals.json"))

    def test_rows(self):
        self.assertEqual([e["topic"] for e in self.rows],
                         ["mail.new", "rule.fired", "unit.failed", "power.ac", "net.request"])
        self.assertEqual([e["level"] for e in self.rows], ["info", "info", "error", "info", "notice"])
        self.assertEqual(self.rows[0]["message"], 'from=Ann subject="Hello there"')
        self.assertEqual(self.rows[0]["data"]["src"], "mail")
        self.assertEqual(self.rows[4]["data"]["data"], {"value": 5})

    def test_rule_fired_points_at_its_signal(self):
        fired = self.rows[1]
        self.assertEqual(fired["data"]["parent"], "a1")
        self.assertEqual(fired["message"], "rule Mail to speaker fired by mail.new")

    def test_watch_skips_what_recent_gave(self):
        p = signals_src.Parser("signals", seen=["a1"])
        self.assertEqual(p.push('{"t": "mail.new", "id": "a1", "ts": 1}'), [])
        self.assertEqual(p.push("garbage"), [])
        self.assertEqual(p.push('{"t": "x.y", "id": "b1", "ts": 2}')[0]["topic"], "x.y")

    def test_patterns(self):
        self.assertEqual(signals_src.patterns("signals:mail.*,ha.*"), ["mail.*", "ha.*"])
        self.assertEqual(signals_src.watch_argv("signals")[1:], ["watch", "--json"])
        self.assertEqual(signals_src.recent_argv("signals:mail.*", 3)[1:], ["recent", "-n", "3", "mail.*", "--json"])


class PlainTest(unittest.TestCase):
    def setUp(self):
        self.rows = filelog.parse_text(fixture("plain.log"), "plain", "file:p")

    def test_rows_times_and_levels(self):
        self.assertEqual([e["level"] for e in self.rows], ["info", "warning", "error", "info", "error", "info"])
        self.assertEqual(self.rows[0]["message"], "INFO starting up")
        self.assertEqual(self.rows[0]["time"][:23], "2026-12-05T09:00:00.123")
        self.assertEqual(self.rows[3]["ts"], self.rows[2]["ts"])   # no time of its own: the one above's
        self.assertEqual(self.rows[5]["message"], "plain bracketed stamp with no level")

    def test_an_indented_trace_folds_into_its_row(self):
        e = self.rows[4]
        self.assertTrue(e["message"].startswith("Exception in thread"))
        self.assertEqual(len(e["trace"].split("\n")), 2)


class ColourTest(unittest.TestCase):
    """A program's colours (a container's) hide neither the level nor the time (#4803)"""

    def test_a_coloured_level(self):
        self.assertEqual(entry.guess_level("\x1b[31mERROR\x1b[0m db gone"), "error")
        self.assertEqual(entry.guess_level("\x1b[1;33mWARN\x1b[0m slow"), "warning")
        self.assertEqual(entry.guess_level("db gone"), "info")

    def test_a_coloured_line_of_a_file(self):
        rows = filelog.parse_text("\x1b[2m2026-12-05 09:00:00\x1b[0m \x1b[31mERROR\x1b[0m db gone\n", "plain", "f")
        self.assertEqual((rows[0]["level"], rows[0]["message"]), ("error", "ERROR db gone"))
        self.assertEqual(rows[0]["time"][:19], "2026-12-05T09:00:00")


class EntryTest(unittest.TestCase):
    NOW = datetime.datetime(2026, 12, 5, 12, 30).astimezone()

    def test_since(self):
        self.assertEqual(entry.parse_since("10m", self.NOW), self.NOW.timestamp() - 600)
        self.assertEqual(entry.parse_since("today", self.NOW), self.NOW.replace(hour=0, minute=0).timestamp())
        self.assertEqual(entry.parse_since("yesterday", self.NOW),
                         (self.NOW.replace(hour=0, minute=0) - datetime.timedelta(days=1)).timestamp())
        self.assertEqual(entry.parse_since("09:15", self.NOW), self.NOW.replace(hour=9, minute=15).timestamp())
        self.assertEqual(entry.parse_since("2026-12-05T08:00:00+00:00", self.NOW), 1796457600)
        with self.assertRaises(ValueError):
            entry.parse_since("soon", self.NOW)

    def test_matches(self):
        e = entry.make("s", "Disk full", ts=100, level="warning", unit="u", trace="at Foo")
        self.assertTrue(entry.matches(e, "warning", "foo", 50))
        self.assertFalse(entry.matches(e, "error"))
        self.assertFalse(entry.matches(e, since=101))
        self.assertFalse(entry.matches(entry.make("s", "x"), since=1))
        self.assertFalse(entry.matches(e, grep="nothing"))

    def test_levels(self):
        self.assertEqual(entry.level_name("WARN"), "warning")
        self.assertEqual(entry.level_name("emergency"), "critical")
        self.assertIsNone(entry.level_name("loud"))
        self.assertEqual(entry.guess_level("KeyError: 'x'"), "error")
        self.assertEqual(entry.guess_level("all good, 0 errors"), "info")

    def test_logging_exception_keeps_its_own_message(self):
        f = entry.Folder()
        rows = []
        for msg in ("ERROR sync failed", "Traceback (most recent call last):", '  File "a.py"', "OSError: gone", "next"):
            rows += f.push(entry.make("s", msg, level=entry.guess_level(msg)))
        rows += f.flush()
        self.assertEqual([e["message"] for e in rows], ["ERROR sync failed", "next"])
        self.assertTrue(rows[0]["trace"].endswith("OSError: gone"))

    def test_human(self):
        e = entry.make("s", "boom", ts=None, level="error", unit="u.service", trace="a\nb")
        self.assertEqual(entry.human(e), "--:--:--.--- ERRO u.service: boom\n    a\n    b")


if __name__ == "__main__":
    unittest.main()
