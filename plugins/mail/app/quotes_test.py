#!/usr/bin/env python3
"""Where a reply's quoted history starts, so Mail folds it behind one row (quotes.js, #5359).

Each style a mail program quotes in, as plain text and as HTML (made-up mails): Outlook's header block, Gmail's and
Apple's "On … wrote:", a run of ">" lines; and what must stay in sight: a forward, a mail with no quote, answers
written between quoted lines, a quote with no own text above it. HTML is read as text by html.js, as Mail does.
Run with `.github/ci/check.py --test plugins/mail/app/quotes_test.py`."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")

RUN_NODE = """
const fs = require("fs")
const load = (f, names) => new Function(fs.readFileSync(f, "utf8").replace(".pragma library", "") + "; return {" + names + "}")()
const Q = load(process.argv[1], "cut, cutHtml"), H = load(process.argv[2], "text")
const ask = JSON.parse(fs.readFileSync(0, "utf8"))
const out = { text: {}, html: {} }
for (const [k, t] of Object.entries(ask.text)) out.text[k] = Q.cut(t)
for (const [k, h] of Object.entries(ask.html)) out.html[k] = Q.cutHtml(h, H.text)
const t0 = Date.now()
Q.cut(ask.hostileText); Q.cutHtml(ask.hostileHtml, H.text)
out.ms = Date.now() - t0
console.log(JSON.stringify(out))
"""

OWN = "Hi Anna,\n\nThe numbers look right to me. Let's go with option B.\n\nBest,\nMatti"
HISTORY = "Hi Matti,\n\nCould you check the attached budget?\n\nThanks,\nAnna"
OUTLOOK_HEAD = ("From: Anna Example <anna@example.com>\nSent: Tuesday, December 15, 2026 9:12 AM\n"
                "To: Matti Example <matti@example.com>\nCc: Team <team@example.com>\nSubject: RE: Budget 2027\n")

# name: (text, the own text it keeps, or None when nothing hides)
TEXT = {
    "outlook": (OWN + "\n\n________________________________\n" + OUTLOOK_HEAD + "\n" + HISTORY, OWN),
    "outlook_original": (OWN + "\n\n-----Original Message-----\n" + OUTLOOK_HEAD + "\n" + HISTORY, OWN),
    "outlook_no_separator": (OWN + "\n\n" + OUTLOOK_HEAD + "\n" + HISTORY, OWN),
    "outlook_bold": (OWN + "\n\n*From:* Anna Example <anna@example.com>\n*Sent:* Tuesday, December 15, 2026 9:12\n"
                     "*To:* Matti Example\n*Subject:* RE: Budget\n\n" + HISTORY, OWN),
    "outlook_finnish": (OWN + "\n\n________________________________\nLähettäjä: Anna Example <anna@example.com>\n"
                        "Lähetetty: tiistai 15. joulukuuta 2026 9.12\nVastaanottaja: Matti Example\n"
                        "Aihe: VS: Budjetti\n\n" + HISTORY, OWN),
    "outlook_reply_to_forward": (OWN + "\n\n________________________________\n"
                                 + OUTLOOK_HEAD.replace("RE: Budget", "RE: FW: Budget") + "\n" + HISTORY, OWN),
    "gmail": (OWN + "\n\nOn Tue, Dec 15, 2026 at 9:12 AM Anna Example <anna@example.com> wrote:\n\n> Hi Matti,\n>\n"
              "> Could you check it?\n", OWN),
    "gmail_wrapped": (OWN + "\n\nOn Tue, Dec 15, 2026 at 9:12 AM Anna Example with a long name <\nanna@example.com> "
                      "wrote:\n\n> Could you check it?\n", OWN),
    "gmail_finnish": (OWN + "\n\nti 15.12.2026 klo 9.12 Anna Example (anna@example.com) kirjoitti:\n\n> Moi,\n"
                      "> tarkistatko?\n", OWN),
    "apple": (OWN + "\n\n> On 15 Dec 2026, at 9.12, Anna Example <anna@example.com> wrote:\n> \n> Hi Matti,\n"
              "> Could you check it?\n", OWN),
    "quoted": (OWN + "\n\n> Hi Matti,\n>\n> Could you check the attached budget?\n> Thanks, Anna\n", OWN),
    # Kept in sight
    "short_quote": (OWN + "\n\n> Option B?\n", None),
    "interleaved": ("> Is option B fine?\nYes.\n\n> And the date?\nFriday works.\n", None),
    "only_quote": ("On Tue, Dec 15, 2026 at 9:12 AM Anna <anna@example.com> wrote:\n> Hi\n> there\n> you\n", None),
    "own_words_wrote": ("Here is what she wrote:\n> Option B?\n", None),
    "no_quote": (OWN, None),
    # Lines like a header block's in a form or a booking, with no separator over them and no Outlook "Sent:" (review)
    "contact_form": ("New message from your website contact form:\n\nFrom: John Smith <john@example.com>\n"
                     "Date: 5.1.2027\nSubject: Quote request\n\nHi, I'd like a quote for 20 chairs.\nThanks", None),
    "booking": ("Here is the booking:\n\nFrom: Helsinki\nDate: 5.1.2027\nTo: Oulu\n\nPlease reply by Friday.", None),
    "header_in_text": ("Change the From: line in the form.\nSubject: matters too.\n\nMatti", None),
    "forward_gmail": ("FYI, see below.\n\n---------- Forwarded message ---------\nFrom: Anna Example "
                      "<anna@example.com>\nDate: Tue, Dec 15, 2026 at 9:12 AM\nSubject: Budget\nTo: Matti\n\n"
                      + HISTORY, None),
    "forward_outlook": ("FYI\n\n________________________________\n" + OUTLOOK_HEAD.replace("RE: Budget", "FW: Budget")
                        + "\n" + HISTORY, None),
    "forward_outlook_finnish": ("Tiedoksi\n\n________________________________\nLähettäjä: Anna\nLähetetty: 15.12.2026\n"
                                "Vastaanottaja: Matti\nAihe: VL: Budjetti\n\n" + HISTORY, None),
    "forward_apple": ("FYI\n\nBegin forwarded message:\n\nFrom: Anna Example <anna@example.com>\nSubject: Budget\n"
                      "Date: 15 December 2026 at 9.12\nTo: Matti\n\n" + HISTORY, None),
    "empty": ("", None),
}

OWN_HTML = '<div dir="ltr"><p>Hi Anna,</p><p>Option B it is.</p><p>Matti</p></div>'
OUTLOOK_BLOCK_HTML = ('<b>From:</b> Anna Example &lt;anna@example.com&gt;<br><b>Sent:</b> Tuesday, December 15, 2026 '
                      '9:12 AM<br><b>To:</b> Matti Example<br><b>Subject:</b> RE: Budget 2027')
HIST_HTML = "<div><p>Hi Matti,</p><p>Could you check the attached budget?</p></div>"

# name: (HTML, the own HTML it keeps, or None)
HTML = {
    "gmail": (OWN_HTML + '<br><div class="gmail_quote gmail_quote_container"><div dir="ltr" class="gmail_attr">On Tue, '
              'Dec 15, 2026 at 9:12 AM Anna &lt;anna@example.com&gt; wrote:<br></div><blockquote class="gmail_quote">'
              + HIST_HTML + "</blockquote></div>", OWN_HTML + "<br>"),
    "outlook_web": (OWN_HTML + '<div id="appendonsend"></div><hr style="display:inline-block;width:98%">'
                    '<div id="divRplyFwdMsg" dir="ltr"><font face="Calibri">' + OUTLOOK_BLOCK_HTML + "</font></div>"
                    + HIST_HTML, OWN_HTML),
    "outlook_desktop": (OWN_HTML + "<div><div style='border:none;border-top:solid #E1E1E1 1.0pt;padding:3.0pt 0cm 0cm "
                        "0cm'><p class=MsoNormal>" + OUTLOOK_BLOCK_HTML + "</p></div></div>" + HIST_HTML,
                        OWN_HTML + "<div>"),
    "apple": (OWN_HTML + '<div><br><blockquote type="cite"><div>On 15 Dec 2026, at 9.12, Anna &lt;anna@example.com&gt; '
              "wrote:</div><br>" + HIST_HTML + "</blockquote></div>", OWN_HTML + "<div><br>"),
    "thunderbird": (OWN_HTML + '<div class="moz-cite-prefix">On 15.12.2026 9.12, Anna wrote:<br></div>'
                    '<blockquote type="cite" cite="mid:x@example.com">' + HIST_HTML + "</blockquote>", OWN_HTML),
    # Kept in sight
    "thunderbird_bottom_posted": ('<div class="moz-cite-prefix">On 15.12.2026 9.12, Anna wrote:<br></div>'
                                  '<blockquote type="cite">' + HIST_HTML + "</blockquote>" + OWN_HTML, None),
    # A quote inside the quote, with the outer one's text after it: still all history
    "gmail_nested": (OWN_HTML + '<div class="gmail_quote"><blockquote>Fine by me.<div class="gmail_quote"><blockquote>'
                     "Option B?</blockquote></div>Anna</blockquote></div>", OWN_HTML),
    # Answers between the quoted paragraphs, the rest of the original quoted at the end (review)
    "gmail_interleaved": ('<div dir="ltr">Answers inline.</div><div class="gmail_quote"><div class="gmail_attr">On Mon, 4 '
                          "Jan 2027 Bob &lt;b@example.com&gt; wrote:</div><blockquote>Can you come Tuesday?</blockquote>"
                          "<div>Yes, Tuesday works.</div><blockquote>And bring the slides?</blockquote></div>", None),
    "thunderbird_interleaved": ('<p>Hi,</p><div class="moz-cite-prefix">On 4.1.2027 Bob wrote:</div><blockquote '
                                'type="cite">Q1</blockquote><p>A1 my answer</p><blockquote type="cite">rest</blockquote>',
                                None),
    "interleaved": ("<p>Hi,</p><blockquote type=\"cite\">Option B?</blockquote><p>Yes.</p>"
                    "<blockquote type=\"cite\">Friday?</blockquote><p>Works.</p>", None),
    "gmail_forward": ("<div>FYI</div><br><div class=\"gmail_quote\"><div dir=\"ltr\" class=\"gmail_attr\">---------- "
                      "Forwarded message ---------<br>From: Anna &lt;anna@example.com&gt;<br>Date: Tue, Dec 15, 2026<br>"
                      "Subject: Budget<br>To: Matti<br></div><br>" + HIST_HTML + "</div>", None),
    "outlook_forward": ('<p>FYI</p><div id="appendonsend"></div><hr><div id="divRplyFwdMsg">'
                        + OUTLOOK_BLOCK_HTML.replace("RE: Budget", "FW: Budget") + "</div>" + HIST_HTML, None),
    "outlook_mark_without_header": ('<p>Hello</p><div id="divRplyFwdMsg"><p>Something else</p></div>', None),
    "only_quote": ('<div class="gmail_quote"><blockquote>' + HIST_HTML + "</blockquote></div>", None),
    "no_quote": (OWN_HTML + "<blockquote>A quote from a book, written as one.</blockquote><p>Matti</p>", None),
}


@unittest.skipUnless(NODE, "needs node")
class Quotes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ask = {"text": {k: v[0] for k, v in TEXT.items()}, "html": {k: v[0] for k, v in HTML.items()},
               "hostileText": ("From: a\n>\n" * 20_000), "hostileHtml": "<div class=x " * 10_000 + "<blockquote " * 10_000}
        run = subprocess.run([NODE, "-e", RUN_NODE, str(HERE / "quotes.js"), str(HERE / "html.js")],
                             capture_output=True, text=True, input=json.dumps(ask), timeout=60)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.out = json.loads(run.stdout)

    def test_text(self):
        for name, (text, own) in TEXT.items():
            with self.subTest(name):
                got = self.out["text"][name]
                if own is None:
                    self.assertIsNone(got)
                    continue
                self.assertIsNotNone(got)
                self.assertEqual(got["own"], own)
                # Nothing lost: the two sides are the whole message, the quote starts where the history does
                self.assertIn(got["quote"].strip(), text)
                self.assertTrue(text.startswith(got["own"]))

    def test_html(self):
        for name, (html, own) in HTML.items():
            with self.subTest(name):
                got = self.out["html"][name]
                if own is None:
                    self.assertIsNone(got)
                    continue
                self.assertIsNotNone(got)
                self.assertEqual(got["own"], own)
                self.assertEqual(got["own"] + got["quote"], html)

    def test_hostile_is_quick(self):
        # 200 kB of near-misses: each search is bounded, so this is a few ms (a regex that backtracked took seconds)
        self.assertLess(self.out["ms"], 1000)


if __name__ == "__main__":
    unittest.main()
