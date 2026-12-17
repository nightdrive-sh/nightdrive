#!/usr/bin/env python3
"""How Mail finds links in a plain-text message (links.js, #2224): `python3 plugins/mail/app/links_test.py`.
A URL in parentheses or at the end of a sentence leaves the ")" and "." out, a Wikipedia address keeps its own
parentheses, a Markdown link [text](url) shows its text as the link, and an address alone in brackets [url] shows
without them (#3321).

links.js is QML's JavaScript, so it runs in Quickshell (offscreen) and its HTML is read back here."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from html import unescape
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Links
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = {}
            for (const [name, text] of Object.entries(%s)) out[name] = Links.rich(text, "green", "gray")
            const took = {}
            for (const [name, text] of Object.entries(%s)) {
                const t = Date.now()
                Links.rich(text, "green", "gray")
                took[name] = Date.now() - t
            }
            out.took = took
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

WIKI = "https://en.wikipedia.org/wiki/Heat_(1995_film)"
ISSUE = "https://github.com/anthropics/claude-code/issues/96288"
CASES = {
    # The task's case: GitHub's issue as a Markdown link, then a full stop
    "markdown": f"[#96288]({ISSUE}).",
    "parens": "Read this (https://example.com/page) first.",
    "parens_stop": "As said (https://example.com/a).",
    "wiki": f"The film {WIKI} is long.",
    "wiki_parens": f"(see {WIKI})",
    "wiki_markdown": f"[Heat]({WIKI}).",
    "stop": "Go to https://example.com/x.",
    "punctuation": "https://a.example/1, https://b.example/2; https://c.example/3! Really https://d.example/4?",
    "query": "https://example.com/s?q=a&b=c.",
    "quoted": "> earlier https://example.com/q.",
    "tags": 'Look <b>here</b> "https://example.com/z"',
    "two": "[one](https://one.example) and [two](https://two.example/(x))",
    "broken_markdown": "[text](https://example.com/open",
    # A newsletter's text made from HTML (#3321): the address alone in brackets
    "bracketed": "Docs: Variants \u2192 [https://www.sketch.com/docs/components-and-styles/variants/]",
    "bracketed_stop": "Download the latest version [https://example.com/dl/]. Or not.",
    "bracketed_two": "Privacy [https://example.com/p] | Unsubscribe [https://example.com/u?id=1&x=2]",
    "bracketed_text": "[see https://example.com/b]",
    "bracketed_markdown": "[https://shown.example](https://real.example)",
    "bracketed_quoted": "> Discord [https://discord.gg/abc] if",
    "bracketed_open": "[https://example.com/a](https://example.com/open",
    # Outlook's shared file (#3626): the file type's icon as its address in brackets, then "name<URL>"
    "outlook_file": "linkki joulu tiedostoon \u200b[https://res.public.onecdn.static.microsoft/assets/item-types/24_1.5x/"
                    "xlsx.png]2026 Lukijailmoitukset.xlsx<https://x-my.sharepoint.com/:x:/g/p/IQ?email=a%40b.fi&e=V>\u200b",
    "outlook_words": "Hi, the agenda is here<https://example.com/agenda>. Thanks",
    "outlook_alone": "See <https://example.com/a> now",
    "outlook_line": "Download Teams<https://aka.ms/getteams> | Join on the web<https://example.com/join>",
    "picture_query": "Logo [https://cdn.example/logo.PNG?w=40] and [https://example.com/page.png.html]",
    # A link whose words are another site's address (#4712): the real one shows beside them
    "outlook_spoof": "Log in at www.bank.example<https://evil.example/login> today",
    "markdown_spoof": "[https://bank.example](https://evil.example/x)",
    "domain_spoof": "Pay at bank.example<https://evil.example/pay>",
    "userinfo": "[www.bank.example](https://bank.example:pw@evil.example/login)",
    "quoted_spoof": "Go to \u201dwww.bank.example\u201d<https://evil.example/q> or [\u00abbank.example\u00bb](https://evil.example/r)",
    "zero_width": "[www.bank.example\u200b](https://evil.example/z)",
    "lookalike": "[b\u0430nk.example](https://evil.example/c)",
    "same_site": "[www.example.com/page](https://example.com/page?utm=1), Report.xlsx<https://files.example/r>",
    # format=flowed paragraphs come as one line: a long one with an address far in it is linked, and quickly (#4712)
    "long_line": "word " * 200 + "https://far.example/end " + "word " * 20,
    "parens_tail": "https://example.com/a" + ")" * 3000,
}
# Lines that made the old pattern go back over the whole line from every character
LONG = {"plain": ("lorem ipsum dolor " * 50 + "\n") * 200, "angle": "x" * 50000 + "<https://a.example>",
        "unclosed": "[" * 20000 + "https://a.example " * 1000, "parens": "https://a.example/" + ")" * 50000}


def links(html):
    """Each <a> as (href, its text), unescaped."""
    return [(unescape(h), unescape(t)) for h, t in re.findall(r'<a href="([^"]*)"[^>]*>(.*?)</a>', html)]


def text(html):
    return unescape(re.sub(r"<[^>]+>", "", html))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Links(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "links.js").as_uri(), json.dumps(CASES), json.dumps(LONG)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("links.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_markdown_link_shows_its_text(self):
        self.assertEqual(links(self.out["markdown"]), [(ISSUE, "#96288")])
        self.assertEqual(text(self.out["markdown"]), "#96288.")

    def test_url_in_parentheses(self):
        self.assertEqual(links(self.out["parens"]), [("https://example.com/page", "https://example.com/page")])
        self.assertEqual(text(self.out["parens"]), CASES["parens"])
        self.assertEqual(links(self.out["parens_stop"])[0][0], "https://example.com/a")

    def test_wikipedia_keeps_its_parentheses(self):
        self.assertEqual(links(self.out["wiki"])[0][0], WIKI)
        self.assertEqual(links(self.out["wiki_parens"])[0][0], WIKI)
        self.assertEqual(links(self.out["wiki_markdown"]), [(WIKI, "Heat")])

    def test_full_stop_at_the_end(self):
        self.assertEqual(links(self.out["stop"])[0][0], "https://example.com/x")
        self.assertEqual(text(self.out["stop"]), CASES["stop"])
        self.assertEqual(links(self.out["query"])[0][0], "https://example.com/s?q=a&b=c")

    def test_other_punctuation(self):
        self.assertEqual([h for h, _ in links(self.out["punctuation"])],
                         ["https://a.example/1", "https://b.example/2", "https://c.example/3", "https://d.example/4"])

    def test_quoted_line_is_faint_and_linked(self):
        self.assertTrue(self.out["quoted"].startswith('<span style="color:gray">'))
        self.assertEqual(links(self.out["quoted"])[0][0], "https://example.com/q")

    def test_text_is_escaped(self):
        self.assertNotIn("<b>", self.out["tags"])
        self.assertEqual(links(self.out["tags"])[0][0], "https://example.com/z")

    def test_several_markdown_links(self):
        self.assertEqual(links(self.out["two"]),
                         [("https://one.example", "one"), ("https://two.example/(x)", "two")])

    def test_unclosed_markdown_falls_back_to_the_url(self):
        self.assertEqual(links(self.out["broken_markdown"])[0][0], "https://example.com/open")

    def test_bracketed_address_loses_its_brackets(self):
        url = "https://www.sketch.com/docs/components-and-styles/variants/"
        self.assertEqual(links(self.out["bracketed"]), [(url, url)])
        self.assertEqual(text(self.out["bracketed"]), "Docs: Variants \u2192 " + url)
        self.assertEqual(text(self.out["bracketed_stop"]), "Download the latest version https://example.com/dl/. Or not.")
        self.assertEqual(links(self.out["bracketed_stop"])[0][0], "https://example.com/dl/")

    def test_several_bracketed_addresses(self):
        self.assertEqual([h for h, _ in links(self.out["bracketed_two"])],
                         ["https://example.com/p", "https://example.com/u?id=1&x=2"])
        self.assertEqual(text(self.out["bracketed_two"]),
                         "Privacy https://example.com/p | Unsubscribe https://example.com/u?id=1&x=2")

    def test_brackets_around_more_than_an_address_stay(self):
        # Only the address is linked: the "]" isn't part of it
        self.assertEqual(links(self.out["bracketed_text"]), [("https://example.com/b", "https://example.com/b")])
        self.assertEqual(text(self.out["bracketed_text"]), CASES["bracketed_text"])

    def test_markdown_link_with_an_address_as_its_text(self):
        # Another site's address as a link's words: they show as written, and the real address as the link
        self.assertEqual(links(self.out["bracketed_markdown"]), [("https://real.example", "https://real.example")])
        self.assertEqual(text(self.out["bracketed_markdown"]), "https://shown.example (https://real.example)")

    def test_spoofed_address_shows_the_real_one(self):
        # Outlook's words are the whole clause: one of them an address is enough
        self.assertEqual(text(self.out["outlook_spoof"]),
                         "Log in at www.bank.example (https://evil.example/login) today")
        self.assertEqual(links(self.out["outlook_spoof"]), [("https://evil.example/login", "https://evil.example/login")])
        self.assertEqual(text(self.out["markdown_spoof"]), "https://bank.example (https://evil.example/x)")
        self.assertEqual(text(self.out["domain_spoof"]), "Pay at bank.example (https://evil.example/pay)")

    def test_spoof_through_userinfo_quotes_and_lookalikes(self):
        # The review's: the host after user:password@, typographic quotes, a zero-width space, a Cyrillic а
        for name, to in (("userinfo", "https://bank.example:pw@evil.example/login"), ("zero_width", "https://evil.example/z"),
                         ("lookalike", "https://evil.example/c")):
            with self.subTest(name=name):
                self.assertEqual(links(self.out[name]), [(to, to)])
        self.assertEqual([t for _, t in links(self.out["quoted_spoof"])], ["https://evil.example/q", "https://evil.example/r"])

    def test_same_site_and_file_names_stay_words(self):
        self.assertEqual(links(self.out["same_site"]), [("https://example.com/page?utm=1", "www.example.com/page"),
                                                        ("https://files.example/r", "Report.xlsx")])

    def test_long_lines(self):
        self.assertEqual(links(self.out["long_line"]), [("https://far.example/end", "https://far.example/end")])
        self.assertEqual(links(self.out["parens_tail"])[0][0], "https://example.com/a")
        for name, ms in self.out["took"].items():
            with self.subTest(name=name):
                self.assertLess(ms, 100)

    def test_bracketed_in_a_quote(self):
        self.assertTrue(self.out["bracketed_quoted"].startswith('<span style="color:gray">'))
        self.assertEqual(text(self.out["bracketed_quoted"]), "> Discord https://discord.gg/abc if")

    def test_bracketed_before_an_unclosed_markdown_url(self):
        self.assertEqual(links(self.out["bracketed_open"])[0][0], "https://example.com/a")

    def test_outlook_file_link_shows_its_name(self):
        self.assertEqual(links(self.out["outlook_file"]),
                         [("https://x-my.sharepoint.com/:x:/g/p/IQ?email=a%40b.fi&e=V", "2026 Lukijailmoitukset.xlsx")])
        self.assertEqual(text(self.out["outlook_file"]).replace("\u200b", ""),
                         "linkki joulu tiedostoon 2026 Lukijailmoitukset.xlsx")

    def test_outlook_words_after_the_clause(self):
        self.assertEqual(links(self.out["outlook_words"]), [("https://example.com/agenda", "the agenda is here")])
        self.assertEqual(text(self.out["outlook_words"]), "Hi, the agenda is here. Thanks")

    def test_angle_brackets_alone_go(self):
        self.assertEqual(links(self.out["outlook_alone"]), [("https://example.com/a", "https://example.com/a")])
        self.assertEqual(text(self.out["outlook_alone"]), "See https://example.com/a now")

    def test_two_outlook_links_on_a_line(self):
        self.assertEqual(links(self.out["outlook_line"]), [("https://aka.ms/getteams", "Download Teams"),
                                                           ("https://example.com/join", "Join on the web")])

    def test_only_a_picture_in_brackets_goes(self):
        self.assertEqual(links(self.out["picture_query"]), [("https://example.com/page.png.html", "https://example.com/page.png.html")])
        self.assertEqual(text(self.out["picture_query"]), "Logo  and https://example.com/page.png.html")


if __name__ == "__main__":
    unittest.main()
