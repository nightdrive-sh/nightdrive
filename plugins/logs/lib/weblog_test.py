#!/usr/bin/env python3
"""Tests for web servers' logs (weblog.py, sources.web_sources, filelog.denied_hint): Apache's and nginx's error and
access lines, PHP's error log with its stack trace, PHP-FPM's, read through filelog's plain parser; a server's folder
found with its unit, and one only root may read. Fixtures and a throwaway folder only."""
import datetime
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import filelog  # noqa: E402
import sources  # noqa: E402
import weblog   # noqa: E402

LOG = """[Sun Dec 06 22:31:00.123456 2026] [proxy_fcgi:error] [pid 12:tid 34] [client 10.0.0.5:5122] AH01071: Got error 'Primary script unknown'
[Sun Dec 06 22:31:01 2026] [core:notice] [pid 12] AH00094: Command line: '/usr/sbin/httpd -D FOREGROUND'
[Sun Dec 06 22:31:02.5 2026] [ssl:trace3] [pid 12] trace words
2026/12/06 22:31:03 [crit] 1234#1234: *5 open() "/x" failed (13: Permission denied), client: 10.0.0.5
10.0.0.5 - bob [06/Dec/2026:22:31:04 +0200] "GET /missing HTTP/1.1" 404 196 "-" "curl/8.0"
10.0.0.5 - - [06/Dec/2026:22:31:05 +0200] "POST /api HTTP/1.1" 502 0
[06-Dec-2026 20:31:06 UTC] PHP Fatal error:  Uncaught Exception: nope in /srv/a.php:3
[06-Dec-2026 20:31:06 UTC] PHP Stack trace:
[06-Dec-2026 20:31:06 UTC] PHP   1. {main}() /srv/a.php:0
[06-Dec-2026 22:31:07] WARNING: [pool www] child 99 said into stderr: "hello"
[06-Dec-2026 22:31:08] PHP Deprecated:  strlen(): Passing null in /srv/b.php on line 4
Stack trace:
#0 {main}
  thrown in /srv/b.php on line 4
"""


def local(*args):
    return datetime.datetime(*args).astimezone().timestamp()


class WeblogTest(unittest.TestCase):
    def setUp(self):
        self.rows = filelog.parse_text(LOG, "plain", "file:/var/log/httpd/error_log")

    def test_levels_and_messages(self):
        self.assertEqual([(r["level"], r["message"][:30]) for r in self.rows], [
            ("error", "AH01071: Got error 'Primary sc"),
            ("notice", "AH00094: Command line: '/usr/s"),
            ("debug", "trace words"),
            ("critical", 'open() "/x" failed (13: Permis'),
            ("warning", "404 GET /missing HTTP/1.1"),
            ("error", "502 POST /api HTTP/1.1"),
            ("error", "PHP Fatal error:  Uncaught Exc"),
            ("warning", 'WARNING: [pool www] child 99 s'),
            ("notice", "PHP Deprecated:  strlen(): Pas")])

    def test_times(self):
        r = self.rows
        self.assertAlmostEqual(r[0]["ts"], local(2026, 12, 6, 22, 31, 0, 123456))
        self.assertEqual(r[3]["ts"], local(2026, 12, 6, 22, 31, 3))
        self.assertEqual(r[4]["ts"], datetime.datetime(2026, 12, 6, 20, 31, 4, tzinfo=datetime.timezone.utc)
                         .timestamp())
        self.assertEqual(r[6]["ts"], datetime.datetime(2026, 12, 6, 20, 31, 6, tzinfo=datetime.timezone.utc)
                         .timestamp())

    def test_data(self):
        self.assertEqual(self.rows[0]["data"], {"pid": "12", "client": "10.0.0.5:5122"})
        self.assertEqual(self.rows[4]["data"], {"client": "10.0.0.5", "status": 404, "user": "bob", "bytes": "196",
                                                "agent": "curl/8.0"})

    def test_traces_fold(self):
        self.assertEqual(self.rows[6]["trace"], "    Stack trace:\n      1. {main}() /srv/a.php:0")
        self.assertEqual(self.rows[8]["trace"], "Stack trace:\n#0 {main}\n  thrown in /srv/b.php on line 4")

    def test_other_lines_are_left_alone(self):
        self.assertIsNone(weblog.parse("2026-12-06 10:00:00 INFO start"))
        self.assertIsNone(weblog.parse("[Mon Foo 99 99:99:99 2026] [core:error] x"))
        self.assertIsNone(weblog.parse(""))


class WebSourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.httpd, self.nginx = os.path.join(self.tmp, "httpd"), os.path.join(self.tmp, "nginx")
        self.units = os.path.join(self.tmp, "units")
        for d in (self.httpd, self.nginx, self.units):
            os.makedirs(d)
        for name in ("error.log", "access.log", "error.log.1", "access.log-20261201.gz"):
            open(os.path.join(self.nginx, name), "w").close()
        open(os.path.join(self.httpd, "error_log"), "w").close()
        open(os.path.join(self.units, "nginx.service"), "w").close()
        self.dirs = ((self.httpd, "Apache", "error_log"), (self.nginx, "nginx", "error.log"),
                     (os.path.join(self.tmp, "none"), "PHP-FPM", "error.log"))

    def tearDown(self):
        os.chmod(self.httpd, 0o755)
        shutil.rmtree(self.tmp)

    def web(self):
        return sources.web_sources(self.dirs, unit_dirs=(self.units,))

    def test_found_with_their_unit(self):
        rows = self.web()
        self.assertEqual([(r["id"], r["title"]) for r in rows], [
            ("journal:system:nginx.service", "nginx service"),
            (f"file:{self.httpd}/error_log", "Apache · error_log"),
            (f"file:{self.nginx}/access.log", "nginx · access.log"),
            (f"file:{self.nginx}/error.log", "nginx · error.log")])
        self.assertEqual({r["group"] for r in rows}, {"Web"})
        self.assertFalse(any(r.get("denied") for r in rows))
        self.assertIsNone(filelog.denied_hint(f"{self.nginx}/error.log"))

    @unittest.skipIf(os.geteuid() == 0, "root reads every folder")
    def test_a_folder_only_root_may_read(self):
        os.chmod(self.httpd, 0)
        row = [r for r in self.web() if r["title"].startswith("Apache")][0]
        self.assertEqual(row["id"], f"file:{self.httpd}/error_log")
        self.assertTrue(row["denied"])
        hint = filelog.denied_hint(f"{self.httpd}/error_log")
        self.assertIn("only root may read it", hint)
        self.assertIn(f"sudo setfacl -R -m u:$USER:rX {self.httpd} && sudo setfacl -d -m u:$USER:rX {self.httpd}",
                      hint)


if __name__ == "__main__":
    unittest.main()
