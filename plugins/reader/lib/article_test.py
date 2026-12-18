#!/usr/bin/env python3
"""article.py on a saved page, no network: a WordPress article whose own classes name its tags (tag-tiktok, as Ars
Technica's) is the article, not a list of tags to drop (#5408); a real list of tags still goes. A block of the site's
own links with no word of its own (MacRumors' "Google favorites" and newsletter callout) goes, a paragraph with links in
its text stays (#5437). 9to5Mac's "preferred source on Google" picture buttons and its "Check out 9to5Mac on YouTube"
line after the article go, a real picture with a link, a caption and a line of the text like it stay (#5449). Its
categories, headline and author line over the text and its shop links after it go, a shop link in the text stays, and
a picture inside a link leaves no "</a>" in the text (#5450). And fetch.article_text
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

# Laid out as MacRumors' page was on 18.12.2026: the callout's two links after the <article>, each a title and a line in
# spans with no space between them, inside a <main> that also holds a paragraph of its own, so <main> is the article
LINKS = ('<p>Apple will ship it, <a href="/r">says Ross Young</a>.</p>'
         '<p><a href="/a">Gurman</a> and <a href="/b">Kuo</a> agree.</p>')
CALLOUT = """<html><body><main class="main--3s50rdtq">
 <article class="article--2pJwZBkO js-article">%s%s</article>
 <div class="storyCallout--2ePp9-Ko"><a class="row--3S9EduvP" href="https://www.google.com/preferences/favorites"><span
  class="icon--2UnEb39F"><svg></svg></span><span class="text--2OBClbFL"><span class="title--3u23w-RP">Google favorites</span><span
  class="sub--2915kwGo">See more MacRumors in Search</span></span></a><a class="row--3S9EduvP" href="https://x.list-manage.com/"><span
  class="text--2OBClbFL"><span class="title--3u23w-RP">Weekly newsletter</span><span class="sub--2915kwGo">Top stories in
  your inbox</span></span></a></div>
 <p>%s</p>
</main></body></html>""" % ("<p>%s</p>" % PARA * 5, LINKS, PARA)

# Laid out as 9to5Mac's page was on 18.12.2026: the two badges (light and dark) in a link to Google, then the YouTube
# line and its embed after the article's container. A real picture linked to its full size, one in a <figure> with its
# caption, and a line of the text that asks the same way stay
REAL_PIC = ('<figure><a href="https://example.com/full.jpg"><img src="https://example.com/m.jpg" alt="Follow the chart" '
            'width="800"></a><figcaption>Sales by year</figcaption></figure>')
BADGE = ('<figure><a href="https://apps.apple.com/app/id1"><img src="https://example.com/badge.png" alt="Get the app">'
         '</a><figcaption>Download it</figcaption></figure>')
NINE = """<html><body><main><article class="post">%s%s
 <p>Check out the full review on YouTube.</p>
 <p class="wp-block-paragraph"><a href="https://amzn.to/x">AirPods 5 | Apple's newest wireless headphones</a></p>
 %s
 <div class="google-preferred-source-badge"><a target="_blank" rel="nofollow" href="https://google.com/preferences/source?q=https://9to5mac.com"
  aria-label="Add 9to5Mac as a preferred source on Google"><img class="google-preferred-source-badge-dark"
  src="https://9to5mac.com/badge-dark.png" alt="Add 9to5Mac as a preferred source on Google" /><img
  class="google-preferred-source-badge-light" src="https://9to5mac.com/badge-light.png" alt="Add 9to5Mac as a preferred source on Google" /></a></div>
 <div class="container med left"><div class="article__youtube-video"><div class="youtube-video__content flex"><div
  class="icon-play-button"><span class="icon"></span></div><p><a href="https://www.youtube.com/c/9to5mac?sub_confirmation=1"
  rel="noopener" target="_blank">Check out 9to5Mac on YouTube for more Apple news:</a></p></div><div
  class="fluid-width-video-wrapper wp-block-embed is-type-video"><iframe data-src="https://www.youtube.com/embed/QJ2"></iframe></div></div></div>
</article></main></body></html>""" % ("<p>%s</p>" % PARA * 5, REAL_PIC, BADGE)

# 9to5Mac's top and end as on 18.12.2026: its guides (categories), the headline (og:title is another one), the author
# line with the author's picture in a link, and after the text a bold line over amzn.to links
TOP = """<html><head><meta property="og:title" content="Another headline"></head><body><main id="main" role="main">
 <div class="container"><div class="container med left">
 <ul class="article__meta-guides fs-xs"><li class="meta__guide"><a href="https://9to5mac.com/guides/apps/">Apps</a></li>
  <li class="meta__guide"><a href="https://9to5mac.com/guides/mac/">Mac</a></li></ul>
 <h1 class="h1">OpenAI rolls out ChatGPT for Apple Watch</h1>
 <div class="post-meta flex fs-sm"><a class="plain author-image flex center" href="https://9to5mac.com/author/z/"><img
  alt="Avatar for Zac Hall" src="https://example.com/a.jpg" width="30" /></a> <span class="author-name"><a
  href="https://9to5mac.com/author/z/" rel="author">Zac Hall</a></span>&nbsp;|&nbsp;Dec 17 2026 - 6:58 pm PT</div>
 %s
 <p>Get it <a href="https://amzn.to/in">on Amazon</a> today.</p>
 <p><a href="https://amzn.to/mid">AirPods 5 | in the text</a></p>
 <p>%s</p>
 <div class="wp-block-group"><hr/><p id="h-do-more"><em><strong>Do more with your Apple products</strong></em></p>
 <p><a href="https://amzn.to/1">AirPods 5 | Apple&#8217;s newest wireless headphones</a></p>
 <p><a href="https://www.amazon.com/dp/B1?tag=x-20">AirTag 2 | Add Find My tracking</a></p></div>
</div></div></main></body></html>""" % ("<p>%s</p>" % PARA * 5, PARA)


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

    def test_a_run_of_site_links_goes(self):
        got = article.from_page(CALLOUT, "https://example.com/a/", "")["blocks"]
        self.assertFalse(any("favorites" in b.get("h", "") or "newsletter" in b.get("h", "") for b in got), got)
        self.assertEqual(len(got), 8, got)

    def test_links_in_a_paragraph_stay(self):
        got = article.from_page(CALLOUT, "https://example.com/a/", "")["blocks"]
        hs = [b["h"] for b in got]
        self.assertIn('Apple will ship it, <a href="https://example.com/r">says Ross Young</a>.', hs)
        self.assertIn('<a href="https://example.com/a">Gurman</a> and <a href="https://example.com/b">Kuo</a> agree.', hs)
        self.assertEqual(article.from_html(LINKS, "https://example.com/a/"), [{"t": "p", "h": h} for h in hs[5:7]])

    def test_site_asks_go(self):
        got = article.from_page(NINE, "https://9to5mac.com/a/", "")["blocks"]
        self.assertFalse(any("preferred source" in b.get("cap", "") or "badge" in b.get("src", "") or
                             "Download it" in b.get("cap", "") or "9to5Mac on YouTube" in b.get("h", "") for b in got), got)

    def test_real_pictures_and_text_stay(self):
        got = article.from_page(NINE, "https://9to5mac.com/a/", "")["blocks"]
        self.assertIn({"t": "img", "src": "https://example.com/m.jpg", "cap": "Sales by year"}, got)
        self.assertIn({"t": "p", "h": "Check out the full review on YouTube."}, got)
        self.assertEqual(got[-1]["h"], "Check out the full review on YouTube.")    # its shop link at the end goes
        self.assertEqual(len(got), 7, got)

    def test_an_ask_inside_the_text_stays(self):
        line = '<p><a href="https://youtube.com/c/x">Check out 9to5Mac on YouTube</a></p>'
        got = article.from_html(line + "<p>%s</p>" % PARA, "https://9to5mac.com/a/")
        self.assertEqual(len(got), 2, got)

    def test_the_top_goes(self):
        got = article.from_page(TOP, "https://9to5mac.com/a/", "")["blocks"]
        self.assertEqual(got[0], {"t": "p", "h": PARA.strip()}, got)

    def test_shop_links_after_the_text_go(self):
        got = article.from_page(TOP, "https://9to5mac.com/a/", "")["blocks"]
        self.assertEqual(got[-1], {"t": "p", "h": PARA.strip()}, got)
        self.assertIn({"t": "p", "h": 'Get it <a href="https://amzn.to/in">on Amazon</a> today.'}, got)
        self.assertIn({"t": "p", "h": '<a href="https://amzn.to/mid">AirPods 5 | in the text</a>'}, got)
        self.assertEqual(len(got), 8, got)

    def test_a_picture_in_a_link_leaves_no_tag_as_text(self):
        got = article.from_html('<p><a href="https://example.com/z">Zac <img src="https://example.com/p.jpg"> Hall</a> '
                                'wrote it</p>', "https://example.com/")
        self.assertEqual([b.get("h") for b in got], ['<a href="https://example.com/z">Zac</a>', None,
                                                     '<a href="https://example.com/z">Hall</a> wrote it'], got)
        self.assertEqual(article.balance("</a> <b>x <i>y</b> z"), (" <b>x <i>y</i></b> z", ""))
        self.assertEqual(article.balance('<b>x <a href="u">y'), ('<b>x <a href="u">y</a></b>', '<b><a href="u">'))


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
