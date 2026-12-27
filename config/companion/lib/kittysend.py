"""Words typed into a Claude Code session in kitty over kitty's remote control, not the keyboard (#6090).

It needs neither the keyboard nor the clipboard, and no window comes to the front: the words get there with another window
in use, on another workspace, under the screensaver, with the screen off or locked. (The keyboard's way, control.py, lost
them under the screensaver: a layer over the screen has the keyboard while Hyprland still calls the window active.)

Each step is seen on the session's screen (claude_draft.py) before the next: the empty input line, the words in it, the
line empty again once Claude Code took them. So a send either got there or says why, and never presses Enter on something
else, such as a question that came up meanwhile.
"""
import os
import re
import sys
import time

_SCRIPTS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../hypr/scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import claude_draft  # noqa: E402

LOOK = 0.1          # seconds between looks at its screen
BOX_WAIT = 1.0      # for the input line to show: a screen caught half drawn has none for a moment
PASTE_WAIT = 4.0    # for the words to show in it
ENTER_WAIT = 5.0    # for it to empty after Enter
SETTLE = 0.15       # between the paste and Enter: Claude Code takes an Enter that comes with a paste as a line break
PASTE = "\x1b[200~", "\x1b[201~"        # written here: kitty's own --bracketed-paste adds an empty paste after stdin's end
PLACEHOLDER = re.compile(r"\[Pastedtext#\d+(\+\d+lines)?\]")     # what a long paste shows as, its spaces out
PLACED = 600        # characters a message has at least to show so (2.1.358 does it from some 800)
PART = 40           # of a message's end that show at least when its line has no room for all of it
PICTURE = re.compile(r"[/~].*\.(png|jpe?g|gif|webp)", re.I)      # a message that is one shows as [Image #1]
MAYBE = "It may have gone already: look at its window on the computer"


class Unsure(ValueError):
    """It stopped after the words left: they may be in the input line, or have gone. entered: Enter was pressed; seen:
    the words were in the line, or something hid it, so that an empty one later doesn't mean they never came. final:
    sending the same message again can't tell either, so it isn't offered."""

    def __init__(self, why, entered=False, seen=True, final=False):
        super().__init__(why)
        self.entered, self.seen, self.final = entered, seen, final


def _until(at, wanted, seconds):
    """Looks until wanted(the input line, None when it doesn't show) or the time is up; the line as last seen"""
    end = time.monotonic() + seconds
    while not wanted(line := claude_draft.line(at)) and time.monotonic() < end:
        time.sleep(LOOK)
    return line


def _bare(text):
    return re.sub(r"\s+", "", text)      # the screen wraps the words anywhere


def _holds(line, words):
    """Whether the input line has these words and no others, such as ones the user has begun to write meanwhile"""
    line, bare = _bare(line or ""), _bare(words)
    if not line or line == bare:
        return bool(line)
    if line.startswith(claude_draft.CUT):       # its end: words written after it aren't the message's
        return len(line) > PART and bare.endswith(line[1:])
    return bool(PLACEHOLDER.fullmatch(line) and len(words) >= PLACED or
                re.fullmatch(r"\[Image#\d+\]", line) and PICTURE.fullmatch(words))


def _still(line, words):
    """After Enter: whether what the line has is the message yet, its last word perhaps completed (@file, /command)"""
    last = words.split()[-1]
    start = words[:words.rindex("@") + 1] if "@" in last else "/" if words == last and last[0] == "/" else words
    return _holds(line, words) or _bare(line).startswith(_bare(start))


def _after_enter(at, was):
    """The input line once Enter has changed it from was, or as it is when the time is up. None when something has
    been over it for longer than a screen half drawn takes: what the words started has opened."""
    end, hidden = time.monotonic() + ENTER_WAIT, None
    while True:
        line, now = claude_draft.line(at), time.monotonic()
        hidden = (hidden or now) if line is None else None
        if line not in (None, was) or now > end or hidden and now - hidden > BOX_WAIT:
            return line
        time.sleep(LOOK)


def key(at, name):
    """One key to the session (escape, enter), as its terminal would send it"""
    if claude_draft.kitty(at, "send-key", name) is None:
        raise ValueError("Its terminal didn't answer")


def send(at, text, submit, again=None):
    """text into the input line of the session at (claude_draft.Target), and Enter with submit. ValueError says what
    stopped it, Unsure when that was after the words left; given back as again, the same message goes on from there
    and isn't typed twice. text has no control codes (control.clean): one would end the paste."""
    before = _until(at, lambda line: line is not None, BOX_WAIT)
    if before is None:
        raise ValueError("Its input line isn't showing (a question or a menu may be open): nothing was sent")
    if again and not before:
        if again.entered:
            return                  # the Enter that seemed not to work did
        if again.seen:              # sent from the computer, or cleared there
            raise Unsure(MAYBE, final=True)
    there = bool(again) and _holds(before, text) and (again.seen or not PLACEHOLDER.fullmatch(_bare(before)))
    if submit and before and not there:
        # Enter would send the user's half-written words with these (#3811); without Enter they go on from them
        raise ValueError("Its input line has a draft in it: nothing was sent")
    entered, seen = False, True
    try:
        if not there and claude_draft.kitty(at, "send-text", "--stdin", text=text.join(PASTE)) is None:
            seen = False
            raise ValueError("Its terminal didn't answer")
        if not submit:
            line = before if there else _until(at, lambda line: line not in (None, before), PASTE_WAIT)
            seen = there or line != before
            if line is None or not seen:
                raise ValueError("The words didn't show in its input line")
            return
        time.sleep(SETTLE)
        line = _until(at, lambda now: _holds(now, text), PASTE_WAIT)
        seen = line != ""
        if line is None:            # Enter would answer what came over it
            raise ValueError("Something opened over its input line: look at it on the computer")
        if not _holds(line, text):
            raise ValueError("The words didn't show in its input line" if not line else
                             "Its input line has other words too: Enter wasn't pressed")
        for _ in range(2):
            entered, was = True, line
            key(at, "enter")
            line = _after_enter(at, was)
            if not line or not _still(line, text):      # empty, or the user's next words: it took them
                return
            if line == was:         # it doesn't answer. Else a completion was picked, and that takes a second Enter
                break
        raise ValueError("The words are in its input line, but Enter didn't send them")
    except ValueError as e:
        raise Unsure(str(e), entered, seen) from None
