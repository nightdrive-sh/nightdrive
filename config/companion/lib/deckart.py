"""Covers by Spotify URI for the Deck view (web/deck*.js, #3186): GET /api/deck/art?uri=spotify:album:… (or an
artist's picture with spotify:artist:…), protocol.md › Deck.

The page's CSP loads images from its own origin alone, and Spotify shouldn't learn of the tailnet's page, so the server
fetches each one. Where its address comes from is the desktop window's way (plugins/deck/app/Covers.qml): Deck's
covers.json, which the window fills, else Spotify's oEmbed (no sign-in, one request per URI, remembered here). Images
come from Spotify's CDN only (deckview.allowed_cover), the last IMAGES kept. covers.json isn't written: the window does
that, and two writers would lose each other's.
"""
import json
import re
import threading
import urllib.request
from collections import OrderedDict
from pathlib import Path
from urllib.parse import quote

import deckview

URI = re.compile(r"spotify:(album|artist):[0-9A-Za-z]{22}")
OEMBED = "https://open.spotify.com/oembed?url=" + quote("https://open.spotify.com/", safe="")
IMAGES = 200            # covers kept in memory (a shelf's worth)
ADDRESSES = 2000        # oEmbed answers kept, a None for one that had none
TIMEOUT = 8


class Art:
    def __init__(self, covers_json=deckview.COVERS_JSON, fetch=None):
        self.covers_json = Path(covers_json)
        self.fetch = fetch or self._fetch       # (url, limit) → (bytes, type); a test's own
        self.lock = threading.Lock()
        self.addresses = OrderedDict()          # uri → address (or None), from oEmbed
        self.images = OrderedDict()             # address → (bytes, type)

    @staticmethod
    def _fetch(url, limit=deckview.COVER_MAX):
        req = urllib.request.Request(url, headers={"User-Agent": "NightdriveCompanion"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read(limit + 1), r.headers.get_content_type()

    def _known(self, uri):
        try:
            url = json.loads(self.covers_json.read_text()).get(uri)
            if deckview.allowed_cover(url):
                return url
        except (OSError, ValueError, AttributeError):
            pass
        with self.lock:
            if uri in self.addresses:
                return self.addresses[uri] or ""
        return None

    def address(self, uri):
        """The image's address for a URI: covers.json's, else oEmbed's thumbnail_url; "" when it has none"""
        url = self._known(uri)
        if url is not None:
            return url
        kind, sid = uri.split(":")[1:]
        try:
            data, _ = self.fetch(OEMBED + quote(f"{kind}/{sid}", safe=""), 64 * 1024)
            url = json.loads(data).get("thumbnail_url") or ""
        except (OSError, ValueError, AttributeError):
            return ""                           # not remembered: the next look asks again
        url = url if deckview.allowed_cover(url) else ""
        with self.lock:
            self.addresses[uri] = url
            while len(self.addresses) > ADDRESSES:
                self.addresses.popitem(last=False)
        return url

    def image(self, uri):
        """(bytes, type) of a URI's cover; LookupError without one, OSError when it couldn't be fetched"""
        if not isinstance(uri, str) or not URI.fullmatch(uri):
            raise LookupError("Not an album's or an artist's URI")
        url = self.address(uri)
        if not url:
            raise LookupError("No cover")
        with self.lock:
            if url in self.images:
                self.images.move_to_end(url)
                return self.images[url]
        data, ctype = self.fetch(url)
        if not ctype.startswith("image/") or ctype == "image/svg+xml" or len(data) > deckview.COVER_MAX:
            raise OSError("Not a cover")
        with self.lock:
            self.images[url] = (data, ctype)
            while len(self.images) > IMAGES:
                self.images.popitem(last=False)
        return data, ctype
