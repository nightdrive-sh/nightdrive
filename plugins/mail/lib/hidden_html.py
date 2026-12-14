"""The parts of an HTML message its reader doesn't see, taken out before Claude reads it (chat_read.py, #5133): a message
can hold a line for an AI in an element that isn't drawn. Most of what is hidden so is harmless (a newsletter's preview
line), so it is only left out and counted.

What an element's own style or attributes say is seen: not drawn, no size, transparent, or in its own background's colour.
Some of it a child can undo, and newsletters are built so (a cell of font-size:0 around texts that set their own), so that
follows the tree. A class hidden by a style sheet isn't seen, nor text that only looks like the page around it."""

import re
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
NAMES = {"white": "#ffffff", "black": "#000000"}
NONE = re.compile(r"(0*\.?0+)(px|pt|r?em|ex|ch|v[wh]|%)?")                 # a size or share of nothing
SMALL = re.compile(r"(0*\.?0+|[01](\.\d+)?)(px|pt)?")                     # a letter's size nobody reads: under 2 px
CLEAR = re.compile(r"transparent|(rgb|hsl)a?\(.*[,/]0*\.?0+%?\)|#[0-9a-f]{3}0|#[0-9a-f]{6}00")
ALPHA = re.compile(r"(rgb|hsl)a?\([^,/]*([,][^,/]*){2}[,/][^,/]*\)|#.*")     # only a fourth part is how clear it is
# What the next one closes by itself, and what an end tag doesn't reach over
CELLS = {"td": {"td", "th"}, "th": {"td", "th"}, "tr": {"td", "th", "tr"}, "li": {"li"}, "tbody": {"td", "th", "tr", "thead", "tbody"}}
WALLS = {"td": {"table"}, "th": {"table"}, "tr": {"table"}, "tbody": {"table"}, "li": {"ul", "ol", "td", "th", "table"}}
CLOSES_P = {"address", "article", "aside", "blockquote", "center", "div", "dl", "fieldset", "footer", "form", "h1", "h2", "h3", "h4",
            "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul"}
WALL = {"td", "th", "table"}


def colour(value):
    value = NAMES.get(value.lower(), value.lower())
    return "#" + "".join(c * 2 for c in value[1:]) if re.fullmatch(r"#[0-9a-f]{3}", value) else value


def styled(attrs):
    """{property: value} of the element's style, without blanks, comments and !important"""
    out = {}
    for one in re.sub(r"/\*.*?\*/", "", attrs.get("style", ""), flags=re.S).split(";"):
        name, _, value = one.partition(":")
        value = re.sub(r"!important$", "", re.sub(r"\s+", "", value).lower())
        if value:
            out[name.strip().lower()] = value
    return out


def gone(attrs, style):
    """Not drawn at all, whatever its children say"""
    shut = any(style.get(p, "").startswith(("hidden", "clip")) for p in ("overflow", "overflow-x", "overflow-y"))
    return ("hidden" in attrs or style.get("display") == "none" or bool(NONE.fullmatch(style.get("opacity", "")))
            or shut and any(NONE.fullmatch(style.get(p, "")) for p in ("height", "max-height", "width", "max-width")))


def lettered(style, was):
    """Whether its letters have no size: its own, or its parent's when it says none or a share of that"""
    size = style.get("font-size", "")
    if not size and "font" in style:
        found = re.search(r"(?:^|[a-z])(\d*\.?\d+(?:px|pt|r?em|%)?)(?=/|[a-z\"',]|$)", style["font"])
        size = found.group(1) if found else ""
    if not size:
        return was
    if NONE.fullmatch(size) or SMALL.fullmatch(size):
        return True
    return was and not re.fullmatch(r"[\d.]+(px|pt|rem)|(xx?-)?(small|large)|medium", size)


def faded(attrs, style, was):
    """Whether its text is clear, or in the colour of the ground given with it. A colour or ground of a child's own ends it"""
    ink = style.get("color", "") or re.sub(r"\s+", "", attrs.get("color", "").lower())
    ground = style.get("background-color", "") or style.get("background", "") or re.sub(r"\s+", "", attrs.get("bgcolor", "").lower())
    if ink and CLEAR.fullmatch(ink) and (ink == "transparent" or ALPHA.fullmatch(ink)):
        return "clear"
    if ink and ground:
        return "same" if colour(ink) == colour(ground) else ""
    if ink or ground and was == "same":
        return ""
    return was


class Seen(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out, self.left = [], 0
        self.open = []          # (tag, its state) of each element around

    def state(self):
        return self.open[-1][1] if self.open else {"gone": False, "small": False, "off": False, "faded": "", "away": False}

    def hidden(self):
        return any(self.state().values())

    def put(self, text, words=0):
        if self.hidden():
            self.left += words
        else:
            self.out.append(text)

    def close_to(self, tags, walls):
        """The innermost of tags ends, and all that is open in it"""
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] in tags:
                del self.open[i:]
                return True
            if self.open[i][0] in walls:
                return False
        return False

    def handle_starttag(self, tag, attrs):
        if tag in CLOSES_P:
            self.close_to({"p"}, WALL)
        while tag in CELLS and self.close_to(CELLS[tag], WALLS[tag]):
            pass
        if tag not in VOID:
            given = {k: v or "" for k, v in attrs}
            was, style = self.state(), styled(given)
            away = style.get("text-indent")
            self.open.append((tag, {
                "gone": was["gone"] or gone(given, style), "small": lettered(style, was["small"]),
                "off": style["visibility"] in ("hidden", "collapse") if "visibility" in style else was["off"],
                "faded": faded(given, style, was["faded"]),
                "away": bool(re.match(r"-\d{3,}", away)) if away else was["away"]}))
        # A hidden element's tag stays for what a child shows; its address or picture would be words of its own
        if not self.state()["gone"] and not (self.hidden() and tag in ("a", "img")):
            self.out.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        # <div/> opens a div in HTML, whatever it looks like
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.state()["gone"]:
            self.out.append(f"</{tag}>")
        self.close_to({tag}, WALLS.get(tag, set() if tag in WALL else WALL))

    def handle_data(self, data):
        self.put(data, len(data.strip()))

    def handle_entityref(self, name):
        self.put(f"&{name};")

    def handle_charref(self, name):
        self.put(f"&#{name};")


def seen(text):
    """(the HTML without what isn't seen, how many characters of text were left out)"""
    p = Seen()
    p.feed(text)
    p.close()
    return "".join(p.out), p.left


def body(parts):
    """notmuch's JSON body with each HTML part as seen: (a new list of parts, the characters left out)"""
    out, left = [], 0
    for part in parts:
        if not isinstance(part, dict):
            out.append(part)
            continue
        part = dict(part)
        content = part.get("content")
        if isinstance(content, list):
            part["content"], n = body(content)
            left += n
        elif isinstance(content, str) and (part.get("content-type") or "").lower() == "text/html":
            part["content"], n = seen(content)
            left += n
        if isinstance(part.get("body"), list):          # a message forwarded inside: its own body
            part["body"], n = body(part["body"])
            left += n
        out.append(part)
    return out, left
