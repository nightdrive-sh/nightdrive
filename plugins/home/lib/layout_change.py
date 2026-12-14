"""A change of the pages given whole (#5069): what `nighthome layout set` and Claude's home_layout_set take, checked
against the layout and Home Assistant, all of it or nothing.

  {rev, pages: [page, …], order: [page id, …], remove: [page id, …]}

A page has the keys `layout show` gives. One with an id changes that page: a key left out stays as it is, null takes it
away, and lists (lights, chips, sections) are given whole. One without an id, or with one that begins "new", is a new page;
order can name it by that. Sections and blocks keep the id they are given back with; those without one are new.

What a page holds that this can't judge stays: keys a newer Home wrote, and the blocks shown as {id, type, kept}
(claude.py), which can be moved but not taken away, changed or copied; a chip shown as {id, kept} stays in its page's row. Nothing here decides whether opening asks:
guard.py reads that from the entity at each press.

Every problem is said at once, each with its place, so one more try is enough.
"""
import os
import re

import blocks
import chips
import claude
import colours
import history
import layout
import rows
import sections
from layout import Refused

MOST_SAID = 40
KEYS = ("rev", "pages", "order", "remove")
FLAGS = {f for spec in blocks.TYPES.values() for f in spec.get("flags", [])}
KNOWN = {*claude.BLOCK, *FLAGS}
ICONS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../app/Icons.qml")


def icons():
    with open(ICONS, encoding="utf-8") as f:
        return set(re.findall(r'^\s+"([a-z0-9-]+)": \d+', f.read(), re.M))


def rest(old, known):
    """What a newer Home keeps beside the keys this one knows"""
    return {k: v for k, v in (old or {}).items() if k not in known}


class Change:
    def __init__(self, rooms, asked, things):
        self.rooms, self.things, self.wrong = {r["id"]: r for r in rooms}, things, []
        # New ids are worked out from the layout they are added to, not at random: the same change made again (the redo of
        # Claude's notification) gives the same pages, so a later change, made to those, fits after it too
        self.rev, self.made = history.rev(rooms), 0
        self.ids = {}           # "new…" → the id the page got
        self.news = set()       # the ids of the new pages
        self.placed = {}        # (page, block) of each kept block → where it is put
        self.icons = icons()
        # Already on a page: it may stay, and move, though Home Assistant has it no longer
        self.here = {e for r in rooms for s in r.get("sections", []) for b in s["blocks"] if not claude.kept(b, things)
                     for e in blocks.entities(b)} | {li["id"] for r in rooms for li in r["lights"]} | {
                         c["entity"] for r in rooms for c in r.get("chips", []) if not claude.chip_kept(c, things)}
        self.asked = asked if isinstance(asked, dict) else {}
        if not isinstance(asked, dict):
            self.no("", "give an object with rev and pages, order or remove")
        for k in self.asked:
            if k not in KEYS:
                self.no("", f"no key {k!r}: it takes {', '.join(KEYS)}")
        self.pages, self.remove = self.listed("pages"), self.listed("remove")
        self.touched = {p["id"] for p in self.pages if isinstance(p, dict) and isinstance(p.get("id"), str)} | {
            r for r in self.remove if isinstance(r, str)}

    def no(self, where, why):
        self.wrong.append(f"{where}: {why}" if where else why)

    def fresh(self, letter, taken):
        self.made += 1
        return sections.worked_out(letter, taken, self.rev, self.made)

    def listed(self, key):
        got = self.asked.get(key)
        if got is not None and not isinstance(got, list):
            self.no("", f"{key} is a list")
        return got if isinstance(got, list) else []

    # The parts of a page

    def text(self, where, key, value):
        if not isinstance(value, str) or not value.strip() or len(value) > layout.MAX_NAME:
            self.no(where, f"{key} is a text of 1–{layout.MAX_NAME} characters")
            return ""
        return " ".join(value.split())

    def glyph(self, where, value, old):
        if value != old and (not isinstance(value, str) or value not in self.icons):
            self.no(where, f"no icon {value!r}: glyph is a Lucide icon's name (sofa, lamp, bed-double)")
        return value

    def extra(self, where, given, known):
        for k in given:
            if k not in known:
                self.no(where, f"no key {k!r}: it takes {', '.join(known)}")

    def entity(self, where, eid):
        # The same words for one that isn't there and one Claude may not see: the difference would tell it is
        if eid not in self.here and not self.things.has(eid):
            self.no(where, f"no {eid} among what a page can have (home_devices lists it, sensors by search)")

    def telling(self, where, eid, given):
        if "name" in given and not self.things.hides(eid) and self.things.hides(eid, given["name"]):
            self.no(where, f"the name {given['name']!r} says whether anyone is home, which the user's Access keeps from you: "
                    "you couldn't see it again. Give it another")

    def lights(self, where, given):
        if not isinstance(given, list):
            self.no(where, "lights is a list of {id, name?}")
            return []
        out = []
        for li in given:
            li = {"id": li} if isinstance(li, str) else li
            lid = li.get("id") if isinstance(li, dict) else None
            if not isinstance(lid, str) or not layout.LIGHT.match(lid) or "\n" in lid:
                self.no(where, f"not a light: {lid!r}")
                continue
            self.extra(f"{where}: {lid}", li, ("id", "name"))
            self.entity(where, lid)
            name = self.text(f"{where}: {lid}", "name", li["name"]) if li.get("name") is not None else ""
            out.append({"id": lid, **({"name": name} if name else {})})
        return out

    def old_block(self, rid, bid):
        """A block given back by its id: the page's own, or one moved here from another page this change gives too"""
        for r in [rid, *(r for r in self.rooms if r != rid)]:
            for s in self.rooms.get(r, {}).get("sections", []):
                for b in s["blocks"]:
                    if b["id"] == bid:
                        return r, b
        return None, None

    def block(self, where, rid, given, used):
        if not isinstance(given, dict):
            self.no(where, "a block is an object")
            return None
        given = {k: v for k, v in given.items() if v is not None}
        bid, home, old = given.get("id"), None, None
        if bid is not None:
            home, old = self.old_block(rid, bid) if isinstance(bid, str) else (None, None)
            if not old:
                self.no(where, f"no block {bid!r}: leave id out of a new one")
            elif (home, bid) in used:
                self.no(where, f"block {bid} is given twice")
            if old:
                used.add((home, bid))
            else:
                del given["id"]
        if old and claude.kept(old, self.things):
            if set(given) - {"id", "type", "kept"} or given.get("type", old["type"]) != old["type"]:
                self.no(where, f"block {bid} can be moved but not changed: give it as it came")
            if home != rid and home not in self.touched:
                self.no(where, f"block {bid} is on the page {home}: give that page too, without it")
            self.placed[home, bid] = where
            return dict(old)
        why = blocks.problem({k: v for k, v in given.items() if k != "id"})
        if why:
            self.no(where, why)
            return None
        self.extra(where, given, (*claude.BLOCK, *blocks.TYPES[given["type"]].get("flags", [])))
        for eid in blocks.entities(given):
            self.entity(where, eid)
            self.telling(where, eid, given)
        # A sensor Claude may not see gets entity's words alone
        if given.get("days") and not (old and old.get("days") and old.get("entity") == given["entity"]) and self.things.has(given["entity"]) and not self.things.counts(given["entity"]):
            self.no(where, f"{given['entity']} has no days in Home Assistant's statistics (home_devices says days: true of those that do): graph shows its last day")
        if "glyph" in given:
            self.glyph(where, given["glyph"], (old or {}).get("glyph"))
        return {**(rest(old, KNOWN) if old and old["type"] == given["type"] else {}), **given}

    def sections(self, where, rid, given, used):
        if not isinstance(given, list):
            self.no(where, "sections is a list (or null: the page shows its lights)")
            return []
        olds = {s["id"]: s for s in self.rooms.get(rid, {}).get("sections", [])}
        if len(given) > max(sections.MAX_SECTIONS, len(olds)):
            self.no(where, f"a page has at most {sections.MAX_SECTIONS} sections")
        # A block's id that is the page's own is always that block (old_block looks there first), and stays
        own = {b["id"] for s in olds.values() for b in s["blocks"]}
        out, taken, seen = [], own | set(olds), set()
        for i, s in enumerate(given):
            at = f"{where}, section {i + 1}"
            if not isinstance(s, dict):
                self.no(at, "a section is an object")
                continue
            s = {k: v for k, v in s.items() if v is not None}
            self.extra(at, s, (*claude.SECTION, "blocks"))
            old = olds.get(s.get("id")) if isinstance(s.get("id"), str) else None
            if "id" in s and (not old or s["id"] in seen):
                self.no(at, f"no section {s['id']!r} on the page, or it is given twice: leave id out of a new one")
            seen.add(old["id"] if old else None)
            sec = {**rest(old, (*claude.SECTION, "blocks")), "id": old["id"] if old else self.fresh("s", taken)}
            taken.add(sec["id"])
            if "title" in s:
                sec["title"] = self.text(at, "title", s["title"])
            if "view" in s:
                sec["view"] = s["view"]
                if s["view"] not in sections.VIEWS and s["view"] != (old or {}).get("view"):
                    self.no(at, "view is " + " or ".join(sections.VIEWS))
            if not isinstance(s.get("closed", False), bool):
                self.no(at, "closed is true or false")
            elif s.get("closed"):
                sec["closed"] = True
            self.place(at, s, old or {}, sec)
            got = s.get("blocks")
            if not isinstance(got, list):       # left out isn't none: that would empty the section
                self.no(at, "give its blocks, a list, all of them")
                got = []
            if len(got) > max(sections.MAX_BLOCKS, len(old["blocks"]) if old else 0):
                self.no(at, f"a section holds at most {sections.MAX_BLOCKS} blocks")
            sec["blocks"] = []
            for j, b in enumerate(got):
                b = self.block(f"{at}, block {j + 1}", rid, b, used)
                if b:
                    if "id" not in b or (b["id"] in taken and b["id"] not in own):      # a moved one's may be taken here
                        b["id"] = self.fresh("b", taken)
                    taken.add(b["id"])
                    sec["blocks"].append(b)
            out.append(sec)
        self.columns(where, out)
        return out

    def place(self, where, given, old, sec):
        """Its row, column and share (rows.py); one out of range, a newer Home's, may be given back as it was"""
        for key, most in (("row", sections.MAX_SECTIONS), ("column", rows.MAX_COLUMNS), ("share", rows.MAX_SHARE)):
            if key not in given:
                continue
            sec[key] = given[key]
            if given[key] != old.get(key) and not (type(given[key]) is int and 1 <= given[key] <= most):
                self.no(where, f"{key} is a whole number, 1–{most}")

    def columns(self, where, secs):
        """What would be shown otherwise than it says: two sections in a row with no word on which is where"""
        rows_ = {}
        for i, s in enumerate(secs):
            n = rows.whole(s.get("row"))
            if n is None:
                if "row" not in s and ("column" in s or "share" in s):
                    self.no(f"{where}, section {i + 1}", "column and share are of a row: give its row too")
            else:
                rows_.setdefault(n, []).append((i, s))
        for n, held in rows_.items():
            shares = {}
            for i, s in held:
                if len(held) > 1 and "column" not in s:
                    self.no(f"{where}, section {i + 1}", f"row {n} has other sections too: give its column (the same one: stacked)")
                if "share" in s and "column" in s and shares.setdefault(str(s["column"]), s["share"]) != s["share"]:
                    self.no(f"{where}, section {i + 1}", f"the column {s['column']} of row {n} has two shares: it has one width")

    def chips(self, where, rid, given):
        """The row under the title, whole. One kept from Claude stays in it, wherever it is put among the others"""
        if not isinstance(given, list):
            self.no(where, "chips is a list (or null: none)")
            return []
        olds = {c["id"]: c for c in self.rooms.get(rid, {}).get("chips", [])}
        if len(given) > max(chips.MAX_CHIPS, len(olds)):
            self.no(where, f"a page has at most {chips.MAX_CHIPS} chips")
        out, taken, seen = [], set(olds), set()
        for i, c in enumerate(given):
            at = f"{where}, chip {i + 1}"
            if not isinstance(c, dict):
                self.no(at, "a chip is an object")
                continue
            c = {k: v for k, v in c.items() if v is not None}
            cid = c.get("id")
            old = olds.get(cid) if isinstance(cid, str) else None
            if cid is not None and (not old or cid in seen):
                self.no(at, f"no chip {cid!r} on the page, or it is given twice: leave id out of a new one")
                continue
            if old:
                seen.add(cid)
                if claude.chip_kept(old, self.things):
                    if set(c) - {"id", "kept"}:
                        self.no(at, f"chip {cid} can be moved but not changed: give it as it came")
                    out.append(dict(old))
                    continue
            why = chips.problem(c)
            if why:
                self.no(at, why)
                continue
            self.extra(at, c, chips.KEYS)
            self.entity(at, c["entity"])
            self.telling(at, c["entity"], c)
            if "glyph" in c:
                self.glyph(at, c["glyph"], (old or {}).get("glyph"))
            c["id"] = cid or self.fresh("c", taken)
            taken.add(c["id"])
            out.append({**rest(old, chips.KEYS), **c})
        for c in self.stuck(rid):
            if c["id"] not in seen:
                self.no(where, f"chip {c['id']} (kept) must stay on the page: give it back as {{id}}. Only the user can take it off, in Home")
        return out

    def stuck(self, rid):
        """The page's chips that only the user can take off"""
        return [c for c in self.rooms.get(rid, {}).get("chips", []) if claude.chip_kept(c, self.things)]

    def page(self, i, given, used):
        if not isinstance(given, dict):
            self.no(f"page {i + 1}", "a page is an object")
            return None
        rid = given.get("id")
        old = self.rooms.get(rid) if isinstance(rid, str) else None
        where = f"page {i + 1} ({given.get('name') or (old or {}).get('name') or rid})"
        self.extra(where, given, (*claude.ROOM, "chips", "sections"))
        if not old:
            if rid is not None and not (isinstance(rid, str) and rid.startswith("new")):
                self.no(where, f"no page {rid!r}: a new one has no id, or one that begins \"new\"")
            fresh = self.fresh("r", {*self.rooms, *self.news})
            self.news.add(fresh)
            if isinstance(rid, str):
                if rid in self.ids:
                    self.no(where, f"two new pages are called {rid}")
                self.ids[rid] = fresh
            old = {"id": fresh, "name": "", "glyph": layout.GLYPH, "lights": []}
            if given.get("name") is None:
                self.no(where, "a new page needs a name")
        new = dict(old)
        if given.get("name") is not None:
            new["name"] = self.text(where, "name", given["name"])
        if "glyph" in given:
            new["glyph"] = self.glyph(where, given["glyph"], old["glyph"]) if given["glyph"] is not None else layout.GLYPH
        if "colour" in given:
            new.pop("colour", None)
            if given["colour"] is not None:
                new["colour"] = given["colour"]
                # One of a newer Home's may be given back as it was
                if given["colour"] not in colours.NAMES and given["colour"] != old.get("colour"):
                    self.no(where, f"no colour {given['colour']!r}: one of {', '.join(colours.NAMES)}, or null for none")
        for key in ("group", "area"):
            if key in given:
                new.pop(key, None)
                if given[key] is not None:
                    new[key] = self.text(where, key, given[key])
        if "lights" in given:
            new["lights"] = self.lights(where, [] if given["lights"] is None else given["lights"])
        if "chips" in given:
            new["chips"] = self.chips(where, old["id"], [] if given["chips"] is None else given["chips"])
        if "sections" in given:
            new.pop("sections", None)
            if given["sections"] is not None:
                new["sections"] = self.sections(where, old["id"], given["sections"], used)
        elif "sections" in old:         # its blocks stay where they are
            for s in old["sections"]:
                for b in s["blocks"]:
                    if (old["id"], b["id"]) in used:
                        self.no(where, f"block {b['id']} is given to another page and stays on this one: give its sections too")
                    used.add((old["id"], b["id"]))
                    if claude.kept(b, self.things):
                        self.placed[old["id"], b["id"]] = where
        return new

    # The whole

    def ordered(self, rooms):
        given = self.asked.get("order")
        if given is None:
            return rooms
        ids = [self.ids.get(i, i) if isinstance(i, str) else None for i in given] if isinstance(given, list) else []
        missing = [r["id"] for r in rooms if r["id"] not in ids]
        strange = [str(g) for g, i in zip(given if isinstance(given, list) else [], ids) if i not in {r["id"] for r in rooms}]
        if missing or strange or len(ids) != len(set(ids)):
            self.no("order", "give every page's id once" + (f", missing: {', '.join(missing)}" if missing else "")
                    + (f", not a page: {', '.join(strange)}" if strange else ""))
            return rooms
        return sorted(rooms, key=lambda r: ids.index(r["id"]))

    def result(self):
        rooms, used, new = dict(self.rooms), set(), []
        twice = [p["id"] for p in self.pages if isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"] in self.rooms]
        for rid in {r for r in twice if twice.count(r) > 1}:
            self.no("", f"the page {rid} is given twice")
        for rid in self.remove:
            if not isinstance(rid, str) or rid not in self.rooms:
                self.no("remove", f"no page {rid!r}")
            elif rid in twice:
                self.no("remove", f"the page {rid} is given in pages too")
            elif self.stuck(rid):
                self.no("remove", f"the page {rid} has a chip only the user can take off (kept), in Home")
            else:
                rooms.pop(rid, None)
        for i, p in enumerate(self.pages):
            got = self.page(i, p, used)
            if got and got["id"] in self.rooms:
                rooms[got["id"]] = got
            elif got:
                new.append(got)
        out = [*rooms.values(), *new]
        if len(out) > max(layout.MAX_ROOMS, len(self.rooms)):
            self.no("", f"Home has at most {layout.MAX_ROOMS} pages")
        for rid in [r for r in self.rooms if r in self.touched]:
            for s in self.rooms[rid].get("sections", []):
                for b in s["blocks"]:
                    if claude.kept(b, self.things) and (rid, b["id"]) not in self.placed:
                        self.no(f"page {self.rooms[rid]['name']}", f"block {b['id']} ({b['type']}, kept) must stay on a page: give it back "
                                "as {id, type}, here or on another page. Only the user can take it off, in Home")
        return self.ordered(out)


def changed(rooms, asked, things):
    """(the rooms with the change made, {"new…": id}); Refused with every problem, a line each"""
    rev = asked.get("rev") if isinstance(asked, dict) else None
    if isinstance(asked, dict) and rev != history.rev(rooms):
        raise Refused("rev is missing: read the layout first" if rev is None else
                      "the layout has changed since you read it, so nothing was changed: read it again")
    c = Change(rooms, asked, things)
    out = c.result()
    if c.wrong:
        more = len(c.wrong) - MOST_SAID
        raise Refused("nothing was changed:\n" + "\n".join(c.wrong[:MOST_SAID]) + (f"\n… and {more} more" if more > 0 else ""))
    out = layout.clean(out)
    if out == rooms:
        raise Refused("the pages are like that already: nothing to change")
    return out, c.ids
