#!/usr/bin/env python3
"""A hostile message in Mail itself, offscreen (writing_app.py, #4712): anyone can send one, and the README promises
"Remote images stay off, and so does the sender's tracking". Its subject, sender, unsubscribe address and HTML hold
pictures the sender's server would see fetched (html_test.py's cases, against a local web server); it is read in all
three views (text, the dark page, paper) and its m menu opened, and the server gets only the control's request. Its
Message-ID is a query of its own (<x"OR-tag:"inbox"OR-id:"y@z>): marking it read marks no other message.
Run it with `.github/ci/check.py --test plugins/mail/app/hostile_test.py`."""

import shutil
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from html_test import CASES, U  # noqa: E402
from writing_app import Mail  # noqa: E402

EVIL_ID = 'x"OR-tag:"inbox"OR-id:"y@z'


def serve(test):
    """A web server that only notes what is asked of it: (its address, the paths)"""
    asked = []

    class Note(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_error(404)

        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Note)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}", asked


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class Hostile(unittest.TestCase):
    def setUp(self):
        self.m = Mail()
        self.addCleanup(self.m.close)
        self.addCleanup(lambda: self.assertNotRegex(self.m.tail(), "TypeError|ReferenceError|Binding loop"))

    def plain(self, name, minute):
        self.m.insert("two/INBOX", f"From: {name} <{name}@example.com>\nTo: two@example.org\nSubject: {name}\n"
                                   f"Message-ID: <{name}@example.com>\nDate: Mon, 07 Dec 2026 10:{minute:02}:00 +0200\n\n"
                                   "Hello\n", "+inbox", "+unread")

    def hostile(self, url):
        html = "".join(CASES.values()).replace(U, url)
        text = f"Log in at www.bank.example<{url}/text_link> now\n<img src=\"{url}/text_img\">\n"
        self.m.insert("two/INBOX", (
            f"From: <img src=\"{url}/from\"> <news@shop.example>\nTo: two@example.org\n"
            f"Subject: Offer <img src=\"{url}/subject\">\nMessage-ID: <{EVIL_ID}>\n"
            f"List-Unsubscribe: <mailto:a@shop.example<img src='{url}/unsubscribe'>>\n"
            "Date: Mon, 07 Dec 2026 11:00:00 +0200\nMIME-Version: 1.0\n"
            "Content-Type: multipart/alternative; boundary=b\n\n"
            f"--b\nContent-Type: text/plain; charset=utf-8\n\n{text}\n"
            f"--b\nContent-Type: text/html; charset=utf-8\n\n<html><body>{html}</body></html>\n--b--\n"),
            "+inbox", "+unread")

    def test_hostile_quoted_history_loads_nothing(self):
        """Both halves of a message cut at its quote (quotes.js) are cleaned, folded and opened"""
        url, asked = serve(self)
        html = "".join(CASES.values()).replace(U, url)
        self.m.insert("two/INBOX", (
            "From: Shop <news@shop.example>\nTo: two@example.org\nSubject: Cut\nMessage-ID: <cut@shop.example>\n"
            "Date: Mon, 07 Dec 2026 11:00:00 +0200\nMIME-Version: 1.0\nContent-Type: text/html; charset=utf-8\n\n"
            f"<html><body><p>My own words</p><img src='{url}/own'><div class='gmail_quote'><p>On Mon, Anna wrote:</p>"
            f"<blockquote><p>Earlier words</p>{html}</blockquote></div></body></html>\n"), "+inbox", "-unread")
        self.m.start()
        self.m.until("win.messages.length === 1")
        self.assertTrue(self.m.js("win.messages[0].htmlCut !== null"))
        for mode in (1, 2, 0):
            self.m.js(f"win.htmlMode = {mode}; reader.toggleQuotes(); 0")
            time.sleep(0.8)
        self.assertNotRegex(self.m.js("win.messages[0].html + win.messages[0].htmlCut.own + win.messages[0].htmlCut.quote"),
                            r"(?i)<img|url\(|background=")
        self.m.js(f"Qt.createQmlObject('import QtQuick; Text {{}}', win.contentItem).text = '<img src=\"{url}/control\">'; 0")
        self.m.wait(lambda: asked, "the control picture wasn't fetched", seconds=5)
        time.sleep(0.3)
        self.assertEqual(asked, ["/control"])

    def test_hostile_message_loads_nothing_and_marks_only_itself(self):
        url, asked = serve(self)
        for i, name in enumerate(("one", "two", "three")):
            self.plain(name, i)
        self.hostile(url)
        self.m.start()
        self.m.until("win.threads.length === 4")
        self.m.js("win.open(win.threads.findIndex(t => t.subject.indexOf('Offer') === 0)); 0")
        self.m.until("win.messages.length === 1 && win.messages[0].subject.indexOf('Offer') === 0")
        for mode in (0, 1, 2, 0):
            self.m.js(f"win.htmlMode = {mode}; 0")
            time.sleep(0.8)
        self.m.js("win.menus.moveMenu(); 0")
        time.sleep(0.8)
        # Read as SeenOnShow marks it when the window is looked at (offscreen is never active)
        self.m.js(f"seen.pending = [{EVIL_ID!r}]; seen.shown = true; 0")
        self.m.wait(lambda: self.m.notmuch("count", "tag:unread").strip() == b"3", "the hostile message wasn't marked read")
        time.sleep(0.5)
        self.assertEqual(self.m.notmuch("count", "tag:unread").strip(), b"3")
        self.assertEqual(self.m.notmuch("count", "tag:unread and subject:Offer").strip(), b"0")
        # The control: a picture Qt does fetch in the same window, so a server that heard nothing heard it right
        self.m.js(f"Qt.createQmlObject('import QtQuick; Text {{}}', win.contentItem).text = '<img src=\"{url}/control\">'; 0")
        self.m.wait(lambda: asked, "the control picture wasn't fetched", seconds=5)
        time.sleep(0.3)
        self.assertEqual(asked, ["/control"])


if __name__ == "__main__":
    unittest.main()
