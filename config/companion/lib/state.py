"""The companion's state (server.py): one thread looks at the desktop every POLL seconds while a page watches and
keeps what it found as one JSON text, which each page's event stream gets when it changes (protocol.md › State). Each
part's own module has its look; this file gathers them, wakes when a request changed something, and sleeps while no
page watches, but for the Hub's snapshot (snapshot.py).
"""
import json
import os
import socket
import subprocess
import tempfile
import threading
import time

import ask
import ask_demo
import calendarcopy
import cards
import calendarview
import calendarview_demo
import control
import deckapi
import devices
import front
import forgeview
import homeorder
import inbox
import mapsview
import mapsview_demo
import mic
import noteview
import noteview_demo
import podcastsview_demo
import namedpics
import netstate
import pictures
import placesapi
import presence
import push
import regional
import remindapi
import sends
import sessions
import sessionsignals
import sleepwatch
import snapshot
import studiolive
import studiolive_demo
import studioview
import taskruns
import todayview
import todayview_demo
import vncshare
try:
    import taskview
    import taskview_demo
    import tasklive
except ImportError:     # a copy of Companion without the repo's Tasks beside it (the app's simulator tests)
    taskview = taskview_demo = tasklive = None

POLL = 1.5          # seconds between looks at the desktop
USAGE_EVERY = 60    # seconds between asks for the plan's usage (claude-usage caches it for two minutes itself)
SLEEP_LOOK = 2      # seconds the snapshot before shutdown waits for a fresh look, before it writes the last one
SAVE_LOOK = 0.8     # the same before sleep, whose waits are short: Sleep's own 1.5 s in all (hypr/scripts/power SAVE_S)
SAVE_WRITE = 1.5    # seconds a write before sleep may wait for the Hub (one takes ~0.1 s)
SAVED_FOR = 15      # seconds after a save that a sleep needs no other: Sleep's save, then logind's word of that sleep
THEME = os.path.expanduser("~/.cache/nightdrive/theme.json")
USAGE = os.path.expanduser("~/.config/topbar/scripts/claude-usage")
# The installed plugins that are on, a line each (`nightdrive plugins installed` writes it): the home draws a tile only
# for an app the computer has (web/home.js, #4282). Only these are told, not the whole list.
PLUGINS = os.path.expanduser("~/.cache/nightdrive/plugins")
TILE_PLUGINS = ("calendar", "deck", "studio", "reader", "forge", "recorder", "podcasts", "maps", "today")
DEMO_USAGE = [{"account": "default", "windows": [{"key": "session", "percent": 62}, {"key": "weekly", "percent": 31}]},
              {"account": "work", "windows": [{"key": "session", "percent": 8}, {"key": "weekly", "percent": 74}]}]


class State:
    def __init__(self, demo):
        self.demo = demo
        self.sessions = sessions.Demo() if demo else sessions.Sessions()
        self.presence = presence.Demo() if demo else presence.Presence()
        self.presence_file = None if demo else presence.StateFile()   # for claude-notify (#3065); not the demo's
        self.inbox = inbox.Demo() if demo else inbox.Inbox()
        # The Tasks view's (web/tasks.js), from Tasks' files or the demo's own
        self.taskview = None if taskview is None else taskview_demo.Demo() if demo else taskview.Computer()
        # task(n), mark(n, done): a task's Done from the page; the demo's changes its view (an added card's, #4484)
        self.tasks = taskruns.Demo(self.taskview) if demo else taskruns
        # and what only this computer knows of them: sessions, runs, branches to land (tasklive.py, #4198)
        self.tasklive = None if taskview is None else (tasklive.Demo if demo else tasklive.Live)(self.taskview)
        # The Podcasts view's made-up ones; None: the computer's own, asked for each time (podcastsview.py, #5741)
        self.podcasts = podcastsview_demo.Demo() if demo else None
        # The Maps view's own places, through Maps' command or the demo's made-up ones (mapsview.py, #6020)
        self.maps = mapsview_demo.Demo() if demo else mapsview.Computer()
        # The Notes view's (web/notes.js, #4074), from ~/Notes or the demo's own, through the `notes` command
        self.noteview = noteview_demo.Demo() if demo else noteview.Computer()
        # Today's events for the home's Today tile (#4284), through the `calendar` command or the demo's own
        self.calendarview = calendarview_demo.Demo() if demo else calendarview.Computer(PLUGINS)
        # The Today view's review of the day, as the desktop's window has it (todayview.py, #6026)
        self.todayview = (todayview_demo.Demo(self.taskview, self.tasklive, self.inbox, self.sessions) if demo
                          else todayview.Computer(PLUGINS))
        self.wake = threading.Event()
        # Settings › Region's clock, so the page writes 13:00 or 1:00 PM as the desktop does (#4340)
        self.region = regional.Region()
        # Deck: what it plays for the Now playing tile (#4287), and the Deck view's library, search, queue and speaker
        # (#3186), each asked again when Deck says it changed (deckapi.py)
        self.deck = deckapi.Deck(demo, PLUGINS, self.wake.set)
        # Forge's print for the home's card and its status page (#5499), through `nightforge` in a thread of its own
        self.forge = forgeview.Demo() if demo else forgeview.Computer()
        self.forge.changed = self.wake.set
        # Studio's control surface on an iPad (#5726): its window's socket, or the demo's made-up song
        self.studiolive = studiolive_demo.Demo() if demo else studiolive.Live()
        # The order the home's tiles were put in, for each kind of device (#5945)
        self.home = homeorder.Demo() if demo else homeorder.Order()
        self.cond = threading.Condition()
        self.mic = mic.Mic(self.cond)     # the app as the computer's microphone (mic.py)
        self.devices = None if demo else devices.Devices()  # which devices have it open, on the signal bus (devices.py)
        # what a device has in front, asked before a push of it (front.py, #6092); the demo pushes nothing
        self.front = None if demo else front.Front(self.cond, self.devices.open)
        self.network = netstate.Network()       # NetworkManager's word of it, followed in sleepwatch.py's thread
        self.network.on_back = self._network_back
        # the sessions on the Hub, for the app (snapshot.py)
        self.snapshot = None if demo else snapshot.Writer(pressing=snapshot.pressing, gone=self._offline)
        self.saved_at = None                    # when save() last got the snapshot to the Hub (_awake_or_not)
        # and today's events, for the app's Today tile with the computer off (calendarcopy.py, #4285)
        self.calendarcopy = None if demo else calendarcopy.Copy(self.calendarview, gone=self._offline)
        self.push = None if demo else push.Store()     # the phone's push subscriptions (push.py, #4361)
        self.places = placesapi.Demo() if demo else placesapi.Places()   # a phone's arrivals and leavings (#5790)
        self.remind = remindapi.Demo() if demo else remindapi.Remind()  # a reminder's Done and Later from the phone (#4498)
        self.vnc = vncshare.Demo() if demo else vncshare.Share()    # the screen for the app's Desktop view (#4362)
        self.ask = ask_demo.Demo() if demo else ask.Ask()     # Ask Claude, the desktop's conversation (ask.py, #4397)
        # Nightdrive's confirmation cards on the phone while you are away (cards.py, #4398); server.py gives it the
        # push and its socket. The demo's Ask Claude offers one for a request about a mail
        self.cards = cards.Demo(self.wake.set) if demo else cards.Cards(self.presence.look, self._reachable, self.wake.set)
        if demo:
            self.ask.card = self.cards.offer
        # A message's pictures (pictures.py, #4793): the demo's in a folder of its own, never Tasks'
        self.pictures = (pictures.Pictures(self.sessions, tempfile.mkdtemp(prefix="companion-pictures-"), tasks="")
                         if demo else pictures.Pictures(self.sessions))
        self.ask.pictures = self.pictures
        # The pictures Claude names in a conversation, by its own words alone (namedpics.py, #6024), and
        # those sent with your messages (#6091)
        self.named = self.ask.named = namedpics.Named(self._lines)
        self.sends = sends.Sends()
        self.actions = control.DEMO_CONFIG if demo else control.CONFIG
        self.json = "{}"
        self.version = 0
        self.usage = DEMO_USAGE if demo else []
        self.usage_at = 0
        self.watchers = 0          # pages with the event stream open: with none, no looks at all
        self.built = 0.0           # when the last look finished

    def _lines(self, where):
        """The lines of a conversation that may have pictures, WHERE as namedpics.py has it; ValueError when there is none"""
        kind, _, what = where.partition(":")
        if kind == "ask":
            return self.ask.said(what)
        if kind == "session":
            lines, asks = self.sessions.log(self.sessions.window(what)), self.sessions.question(what)
            return lines + [{"role": "assistant", "kind": "text", "text": q["question"]} for q in (asks or {}).get("questions", [])]
        if kind not in ("task", "pm"):
            raise ValueError("No such conversation")
        got = self.tasks.task_thread(what) if kind == "task" else self.tasks.pm_thread(what)
        return got["thread"]

    def _theme(self):
        try:
            with open(THEME) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _usage(self):
        if self.demo or time.time() - self.usage_at < USAGE_EVERY:
            return self.usage
        self.usage_at = time.time()
        try:
            # every account's, as the Claude menu shows them: [{account, windows: [{key, percent, resetsAt}]}]
            got = json.loads(subprocess.run([USAGE, "--all"], capture_output=True, timeout=20).stdout or "[]")
            self.usage = got if isinstance(got, list) else [got]
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        return self.usage

    def _plugins(self):
        if self.demo:
            return list(TILE_PLUGINS)
        try:
            with open(PLUGINS) as f:
                on = {line.strip() for line in f}
        except OSError:
            return []
        # Studio's songs come from the Hub's folder: a computer without Studio shows them too once the Hub brought it
        if studioview.root().is_dir():
            on.add("studio")
        return [p for p in TILE_PLUGINS if p in on]

    def build(self):
        built = {"host": socket.gethostname().split(".")[0], "demo": self.demo, "theme": self._theme(),
                "usage": self._usage(), "sessions": self.named.sessions(self.sessions.look()), "active": self.sessions.active,
                # false until the sessions could be read once: none in the list then doesn't mean none run (#5954)
                "sessionsKnown": self.sessions.known,
                # away from the computer (locked, idle, or as set on the page): a tile's tap opens its view there
                "presence": self.presence.look(),
                # Nightdrive Inbox's unread count, and a stamp: the page reads the list again when it changes (inbox.py)
                "inbox": self.inbox.state(),
                # which of the home's tiles' apps the computer has (calendar, today, deck, studio, reader, forge, recorder, podcasts, maps)
                "plugins": self._plugins(),
                # the home's tiles' order and sizes: {phone: [ids], pad: [ids], sizes: {phone: {id: size}}} (homeorder.py)
                "home": self.home.state(),
                # Settings › Region: {name, time}, the clock's pattern the page writes times with (web/region.js)
                "region": self.region.state(),
                # the lid is closed: the dictation key wants the app's microphone (mic.py), and the app keeps awake
                "mic": {"wanted": not self.demo and mic.lid_closed()},
                # Ask Claude's latest conversation: its tile, and the view reads its events again as `size` grows
                "ask": self.ask.state(),
                # the confirmation cards waiting for the phone's Allow or Deny, without their text (cards.py)
                "cards": self.cards.state(),
                "actions": control.public_actions(self.actions), "web": self.web()}
        deck = self.deck.view.state()    # none without the Deck plugin
        if deck is not None:
            built["deck"] = deck
        if "maps" in built["plugins"]:
            built["maps"] = self.maps.stamp()       # the places may have changed: the page asks for them again (#6020)
        forge = self.forge.state()      # only while there is a print: printing, done on the bed or waiting (#5499)
        if forge is not None:
            built["forge"] = forge
        return built

    def loop(self):
        while True:
            if self.watchers:
                try:
                    built = self.build()
                    text = json.dumps(built, ensure_ascii=False)
                    if self.presence_file:
                        self.presence_file.write(built["presence"])
                    self._offer(built["sessions"])
                except Exception as e:   # a look that failed keeps the last state; the next one tries again
                    print("companion: look failed:", e, flush=True)
                    text = self.json
                with self.cond:
                    if text != self.json:
                        self.json, self.version = text, self.version + 1
                    self.built = time.time()
                    self.cond.notify_all()
            else:
                if self.presence_file:
                    self.presence_file.remove()     # nobody looks now: the hook goes by the window, as without Companion
                if self._snapshots():
                    try:
                        self._offer(self.sessions.look())
                    except Exception as e:
                        print("companion: look failed:", e, flush=True)
                    with self.cond:
                        self.built = time.time()
                        self.cond.notify_all()
            # Nobody watching: no looks until a page opens the stream, but for the Hub's snapshot once a minute. A look
            # runs claude-sessions, ~0.3 s of CPU: every POLL seconds all day, a fifth of a core on a laptop's battery
            # for a page nobody had open.
            self.wake.wait(POLL if self.watchers else snapshot.MIN_GAP if self._snapshots() else None)
            self.wake.clear()

    def _reachable(self):
        """A phone can see a card now: a page has the stream open, or a device takes the app's notifications"""
        return self.watchers > 0 or bool(self.push and self.push.read())

    def _snapshots(self):
        """A Hub is joined: the sessions go there (snapshot.py)"""
        return bool(self.snapshot) and self.snapshot.joined()

    def _offer(self, found):
        # a look without Hyprland's answer (it went first at logout) would write every window's session as ended
        if self.snapshot and not self.sessions.blind:
            self.snapshot.offer(found)

    def watch_sleep(self):
        """The Hub's copies kept close to now, and written before a sleep or shutdown (server.py starts it, and
        sleepsave.py once it has its port)"""
        self.calendarcopy.start()
        sessionsignals.start(self._session_changed)
        sleepwatch.start(self.before_sleep, self._snapshots, self.network)

    def _offline(self):
        return self.network.gone

    def _network_back(self):
        for w in (self.snapshot, self.calendarcopy and self.calendarcopy.writer):
            if w:
                w.back()

    def _session_changed(self):
        if not self.watchers:       # with a page open the next look is at most POLL away
            self.wake.set()

    def before_sleep(self, sleep=True):
        """sleepwatch.py: a look now, and the snapshot written with it, while logind waits; sleep: False at shutdown"""
        if not sleep:
            self._write_now(SLEEP_LOOK, None)
        elif self.saved_at is None or _awake_or_not() - self.saved_at > SAVED_FOR:
            self.save()

    def save(self):
        """The snapshot written now, before a sleep (sleepsave.py): "saved", or why not. It answers at once when it
        can't get there: no Hub, no network, or a Hub that didn't answer a moment ago"""
        if not self._snapshots():
            return "no hub"
        if self.network.gone:
            return "no network"
        if self.snapshot.failing():
            return "no answer from the hub"
        if not self._write_now(SAVE_LOOK, SAVE_WRITE):
            return "not saved"
        self.saved_at = _awake_or_not()
        return "saved"

    def _write_now(self, look, timeout):
        """A look, waited for `look` seconds, and it and the calendar written; True when the sessions were"""
        came = time.time()
        # the calendar's at once beside it: both within the same few seconds
        cal = threading.Thread(target=self.calendarcopy.flush, kwargs={"timeout": timeout}, daemon=True) if self.calendarcopy else None
        if cal:
            cal.start()
        self.wake.set()
        with self.cond:
            self.cond.wait_for(lambda: self.built >= came, timeout=look)
        written = self.snapshot.flush(timeout)
        if cal:
            cal.join(snapshot.TIMEOUT if timeout is None else timeout)
        return written

    def web(self):
        """The page's files' stamp (server.py's State: webfiles.py), "" here"""
        return ""

    def watch(self, delta):
        """A page opened (1) or closed (-1) the event stream; the loop wakes either way, a new page gets a look at once."""
        with self.cond:
            self.watchers += delta
        self.wake.set()


def _awake_or_not():
    """Seconds on a clock that runs through a sleep too, and isn't set"""
    return time.clock_gettime(time.CLOCK_BOOTTIME)
