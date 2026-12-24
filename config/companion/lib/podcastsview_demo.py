"""Made-up podcasts for Companion's demo and its tests (podcastsview.py): a shelf of five, one episode half heard, three
in Up Next, and two more that a search or Claude finds. Its covers are drawn here. What is done to them holds until the server
stops; the demo has no sound."""
import hashlib
import html
import time
from urllib.parse import urlsplit

SITE = "https://podcasts.example/"
# name: (title, maker, about, the cover's ground, ink and shape, [(title, days ago, minutes, about)])
SHELF = {
    "harbour": ("Harbour Lights", "Mill Lane Audio", "Boats, the people who mend them, and the towns that wait for them to come home. A new story every week.",
                "#183e62", "#f0a258", "M20 74h60l-9 14H29zM48 26v42H26zM53 34v34h20z", [
        ("The last wooden ferry", .15, 47, "A ferry built in 1931 makes its last crossing. We ride along with the engineer who has kept her running for forty years, and with the three passengers who came to say goodbye.\n\nMore about the ferry: https://example.com/ferry"),
        ("Fog", 3.2, 38, "What a harbour sounds like when nobody can see it."),
        ("A lighthouse with nobody in it", 7.3, 52, "The lamp still turns. Who looks after it?"),
        ("Rope", 14, 41, "How to make one, and how to trust one.")]),
    "orbit": ("Slow Orbit", "Ida Fern", "Space, told at the pace of a long walk.", "#28184a", "#c46edc",
              "M50 36a20 20 0 1 0 .1 0zM14 66c8 14 62-8 72-30l4 3c-8 26-68 48-80 32z", [
        ("Why the Moon is leaving us", .3, 63, "Thirty-eight millimetres a year. It adds up."),
        ("A telescope in a salt mine", 2.1, 58, "Looking for what doesn't shine."),
        ("The quiet planets", 6.4, 71, "Most of what is out there makes no trouble at all.")]),
    "crumb": ("Crumb & Crust", "Night Bakery", "Two bakers answer one question about bread.", "#783e1e", "#f8d696",
              "M18 66c0-24 14-32 32-32s32 8 32 32v14H18z", [
        ("Is it done yet?", 1.1, 24, "How a loaf tells you."),
        ("Cold hands, warm dough", 5.2, 27, "Winter baking.")]),
    "stacks": ("In the Stacks", "Rowan Pell", "Lost books, found again by the librarians who wouldn't give up on them.", "#164a42", "#96e2b4",
               "M22 30h12v56H22zM38 36h10v50H38zM53 38l11-4 16 48-11 4z", [
        ("The atlas with a missing sea", 1.4, 35, "Someone cut it out in 1874. We know who."),
        ("Returned after 82 years", 9, 33, "The fine was waived.")]),
    "gears": ("Small Gears", "Otto & Wren", "The history of one ordinary machine at a time.", "#40424e", "#f05c5c",
              "M44 26h12v10l9 4 8-7 8 8-7 8 4 9h10v12H78l-4 9 7 8-8 8-8-7-9 4v0H44v0l-9-4-8 7-8-8 7-8-4-9H12V58h10l4-9-7-8 8-8 8 7 9-4z", [
        ("The zip", 4.1, 29, "It took thirty years to work."),
        ("The bicycle bell", 11, 26, "Ding.")]),
}
FAR = {"moss": ("Moss and Lichen", "Green Hour", "What grows where nobody looks.", "#1e4222", "#bedc5a",
                "M20 80c0-30 16-46 30-50 14 4 30 20 30 50z", [
    ("On a north wall", 2, 31, "It has been there longer than the wall's owner."), ("Under the snow", 9, 28, "It doesn't mind.")]),
       "lamp": ("One Lamp On", "Ida Fern", "Twenty quiet minutes from one lit window, read slowly.", "#2a2338", "#f4cf7a",
                "M34 26h32l12 30H22zM47 56h6v24h-6zM36 80h28v6H36z", [
           ("The baker's window", .6, 21, "Four in the morning, and one light on the street."), ("A letter to nobody", 7.6, 19, "It was never posted.")])}
WHYS = {"moss": "Slow and close to the ground, with hardly any talk.", "lamp": "By the maker of Slow Orbit, which you follow already."}
THINKS = 1.2        # s Claude takes in the demo
ALL = {**SHELF, **FAR}
NEW_DAYS = 30


def ident(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def picture(name):
    title, _, _, ground, ink, shape, _ = ALL[name]
    words, lines = title.split(" "), []
    for w in words:
        if lines and len(lines[-1]) + len(w) < 11:
            lines[-1] += " " + w
        else:
            lines.append(w)
    text = "".join('<text x="7" y="%d">%s</text>' % (15 + 11 * i, html.escape(t)) for i, t in enumerate(lines))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="%s"/>'
            '<g transform="translate(14 28) scale(.72)"><path d="%s" fill="%s"/></g>'
            '<g font-family="Inter, system-ui, sans-serif" font-size="10.5" font-weight="700" fill="%s">%s</g></svg>'
            % (ground, shape, ink, ink, text)).encode()


class Suggest:
    """Claude's suggestions in the demo (podcastsuggest.py's get and ask): the same two for anything said."""

    def __init__(self):
        self.say, self.at = "", 0

    def get(self):
        if not self.say:
            return {"say": "", "state": "", "found": [], "error": ""}
        if time.time() - self.at < THINKS:
            return {"say": self.say, "state": "asking", "found": [], "error": ""}
        shelf, found = Demo(), []
        for name, why in WHYS.items():
            pid = ident(SITE + name)
            newest = max((k for k in shelf.eps if k.startswith(pid + "/")), key=lambda k: shelf.eps[k]["published"])
            found.append({**shelf.podcast(pid), "genre": "Nature" if name == "moss" else "Stories", "why": why, "newest": shelf.episode(newest)})
        return {"say": self.say, "state": "done", "found": found, "error": ""}

    def ask(self, body, allow=None):
        self.say, self.at = str(body.get("say") or "")[:500], time.time()
        return 200, {"ok": True}


class Demo:
    def __init__(self):
        now = time.time()
        self.eps, self.of = {}, {ident(SITE + n): n for n in ALL}
        for name, shelf in ALL.items():
            for i, (title, days, minutes, about) in enumerate(shelf[6]):
                eid = "%s/%s" % (ident(SITE + name), ident("%s %d" % (name, i)))
                self.eps[eid] = {"id": eid, "podcast": shelf[0], "title": title, "url": "%s%s-%d.mp3" % (SITE, name, i),
                                 "type": "audio/mpeg", "secs": minutes * 60, "published": int(now - days * 86400),
                                 "image": SITE + name + ".svg", "about": about, "link": "", "place": 0, "played": False, "at": 0, "by": ""}
        self.subs = {ident(SITE + n) for n in SHELF}
        title = {e["title"]: k for k, e in self.eps.items()}
        self.now = title["The last wooden ferry"]
        self.eps[self.now].update(place=1040, by="laptop", at=int((now - 3600) * 1000))
        self.eps[title["A telescope in a salt mine"]].update(place=1865, by="laptop")
        self.eps[title["Rope"]].update(played=True, by="laptop")
        self.queue = [title[t] for t in ("Why the Moon is leaving us", "Is it done yet?", "The atlas with a missing sea")]

    def episode(self, k):
        pid = k.partition("/")[0]
        return {**self.eps[k], "queued": k in self.queue, **({} if pid in self.subs else {"feed": SITE + self.of[pid]})}

    def podcast(self, pid):
        title, author, about, *_ = ALL[self.of[pid]]
        mine = [e for k, e in self.eps.items() if k.startswith(pid + "/")]
        return {"id": pid, "title": title, "author": author, "about": about, "image": SITE + self.of[pid] + ".svg", "link": "",
                "feed": SITE + self.of[pid], "subscribed": pid in self.subs, "episodes": len(mine),
                "latest": max(e["published"] for e in mine), "error": ""}

    def view(self, page=""):
        newest = sorted(self.eps, key=lambda k: -self.eps[k]["published"])
        since = time.time() - NEW_DAYS * 86400
        out = {"host": "laptop", "podcasts": sorted((self.podcast(p) for p in self.subs), key=lambda p: p["title"]),
               "new": [self.episode(k) for k in newest if k.partition("/")[0] in self.subs and not self.eps[k]["played"]
                       and self.eps[k]["published"] > since],
               "queue": [self.episode(k) for k in self.queue], "now": self.episode(self.now) if self.now else None, "fetching": False}
        if page in self.of:
            out["page"] = {**self.podcast(page), "items": [self.episode(k) for k in newest if k.startswith(page + "/")]}
        return out

    def get(self, parts, word):
        if not parts:
            return 200, self.view(word.get("page", ""))
        if parts == ["search"]:
            q = word.get("q", "").lower()
            return 200, {"found": [{**self.podcast(p), "genre": "Nature" if n in FAR else "Stories"} for p, n in self.of.items()
                                   if q and q in (ALL[n][0] + ALL[n][1]).lower()]}
        if parts == ["look"]:
            pid = next((p for p, n in self.of.items() if word.get("of") in (p, SITE + n)), None)
            return (200, {"id": pid}) if pid else (502, {"error": "That address isn't a podcast's"})
        name = urlsplit(word.get("of", "")).path.strip("/").removesuffix(".svg")
        if parts == ["cover"] and name in ALL:
            return 200, picture(name)
        return 404, {"error": "No such page"}

    def act(self, body):
        what, k = body.get("do"), body.get("episode")
        pid = next((p for p, n in self.of.items() if body.get("podcast") in (p, SITE + n)), None)
        at = body.get("at") if isinstance(body.get("at"), int) else 0
        if what == "fetch":
            return 200, {"ok": True}
        if what in ("subscribe", "unsubscribe") and pid:
            (self.subs.add if what == "subscribe" else self.subs.discard)(pid)
        elif k not in self.eps:
            return 400, {"error": "This is the demo: with your own computer, it works here."}
        elif what in ("queue", "unqueue", "move", "played"):
            self.queue = [q for q in self.queue if q != k]
            if what == "played":
                self.eps[k].update(played=True, place=0)
                self.now = None if self.now == k else self.now
            elif what != "unqueue":
                self.queue.insert(at - 1 if at > 0 else len(self.queue), k)
        elif what in ("unplayed", "place"):
            self.eps[k].update(played=False, place=body.get("to") if what == "place" else 0)
        else:
            return 400, {"error": "This is the demo: with your own computer, it works here."}
        return 200, {"ok": True}
