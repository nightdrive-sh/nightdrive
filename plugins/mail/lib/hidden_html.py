"""The parts of an HTML message its reader doesn't see, taken out before Claude reads it (chat_read.py, #5133): a message
can hold a line for an AI in an element that isn't drawn. Most of what is hidden so is harmless (a newsletter's preview
line), so it is only left out and counted.

What an element's own style or attributes say is seen: not drawn, no size, transparent, or in its own background's colour.
A class hidden by a style sheet isn't, nor text that only looks like the page around it."""

import re
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
UNSEEN = re.compile(r"display:none|visibility:(hidden|collapse)|opacity:0*\.?0+(?![.\d])|mso-hide:all"
                    r"|font-size:0*\.?0+(px|pt|em|rem|%)?(;|!|$)|(max-)?(height|width):0(px|pt|em|%)?(;|!|$)"
                    r"|(^|;)color:(transparent|rgba\([^)]*,0*\.?0*\))|text-indent:-\d{3,}", re.I)
COLOUR = re.compile(r"(?:^|;)color:([^;!]+)", re.I)
GROUND = re.compile(r"(?:^|;)background(?:-color)?:([^;!]+)", re.I)
NAMES = {"white": "#ffffff", "black": "#000000"}


def colour(value):
    value = NAMES.get(value.lower(), value.lower())
    return "#" + "".join(c * 2 for c in value[1:]) if re.fullmatch(r"#[0-9a-f]{3}", value) else value


def unseen(attrs):
    given = {k: v or "" for k, v in attrs}
    style = re.sub(r"\s+|/\*.*?\*/", "", given.get("style", ""))
    if "hidden" in given or UNSEEN.search(style) or given.get("size") == "0":
        return True
    ink, ground = COLOUR.search(style), GROUND.search(style)
    ink = ink.group(1) if ink else given.get("color", "")
    ground = ground.group(1) if ground else given.get("bgcolor", "")
    return bool(ink and ground) and colour(ink) == colour(ground)


class Seen(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out, self.left = [], 0
        self.inside, self.depth = "", 0         # the hidden element's tag, and how many of them are open

    def put(self, text, words=0):
        if self.inside:
            self.left += words
        else:
            self.out.append(text)

    def handle_starttag(self, tag, attrs):
        if self.inside:
            self.depth += tag == self.inside
        elif tag not in VOID and unseen(attrs):
            self.inside, self.depth = tag, 1
        else:
            self.put(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        # <div/> opens a div in HTML, whatever it looks like
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.inside:
            self.put(f"</{tag}>")
        elif tag == self.inside:
            self.depth -= 1
            if not self.depth:
                self.inside = ""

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
