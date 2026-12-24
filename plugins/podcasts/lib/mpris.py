"""The window's player on the session bus (#5869), as MPRIS: what the media keys (hypr/scripts/media), a headset's buttons
and dictation's pause look for. app/MediaKeys.qml runs it as long as the window is open. On stdin, a JSON line at each
change, null when there is nothing to go on with (no player then, so F8 goes to another):

    {"id": "…", "title": "…", "podcast": "…", "cover": "/…", "secs": 1834.2, "at": 312.4, "playing": true, "moving": true}

moving: false while it waits for its first sound. On stdout, what was asked of it, a line at a time: play, pause, toggle,
next, previous, seek SECONDS (from here), to SECONDS. Next and previous are the window's skips, as they are its buttons.

It ends with the window (stdin's end). Without PyGObject or a session bus there is nothing to be on, and it ends at once.
"""
import json
import os
import sys
import time
from pathlib import Path

PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = ROOT + ".Player"
# A second window (a worktree's Try) is a player of its own: MPRIS's way to name one of many
NAME = ROOT + ".podcasts.instance%d" % os.getpid()
JUMP = 1.5      # s off from where it should be by now: it was moved
XML = """<node>
<interface name="org.mpris.MediaPlayer2">
  <method name="Raise"/><method name="Quit"/>
  <property name="CanQuit" type="b" access="read"/><property name="CanRaise" type="b" access="read"/>
  <property name="HasTrackList" type="b" access="read"/><property name="Identity" type="s" access="read"/>
  <property name="DesktopEntry" type="s" access="read"/>
  <property name="SupportedUriSchemes" type="as" access="read"/><property name="SupportedMimeTypes" type="as" access="read"/>
</interface>
<interface name="org.mpris.MediaPlayer2.Player">
  <method name="Next"/><method name="Previous"/><method name="Pause"/><method name="PlayPause"/><method name="Stop"/>
  <method name="Play"/>
  <method name="Seek"><arg direction="in" name="Offset" type="x"/></method>
  <method name="SetPosition"><arg direction="in" name="TrackId" type="o"/><arg direction="in" name="Position" type="x"/></method>
  <method name="OpenUri"><arg direction="in" name="Uri" type="s"/></method>
  <signal name="Seeked"><arg name="Position" type="x"/></signal>
  <property name="PlaybackStatus" type="s" access="read"/><property name="Metadata" type="a{sv}" access="read"/>
  <property name="Position" type="x" access="read"/><property name="Rate" type="d" access="read"/>
  <property name="MinimumRate" type="d" access="read"/><property name="MaximumRate" type="d" access="read"/>
  <property name="Volume" type="d" access="read"/>
  <property name="CanGoNext" type="b" access="read"/><property name="CanGoPrevious" type="b" access="read"/>
  <property name="CanPlay" type="b" access="read"/><property name="CanPause" type="b" access="read"/>
  <property name="CanSeek" type="b" access="read"/><property name="CanControl" type="b" access="read"/>
</interface>
</node>"""
ASKS = {"Next": "next", "Previous": "previous", "Pause": "pause", "Stop": "pause", "PlayPause": "toggle", "Play": "play"}


def track(ep):
    """An episode's id as a D-Bus path, which takes only letters, digits and _."""
    return "/sh/nightdrive/podcasts/" + ep.encode().hex()


def has_bus():
    """Whether there is a session bus to ask. Without this Gio would start one of its own where there is a DISPLAY."""
    return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")) or Path(os.environ.get("XDG_RUNTIME_DIR") or "/nowhere", "bus").exists()


class Player:
    def __init__(self, Gio, GLib, bus):
        self.Gio, self.GLib, self.bus = Gio, GLib, bus
        self.state, self.since, self.owner = None, 0.0, 0
        self.told = self.values()
        # The older name warns since GLib 2.84, which brought the newer
        put = getattr(bus, "register_object_with_closures2", None) or bus.register_object
        for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
            put(PATH, i, self.called, self.get, None)

    def place(self):
        """How far it is now, in s: the window tells it now and then, and it goes on meanwhile."""
        s = self.state
        at = s["at"] + (time.monotonic() - self.since if s["playing"] and s["moving"] else 0)
        return min(at, s["secs"]) if s["secs"] else at

    def values(self):
        """The Player interface's properties, but for Position, which is asked for and never told."""
        v, s = self.GLib.Variant, self.state
        if not s:
            meta = {}
        else:
            meta = {"mpris:trackid": v("o", track(s["id"])), "xesam:title": v("s", s["title"]),
                    "xesam:artist": v("as", [s["podcast"]]), "xesam:album": v("s", s["podcast"])}
            if s["secs"]:
                meta["mpris:length"] = v("x", int(s["secs"] * 1e6))
            if s["cover"]:
                meta["mpris:artUrl"] = v("s", Path(s["cover"]).as_uri())
        there = v("b", bool(s))
        return {"PlaybackStatus": v("s", "Stopped" if not s else "Playing" if s["playing"] else "Paused"),
                "Metadata": v("a{sv}", meta), "Rate": v("d", 1), "MinimumRate": v("d", 1), "MaximumRate": v("d", 1),
                "Volume": v("d", 1), "CanControl": v("b", True), **dict.fromkeys(("CanGoNext", "CanGoPrevious", "CanPlay", "CanPause", "CanSeek"), there)}

    def get(self, bus, sender, path, interface, name):
        v = self.GLib.Variant
        if interface == PLAYER:
            return v("x", int(self.place() * 1e6) if self.state else 0) if name == "Position" else self.values()[name]
        return {"Identity": v("s", "Podcasts"), "DesktopEntry": v("s", "nightdrive-podcasts"),
                "SupportedUriSchemes": v("as", []), "SupportedMimeTypes": v("as", [])}.get(name, v("b", False))

    def called(self, bus, sender, path, interface, method, args, call):
        args = args.unpack()
        if self.state and method in ASKS:
            say(ASKS[method])
        elif self.state and method == "Seek":
            say("seek %.3f" % (args[0] / 1e6))
        # One for the episode before it came late: MPRIS has it do nothing, as one outside the episode
        elif self.state and method == "SetPosition" and args[0] == track(self.state["id"]) and 0 <= args[1] / 1e6 <= (self.state["secs"] or float("inf")):
            say("to %.3f" % (args[1] / 1e6))
        call.return_value(None)

    def tell(self, interface, signal, value):
        self.bus.emit_signal(None, PATH, interface, signal, value)

    def take(self, state):
        old = self.state
        moved = old and state and old["id"] == state["id"] and abs(state["at"] - self.place()) > JUMP
        self.state, self.since = state, time.monotonic()
        now = {k: v for k, v in self.values().items() if not v.equal(self.told[k])}
        # playerctld takes any word from a player for its being the last used, the one F8 plays. So what changes while this
        # one is paused (a cover came, another device moved on) is told once it plays; who asks gets it at once
        quiet = "PlaybackStatus" not in now and not (state and state["playing"])
        if now and not quiet:
            self.told.update(now)
            self.tell("org.freedesktop.DBus.Properties", "PropertiesChanged", self.GLib.Variant("(sa{sv}as)", (PLAYER, now, [])))
        if moved and not quiet:
            self.tell(PLAYER, "Seeked", self.GLib.Variant("(x)", (int(state["at"] * 1e6),)))
        # On the bus once there is something to say
        if state and not self.owner:
            self.owner = self.Gio.bus_own_name_on_connection(self.bus, NAME, self.Gio.BusNameOwnerFlags.NONE, None, None)
        elif not state and self.owner:
            self.Gio.bus_unown_name(self.owner)
            self.owner = 0


def say(line):
    print(line, flush=True)


def main():
    if not has_bus():
        return
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except Exception:       # no PyGObject, no bus there: GLib.Error can't be named before gi loads
        return
    bus.set_exit_on_close(False)
    player, loop = Player(Gio, GLib, bus), GLib.MainLoop()
    bus.connect("closed", lambda *_: loop.quit())
    rest = b""

    def read(fd, why):
        nonlocal rest
        data = os.read(fd, 65536)
        if not data:
            loop.quit()
            return False
        *lines, rest = (rest + data).split(b"\n")
        for line in lines:
            player.take(json.loads(line))
        return True
    GLib.io_add_watch(sys.stdin.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, read)
    loop.run()


if __name__ == "__main__":
    main()
