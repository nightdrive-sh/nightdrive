"""A podcast's feed (RSS 2.0 with Apple's itunes: tags) as what the devices show, and the ids they all agree on.

This file is in two repositories, byte for byte: Nightdrive Hub's hub/podcasts/feed.py, which fetches the
subscriptions, and Nightdrive's plugins/podcasts/lib/podfeed.py, which shows a podcast before it is subscribed to and
fetches where no Hub does. Both write the same bytes for the same feed, so neither's file looks like a change to the
other. Change both together (a test there compares them). Python 3.9, the standard library only.

The XML is anyone's, read on the machine that has every app's files: expat with no entities of the feed's own (no
billion laughs, no outside files), each text cut, the oldest episodes past EPISODES dropped as it goes.

    feed_id(url)                 the podcast's id, from its feed's address
    parse(data, url)             {v, id, feed, title, author, about, image, link, episodes: [...]}
    dump(doc)                    the file's bytes
"""
import email.utils
import hashlib
import html
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from xml.parsers import expat

VERSION = 1
EPISODES = 300          # the newest kept: a daily podcast's year, about 200 kB
ABOUT = 1000            # characters of a description
LINE = 300              # characters of a title or a name
RAW = 16 * 1024         # characters read of any one text before it is cut
DEEP = 50               # elements inside one another: a feed has five
MENDED = 8 * 1024 * 1024        # bytes, and &s, of a broken feed that is still mended
MENDED_ANDS = 50000
URL = 2000              # characters of an address: a longer one is no one's
ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
CONTENT = "http://purl.org/rss/1.0/modules/content/"
SCHEMES = {"feed": "https", "itpc": "https", "pcast": "https", "podcast": "https"}   # what "subscribe" links say
# The texts taken; the rest of a feed is passed over
WANTED = {"title", "itunes:title", "description", "itunes:summary", "content:encoded", "link", "guid", "pubDate",
          "itunes:duration", "itunes:author", "managingEditor"}
MEDIA = re.compile(r"\.(mp3|m4a|m4b|aac|ogg|oga|opus|flac|wav|mp4|m4v|mov)$", re.I)


class NotAFeed(ValueError):
    """What came isn't a podcast's feed, with the reason for the person."""


# --- Addresses and ids ---

def web_url(url):
    """An http(s) address made fit to ask for (ASCII, its host in lower case, no #part), or "" when it isn't one. One
    with a password in it (https://me:secret@host/) isn't taken: it would show on every device."""
    url = (url or "").strip()
    if not url or len(url) > URL or re.search(r"[\x00-\x20\x7f]", url):
        return ""
    try:
        p = urlsplit(url)
        host, port = p.hostname, p.port
        if p.scheme.lower() not in ("http", "https") or not host or "@" in p.netloc:
            return ""
        if not host.isascii():
            host = host.encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return ""
    scheme = p.scheme.lower()
    host = "[%s]" % host if ":" in host else host
    if port and port != {"http": 80, "https": 443}[scheme]:
        host += ":%d" % port
    keep = "%/:=&?~+!$,;'@()*[]"
    return urlunsplit((scheme, host, quote(p.path or "/", safe=keep), quote(p.query, safe=keep), ""))


def joined(base, url):
    """web_url of an address a feed gives, a relative one too; "" for one that is none (http://[bad/)."""
    try:
        return web_url(urljoin(base, url.strip()))
    except ValueError:
        return ""


def feed_url(url):
    """web_url of a feed's address as people paste it: feed://host/…, feed:https://…, host/path too."""
    url = (url or "").strip()
    scheme, sep, rest = url.partition(":")
    if sep and scheme.lower() in SCHEMES:
        url = rest if re.match(r"https?:", rest, re.I) else SCHEMES[scheme.lower()] + "://" + rest.lstrip("/")
    elif not re.match(r"[a-z][a-z0-9+.-]*://", url, re.I):
        url = "https://" + url
    return web_url(url)


def short_hash(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def feed_id(url):
    """The podcast's id: 16 hex digits of the SHA-256 of feed_url without its scheme, so http and https are one."""
    return short_hash(feed_url(url).partition("://")[2])


# --- Texts ---

class _Text(HTMLParser):
    """HTML as text, a line for each paragraph, break and list item."""
    BLOCKS = ("p", "br", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "tr", "blockquote")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCKS:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCKS:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def text(s, most, lines=False):
    """A feed's text or HTML as plain text of at most `most` characters, on one line or in paragraphs."""
    s = s or ""
    if "<" in s or "&" in s:
        p = _Text()
        try:
            p.feed(s)
            p.close()
            s = "".join(p.out)
        except (AssertionError, ValueError):        # HTMLParser on broken markup (<![x)
            s = html.unescape(re.sub(r"<[^>]*>", " ", s))
    s = re.sub(r"[\x00-\x09\x0b-\x1f\x7f\ud800-\udfff]", " ", s)
    rows = [" ".join(r.split()) for r in (s.split("\n") if lines else [s])]
    s = "\n".join(r for r in rows if r)
    if len(s) <= most:
        return s
    cut = s[:most - 1]
    return (cut.rsplit(None, 1)[0] if re.search(r"\s", cut) else cut).rstrip(" ,.;:–-") + "…"


def when(s):
    """A date (RFC 822, or ISO 8601) in seconds since 1970, 0 when it can't be read."""
    s = (s or "").strip()
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError, OverflowError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return 0
    try:
        return max(0, int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()))
    except (ValueError, OverflowError):
        return 0


def seconds(s):
    """itunes:duration (1:02:03, 62:03 or 3723) in seconds, 0 when it says nothing."""
    s = (s or "").strip()
    if not re.fullmatch(r"\d{1,6}(:\d{1,2}){0,2}(\.\d{1,6})?", s):
        return 0
    n = 0
    for part in s.partition(".")[0].split(":"):
        n = n * 60 + int(part)
    return n


# --- The feed ---

class _Reader:
    """expat's handlers. A text is taken from its element's start to its end, what is inside it too."""

    def __init__(self, base):
        self.base = base
        self.path, self.take, self.depth, self.buf, self.size = [], None, 0, [], 0
        self.channel, self.item, self.found = {}, None, []
        self.bare = {}      # an address without its ?part, hashed: the one whole address with it, or "" for several

    def start(self, name, attrs):
        ns, _, tag = name.rpartition(" ")
        ns = ns.lower()
        key = {"": "", ITUNES: "itunes:", CONTENT: "content:"}.get(ns)
        key = None if key is None else key + tag
        self.path.append(key)
        if len(self.path) > DEEP:
            raise NotAFeed("not a podcast's feed (too deep)")
        if len(self.path) == 1 and key != "rss":
            raise NotAFeed("a web page, not a podcast's feed" if tag.lower() == "html" else
                           "not a podcast's feed (<%s>)" % tag[:40])
        if self.take is not None or self.path[:2] != ["rss", "channel"][:len(self.path[:2])]:
            return
        if self.path == ["rss", "channel", "item"]:
            self.item = {}
            return
        where = self.item if self.item is not None else self.channel
        level = 4 if self.item is not None else 3
        if len(self.path) == level and key:
            if key == "itunes:image":
                where.setdefault("itunes:image", attrs.get("href", "")[:URL + 1])
            elif key == "enclosure" and self.item is not None:
                files = self.item.setdefault("enclosures", [])
                if len(files) < 10:
                    files.append([attrs.get(k, "")[:URL + 1] for k in ("url", "type", "length")])
            elif key in WANTED:
                self.take, self.depth, self.buf, self.size = (where, key), len(self.path), [], 0
        elif self.item is None and self.path == ["rss", "channel", "image", "url"]:
            self.take, self.depth, self.buf, self.size = (where, "image:url"), 4, [], 0

    def data(self, s):
        if self.take is not None and self.size < RAW:
            self.buf.append(s[:RAW - self.size])
            self.size += len(s)

    def end(self, name):
        if self.take is not None and len(self.path) == self.depth:
            where, key = self.take
            value = "".join(self.buf).strip()
            if value and not where.get(key):        # the first that says something
                where[key] = value
            self.take = None
        elif self.path == ["rss", "channel", "item"]:
            e = self.episode(self.item)
            if e:
                self.found.append(e)
                if len(self.found) >= 4 * EPISODES:
                    self.found = newest(self.found)
            self.item = None
        self.path.pop()

    def episode(self, it):
        """The item's episode, or None: one without a file to play (a text post) is no episode."""
        for url, kind, size in it.get("enclosures", []):
            url = joined(self.base, url)
            if url and (kind.lower().startswith(("audio/", "video/")) or MEDIA.search(urlsplit(url).path)):
                break
        else:
            return None
        about = it.get("description") or it.get("itunes:summary") or it.get("content:encoded") or ""
        if it.get("guid"):
            own = {"id": short_hash(it["guid"])}
        else:                   # by its file, settled in episodes(), once all of the feed's are known
            own = {"id": short_hash(url), "bare": short_hash(url.partition("?")[0])}
            if self.bare.setdefault(own["bare"], own["id"]) != own["id"]:
                self.bare[own["bare"]] = ""
        return {**own,
                "title": text(it.get("title") or it.get("itunes:title"), LINE) or "Untitled",
                "about": text(about, ABOUT, lines=True),
                "published": when(it.get("pubDate")),
                "secs": seconds(it.get("itunes:duration")),
                "url": url, "type": text(kind, 80).lower(),
                "size": int(size) if re.fullmatch(r"\d{1,12}", size.strip()) else 0,
                "image": joined(self.base, it["itunes:image"]) if it.get("itunes:image") else "",
                "link": web_url(it.get("link"))}


    def episodes(self):
        """The newest, each with its id: the hash of its guid, or without one of its file's address without the ?part
        (often a token, new on every fetch), or the whole address where the feed has several that differ only there."""
        out = []
        for e in newest(self.found):
            bare = e.pop("bare", None)
            out.append({**e, "id": bare} if bare and self.bare[bare] else e)
        return newest(out)


def newest(episodes):
    """The EPISODES newest, the newest first, one of each id (a feed that lists one twice)."""
    seen, out = set(), []
    for e in sorted(episodes, key=lambda e: -e["published"]):       # stable: the feed's own order within a moment
        if e["id"] not in seen:
            seen.add(e["id"])
            out.append(e)
    return out[:EPISODES]


def _no_entities(*args):
    raise NotAFeed("it declares entities of its own")


def _read(data, base, encoding=None):
    r = _Reader(base)
    p = expat.ParserCreate(encoding, " ")
    p.buffer_text = True
    p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler = r.start, r.end, r.data
    p.EntityDeclHandler = _no_entities
    p.Parse(data, True)
    return r


def _mended(data):
    """A feed that isn't well-formed XML for its & (AT&T, &nbsp;): those as XML takes them, in UTF-8."""
    if len(data) > MENDED or data.count(b"&") > MENDED_ANDS:
        raise NotAFeed("not a feed that can be read")
    m = re.search(rb"""^[^>]{0,200}encoding=["']([\w.-]+)""", data[:300])
    try:
        s = data.decode(m.group(1).decode() if m else "utf-8", "replace")
    except LookupError:
        s = data.decode("utf-8", "replace")

    def named(m):
        ch = html.unescape(m.group(0))
        if m.group(1) in ("amp", "lt", "gt", "quot", "apos"):
            return m.group(0)
        return "".join("&#%d;" % ord(c) for c in ch) if ch != m.group(0) else "&amp;" + m.group(0)[1:]
    s = re.sub(r"&(?!#?\w+;)", "&amp;", s)
    s = re.sub(r"&([A-Za-z][A-Za-z0-9]*);", named, s)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", s).encode("utf-8", "replace")


def parse(data, url):
    """The feed's bytes, got from url (the subscription's address), as the podcast's file. Raises NotAFeed."""
    url = feed_url(url)
    try:
        try:
            r = _read(data, url)
        except (expat.ExpatError, ValueError, LookupError) as e:        # ValueError: an encoding expat can't have
            if isinstance(e, NotAFeed):
                raise
            if re.match(rb"\s*(<!doctype html|<html)", data[:200], re.I):
                raise NotAFeed("a web page, not a podcast's feed")
            r = _read(_mended(data), url, "utf-8")
    except NotAFeed:
        raise
    except (expat.ExpatError, ValueError) as e:
        raise NotAFeed("not a feed that can be read (%s)" % e)
    c = r.channel
    if not r.found and not c.get("title"):
        raise NotAFeed("a feed with nothing in it")
    image = c.get("itunes:image") or c.get("image:url") or ""
    return {"v": VERSION, "id": feed_id(url), "feed": url,
            "title": text(c.get("title"), LINE) or urlsplit(url).hostname,
            "author": text(c.get("itunes:author") or c.get("managingEditor"), LINE),
            "about": text(c.get("description") or c.get("itunes:summary"), ABOUT, lines=True),
            "image": joined(url, image) if image else "",
            "link": web_url(c.get("link")),
            "episodes": r.episodes()}


def dump(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def without_queries(doc):
    """doc with the ?part of every address gone, to compare: some hosts put a new token there on every fetch."""
    def bare(d):
        return {k: v.partition("?")[0] if k in ("url", "image", "link") else v for k, v in d.items()}
    return dict(bare(doc), episodes=[bare(e) for e in doc["episodes"]])
