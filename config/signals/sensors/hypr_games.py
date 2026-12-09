"""game.running from Hyprland's socket2 (Dashboard #3772): whether a game of the Games library runs, for rules like "when
a game starts, turn Game mode on". sensors/hyprland.py feeds it beside the windows' handler; the catalogue entry is in
plugins/games/signals.json.

  game.running (state)  {on, game, id}: the game whose window was used last, or on false with both empty

Which window is a game's is games_running.py's (Games marks a running game the same way): its class, or its process
having been started for the game. Only a window opening or closing can change it, so those events are the only ones
read: SETTLE_S after the first of a burst the windows are read again (hyprctl, which still lists one just closed for a
moment) and the state goes only when it differs. At the start, and when Hyprland restarts, it goes while a game runs,
and as off only when the bus still holds one as on (this sensor's last value, or the bus's own after the sensor
restarted, #4690): a game that ended meanwhile doesn't stay on for a rule's while, and a restart with no game before
or after doesn't fire "when the game stops". Without the Games plugin (the bar's list of plugins) nothing is
read at all, and the library is read again at most every LIBRARY_S, as an install doesn't need telling at once.
"""
import os, sys, time

SCRIPTS = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../hypr/scripts"))
sys.path.insert(0, SCRIPTS)
import games_library, games_running  # noqa: E402

SETTLE_S = 0.5         # s after a window opened or closed before the windows are read
LIBRARY_S = 60.0       # s a read of the library is used for
PLUGINS = os.path.expanduser("~/.cache/nightdrive/plugins")   # the installed plugins that are on, a line each
NONE = ("", "")
STALE = ("?", "?")     # on, as the bus last heard, and not seen running since start(): tick tells which


def games_on(path=PLUGINS):
    try:
        with open(path) as f:
            return "games" in f.read().split()
    except OSError:
        return False


class Games:
    """send(topic, data, kind) sends; clients() gives hyprctl's windows now; library() the games; enabled() whether
    the Games plugin is on; on_bus() whether the bus holds game.running as on (None: it didn't answer). The tests give
    their own."""

    def __init__(self, send, clients, library=None, enabled=None, now=None, proc=games_running.PROC, on_bus=None):
        self.send, self.clients = send, clients
        self.library = library or games_library.all_games
        self.enabled = enabled or games_on
        self.now = now or time.monotonic
        self.proc = proc
        self.on_bus = on_bus or (lambda: False)
        self.games, self.read_at = [], None
        self.current = NONE       # (id, name) as last sent
        self.due_at = None

    def load(self):
        if self.read_at is None or self.now() - self.read_at >= LIBRARY_S:
            self.read_at = self.now()
            try:
                self.games = self.library()
            except (OSError, ValueError):
                self.games = []
        return self.games

    def running(self, clients):
        """(id, name) of the running game whose window was used last, or NONE."""
        if not clients or not self.enabled():
            return NONE
        best, cache = None, {}
        for g in self.load():
            w = games_running.window_of(g, clients, self.proc, cache)
            if w is not None and (best is None or w.get("focusHistoryID", 99) < best[0]):
                best = (w.get("focusHistoryID", 99), g)
        return (best[1]["id"], best[1]["name"]) if best else NONE

    def tell(self, cur):
        self.current = cur
        self.send("game.running", {"on": cur != NONE, "game": cur[1], "id": cur[0]}, "state")

    # --- sensors/hyprland.py's handler interface ---------------------------------------------------------------------

    def start(self, clients, active, workspace, monitor):
        self.due_at = None
        cur = self.running([c for c in clients if c.get("mapped", True)])
        if cur != NONE:
            self.tell(cur)
        elif self.current != NONE or self.on_bus() is True:
            # On before (here, or on the bus from this sensor's last run) and gone now: it ended while no one read.
            # Not sent here: an empty list may be a hyprctl that didn't answer (snapshot), so tick reads the windows
            # at once and sends off only from an answer. A bus that didn't answer sends nothing: an off it never had
            # would fire "when the game stops" with no game (#4690).
            self.current = STALE
            self.due_at = self.now()

    def line(self, raw):
        name = raw.partition(">>")[0]
        if name in ("openwindow", "closewindow") and self.due_at is None and self.enabled():
            self.due_at = self.now() + SETTLE_S

    def due(self):
        return self.due_at

    def tick(self):
        if self.due_at is None or self.now() < self.due_at:
            return
        self.due_at = None
        got = self.clients()
        if got is None:           # hyprctl didn't answer: nothing is known, so nothing changes
            return
        cur = self.running([c for c in got if c.get("mapped", True)])
        if cur != self.current:
            self.tell(cur)
