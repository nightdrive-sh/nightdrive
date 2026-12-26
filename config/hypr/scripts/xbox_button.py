"""The controller's Xbox button for gamepad-home (#5946): a press or a hold, what each does, and Steam's own answer to it.

The choices are Controllers' (plugins/controllers: what it gives the Xbox button and the button held), whether that is
installed or not, so there is one of each: Settings › System shows and changes them too (prefs/XboxButtonPrefs.qml). An
action only Controllers can do (the Launcher, whose moves come from it) is here the button's own to start with.

Steam in the background opens Big Picture by itself as the button is let go after a press, whatever its setting "Guide
button focuses Steam" says. Where that wasn't asked for, full-screen.lua keeps the window out of sight, and it is closed here."""
import time

import games_big_picture
import games_library
import games_check_steam as steamlog
import ndsettings
from testwin_shot import locked

GAMES, BIG_PICTURE, NOTHING = "desktop.games", "desktop.bigpicture", ""
PRESS, HELD = "xbox.guide", "xbox.hold"     # controllers.json's keys
OWN = {PRESS: GAMES, HELD: BIG_PICTURE}
HOLD = 0.7          # s; Controllers' pad.py takes it from here
DEBOUNCE = 0.35     # s: one press may come as both BTN_MODE and KEY_HOMEPAGE, or from Steam's virtual pad too
STEAMS_OWN = 3.0    # s after the button is let go in which a Big Picture is Steam's own doing
LOOK = 0.2          # s between looks for it


def choice(key):
    action = ndsettings.read("controllers").get(key, OWN[key])
    return action if action in (GAMES, BIG_PICTURE, NOTHING) else OWN[key]


class Button:
    def __init__(self, act):
        """act(action): does it on the desktop -> whether Big Picture was asked for"""
        self.act = act
        self.pressed = None         # (device, key) while it is down
        self.at, self.front, self.ours, self.last = 0.0, "", False, -DEBOUNCE      # last: when it last went down or up
        self.done = self.wanted = False     # done: the hold is; wanted: a Big Picture that opens now is the user's
        self.watch = None           # (until, next look)

    def down(self, dev, key, games_open=False):
        now = time.monotonic()
        if self.pressed or now - self.last < DEBOUNCE:
            return
        self.pressed, self.at, self.last, self.done, self.wanted = (dev, key), now, now, False, False
        self.ours = games_open
        # As it goes down, before Steam answers it. With Games open the controller is ours, over whatever is behind
        self.front = "" if games_open else games_big_picture.front()

    def up(self, dev, key):
        if self.pressed != (dev, key):
            return
        self.pressed, self.last = None, time.monotonic()
        if self.done:
            if not self.wanted:
                self.refuse()
        elif not self.front and (self.ours or not games_library.steam_game_running()) :
            if locked():
                return self.refuse()
            action = choice(PRESS)
            if action != BIG_PICTURE:
                self.refuse()       # first: Steam may be the faster one
            self.act(action)

    def lost(self, dev):
        if self.pressed and self.pressed[0] is dev:
            self.pressed = None

    def hold(self):
        self.done = True
        if locked():
            return
        if self.front == "big-picture":
            try:
                games_big_picture.off()
            except (OSError, RuntimeError):         # a Steam without its command (a Flatpak's): left open
                games_big_picture.leave()
        elif self.front == "game":
            games_big_picture.leave()
        else:
            self.wanted = self.act(choice(HELD))

    def refuse(self):
        if not steamlog.steam_runs():
            return
        games_big_picture.refuse(STEAMS_OWN)
        now = time.monotonic()
        self.watch = (now + STEAMS_OWN + 1, now + LOOK)

    def tick(self):
        now = time.monotonic()
        if self.pressed and not self.done and now >= self.at + HOLD:
            self.hold()
        if self.watch and now >= self.watch[1]:
            until, big = self.watch[0], games_big_picture.hidden()
            self.watch = (until, now + LOOK) if now < until and not big else None
            if big:
                try:
                    games_big_picture.off([big])
                except (OSError, RuntimeError):     # can't be closed: better seen than running out of sight
                    games_big_picture.allow()

    def due(self):
        """When tick() has something to do, None for never"""
        due = ([self.at + HOLD] if self.pressed and not self.done else []) + ([self.watch[1]] if self.watch else [])
        return min(due, default=None)
