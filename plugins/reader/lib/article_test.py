#!/usr/bin/env python3
"""article.py on a saved page, no network: a WordPress article whose own classes name its tags (tag-tiktok, as Ars
Technica's) is the article, not a list of tags to drop (#5408); a real list of tags still goes. And fetch.article_text
says why only the feed's summary shows when the page opened but held no article text.
On a throwaway home."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-article-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import article  # noqa: E402
import fetch  # noqa: E402

PARA = "The regulator found that the app's design kept people scrolling, and ordered a plan within ninety days. "
# Laid out as Ars Technica's page was on 18.12.2026: <main> > <article class="… tag-…"> > grid divs > .post-content,
# the text split over two .post-content blocks by an ad between them, and a "tags" list after it
WORDPRESS = """<html><head><meta property="og:title" content="A fine"></head><body class="single tag-x">
<div id="app"><a href="#main">Skip to content</a>
<main id="main" class="main relative">
 <article class="double-column h-entry post-1 post type-post hentry category-tech-policy category-ads tag-bytedance tag-social-media tag-cookies tag-tiktok">
  <header><h1>A fine</h1></header>
  <div class="mx-auto lg:grid"><div class="relative lg:col-span-2"><div class="post-content post-content-double">
   %s
   <h2>It plans to appeal</h2>
   %s
  </div></div><div class="ad-wrapper is-rail"><div class="ad"></div></div></div>
  <div class="mx-auto lg:grid"><div class="relative"><div class="post-content">%s</div></div></div>
  <div class="tags-list"><a href="/tag/tiktok">TikTok</a> <a href="/tag/eu">EU</a></div>
 </article>
</main></div></body></html>""" % ("<p>%s</p>" % PARA * 4, "<p>%s</p>" % PARA * 3, "<p>%s</p>" % PARA * 3)


class Page(unittest.TestCase):
    def test_wordpress_tag_classes_keep_the_article(self):
        got = article.from_page(WORDPRESS, "https://example.com/a/", "A fine")
        text = [b for b in got["blocks"] if b["t"] == "p"]
        self.assertEqual(len(text), 10, got["blocks"])
        self.assertIn({"t": "h", "h": "It plans to appeal"}, got["blocks"])
        self.assertGreater(article.words(got["blocks"]), 150)

    def test_a_list_of_tags_still_goes(self):
        got = article.from_page(WORDPRESS, "https://example.com/a/", "A fine")
        self.assertFalse(any("TikTok" in b.get("h", "") for b in got["blocks"]), got["blocks"])


class Summary(unittest.TestCase):
    def test_page_without_text_says_so(self):
        real = fetch.read_page
        fetch.read_page = lambda link, local=False: {"blocks": [{"t": "p", "h": "Skip to content"}]}
        try:
            data = fetch.article_text({"id": "a1", "link": "https://example.com/a/", "summary": "It plans to appeal."})
        finally:
            fetch.read_page = real
        self.assertEqual(data["blocks"], [{"t": "p", "h": "It plans to appeal."}])
        self.assertEqual(data.get("error"), "no article text on it")


if __name__ == "__main__":
    unittest.main()
