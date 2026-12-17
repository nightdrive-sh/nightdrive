"""Where a page's sections land in the window, in words (#5129): what `nighthome layout check` and Claude's
home_layout_set say after a change, so it can be seen without a picture.

    [{page, at: [{window: px, lines: ["1 Ceiling, 374 px | 2 Shelf over 3 Desk, 374 px", …]}, …]}]

A line here is one on the screen: a row is several where its columns don't fit beside each other (rows.py). The measures
are the window's (app/shell.qml, RoomPage.qml, SectionView.qml), without Claude beside the page."""
import blocks
import rows

WINDOWS = (1400, 860, 420)      # wide, as the window opens, and half of a small screen
SIDEBAR, ONE_PANE = 210, 600
GAP = 28                        # between columns: their rows' padding twice (kit/AppLook.qml rowPad)
CARD, CARD_GAP = 172, 8


def margin(window):
    """The page's name from its edge (kit/AppPageHeader.qml's indent)"""
    return (16 if window < 900 else 24) + 16


def content(window):
    return window - (SIDEBAR if window >= ONE_PANE else 0) - 2 * margin(window)


def tiled(section):
    return any(b.get("look", "tile" if section.get("view") == "cards" else "row") == "tile" for b in section["blocks"])


def name(section, number):
    held = ", ".join(b["type"] + (" " + b["look"] if isinstance(b.get("look"), str) and b["look"] in blocks.LOOKS else "") for b in section["blocks"][:4])
    more = len(section["blocks"]) - 4
    return f"{number} {section.get('title') or 'no name'} ({held or 'empty'}{f' and {more} more' if more > 0 else ''})"


def column(sections, px, numbers):
    cards = max(2 if px >= rows.MIN_WIDTH else 1, int((px + CARD_GAP) // (CARD + CARD_GAP)))
    return " over ".join(name(s, numbers[s["id"]]) for s in sections) + f", {round(px)} px" + (
        f", up to {cards} cards abreast" if any(map(tiled, sections)) else "")


def page(room):
    shape = rows.shape(room["sections"])
    numbers = {s["id"]: i + 1 for i, s in enumerate(rows.flat(shape))}
    return {"page": room["name"], "at": [{"window": w, "lines": [
        " | ".join(column(c, px, numbers) for c, px in line) for row in shape for line in rows.lines(row, content(w), GAP)]} for w in WINDOWS]}


def changed(before, after):
    """The pages whose sections are others than before"""
    was = {r["id"]: r.get("sections") for r in before}
    return [page(r) for r in after if r.get("sections") and r["sections"] != was.get(r["id"])]
