"""A made-up shelf of podcasts for the window's tests and pictures: `fill` lays it out in a home, through the command
itself, from a server on 127.0.0.1 (testfeeds.Feeds). As a program it keeps that server up for a window to play from:

    python3 -I plugins/podcasts/lib/sample.py HOME [SECONDS]        then: nightdrive testwin --fill HOME -- …
"""
import html
import os
import struct
import subprocess
import sys
import time
import zlib
from email.utils import formatdate
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import covers  # noqa: E402
import testfeeds  # noqa: E402

# name: (title, maker, about, the cover's two colours, [(title, days ago, minutes, about)])
SHELF = {
    "harbour": ("Harbour Lights", "Mill Lane Audio", "Boats, the people who mend them, and the towns that wait for them to come home. A new story every week.",
                ((24, 62, 98), (240, 162, 88)), [
        ("The last wooden ferry", 0.15, 47, "A ferry built in 1931 makes its last crossing. We ride along with the engineer who has kept her running for forty years, and with the three passengers who came to say goodbye.\n\nMore about the ferry: https://example.com/ferry"),
        ("Fog", 3.2, 38, "What a harbour sounds like when nobody can see it."),
        ("A lighthouse with nobody in it", 7.3, 52, "The lamp still turns. Who looks after it?"),
        ("Rope", 14, 41, "How to make one, and how to trust one."),
        ("The net menders", 21, 44, "Two sisters, one shed and nine kilometres of net.")]),
    "orbit": ("Slow Orbit", "Ida Fern", "Space, told at the pace of a long walk.",
              ((40, 24, 74), (196, 110, 220)), [
        ("Why the Moon is leaving us", 0.3, 63, "Thirty-eight millimetres a year. It adds up."),
        ("A telescope in a salt mine", 2.1, 58, "Looking for what doesn't shine."),
        ("The quiet planets", 6.4, 71, "Most of what is out there makes no trouble at all.")]),
    "crumb": ("Crumb & Crust", "Night Bakery", "Two bakers answer one question about bread.",
              ((120, 62, 30), (248, 214, 150)), [
        ("Is it done yet?", 1.1, 24, "How a loaf tells you."),
        ("Cold hands, warm dough", 5.2, 27, "Winter baking.")]),
    "stacks": ("In the Stacks", "Rowan Pell", "Lost books, found again by the librarians who wouldn't give up on them.",
               ((22, 74, 66), (150, 226, 180)), [
        ("The atlas with a missing sea", 1.4, 35, "Someone cut it out in 1874. We know who."),
        ("Returned after 82 years", 9, 33, "The fine was waived.")]),
    "gears": ("Small Gears", "Otto & Wren", "The history of one ordinary machine at a time.",
              ((64, 66, 78), (240, 92, 92)), [
        ("The zip", 4.1, 29, "It took thirty years to work."),
        ("The bicycle bell", 11, 26, "Ding.")]),
}
FAR = "moss"        # not subscribed to: the directory has it
MOSS = ("Moss and Lichen", "Green Hour", "What grows where nobody looks.", ((30, 66, 34), (190, 220, 90)), [("On a north wall", 2, 31, "It has been there longer than the wall's owner."), ("Under the snow", 9, 28, "It doesn't mind.")])


def cover(a, b, size=240):
    """A PNG of two colours, one a disc in the other."""
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            in_disc = (x - size * .5) ** 2 + (y - size * .62) ** 2 < (size * .27) ** 2
            t = y / size * .5
            rows += bytes(b if in_disc and y < size * .66 else [round(p + (q - p) * t * .6) for p, q in zip(a, b)])

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")


def feed(feeds, name, shelf, audio=b""):
    title, maker, about, colours, episodes = shelf
    feeds.pages["/%s.png" % name] = cover(*colours)
    items = []
    for i, (t, days, minutes, notes) in enumerate(episodes):
        path = "/%s-%d.mp3" % (name, i)
        if audio:
            feeds.files[path] = audio
        items.append("<item><title>%s</title><guid>%s-%d</guid><pubDate>%s</pubDate><itunes:duration>%d</itunes:duration><description>%s</description>"
                     '<enclosure url="%s%s" type="audio/mpeg"/></item>' % (html.escape(t), name, i, formatdate(time.time() - days * 86400), minutes * 60, html.escape(notes), feeds.url, path))
    feeds.pages["/%s.xml" % name] = (
        '<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><title>%s</title>'
        "<itunes:author>%s</itunes:author><description>%s</description><itunes:image href=\"%s/%s.png\"/>%s</channel></rss>"
        % (html.escape(title), maker, html.escape(about), feeds.url, name, "".join(items))).encode()
    return "%s/%s.xml" % (feeds.url, name)


def fill(home, feeds, audio=b""):
    """The shelf in HOME: five podcasts, one half heard and playing, three in Up Next. Its Listener (testfeeds)."""
    home = Path(home)
    pod = testfeeds.Listener({"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "en_GB.UTF-8", "XDG_RUNTIME_DIR": str(home)}, feeds)
    eps = {}
    for name, shelf in SHELF.items():
        address = feed(feeds, name, shelf, audio)
        pod("subscribe", address)
        url = "%s/%s.png" % (feeds.url, name)
        file = home / ".cache/nightdrive/podcasts/covers" / covers.path(url).name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(feeds.pages["/%s.png" % name])
        for e in pod("show", address)["items"]:
            eps[e["title"]] = e["id"]
    address = feed(feeds, FAR, MOSS, audio)
    feeds.directory.append({"collectionId": 7654321, "collectionName": MOSS[0], "artistName": MOSS[1], "feedUrl": address, "trackCount": 2,
                            "primaryGenreName": "Nature", "artworkUrl600": "%s/%s.png" % (feeds.url, FAR)})
    pod("now", eps["The last wooden ferry"])
    pod("place", eps["The last wooden ferry"], "17:20")
    pod("place", eps["A telescope in a salt mine"], "31:05")
    pod("played", eps["Rope"])
    for t in ("Why the Moon is leaving us", "Is it done yet?", "The atlas with a missing sea"):
        pod("queue", "add", eps[t])
    pod.eps = eps
    return pod


if __name__ == "__main__":
    server = testfeeds.Feeds()
    # An hour of silence, small, for a window to play
    fill(sys.argv[1], server, subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "3600", "-b:a", "8k", "-f", "mp3", "-"],
                                             capture_output=True, check=True).stdout)
    print(server.url, flush=True)
    time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 1800)
