#!/usr/bin/env python3
"""feedparse.py and article.py: RSS, Atom and RDF read alike, HTML entities in an RSS feed don't stop it, a site's page
leads to its feed, and an article's HTML becomes blocks with only Qt's StyledText markup (nothing that loads)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import article  # noqa: E402
import feedparse  # noqa: E402

RSS = b"""<?xml version="1.0"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<title>Ledger &amp; Co</title><link>https://ledger.example/</link>
<item><title>Trams return&nbsp;at night</title><link>https://ledger.example/a</link><guid>a1</guid>
<pubDate>Tue, 15 Dec 2026 18:30:00 +0200</pubDate><description>&lt;p&gt;The &lt;b&gt;night&lt;/b&gt; line.&lt;/p&gt;</description>
<media:content url="https://ledger.example/a.jpg" medium="image" width="1200" height="800"/></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Slow Light</title>
<link rel="alternate" href="https://slow.example/"/>
<entry><title>Notes on dusk</title><link rel="alternate" href="https://slow.example/dusk"/><id>tag:dusk</id>
<updated>2026-12-15T16:00:00Z</updated><author><name>Mira</name></author>
<content type="html">&lt;p&gt;First.&lt;/p&gt;&lt;img src="/d.png" width="900"&gt;</content></entry></feed>"""

RDF = b"""<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/">
<channel><title>Old Wire</title><link>https://wire.example/</link></channel>
<item><title>One</title><link>https://wire.example/1</link><description>Text</description></item></rdf:RDF>"""


class Feeds(unittest.TestCase):
    def test_rss_with_entities(self):
        f = feedparse.parse(RSS, "https://ledger.example/feed")
        self.assertEqual(f["title"], "Ledger & Co")
        it = f["items"][0]
        self.assertEqual(it["title"], "Trams return at night")
        self.assertEqual(it["link"], "https://ledger.example/a")
        self.assertIn("night line", it["summary"])
        self.assertTrue(it["published"])
        self.assertEqual(it["image"], "https://ledger.example/a.jpg")

    def test_atom(self):
        f = feedparse.parse(ATOM, "https://slow.example/atom")
        it = f["items"][0]
        self.assertEqual((f["title"], it["title"], it["author"]), ("Slow Light", "Notes on dusk", "Mira"))
        self.assertEqual(it["link"], "https://slow.example/dusk")
        self.assertIn("First.", it["content"])

    def test_rdf(self):
        f = feedparse.parse(RDF, "https://wire.example/rss")
        self.assertEqual([i["title"] for i in f["items"]], ["One"])

    def test_not_a_feed(self):
        with self.assertRaises(feedparse.NotAFeed):
            feedparse.parse(b"<html><body>Hello</body></html>", "https://x.example/")

    def test_discovery(self):
        page = '<html><head><link rel="alternate" type="application/rss+xml" href="/feed.xml"></head></html>'
        self.assertEqual(feedparse.discover(page, "https://site.example/blog/"), ["https://site.example/feed.xml"])


class Blocks(unittest.TestCase):
    def test_only_styled_text(self):
        html = ('<p>A <b>bold</b> <a href="https://x.example/">link</a> <a href="javascript:alert(1)">bad</a>'
                '<img src="data:x" onerror="x"><span style="x">&lt;script&gt;</span></p><h2>Head</h2>'
                '<ul><li>one</li></ul><blockquote>Quote</blockquote>')
        b = article.from_html(html, "https://x.example/post")
        kinds = [x["t"] for x in b]
        self.assertEqual(kinds[-3:], ["h", "li", "q"])
        self.assertEqual(set(kinds[:-3]), {"p"})        # a picture that isn't one parts the paragraph, and goes
        text = " ".join(x["h"] for x in b)
        self.assertIn('<a href="https://x.example/">link</a>', text)
        self.assertNotIn("javascript", text)
        self.assertIn("&lt;script&gt;", text)
        self.assertNotIn("<img", text)
        self.assertNotIn("style", text)

    def test_page_main_text(self):
        page = ('<html><head><meta property="og:image" content="/hero.jpg"></head><body><nav><p>Menu menu menu</p></nav>'
                '<article><h1>Title</h1>' + "<p>%s</p>" % ("Words, many words, " * 40) * 3
                + '<div class="share">Share this</div></article><footer>Footer</footer></body></html>')
        got = article.from_page(page, "https://x.example/p", "Title")
        self.assertEqual(got["image"], "https://x.example/hero.jpg")
        self.assertEqual([x["t"] for x in got["blocks"]], ["p", "p", "p"])


class LostLetter(unittest.TestCase):
    """IGN's descriptions say "Pok¿mon" where its content says "Pokémon" (#5646): the excerpt from the content then."""
    FEED = ("<?xml version='1.0' encoding='UTF-8'?><rss version='2.0' xmlns:content='http://purl.org/rss/1.0/modules/content/'>"
            "<channel><title>G</title><link>https://g.example/</link>"
            "<item><title>Silver</title><link>https://g.example/s</link><description>Pok¿mon Gold is here.</description>"
            "<content:encoded><![CDATA[<p><em>Pokémon Gold</em> is here to stay.</p>]]></content:encoded></item>"
            "<item><title>Only</title><link>https://g.example/o</link><description>Pok¿mon alone.</description></item>"
            "<item><title>Pregunta</title><link>https://g.example/p</link><description>Dice: ¿qué pasa?</description>"
            "<content:encoded><![CDATA[<p>Otro texto.</p>]]></content:encoded></item>"
            "</channel></rss>").encode()

    def test_content_for_a_lost_letter(self):
        s, o, p = (it["summary"] for it in feedparse.parse(self.FEED, "https://g.example/feed")["items"])
        self.assertEqual(s, "Pokémon Gold is here to stay.")
        self.assertEqual(o, "Pok¿mon alone.")             # nothing better: as the source has it
        self.assertEqual(p, "Dice: ¿qué pasa?")           # a Spanish question is no lost letter


if __name__ == "__main__":
    unittest.main()
