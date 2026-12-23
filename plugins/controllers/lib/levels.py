"""What a knob sets: a volume, a display's brightness, a light's. Each level reads and writes a percent.

A knob on a Launchkey stands where it was left, not where the volume is, so a level isn't set to the knob's place: the
volume would jump to full at a touch. takeover() moves it the knob's way instead, by the share of the way left that the
knob turned: it goes up as the knob does, never jumps, and meets the knob at either end.

The commands take tens of milliseconds and a turn sends a message each few, so each knob has a thread of its own that
takes the knob's latest place when it is free (Knob).
"""
import json
import os
import subprocess
import sys
import threading
import time

FULL = 127             # a knob's own steps
AGAIN = 1.5            # s of rest after which the level is read again: something else may have changed it
SCRIPTS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/hypr/scripts")
BIN = os.path.expanduser("~/.local/bin")
SINK = "@DEFAULT_AUDIO_SINK@"
# What records the microphone with no call: the sound system's own parts and Nightdrive's meters (config/signals/sensors/pw_users.py)
NO_CALL = ("pipewire", "wireplumber", "easyeffects", "quickshell", "qs", "pw-record", "voxtype")


def run(argv, timeout=10):
    """A command's stdout, or None when it failed (said in the journal)"""
    try:
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"controllers: {argv[0]}: {e}", file=sys.stderr, flush=True)
        return None
    if r.returncode:
        print(f"controllers: {' '.join(argv[:3])}: {(r.stderr or r.stdout).strip()[-200:]}", file=sys.stderr, flush=True)
        return None
    return r.stdout


def takeover(level, last, pos):
    """The level (0-100) after the knob went from last to pos (0-127)"""
    if pos > last:
        return level + (100 - level) * (pos - last) / (FULL - last)
    return level * pos / last if pos < last else level


class System:
    """The default output's, set by the volume keys' own script: turned up it isn't muted, at 0 it is"""
    pause = 0
    command = os.path.join(SCRIPTS, "volume")

    def read(self):
        words = (run(["wpctl", "get-volume", SINK]) or "").split()
        return float(words[1]) * 100 if len(words) > 1 else None

    def write(self, pct):
        run([self.command, str(pct)])


def listed(kind):
    try:
        got = json.loads(run(["pactl", "-f", "json", "list", kind]) or "[]")
    except ValueError:
        return []
    return [s for s in got if isinstance(s, dict)] if isinstance(got, list) else []


def who(stream):
    p = stream.get("properties") or {}
    return {str(p[k]).lower() for k in ("application.name", "application.process.binary") if p.get(k)}


def deck_streams(outputs, inputs):
    """Its player's, "PipeWire ALSA [deck]" as PipeWire names a program that plays through ALSA"""
    return [s for s in outputs if any(n == "deck" or n.endswith("[deck]") for n in who(s))]


def call_streams(outputs, inputs):
    """What an app that records the microphone now plays: the call"""
    calling = set()
    for s in inputs():
        names = who(s)
        if names and not s.get("corked") and not names & set(NO_CALL) \
                and (s.get("properties") or {}).get("stream.monitor") != "true":
            calling |= names
    return [s for s in outputs if who(s) & calling]


class Streams:
    """An app's own volume, over the system's: its streams found at each turn's start. None playing, nothing to turn"""
    pause = 0

    def __init__(self, pick):
        self.pick, self.ids = pick, []

    def read(self):
        found = self.pick(listed("sink-inputs"), lambda: listed("source-outputs"))
        self.ids = [s["index"] for s in found if isinstance(s.get("index"), int)]
        for s in found:
            for ch in (s.get("volume") or {}).values():
                try:
                    return min(100.0, float(str(ch["value_percent"]).rstrip("%")))
                except (KeyError, TypeError, ValueError):
                    pass
        return None

    def write(self, pct):
        for i in self.ids:
            run(["pactl", "set-sink-input-volume", str(i), f"{pct}%"])


class Builtin:
    """The laptop's own display, never to 0: that turns it off (config/hypr/scripts/brightness)"""
    pause = 0
    command = [os.path.join(SCRIPTS, "brightness"), "screen"]

    def read(self):
        try:
            return float(json.loads(run(self.command) or "{}")["brightness"])
        except (ValueError, KeyError, TypeError):
            return None

    def write(self, pct):
        run(self.command + [str(max(1, pct))])


class Light:
    """A Home Assistant light's brightness, through the plugin's command; known: what the pads' watcher has of it"""
    pause = 0.15        # s between two: a light takes its time, and a home's radio shouldn't be flooded
    command = os.path.join(BIN, "home-assistant")

    def __init__(self, entity, known=lambda entity: None):
        self.entity, self.known = entity, known

    def read(self):
        have = self.known(self.entity)
        if have is not None:
            return have
        try:
            return float(json.loads(run([self.command, "brightness", self.entity, "0", "--before"]) or "{}")["was_brightness"])
        except (ValueError, KeyError, TypeError):
            return None

    def write(self, pct):
        run([self.command, "brightness", self.entity, str(pct)])


def level(kind, target, known):
    return {"volume.system": System, "volume.deck": lambda: Streams(deck_streams),
            "volume.call": lambda: Streams(call_streams), "brightness.builtin": Builtin,
            "ha.dim": lambda: Light(target, known)}[kind]()


OWN = ("volume.system", "volume.deck", "volume.call", "brightness.builtin")      # this computer's: read without a target


def now():
    """{action: percent} of this computer's own levels, without what has none (nothing plays, no built-in display)"""
    return {k: round(v) for k in OWN for v in [level(k, "", None).read()] if v is not None}


class Turner:
    """A knob's place turned into its level; the thread's work without the thread"""

    def __init__(self, level):
        self.level = level
        self.last = self.value = None     # where the knob was, and the level then
        self.at = 0.0

    def turn(self, pos, now):
        """The knob is at pos (0-127). The first place after it was taken tells only where it stands"""
        last, self.last = self.last, pos
        if last is None or last == pos:
            return
        if self.value is None or now - self.at > AGAIN:
            have = self.level.read()
            # The same percent as was set: the finer value is kept, so slow turns add up
            if have is None or self.value is None or abs(have - self.value) > 1:
                self.value = have
        self.at = now
        if self.value is None:
            return
        before, self.value = round(self.value), takeover(self.value, last, pos)
        if round(self.value) != before:
            self.level.write(round(self.value))


class Knob(threading.Thread):
    def __init__(self, level):
        super().__init__(daemon=True)
        self.turner, self.cond, self.pos, self.over = Turner(level), threading.Condition(), None, False
        self.done = lambda: None        # called after each turn's level is set, from this thread
        self.start()

    @property
    def value(self):
        """The level as this knob last set it, 0-100; None before the first turn"""
        v = self.turner.value
        return None if v is None else round(v)

    def turn(self, pos):
        with self.cond:
            # Where it stood before the first turn is needed even when the thread is slow to take it
            if self.turner.last is None and self.pos is None:
                self.turner.last = pos
            else:
                self.pos = pos
                self.cond.notify()

    def stop(self):
        with self.cond:
            self.over = True
            self.cond.notify()

    def run(self):
        while True:
            with self.cond:
                self.cond.wait_for(lambda: self.over or self.pos is not None)
                if self.over:
                    return
                pos, self.pos = self.pos, None
            try:
                self.turner.turn(pos, time.monotonic())
            except Exception as e:      # a surprise in one level mustn't end the knob for good
                print(f"controllers: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            self.done()
            time.sleep(self.turner.level.pause)
