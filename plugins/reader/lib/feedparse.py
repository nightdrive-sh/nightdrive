"""RSS 2.0, RSS 1.0 (RDF) and Atom into one shape, with the standard library only, and a site's feeds from its page.

parse(bytes, url) -> { title, site, items: [{ key, title, link, author, published, summary, content, image }] }
discover(html, url) -> [feed urls the page names]
"""
import email.utils
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "media": "http://search.yahoo.com/mrss/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rss1": "http://purl.org/rss/1.0/",
}
SUMMARY_CHARS = 420     # the excerpt a card shows, at most


class NotAFeed(ValueError):
    pass


def local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def text_of(el):
    return "".join(el.itertext()).strip() if el is not None else ""


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "blockquote"):
            self.out.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def plain(s):
    """HTML (or text with entities) as one line of plain text."""
    if not s:
        return ""
    if "<" in s or "&" in s:
        p = _Text()
        p.feed(s)
        p.close()
        s = "".join(p.out)
    return re.sub(r"\s+", " ", s).strip()


def excerpt(s, n=SUMMARY_CHARS):
    s = plain(s)
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0]
    return cut.rstrip(",.;:–-") + "…"


def first_img(s):
    m = re.search(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", s or "", re.I)
    return html.unescape(m.group(1)) if m else ""


# A letter lost to a wrong charset at the source: "Pok¿mon" (IGN's descriptions), "Pok�mon". An ¿ opens a Spanish
# question and so never stands inside a word; the replacement character is never meant at all (#5646)
LOST_LETTER = re.compile(r"\w[¿\ufffd]\w|\ufffd")


def summary_of(desc, content):
    """The card's excerpt: the feed's description, or its content's start when there is none, or when the description
    lost a letter the content has (the source's own slip: the text itself isn't guessed at)."""
    if desc and content and LOST_LETTER.search(plain(desc)) and not LOST_LETTER.search(plain(content)):
        return excerpt(content)
    return excerpt(desc or content)


def when(s):
    """A feed's date (RFC 822 or ISO 8601) as seconds since the epoch, 0 if it can't be read."""
    s = (s or "").strip()
    if not s:
        return 0
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return 0
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return int(d.timestamp())


def media_image(el):
    """The picture a feed gives an article: media:content/thumbnail, an image enclosure (largest first)."""
    best, best_w = "", -1
    for m in el.iter():
        name = local(m.tag)
        url = m.get("url") or ""
        if not url:
            if name == "link" and m.get("rel") == "enclosure" and (m.get("type") or "").startswith("image/"):
                url = m.get("href") or ""
            if not url:
                continue
        typ, medium = m.get("type") or "", m.get("medium") or ""
        if name == "enclosure" and not typ.startswith("image/"):
            continue
        if name == "content" and m.tag.startswith("{" + NS["media"]) and not (
                medium == "image" or typ.startswith("image/") or re.search(r"\.(jpe?g|png|webp|gif)(\?|$)", url, re.I)):
            continue
        if name not in ("content", "thumbnail", "enclosure", "link"):
            continue
        w = int(m.get("width") or 0) if (m.get("width") or "").isdigit() else 0
        if name == "thumbnail":
            w = min(w, 1)       # a thumbnail only when nothing bigger is there
        if w > best_w:
            best, best_w = url, w
    return best


def _fix_entities(txt):
    def named(m):
        name = m.group(1)
        if name.lower() in ("amp", "lt", "gt", "quot", "apos"):
            return m.group(0)
        ch = html.unescape("&%s;" % name)
        return "&#%d;" % ord(ch[0]) if ch != "&%s;" % name else "&amp;%s;" % name
    txt = re.sub(r"&(?!#?\w+;)", "&amp;", txt)     # a bare & (AT&T)
    return re.sub(r"&([A-Za-z][A-Za-z0-9]*);", named, txt)


def parse(data, url):
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        # HTML's named entities (&nbsp; &mdash;) aren't XML's: as numbers, then once more
        txt = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        if re.match(r"\s*(<!doctype html|<html)", txt, re.I):
            raise NotAFeed("a web page, not a feed")
        txt = _fix_entities(txt)
        try:
            root = ET.fromstring(txt.encode("utf-8"))
        except ET.ParseError as e:
            raise NotAFeed("not a feed (%s)" % e)
    kind = local(root.tag)
    if kind == "feed":
        return _atom(root, url)
    if kind == "rss":
        return _rss(root.find("channel"), root.find("channel"), url)
    if kind == "RDF":
        return _rss(root.find("rss1:channel", NS), root, url)
    raise NotAFeed("not a feed (<%s>)" % kind)


def _child(el, *names):
    for n in names:
        c = el.find(n, NS)
        if c is not None and (c.text or len(c)):
            return c
    return None


def _rss(channel, holder, url):
    if channel is None:
        raise NotAFeed("an RSS file without a channel")
    site = text_of(_child(channel, "link", "rss1:link")) or url
    out = {"title": plain(text_of(_child(channel, "title", "rss1:title"))), "site": site, "items": []}
    for it in list(holder.iter("item")) + holder.findall("rss1:item", NS):
        link = text_of(_child(it, "link", "rss1:link"))
        guid = text_of(it.find("guid"))
        if not link and guid.startswith("http"):
            link = guid
        desc = text_of(_child(it, "description", "rss1:description"))
        content = text_of(it.find("content:encoded", NS))
        out["items"].append({
            "key": guid or link or text_of(it.find("title")),
            "title": plain(text_of(_child(it, "title", "rss1:title"))),
            "link": urljoin(site, link) if link else "",
            "author": plain(text_of(_child(it, "dc:creator", "author"))),
            "published": when(text_of(_child(it, "pubDate", "dc:date"))),
            "summary": summary_of(desc, content),
            "content": content or desc,
            "image": media_image(it) or first_img(content or desc),
        })
    return out


def _atom_link(el, rel="alternate"):
    for l in el.findall("atom:link", NS):
        if (l.get("rel") or "alternate") == rel and l.get("href"):
            return l.get("href")
    return ""


def _atom_text(el):
    if el is None:
        return ""
    if el.get("type") == "xhtml":
        return "".join(ET.tostring(c, encoding="unicode") for c in el)
    return el.text or ""


def _atom(root, url):
    site = _atom_link(root) or url
    out = {"title": plain(_atom_text(root.find("atom:title", NS))), "site": site, "items": []}
    for e in root.findall("atom:entry", NS):
        link = _atom_link(e)
        summary = _atom_text(e.find("atom:summary", NS))
        content = _atom_text(e.find("atom:content", NS))
        author = e.find("atom:author/atom:name", NS)
        out["items"].append({
            "key": text_of(e.find("atom:id", NS)) or link,
            "title": plain(_atom_text(e.find("atom:title", NS))),
            "link": urljoin(site, link) if link else "",
            "author": plain(text_of(author)),
            "published": when(text_of(e.find("atom:published", NS)) or text_of(e.find("atom:updated", NS))),
            "summary": summary_of(summary, content),
            "content": content or summary,
            "image": media_image(e) or first_img(content or summary),
        })
    return out


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.feeds = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and "alternate" in (a.get("rel") or "").lower().split() and a.get("href") and \
                (a.get("type") or "").lower() in ("application/rss+xml", "application/atom+xml", "application/rdf+xml"):
            self.feeds.append(a["href"])


def discover(page, url):
    p = _Links()
    try:
        p.feed(page if isinstance(page, str) else page.decode("utf-8", "replace"))
    except Exception:
        pass
    seen, out = set(), []
    for h in p.feeds:
        u = urljoin(url, html.unescape(h))
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


# Where a site without a <link> to its feed usually keeps one
GUESSES = ("/feed", "/rss", "/feed.xml", "/rss.xml", "/atom.xml", "/index.xml", "/feed/")
