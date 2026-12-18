"""An article's text as blocks the window lays out in pages: from a feed's full content, or from the article's own page
when the feed gives only an excerpt (the page's main text found as readability tools do: the element whose paragraphs
hold the most text, without the menus, share buttons and related links around it).

blocks: [{ t: "p" | "h" | "q" | "li" | "pre", h: text with <b> <i> <a href> <br> only, n: a list item's mark },
         { t: "img", src, cap }]
The inline markup is Qt's StyledText: everything else is escaped, so nothing in a page can load or run anything.
"""
import html
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

DROP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "button", "svg", "iframe", "select",
        "input", "textarea", "template", "canvas", "video", "audio", "object", "embed", "dialog", "menu"}
VOID = {"br", "img", "hr", "meta", "link", "input", "source", "wbr", "area", "base", "col", "embed", "param", "track"}
# Classes and ids of what sits around an article rather than in it
NOISE = re.compile(r"comment|share|social|related|promo|advert|\bads?\b|ad-|newsletter|subscri|sidebar|footer|"
                   r"\bnav|menu|cookie|consent|popup|modal|breadcrumb|recommend|paywall|signup|sponsor|outbrain|"
                   r"taboola|toolbar|tags?\b|byline|author-bio|more-stories|read-more|skip|"
                   # the line over or under a headline: its categories, author and date (9to5Mac's article__meta-guides
                   # and post-meta, WordPress's entry-meta), the window's to show (#5450)
                   r"(post|entry|article)[-_]+meta\b", re.I)
TAXONOMY = re.compile(r"(?<!\S)(?:tag|category)-\S+")
GOOD = re.compile(r"article|content|entry|post|story|body|text|main|prose", re.I)
BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "ul", "ol", "li", "pre", "figure", "img", "table",
          "div", "section", "article", "main", "dl", "dd", "dt", "figcaption", "picture", "hr"}
MAX_IMAGES = 12
# Deeper elements are laid flat into the one at this depth: every walk over the tree (text(), find_all, clean, the
# blocks) recurses a frame or two per level, and a page nested thousands deep would hit Python's recursion limit
MAX_DEPTH = 120


class Node:
    __slots__ = ("tag", "attrs", "kids", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent = tag, attrs, [], parent

    def text(self):
        return "".join(k if isinstance(k, str) else k.text() for k in self.kids)

    def find_all(self, tag):
        for k in self.kids:
            if isinstance(k, Node):
                if k.tag == tag:
                    yield k
                yield from k.find_all(tag)


class _Tree(HTMLParser):
    """A forgiving DOM: unclosed tags close with their parent, as browsers do well enough for text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", {}, None)
        self.cur = self.root
        self.meta = {}
        self.title = ""
        self._in_title = False
        self.depth = 0          # of self.cur
        self._went_in = False   # the last start tag became self.cur (not at MAX_DEPTH)

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        self._went_in = False
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"])
            return
        if tag == "title":
            self._in_title = True
        if tag == "p" and self.cur.tag == "p":     # <p> closes an open <p>
            self.cur = self.cur.parent
            self.depth -= 1
        n = Node(tag, a, self.cur)
        self.cur.kids.append(n)
        self._went_in = tag not in VOID and self.depth < MAX_DEPTH
        if self._went_in:
            self.cur = n
            self.depth += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self._went_in:
            self.cur = self.cur.parent
            self.depth -= 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        n, up = self.cur, 1
        while n is not self.root and n.tag != tag:
            n, up = n.parent, up + 1
        if n is not self.root:
            self.cur = n.parent
            self.depth -= up

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        self.cur.kids.append(data)


def tree(page):
    t = _Tree()
    try:
        t.feed(page)
        t.close()
    except Exception:
        pass
    return t


def noisy(n):
    if n.tag in DROP:
        return True
    if "hidden" in n.attrs or n.attrs.get("aria-hidden") == "true":
        return True
    label = n.attrs.get("class", "") + " " + n.attrs.get("id", "") + " " + n.attrs.get("role", "")
    # WordPress names the article's own tags and categories in its classes (tag-social-media, category-ads): those say
    # what it is about, not that it is noise, and took Ars Technica's whole text away (#5408)
    label = TAXONOMY.sub(" ", label)
    return bool(label.strip()) and NOISE.search(label) is not None and not GOOD.search(n.attrs.get("id", ""))


def _texts(n, in_link=False):
    """(text outside links, the links with text of their own, whether it holds a list) under n."""
    out, links, lists = "", 0, False
    for k in n.kids:
        if isinstance(k, str):
            out += "" if in_link else k
        elif k.tag == "a" and not in_link:
            links += bool(k.text().strip())
            lists |= _texts(k, True)[2]
        else:
            o, l, s = _texts(k, in_link)
            out, links, lists = out + o, links + l, lists or s or k.tag in ("ul", "ol")
    return out, links, lists


def link_run(n):
    """A block of the site's own links and nothing else, which reads as words run together: MacRumors' "Google
    favoritesSee more MacRumors in SearchWeekly newsletterTop stories in your inbox" after the article (#5437). Two
    links at least and not a word outside them, so a paragraph with a link in its text stays; a list of links is left
    to the classes, as an article's own list of sources is one too."""
    if n.tag not in ("div", "section", "p", "span"):
        return False
    out, links, lists = _texts(n)
    return links >= 2 and not out.strip() and not lists


# The site's own asks around a picture link or a lone link: 9to5Mac's "Add 9to5Mac as a preferred source on Google"
# buttons and "Check out 9to5Mac on YouTube for more Apple news:" (#5449)
ASK_HREF = re.compile(r"google\.[a-z.]+/preferences/(source|favorites)", re.I)
ASK_ALT = re.compile(r"preferred source|^\s*(add|follow|subscribe|join)\b|^\s*(get|download) (the|our) app", re.I)
ASK_LINE = re.compile(r"^\s*(check out|follow|subscribe to|find|join|watch) \S.{0,60}?\bon [\w .!+-]{2,30}[:.!]?\s*$", re.I)
PICTURE_FILE = re.compile(r"\.(jpe?g|png|gif|webp|avif)(\?|#|$)", re.I)


def ask_picture(n):
    """A link that is only a picture of the site's ask (a store or follow badge), its caption with it. A picture linked
    to its full size, or with an alt that only begins so, stays: the link has to lead elsewhere than a picture file."""
    if n.tag != "a" or n.text().strip():
        return False
    imgs = list(n.find_all("img"))
    href = n.attrs.get("href", "")
    if not imgs or PICTURE_FILE.search(href):
        return False
    labels = [n.attrs.get("aria-label", "")] + [i.attrs.get("alt", "") for i in imgs]
    return bool(ASK_HREF.search(href)) or any(ASK_ALT.search(l) for l in labels if l.strip())


def clean(n):
    n.kids = [k for k in n.kids if isinstance(k, str) or not (noisy(k) or link_run(k) or ask_picture(k))]
    for k in n.kids:
        if isinstance(k, Node):
            clean(k)


def main_node(root):
    """The element that holds the article's paragraphs: the <article> with the most text, else the best scored parent."""
    arts = [a for a in root.find_all("article")] + [m for m in root.find_all("main")]
    arts = [a for a in arts if len(re.sub(r"\s+", " ", a.text())) > 500]
    if arts:
        return max(arts, key=lambda a: sum(len(p.text()) for p in a.find_all("p")))
    score = {}
    for p in root.find_all("p"):
        t = re.sub(r"\s+", " ", p.text()).strip()
        if len(t) < 25:
            continue
        s = 1 + t.count(",") + min(len(t) / 100, 3)
        for parent, share in ((p.parent, 1.0), (p.parent and p.parent.parent, 0.5)):
            if parent is None:
                continue
            bonus = 1.25 if GOOD.search(parent.attrs.get("class", "") + parent.attrs.get("id", "")) else 1.0
            score[id(parent)] = (score.get(id(parent), (0, parent))[0] + s * share * bonus, parent)
    if not score:
        return root
    return max(score.values(), key=lambda x: x[0])[1]


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Blocks:
    def __init__(self, base, max_images=MAX_IMAGES):
        self.base, self.out, self.buf, self.images, self.max_images = base, [], [], 0, max_images
        self.h1 = None      # the first <h1>'s block, the page's headline when it opens the text

    def inline(self, n):
        for k in n.kids:
            if isinstance(k, str):
                self.buf.append(esc(re.sub(r"\s+", " ", k)))
            elif k.tag in ("b", "strong"):
                self.wrap(k, "b")
            elif k.tag in ("i", "em", "cite"):
                self.wrap(k, "i")
            elif k.tag == "a":
                href = urljoin(self.base, k.attrs.get("href", ""))
                if href.startswith(("http://", "https://")):
                    self.buf.append('<a href="%s">' % html.escape(href, quote=True))
                    self.inline(k)
                    self.buf.append("</a>")
                else:
                    self.inline(k)
            elif k.tag == "br":
                self.buf.append("<br>")
            elif k.tag == "img":
                self.flush("p")
                self.image(k)
            elif k.tag in BLOCKS:
                self.walk(k)
            else:
                self.inline(k)

    def wrap(self, n, tag):
        self.buf.append("<%s>" % tag)
        self.inline(n)
        self.buf.append("</%s>" % tag)

    def flush(self, t, **extra):
        h = "".join(self.buf).strip()
        h = re.sub(r"^(<br>\s*)+|(\s*<br>)+$", "", h)
        h, still = balance(h)
        h = re.sub(r"^((?:<(?:a|b|i)\b[^>]*>)+)\s+", r"\1", h)    # a reopened link's text begins with its space
        h = re.sub(r'<(b|i|a)( href="[^"]*")?>\s*</\1>', "", h)
        # What was still open (a link around a picture) goes on in the next block, closed there by its own end tag
        self.buf = [still] if still else []
        if re.sub(r"<[^>]+>", "", h).strip():
            self.out.append(dict(t=t, h=h, **extra))

    def image(self, n):
        src = n.attrs.get("src") or n.attrs.get("data-src") or ""
        if not src or src.startswith("data:"):
            srcset = n.attrs.get("srcset") or n.attrs.get("data-srcset") or ""
            src = srcset.split(",")[-1].strip().split(" ")[0] if srcset else ""
        w = n.attrs.get("width", "")
        if not src or src.startswith("data:") or (w.isdigit() and int(w) < 160) or self.images >= self.max_images:
            return
        self.images += 1
        self.out.append({"t": "img", "src": urljoin(self.base, src), "cap": re.sub(r"\s+", " ", n.attrs.get("alt", "")).strip()})

    def walk(self, n):
        tag = n.tag
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.flush("p")
            self.inline(n)
            self.flush("h")
            if tag == "h1" and self.h1 is None and self.out and self.out[-1]["t"] == "h":
                self.h1 = len(self.out) - 1
        elif tag == "blockquote":
            self.flush("p")
            self.inline(n)
            self.flush("q")
        elif tag in ("ul", "ol"):
            self.flush("p")
            num = 0
            for li in n.kids:
                if isinstance(li, Node) and li.tag == "li":
                    num += 1
                    self.inline(li)
                    self.flush("li", n="%d." % num if tag == "ol" else "•")
        elif tag == "pre":
            self.flush("p")
            self.buf.append(esc(n.text()).replace("\n", "<br>"))
            self.flush("pre")
        elif tag == "figure" or tag == "picture":
            self.flush("p")
            img = next(n.find_all("img"), None)
            if img is not None:
                self.image(img)
                cap = next(n.find_all("figcaption"), None)
                if cap is not None and self.out and self.out[-1]["t"] == "img":
                    self.out[-1]["cap"] = re.sub(r"\s+", " ", cap.text()).strip()
        elif tag == "img":
            self.flush("p")
            self.image(n)
        elif tag in ("table", "hr", "figcaption"):
            self.flush("p")
        elif tag in ("p", "li", "dd", "dt"):
            self.flush("p")
            self.inline(n)
            self.flush("p")
        else:                               # div, section…: their text, a block of its own where it ends
            self.inline(n)
            self.flush("p")


def blocks_of(node, base, title=""):
    b = Blocks(base)
    b.walk(node)
    b.flush("p")
    out = b.out
    # The page's own headline, byline lines and the feed's title again are the window's to show. A page's <h1> opening
    # the text is its headline even when it differs from the title given (9to5Mac's og:title is another one, #5450)
    norm = lambda s: re.sub(r"\W+", "", re.sub(r"<[^>]+>", "", s)).lower()
    if out and (b.h1 == 0 or title and out[0].get("h") and norm(out[0]["h"]) == norm(title)):
        out = out[1:]
    # The site's ask to follow it elsewhere, a lone link after the article ("Check out 9to5Mac on YouTube for more
    # Apple news:", its video an iframe already gone), and its shop links there ("Do more with your Apple products" over
    # lone amzn.to links): only at the end, so a sentence or link like it in the text stays (#5449, #5450)
    shop = False
    while out and out[-1]["t"] == "p" and (ask_line(out[-1]["h"]) or shop_line(out[-1]["h"])):
        shop |= shop_line(out[-1]["h"])
        out = out[:-1]
    if shop and out and out[-1]["t"] in ("p", "h") and lead_in(out[-1]["h"]):
        out = out[:-1]
    return out


def lone_link(h):
    """(href, text) of a block that is one link and nothing else, else None."""
    m = re.fullmatch(r'<a href="([^"]*)">([^<]*)</a>', h.strip())
    return m and (html.unescape(m.group(1)), html.unescape(m.group(2)))


def ask_line(h):
    m = lone_link(h)
    return bool(m) and ASK_LINE.match(m[1]) is not None


# Shops' affiliate links: Amazon's short links and tagged ones, and the link services sites use for them
SHOP_HREF = re.compile(r"^https?://(amzn\.to|a\.co|geni\.us|howl\.me|go\.skimresources\.com|(www\.)?amazon\.[a-z.]+/\S*[?&]tag=)/?", re.I)


def shop_line(h):
    m = lone_link(h)
    return bool(m) and SHOP_HREF.match(m[0]) is not None


def lead_in(h):
    """The short bold or italic line over the shop links ("Do more with your Apple products"), no link of its own."""
    text = re.sub(r"<[^>]+>", "", h).strip()
    return "<a " not in h and 0 < len(text) <= 60 and re.fullmatch(r"(<(b|i)>)+.*?(</(b|i)>)+", h.strip()) is not None


def balance(h):
    """(h with every <a> <b> <i> closed and no stray closing tag, the tags it closed at its end to open again): a block
    flushed at a picture inside a link ended with the link open, and the next one began with its "</a>", shown as text
    (9to5Mac's author picture, #5450)."""
    out, open_ = [], []
    for part in re.split(r'(</?(?:a|b|i)(?: href="[^"]*")?>)', h):
        m = re.fullmatch(r'<(/?)(a|b|i)\b[^>]*>', part)
        if not m:
            out.append(part)
        elif not m.group(1):
            open_.append((m.group(2), part))
            out.append(part)
        elif m.group(2) in [t for t, _ in open_]:
            while open_:
                t, _ = open_.pop()
                out.append("</%s>" % t)
                if t == m.group(2):
                    break
    return "".join(out) + "".join("</%s>" % t for t, _ in reversed(open_)), "".join(o for _, o in open_)


def from_html(fragment, base, title=""):
    """A feed's content (the whole of it is the article)."""
    t = tree(fragment)
    clean(t.root)
    return blocks_of(t.root, base, title)


def from_page(page, base, title=""):
    """{ blocks, image, title } of an article's web page."""
    t = tree(page)
    image = t.meta.get("og:image") or t.meta.get("twitter:image") or ""
    body = next(t.root.find_all("body"), t.root)
    clean(body)
    node = main_node(body)
    blocks = blocks_of(node, base, title or t.meta.get("og:title", ""))
    return {"blocks": blocks, "image": urljoin(base, image) if image else "",
            "title": t.meta.get("og:title") or t.title.strip(), "site": t.meta.get("og:site_name", "")}


def words(blocks):
    return sum(len(re.sub(r"<[^>]+>", " ", b.get("h", "")).split()) for b in blocks)
