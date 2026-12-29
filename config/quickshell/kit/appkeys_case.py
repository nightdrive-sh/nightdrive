"""The shared keys (SharedKeys.js) pressed in an app's window (#5667): what each does there must be what the list says.

An app's test (its app/appkeys_test.py) is a Case with its folder, made-up data and places (the list, the sidebar, a page: the
keys that lead there from a fresh window). Each shared key is pressed in each place, from the same state every time,
and what it did is read from the window (AppTestProbe.qml):
  right    what the list says it means (the sidebar has the keys, the pick moved on, the sheet opened, …)
  nothing  the window is as it was
  other    anything else: a deviation, which fails unless SharedKeys.js has an exception for the app's key
Between two keys the window is taken back to that state by the app's own keys (back()), and only one that doesn't come
back is started anew: starts were most of these tests' time (#6310). How many there were is said on stderr; an app whose way back
is its own says so with START, anew(), settled() or back().
A place named "narrow …" is in a window 560 px wide, where an app shows one pane.
Where one of a meaning's keys works, so must the others (gg where Home does, o where ⏎ does), and ? / ⌘F ⌘K ⌘B Ctrl ↑ ↓ work wherever
the keys are. A key on the app's own sheet (Shared.line, Shared.group, Shared.like) must be right in one place at least, and one that
works must be on the sheet. `python3 appkeys_test.py --table` prints what each key did, without judging it."""
import os
import re
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import appkeys
import sharedkeys_test as sheets

KEYS = {"↑": "Up", "↓": "Down", "←": "Left", "→": "Right", "⏎": "Return", "Esc": "Escape", "Del": "Delete", "⌫": "BackSpace"}
MODS = (("⌘", "ctrl"), ("⇧", "shift"), ("Ctrl", "ctrl"), ("⌥", "alt"))
PARTS = 3       # windows a place's keys are shared among: they mostly wait
NARROW = 560
EVERYWHERE = {"help", "search", "goto", "sidebar", "stepView"}
# Their keys each do something of their own (s, ⇧↓, ⌘A), or nothing the window shows
APART = {"select", "views", "cut", "copy", "paste", "undo", "reload", "close"}
BY_PROGRAM = {"new", "newFolder", "rename", "delete", "claude"}     # done by the app's command, mostly
QUIET = APART - {"select", "views"}
# The key that takes back what another did, for back(): most often one press, where the way round takes four or more
UNDOES = {"↓": "Up", "j": "k", "↑": "Down", "k": "j", "→": "Left", "l": "h", "←": "Right", "h": "l", "Tab": "Tab", "⌘B": "ctrl+b",
          "⌘J": "ctrl+j", "Ctrl↑": "ctrl+Down", "Ctrl↓": "ctrl+Up"}
DATA = sheets.load()
OWNER = {t: k["id"] for k in DATA["keys"] for t in sheets.tokens(k["keys"])}
USED = re.compile(r'\bShared\.(line|like)\(\s*(\[[^\]]*\]|"[^"]*")(?:\s*,\s*"((?:[^"\\]|\\.)*)")?')
GROUP = re.compile(r'\bShared\.group\(\s*"[^"]*"\s*,\s*(\[(?:[^\[\]]|\[[^\]]*\])*\])')


def chords(token):
    """A sheet's key as the chords to press: "⌘⇧N" → [["ctrl+shift+n"]], "gg" → [["g", "g"]]."""
    if token == "gg":
        return ["g", "g"]
    mods = []
    for sign, name in MODS:
        if sign in token and token != sign:
            token = token.replace(sign, "")
            mods.append(name)
    key = KEYS.get(token, token)
    if mods and len(key) == 1:
        key = key.lower()
    return ["+".join([*mods, key])]


def on_sheet(app):
    """The shared keys the app's sheet has, each with the meaning it gives."""
    text = "\n".join((sheets.ROOT / f).read_text() for f in sheets.APPS[app])
    keys = {k["id"]: k["keys"] for k in DATA["keys"]}
    out = {}
    for kind, ids, given in USED.findall(text):
        ids = re.findall(r'"([^"]+)"', ids)
        for t in sheets.tokens(given if kind == "like" else keys[ids[0]]):
            if t in OWNER:
                out[t] = OWNER[t]
    for group in GROUP.findall(text):
        for one in re.findall(r'\[\s*"(\w+)"\s*,|(?<=[\[,])\s*"(\w+)"\s*(?=[,\]])', group):
            i = one[0] or one[1]
            if i in keys:
                out.update({t: i for t in sheets.tokens(keys[i])})
    return out


def excepted(app, place, token):
    """An exception holds in the places it names ("places"; none of the test's: a form's field), else in the whole app."""
    return any(e["app"] == app and e["key"] == token and place in e.get("places", [place]) for e in DATA["exceptions"])


# What the window says ------------------------------------------------------------------------------------------------

def in_sidebar(s):
    return any(n["active"] for n in s["nav"]) or any("Sidebar" in f for f in s["focus"])


def nav_pick(s):
    return next((i for i, n in enumerate(s["nav"]) if n["selected"]), -1)


def row_pick(s):
    for state in ("selected", "marked"):
        for i, r in enumerate(s["rows"]):
            if r[state]:
                return i
    return -1


def checked(s):
    return sum(r["checked"] for r in s["rows"])


class Case(unittest.TestCase):
    APP = ""                # its name in SharedKeys.js and sharedkeys_test's APPS
    FOLDER = ""             # its Quickshell config, from the repo
    PLACES = {"list": [], "sidebar": ["Tab"]}       # the keys that lead there from a fresh window
    START = []              # the keys that lead from anywhere to the view a fresh window shows, if not its row in the sidebar
    STUBS, ENV, STAND_INS = {}, {}, {}       # appkeys.App's
    STAYS = ()              # its commands that run as long as it does, which no key is waited for (appkeys.stays)
    SKIP = {}               # key: why it can't be read here (an outside program, a device)
    STILL = {}              # (place, key): why it rightly does nothing there, where another key of its meaning works
    ROOT = Path(os.environ.get("APPKEYS_ROOT") or appkeys.ROOT)     # another checkout's app, to see an old one fail

    @classmethod
    def fill(cls, home, env):
        """Its made-up data."""

    def ready(self, s):
        """The fresh window has its data."""
        return bool(s["rows"])

    # An app whose list isn't the kit's rows says itself where the pick is, how many there are and how many are marked
    def pick(self, s):
        return row_pick(s)

    def count(self, s):
        return len(s["rows"])

    def marked(self, s):
        return checked(s)

    def side(self, s):
        return in_sidebar(s)

    def nav(self, s):
        return nav_pick(s)

    def same(self, a, b):
        return a == b

    # The window ------------------------------------------------------------------------------------------------------
    def fresh(self):
        app = appkeys.App(self.FOLDER, self.fill, self.STUBS, self.ENV, root=self.ROOT, stand_ins=self.STAND_INS,
                          stays=self.STAYS)
        self.addCleanup(app.close)
        s = app.until(self.ready, still=True)
        if not s or not self.ready(s):
            self.fail("%s's data never showed:\n%s\n%s" % (self.APP, s, app.output()))
        return app

    # ⌘K (#5820): the keys pressed before it, the letters typed, and the sidebar's row it then is on
    GOES = ()

    def test_go_to(self):
        for before, typed, label in self.GOES:
            with self.subTest(before=before, typed=typed):
                app = self.fresh()
                app.press(*before, "ctrl+k", *typed, "Return")
                s = app.until(lambda s: self.on_row(s) == label)
                self.assertEqual((self.on_row(s), s["field"]), (label, False))

    @staticmethod
    def on_row(s):
        return next((n["label"] for n in s["nav"] if n["selected"]), "")

    def link_while_writing(self, place, *into):
        """While a text is written in ⌘K is its link: no menu of places."""
        app, _ = self.go(place)
        s = app.press(*into, "ctrl+k", quiet=300)
        self.assertTrue(s["field"])
        self.assertFalse([t for t in s["texts"] if t.startswith("Go to")])

    def go(self, place):
        app = self.fresh()
        if place.startswith("narrow"):
            app.resize(NARROW, soon=True)
        return app, app.press(*self.PLACES[place])

    def back(self, app, now, base, place):
        """The window as it was before a key, by the app's own keys, or None: then a fresh one. It is compared whole, so
        a key that doesn't do its part costs a start and hides nothing."""
        path = self.PLACES[place]
        steps = [["Escape"], ["Escape"], ["Tab"] if self.side(now) != self.side(base) else [], ["Home"], path[-1:]]
        for keys in steps if self.nav(now) == self.nav(base) else []:       # another view: straight to the way round
            if keys:
                now = app.press(*keys)
            if not now or self.same(now, base):
                break
        if now and not self.same(now, base):
            now = self.again(app, now, base, self.anew(place))
        return now if now and self.same(now, base) else None

    def anew(self, place):
        """The keys that lead to the place from START, in a window that has been there already."""
        return self.PLACES[place]

    def undone(self, app, token, now, base):
        """The window after the key that takes token's back, where there is one and nothing is open that would get it, and
        with the notice of it gone."""
        key = "ctrl+z" if OWNER[token] in ("delete", "paste") else UNDOES.get(token)
        if base["field"] and now["typed"] != base["typed"]:
            key = "ctrl+z"                          # written in a text
        if key and (base["field"] or not now["field"]) and not now["sheet"] and now["panels"] == base["panels"]:
            now = app.press(key)
        return app.hush() if now and now["toast"] and not base["toast"] else now

    def again(self, app, now, base, path):
        """The longer way back, still far shorter than a start (Mail's takes 6 s): what was taken out put back, the view
        that a fresh window has (START, or its row in the sidebar), and from there the place's own keys, with the pick where
        a view leaves it as it opens and then from the first row; then a toast that isn't the kit's waited away."""
        if self.count(now) < self.count(base) and self.nav(now) == self.nav(base):
            now = app.press("ctrl+z")
        if now and now["toast"] and not base["toast"]:
            now = app.hush()
        view = [self.START] if self.START else [["Tab"], ["Home", *["j"] * max(0, self.nav(app.first))], ["Escape"]]
        # In a fresh window with no row picked the first j may be what Home does
        rows = [path[1:], path] if path[:1] == ["j"] and self.pick(app.first) < 0 else [path]
        for keys in (["Escape", "Escape"], *view, path, *(keys for row in rows for keys in (["Escape"], ["Home"], row))):
            now = self.near(app, now, base)
            if not now or self.same(now, base):
                return now
            if keys[:1] != ["Escape"] and (keys[:1] == ["Home"] and len(now["panels"]) > len(base["panels"])
                                           or now["field"] and not base["field"]):
                return None                         # a panel or a field that Esc left: no more keys into it
            now = self.settled(app, app.press(*keys))
        now = self.near(app, now, base)
        end = time.monotonic() + 5
        while now and not self.same(now, base) and {**now, "texts": 0} == {**base, "texts": 0} and time.monotonic() < end:
            time.sleep(0.2)
            now = app.state()
        return now

    def settled(self, app, s):
        """s, or the state once the window has what no command's end tells of (an app whose rows come through a watch)."""
        return s

    def near(self, app, now, base):
        """The window with its pick stepped to where it was, when that alone may be left: a view may open with the row picked
        that it had, and its first j is then the second."""
        off = self.pick(now) - self.pick(base) if now else 0
        alike = off and min(self.pick(now), self.pick(base)) >= 0 and all(now[k] == base[k] for k in ("focus", "field", "panels", "nav"))
        return app.press(*["k" if off > 0 else "j"] * abs(off)) if alike and not self.side(now) else now

    def digit(self, a):
        """A number key that picks another row of the sidebar than the one picked."""
        return "1" if self.nav(a) == 1 else "2"

    def letter(self, a):
        """What ⌥ + a letter is pressed with: the first letter of the row after the picked one."""
        rows = [r["text"] for r in a["rows"]]
        name = rows[(self.pick(a) + 1) % len(rows)] if rows else ""
        return name[:1].lower() if name[:1].isascii() and name[:1].isalpha() else "a"

    def chords(self, token, a):
        """The keys to press for token: a range (1–9, ⌥A–Z) by the one of it that has somewhere to go."""
        return {"1–9": [self.digit(a)], "⌥A–Z": ["alt+" + self.letter(a)]}.get(token) or chords(token)

    # What a key did --------------------------------------------------------------------------------------------------
    def right(self, token, a, b):
        """Whether the window went from a to b as token's meaning says."""
        kind, side = OWNER[token], self.side(a)
        opened = b["field"] and not a["field"] or len(b["panels"]) > len(a["panels"])
        if kind == "stepView" and self.nav(a) < 0:      # the sidebar isn't there to say: another view shows
            return self.nav(b) < 0 and (a["texts"], a["rows"]) != (b["texts"], b["rows"])
        if kind in ("move", "ends", "stepView"):
            nav = side or kind == "stepView"
            was, now = (self.nav(a), self.nav(b)) if nav else (self.pick(a), self.pick(b))
            last = (len(b["nav"]) if nav else self.count(b)) - 1
            want = {"↑": max(0, was - 1), "k": max(0, was - 1), "Ctrl↑": max(0, was - 1), "gg": 0, "Home": 0,
                    "⇧G": last, "End": last}.get(token, min(last, was + 1))
            return now == want and self.side(b) == side
        if kind == "jump":
            return self.side(b) == side and self.pick(b) not in (-1, self.pick(a))
        if kind == "panes":
            return self.side(b) != side
        if kind == "back":
            return self.side(b) != side
        if kind == "views":
            return self.nav(b) in (int(self.digit(a)) - 1, -1)        # -1: a narrow window's list hides the sidebar
        if kind == "open":
            # The pick opened: the keys went on to it, or it shows; only never another row picked
            return self.side(b) != side or self.nav(b) in (self.nav(a), -1) and self.pick(b) in (self.pick(a), -1)
        if kind == "search":
            return b["field"]
        if kind == "goto":
            return opened and b["field"]
        if kind == "close":
            return not b["field"] and len(b["panels"]) <= len(a["panels"])
        if kind == "select":
            if side:                        # nothing is marked in a sidebar: ⇧ held changes nothing of ↑ ↓
                return self.side(b) and self.marked(b) == 0
            n = self.marked(b)
            return n == self.count(b) if token == "⌘A" else n > self.marked(a)
        if kind in ("new", "newFolder", "rename"):
            return opened or self.count(b) == self.count(a) + 1
        if kind == "delete":
            return len(b["panels"]) > len(a["panels"]) or self.count(b) < self.count(a)
        if kind == "sidebar":
            return (len(a["nav"]), len(a["lists"])) != (len(b["nav"]), len(b["lists"]))
        if kind == "claude":
            return b["field"] and any("Claude" in f for f in b["focus"])
        if kind == "settings":
            return len(b["panels"]) > len(a["panels"]) or b["focus"] != a["focus"]
        if kind == "help":
            return b["sheet"]
        if kind == "quit":
            return not b
        # What can't be told from the window alone (a clipboard, a reread): the pick, the panes and the panels stay
        return (self.side(b), self.pick(b), self.nav(b), b["panels"], b["field"]) == \
            (side, self.pick(a), self.nav(a), a["panels"], a["field"])

    def did(self, token, a, b):
        if token == "⌘Q":
            return "nothing" if b else "right"
        if not b:
            return "other"                                  # the window closed, or the app died
        if self.same(a, b):
            return "nothing"
        if token in ("⇧↑", "⇧↓") and not self.marked(b) and self.right(token[1:], a, b):
            return "nothing"                                # marks nothing: ⇧ held changes nothing of ↑ ↓
        return "right" if self.right(token, a, b) else "other"

    def pressed(self, place, tokens, quiet=60):
        """{(place, key): (what it did, the window before, after)}, each key from the same state."""
        out, sheet = {}, on_sheet(self.APP)
        tokens = sorted(tokens, key=lambda t: t == "⌘Q")        # last, as it ends the window
        app, base = self.go(place)
        now = base = app.still()
        for token in tokens:
            if now is None:
                app.close()
                self.lost.append((place, before))
                app, now = self.go(place)
                base = now = app.still()
            b = app.press(*self.chords(token, now), quiet=quiet)
            if b and self.same(now, b):
                # A program's answer takes longer to show, on a busy machine a second
                slow = OWNER[token] in BY_PROGRAM and token in sheet
                b = app.until(lambda s: not self.same(now, s), 2) if slow else app.still()
            out[place, token] = (self.did(token, now, b), now, b)
            if token == tokens[-1]:
                break
            before = token
            if b and not self.same(b, base):
                b = self.undone(app, token, b, base)
            now = b if b and self.same(b, base) else self.back(app, b, base, place) if b else None
        app.close()
        return out

    def results(self):
        """Every place's, in parts side by side, each with a window and a home of its own."""
        tokens = [t for t in OWNER if t not in self.SKIP]
        self.lost = []          # (place, key) after which the window was started anew
        parts = [(place, tokens[i::PARTS]) for place in self.PLACES for i in range(PARTS)]
        with ThreadPoolExecutor(min(len(parts), 2 * len(os.sched_getaffinity(0)))) as pool:
            done = {k: v for part in pool.map(lambda p: self.pressed(*p), parts) for k, v in part.items()}
        return {(place, t): done[place, t] for place in self.PLACES for t in tokens}

    def test_shared_keys(self):
        results = self.results()
        said = {p: " ".join(t for at, t in self.lost if at == p) for p, _ in self.lost}
        print("appkeys: %d windows started, %d for a key that left its own elsewhere: %s" % (
            PARTS * len(self.PLACES) + len(self.lost), len(self.lost),
            "; ".join("%s %s" % at for at in said.items()) or "none"), file=sys.stderr)
        wrong = self.wrong(results)
        # Once more, alone and slowly, what was wrong: a deviation is there again, what a busy machine made of it isn't
        suspects = {}
        for place, token in sorted({at for ats in wrong.values() for at in ats}):
            suspects.setdefault(place, []).append(token)
        for place, tokens in suspects.items():
            results.update(self.pressed(place, tokens, quiet=250))
        if suspects:
            wrong = self.wrong(results)
        self.assertEqual(sorted(wrong), [], "\n" + "\n".join(sorted(wrong)))

    def wrong(self, results):
        """{what is wrong, in words: the (place, key)s it was seen from}"""
        sheet = on_sheet(self.APP)
        allowed = {t for p, t in results if excepted(self.APP, p, t)}
        wrong, works, where = {}, {}, {}
        for (place, token), (did, a, b) in results.items():
            if did == "right":
                works.setdefault(token, []).append((place, token))
                where.setdefault((place, OWNER[token]), []).append(token)
            if did == "other" and not excepted(self.APP, place, token):
                wrong["%s in the %s: not “%s” but %s" % (
                    token, place, next(k["what"] for k in DATA["keys"] if k["id"] == OWNER[token]), change(a, b))] = [(place, token)]
        for (place, token), (did, a, _) in results.items():
            kind = OWNER[token]
            if did != "nothing" or excepted(self.APP, place, token) or (place, token) in self.STILL:
                continue
            others = [t for t in where.get((place, kind), []) if not excepted(self.APP, place, t)]
            # Already at that end, or that row picked: another key of the same direction says so too
            # (or the sidebar isn't there to say)
            at_end = kind in ("move", "ends", "stepView") and self.right(token, a, a) or kind == "stepView" and self.nav(a) < 0
            if kind not in APART and others and not at_end:
                wrong["%s does nothing in the %s, where %s works" % (token, place, " ".join(others))] = \
                    [(place, t) for t in (token, *others)]
            elif kind in EVERYWHERE and token in sheet and not others and not at_end:
                wrong["%s does nothing in the %s" % (token, place)] = [(place, token)]
        quiet = {t for t in OWNER if OWNER[t] in QUIET}
        for token in sheet.keys() - works.keys() - allowed - self.SKIP.keys() - quiet:
            wrong["%s is on the sheet but does nothing in: %s" % (token, ", ".join(self.PLACES))] = [(p, token) for p in self.PLACES]
        for token in works.keys() - sheet.keys() - allowed - quiet:
            wrong["%s works but isn't on the sheet" % token] = works[token]
        return wrong


def change(a, b):
    """What went from a to b, in a line."""
    if not b:
        return "the window closed"
    out = []
    for k in b:
        if a.get(k) != b[k]:
            was, now = a.get(k), b[k]
            if isinstance(now, list):
                now = [x for x in now if x not in (was or [])] or "%d → %d" % (len(was or []), len(now))
            out.append("%s: %s" % (k, str(now)[:150]))
    return "; ".join(out) or "nothing"


def main(module="__main__"):
    """The test, or with --table what each key did in each place."""
    if "--table" not in sys.argv:
        return unittest.main(module)
    for case in unittest.defaultTestLoader.loadTestsFromModule(sys.modules[module]):
        for test in case:
            if test._testMethodName != "test_shared_keys":
                continue
            sheet = on_sheet(test.APP)
            try:
                for (place, token), (did, a, b) in test.results().items():
                    note = " ".join(w for w, on in (("sheet", token in sheet), ("exception", excepted(test.APP, place, token))) if on)
                    print("%-9s %-5s %-8s %-15s %s" % (place, token, did, note, change(a, b) if did == "other" else ""))
            finally:
                test.doCleanups()
