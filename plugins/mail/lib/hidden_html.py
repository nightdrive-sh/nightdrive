"""The parts of an HTML message its reader doesn't see, taken out before Claude reads it (chat_read.py, #5133): a message
can hold a line for an AI in an element that isn't drawn. Most of what is hidden so is harmless (a newsletter's preview
line), so it is only left out and counted.

What an element's own style or attributes say is seen: not drawn, no size, transparent, or in its own background's colour.
Some of it a child can undo, and newsletters are built so (a cell of font-size:0 around texts that set their own), so that
follows the tree. A class hidden by a style sheet isn't seen, nor text that only looks like the page around it."""

import re
from collections import Counter
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
NAMES = {"white": "#ffffff", "black": "#000000"}
SIZE = re.compile(r"(\d{1,9}(?:\.\d{0,9})?|\.\d{1,9})([a-z]{0,4}|%)")
STYLE = 4000          # characters of a style that are read, and elements in each other: a mail can have any number
DEEP = 500            # (browsers stop at about as many too)
CLEAR = re.compile(r"transparent|(rgb|hsl)a?\(.*[,/]0*\.?0+%?\)|#[0-9a-f]{3}0|#[0-9a-f]{6}00")
ALPHA = re.compile(r"(rgb|hsl)a?\([^,/]*([,][^,/]*){2}[,/][^,/]*\)|#.*")     # only a fourth part is how clear it is
# What the next one closes by itself, and what an end tag doesn't reach over
CELLS = {"td": {"td", "th"}, "th": {"td", "th"}, "tr": {"td", "th", "tr"}, "li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "tbody": {"td", "th", "tr", "thead", "tbody"}}
WALLS = {"td": {"table"}, "th": {"table"}, "tr": {"table"}, "tbody": {"table"}, "li": {"ul", "ol", "td", "th", "table"},
         "dt": {"dl", "td", "th", "table"}, "dd": {"dl", "td", "th", "table"}}
CLOSES_P = {"address", "article", "aside", "blockquote", "center", "div", "dl", "fieldset", "footer", "form", "h1", "h2", "h3", "h4",
            "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul"}
WALL = {"td", "th", "table"}


def colour(value):
    value = NAMES.get(value.lower(), value.lower())
    return "#" + "".join(c * 2 for c in value[1:]) if re.fullmatch(r"#[0-9a-f]{3}", value) else value


def size(value):
    """(number, unit) of a size, or None"""
    found = SIZE.fullmatch(value)
    return (float(found.group(1)), found.group(2)) if found else None


def nothing(value):
    found = size(value)
    return bool(found) and found[0] == 0


# The values a browser takes: one it doesn't know leaves the earlier in force (display:none;display:x)
TAKEN = {
    "display": re.compile(r"none|contents|flow|flow-root|block|flex|grid|list-item|inline(-(block|flex|grid|table))?|table(-[a-z-]+)?|ruby|initial|unset|revert|inherit|-(webkit|ms)-[a-z-]+"),
    "visibility": re.compile(r"visible|hidden|collapse|initial|unset|revert|inherit"),
    "opacity": re.compile(r"[\d.]{1,20}%?|initial|unset|revert|inherit"),
    "font-size": re.compile(r"[\d.]{1,20}([a-z]{1,4}|%)?|(xx?-|xxx-)?(small|large)|medium|smaller|larger|initial|unset|revert|inherit|(calc|min|max|clamp)\(.*\)"),
    "text-indent": re.compile(r"-?[\d.]{1,20}([a-z]{1,4}|%)?|initial|unset|revert|inherit"),
}


def styled(attrs):
    """{property: value} of the element's style, the last of each last, without blanks and comments"""
    out, firm = {}, set()
    for one in re.sub(r"/\*.*?\*/", "", attrs.get("style", "")[:STYLE], flags=re.S).split(";"):
        name, _, value = one.partition(":")
        name, value = name.strip().lower(), re.sub(r"\s+", "", value).lower()
        important = value.endswith("!important")
        value = value.removesuffix("!important")
        if not value or name in firm and not important or name in TAKEN and not TAKEN[name].fullmatch(value):
            continue
        if important:
            firm.add(name)
        out.pop(name, None)
        out[name] = value
    return out


def gone(tag, attrs, style):
    """Not drawn at all, whatever its children say"""
    # A table's cell grows to what is in it: max-width:0 there only shortens the line with an ellipsis
    shut = tag not in ("td", "th", "tr", "tbody", "table") and any(
        style.get(p, "").startswith(("hidden", "clip")) for p in ("overflow", "overflow-x", "overflow-y"))
    return ("hidden" in attrs or style.get("display") == "none" or nothing(style.get("opacity", ""))
            or shut and any(nothing(style.get(p, "")) for p in ("height", "max-height", "width", "max-width")))


def lettered(tag, attrs, style, was):
    """Whether its letters have no size, or one nobody reads (under 2 px): its own, or its parent's when it says none or a
    share of that"""
    if tag == "font" and "size" in attrs:
        was = False
    given = style.get("font-size", "")
    if "font" in style and (not given or list(style).index("font") > list(style).index("font-size")):
        found = re.search(r"(?:^|[a-z])(\d{1,9}(?:\.\d{1,9})?(?:px|pt|r?em|%)?)(?=/|[a-z\"',]|$)", style["font"])
        given = found.group(1) if found else "medium"
    if not given or given in ("inherit", "unset", "smaller", "larger"):
        return was
    if "(" in given:
        return not re.search(r"[1-9]", given)
    number = size(given)
    if not number:
        return False                    # a word of its own: medium, large, initial
    if number[0] == 0 or number[1] in ("", "px", "pt") and number[0] < 2:
        return True
    return was and number[1] in ("em", "ex", "ch", "%")


def faded(tag, attrs, style, was):
    """Whether its text is clear, or in the colour of the ground given with it. A colour or ground of a child's own ends it"""
    ink = style.get("color", "") or re.sub(r"\s+", "", attrs.get("color", "").lower())
    ground = style.get("background-color", "") or style.get("background", "") or re.sub(r"\s+", "", attrs.get("bgcolor", "").lower())
    # A picture or a slide of colours under it, or showing through the letters: it can be read, as far as is known here
    picture = attrs.get("background") or any(re.search(r"url\(|gradient\(|image", style.get(p, "")) for p in ("background", "background-image"))
    if picture:
        return ""
    if ink and len(ink) < 60 and CLEAR.fullmatch(ink) and (ink == "transparent" or ALPHA.fullmatch(ink)):
        return "clear"
    if ink and ground:
        return "same" if colour(ink) == colour(ground) else ""
    if ink or ground and was == "same" or tag == "a":       # a link has a colour of its own
        return ""
    return was


class Seen(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out, self.left = [], 0
        self.open = []          # (tag, its state) of each element around
        self.many = Counter()   # how many of each tag are open, so one that isn't is never looked for
        self.deeper = 0         # elements inside the DEEPth, taken as a part of it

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
        if not any(self.many[t] for t in tags):
            return False
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] in tags:
                self.many.subtract(t for t, _ in self.open[i:])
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
        if tag not in VOID and len(self.open) >= DEEP:
            self.deeper += 1
        elif tag not in VOID:
            given = {}
            for k, v in attrs:
                given.setdefault(k, v or "")        # of the same attribute twice a browser takes the first
            was, style = self.state(), styled(given)
            away = style.get("text-indent")
            self.many[tag] += 1
            self.open.append((tag, {
                "gone": was["gone"] or gone(tag, given, style), "small": lettered(tag, given, style, was["small"]),
                "off": style["visibility"] in ("hidden", "collapse") if "visibility" in style else was["off"],
                "faded": faded(tag, given, style, was["faded"]),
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
        if self.deeper and tag not in VOID:
            self.deeper -= 1
            return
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
