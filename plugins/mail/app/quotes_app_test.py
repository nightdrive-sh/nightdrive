#!/usr/bin/env python3
"""A reply's quoted history folds behind one row in Mail's message view, and opens in place (#5359): Mail itself,
offscreen (writing_app.py), with made-up replies as Outlook, Gmail and a plain ">" quoter send them, in the text view
and as HTML. quotes_test.py tests the finding itself. QUOTES_SHOTS=DIR saves each folded and opened, as pictures.
Run it with `.github/ci/check.py --test`."""

import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from writing_app import Mail  # noqa: E402

SHOTS = os.environ.get("QUOTES_SHOTS", "")

OWN = "Hi Anna,\n\nThe numbers look right to me. Let's go with option B and send it to the board on Friday.\n\nBest,\nMatti"
HISTORY = ("Hi Matti,\n\nCould you check the attached budget before Thursday? The travel line grew a lot.\n\n"
           "Thanks,\nAnna\n\n________________________________\nFrom: Matti Example <matti@example.com>\n"
           "Sent: Monday, December 14, 2026 4:40 PM\nTo: Anna Example <anna@example.com>\nSubject: Budget 2027\n\n"
           "Anna, the first draft is in the shared folder.\n")
OUTLOOK_HEAD = ("From: Anna Example <anna@example.com>\nSent: Tuesday, December 15, 2026 9:12 AM\n"
                "To: Matti Example <matti@example.com>\nCc: Board <board@example.com>\nSubject: RE: Budget 2027\n")
OUTLOOK_HTML = ("<html><body><div><p>Hi Anna,</p><p>The numbers look right to me. Let's go with option B and send it to "
                "the board on Friday.</p><p>Best,<br>Matti</p></div><div id=\"appendonsend\"></div><hr>"
                "<div id=\"divRplyFwdMsg\"><b>From:</b> Anna Example &lt;anna@example.com&gt;<br><b>Sent:</b> Tuesday, "
                "December 15, 2026 9:12 AM<br><b>To:</b> Matti Example<br><b>Subject:</b> RE: Budget 2027</div>"
                "<div><p>Hi Matti,</p><p>Could you check the attached budget before Thursday?</p></div></body></html>")

MAILS = {
    # subject: (the plain text, the HTML or "")
    "Outlook": (OWN + "\n\n________________________________\n" + OUTLOOK_HEAD + "\n" + HISTORY, OUTLOOK_HTML),
    "Gmail": (OWN + "\n\nOn Tue, Dec 15, 2026 at 9:12 AM Anna Example <anna@example.com> wrote:\n\n"
              + "".join("> " + line + "\n" for line in HISTORY.split("\n")), ""),
    "Quoted": (OWN + "\n\n" + "".join("> " + line + "\n" for line in HISTORY.split("\n")[:6]), ""),
    "Plain": (OWN, ""),
}

# The thread's message bodies on show (MessageBody.qml): whether one has a cut, is open, and the text it shows
BODIES = """(() => {
    const out = []
    const walk = it => { for (const ch of it.children) { if (ch.msg !== undefined && ch.cut !== undefined) out.push(ch); else walk(ch) } }
    walk(reader)
    return out.filter(b => b.visible).map(b => {
        const col = b.children[0].children[0]
        return { cut: b.cut !== null, open: b.open,
                 text: col.children.filter(x => x.visible && x.getText).map(x => x.getText(0, x.length)).join("\\n---\\n") }
    })
})()"""


def mime(subject, minute, text, html):
    head = (f"From: Matti Example <matti@example.com>\nTo: two@example.org\nSubject: Re: {subject}\n"
            f"Message-ID: <{subject}@example.com>\nDate: Wed, 16 Dec 2026 10:{minute:02}:00 +0200\nMIME-Version: 1.0\n")
    if not html:
        return head + "Content-Type: text/plain; charset=utf-8\n\n" + text
    return (head + "Content-Type: multipart/alternative; boundary=b\n\n--b\nContent-Type: text/plain; charset=utf-8\n\n"
            + text + "\n--b\nContent-Type: text/html; charset=utf-8\n\n" + html + "\n--b--\n")


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class Folded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = Mail()
        for i, (subject, (text, html)) in enumerate(MAILS.items()):
            cls.m.insert("two/INBOX", mime(subject, 30 - i, text, html), "+inbox", "-unread")
        cls.m.start()
        cls.m.until(f"win.threads.length === {len(MAILS)}")

    @classmethod
    def tearDownClass(cls):
        cls.m.close()

    def tearDown(self):
        self.assertNotRegex(self.m.tail(), "TypeError|ReferenceError|Binding loop|Cannot assign")

    def go(self, subject, html=0):
        self.m.js(f"win.open(win.threads.findIndex(t => t.subject === '{subject}')); 0")
        self.m.until(f"win.messages.length && win.messages[0].subject === 'Re: {subject}'")
        self.m.js(f"win.htmlMode = {html}; 0")
        return self.m.js(BODIES)

    def shot(self, name):
        if not SHOTS:
            return
        path = Path(SHOTS) / f"{name}.png"
        path.unlink(missing_ok=True)
        self.m.js(f"reader.grabToImage(r => r.saveToFile({str(path)!r})); 0")
        self.m.wait(path.exists, f"no picture {path}")

    def check(self, subject, html=0):
        body, = self.go(subject, html)
        self.assertTrue(body["cut"], subject)
        self.assertFalse(body["open"])
        self.assertIn("option B", body["text"])
        self.assertNotIn("attached budget", body["text"])
        self.shot(f"{subject.lower()}{'-html' if html else ''}-folded")
        # `.` opens it in place, under the own text; again, folds it
        self.m.js("reader.toggleQuotes(); 0")
        body, = self.m.js(BODIES)
        self.assertTrue(body["open"])
        own, quote = body["text"].split("\n---\n")
        self.assertIn("option B", own)
        self.assertIn("attached budget", quote)
        self.shot(f"{subject.lower()}{'-html' if html else ''}-open")
        self.m.js("reader.toggleQuotes(); 0")
        self.assertFalse(self.m.js(BODIES)[0]["open"])

    def test_outlook(self):
        self.check("Outlook")

    def test_outlook_html(self):
        self.check("Outlook", html=1)

    def test_gmail(self):
        self.check("Gmail")

    def test_quoted(self):
        self.check("Quoted")

    def test_no_quote_shows_all(self):
        body, = self.go("Plain")
        self.assertFalse(body["cut"])
        self.assertIn("option B", body["text"])
        self.assertNotIn("---", body["text"])


if __name__ == "__main__":
    unittest.main()
