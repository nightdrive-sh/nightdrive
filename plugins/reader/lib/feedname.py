"""A feed's own title made into a name that fits the sidebar and a story's source line (#5409).

Feeds title themselves for a feed reader's list of feeds: "MacRumors: Mac News and Rumors - All Stories", "The Verge -
All Posts", "Kottke.org - home of fine hypertext products". The site's name is the part that tells them apart: a generic
ending ("All Stories", "RSS Feed") goes, and a tagline after the site's name goes. A section ("BBC News - Technology")
stays, as it tells two feeds of one site apart, and when the part before the separator isn't plainly a site's name
("Blog: …", "AI: …") the whole title stays: a name a little long is better than one that says nothing.

Used when a feed is added and when a rename is cleared; feeds already added keep the name they have.
"""
import re

# Between a site's name and what follows: spaced dashes, a bar, a colon with a space after it, », >, ::
SEPARATOR = re.compile(r"\s+(?:[-–—|»>]|::)\s+|:\s+")

# Endings that say only "this is the feed", in English and Finnish, compared lowercase
GENERIC = {
    "all", "all stories", "all content", "all posts", "all articles", "all news", "all entries", "all items",
    "latest", "latest news", "latest stories", "latest posts", "latest articles", "latest headlines", "the latest",
    "recent posts", "recent articles", "recent stories", "newest", "top stories", "top news", "front page", "home",
    "homepage", "home page", "news", "stories", "posts", "articles", "entries", "blog", "the blog", "feed", "rss",
    "rss feed", "rss 2.0", "atom", "atom feed", "full feed", "full text", "news feed", "main feed", "headlines",
    "uutiset", "tuoreimmat", "tuoreimmat uutiset", "uusimmat", "uusimmat uutiset", "kaikki", "kaikki uutiset",
    "pääuutiset", "etusivu", "artikkelit",
}
# Words left at the end without a separator: "Engadget RSS Feed", "Phoronix Feed"
TRAILING = re.compile(r"\s+(?:rss|atom)?\s*(?:feed|rss)$", re.I)

MIN_NAME = 3          # a site's name shorter than this ("AI", "TV") doesn't say whose the feed is
MAX_NAME_WORDS = 4    # longer than this, the first part is a sentence rather than a site's name
MIN_TAGLINE_WORDS = 3  # a tagline is a phrase; one or two words are a section, which stays


def _generic(part):
    return part.strip(" .").lower() in GENERIC


def _site_like(part):
    """Could this be a site's name, standing alone?"""
    words = part.split()
    return len(part) >= MIN_NAME and 0 < len(words) <= MAX_NAME_WORDS and not _generic(part)


def tidy(title):
    """The feed's title without its generic ending or tagline; the title as it is when that would leave too little."""
    full = " ".join((title or "").split())
    if not full:
        return ""
    parts = [p for p in SEPARATOR.split(full) if p.strip()]
    if not parts:
        return full
    # The site's name repeated at the end ("Kottke.org - Home - Kottke.org"), then the generic endings
    while len(parts) > 1 and parts[-1].lower() == parts[0].lower():
        parts.pop()
    while len(parts) > 1 and _generic(parts[-1]):
        parts.pop()
    # A tagline after the site's name: everything after it goes once one part of it reads as a phrase
    if len(parts) > 1 and _site_like(parts[0]) and any(len(p.split()) >= MIN_TAGLINE_WORDS for p in parts[1:]):
        parts = parts[:1]
    if len(parts) == 1:
        name = parts[0]
        bare = TRAILING.sub("", name)
        if bare != name and _site_like(bare):
            name = bare
        return name if _site_like(name) or name == full else full
    # Sections stay with their separators as the feed wrote them: cut the title where the kept parts end
    return _rejoin(full, parts)


def name_for(title, taken):
    """The name a feed gets when added: tidy(title), unless another feed has that name already (a second section of
    one site, "BBC News - Science & Environment" beside "BBC News - Home"): then its whole title, which tells them apart."""
    name = tidy(title)
    if name.lower() in {t.lower() for t in taken}:
        return " ".join((title or "").split())
    return name


def _rejoin(full, parts):
    """full up to the end of its parts[-1] (the separators between the kept parts as they were)."""
    at = 0
    for p in parts:
        at = full.index(p, at) + len(p)
    return full[:at].strip()
