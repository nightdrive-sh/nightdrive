#!/usr/bin/python3
"""nightdrive connect's window (#5059): another computer's screen, scaled to fit the window, over a Unix socket.

  view.py SOCKET [--title TEXT]

A native Wayland window (GTK 3 and gtk-vnc, Fedora's gtk-vnc2), not TigerVNC's X11 one, for two reasons:
- it scales: a 4K screen fits the window (its shape kept, black around it: gtk-vnc's own), where TigerVNC showed
  scroll bars;
- while it has the keyboard, the ⌘ keys this desktop binds go to the other computer, as over a VM's window: it asks
  for Wayland's keyboard-shortcuts-inhibit (GTK 3 makes that request for a keyboard grab), which Hyprland applies
  whenever this window is focused. Hyprland's binds marked dont_inhibit stay here (⌘ + a number or an arrow, ⌘⇧F
  full screen, ⌘⇧T float), so the way out is the same keys as from a VM. An X11 window can't do this: Hyprland has
  no xwayland-keyboard-grab.

The clipboard goes both ways as text. The other computer's screen keeps its own size (no resize to the window).

Exit 0: the user closed the window. 2: the other side closed the connection (lib.py then reads why from far.py).
1: an error, its one line on stderr.
"""
import argparse
import os
import socket
import sys
import time

import gi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipsync import ClipSync  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")   # not implied by Gtk: unpinned, Gdk 4 loads and GtkVnc then fails
gi.require_version("GtkVnc", "2.0")
from gi.repository import Gdk, GLib, Gtk, GtkVnc  # noqa: E402

APP_ID = "nightdrive-connect"   # the Wayland app_id: a window rule can know it
REGRAB = 1.0                    # s at least between two keyboard grabs (inhibit())
FIT = 0.85                      # of the screen here, for the window's first size when it floats


class View:
    def __init__(self, path, title):
        self.code = 0
        self.closing = False
        self.up = False           # the screen came: an end after it is the far side's, not a failure here
        self.error = ""           # gtk-vnc's error, said when it disconnects
        self.sync = ClipSync()    # which local texts go to the other computer, and when
        self.win = Gtk.Window(title=title)
        self.win.set_default_size(1280, 720)
        self.win.connect("delete-event", self.closed)
        d = self.display = GtkVnc.Display()
        d.set_scaling(True)
        d.set_keep_aspect_ratio(True)
        d.set_smoothing(True)
        d.set_allow_resize(False)
        d.set_pointer_grab(False)   # wayvnc's pointer is absolute: nothing to hold
        # gtk-vnc's own keyboard grab comes only with the pointer entering it, and goes when the pointer leaves: a
        # window focused by keys (⌘ + an arrow) would get none. Ours (inhibit()) is asked on the first focus instead.
        d.set_keyboard_grab(False)
        # Its grab sequence (Ctrl+Alt by default) would take the pointer, which we never want, and eat those keys
        d.set_grab_keys(GtkVnc.GrabSequence.new([Gdk.KEY_Pause, Gdk.KEY_Scroll_Lock, Gdk.KEY_Sys_Req]))
        d.connect("vnc-initialized", self.initialized)
        d.connect("vnc-disconnected", self.disconnected)
        d.connect("vnc-error", lambda _d, msg: self.fail(msg))
        d.connect("vnc-auth-failure", lambda _d, msg: self.fail(f"it asked for a password ({msg})"))
        d.connect("vnc-auth-unsupported", lambda *_: self.fail("it wants a way of logging in this viewer doesn't have"))
        d.connect("vnc-server-cut-text", self.server_text)
        self.clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.clip.connect("owner-change", self.local_text)
        self.grabbed = False      # our keyboard grab stands: asked once, again only if GTK says it broke
        self.grab_at = -REGRAB
        self.win.connect("focus-in-event", self.inhibit)
        self.win.connect("grab-broken-event", self.broken)
        self.win.add(d)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.sock.connect(path)
        except OSError as e:
            raise SystemExit(f"Can't reach the screen's socket: {e.strerror}") from None
        d.open_fd(self.sock.fileno())
        self.win.show_all()
        d.grab_focus()

    def initialized(self, d):
        """First size: the screen's shape, as large as fits here (a tile ignores it; a floating window keeps it)."""
        self.up = True
        self.sync.ready()
        self.clip.request_text(self.send_text)   # what is copied here already, now that it can go
        w, h = d.get_width(), d.get_height()
        mon = self.win.get_display().get_monitor_at_window(self.win.get_window()) if self.win.get_window() else None
        if mon and w and h:
            area = mon.get_workarea()
            k = min(area.width * FIT / w, area.height * FIT / h, 1.0)
            self.win.resize(max(320, int(w * k)), max(200, int(h * k)))

    def inhibit(self, *_):
        """A keyboard grab, which GTK 3 on Wayland turns into a shortcuts inhibitor on this window. The compositor
        applies it only while the window has the keyboard, so it is never released here, and asked only once: a grab
        sends a focus-in of its own, and asking on each one spun the window at full CPU, "not responding" (#5059)."""
        # A grab broken and asked again at most every REGRAB s: even a broken one can never spin it
        if not self.grabbed and time.monotonic() - self.grab_at > REGRAB:
            self.grabbed = True
            self.grab_at = time.monotonic()
            GLib.idle_add(self.grab)   # out of the focus event's dispatch, where the grab's own events come
        return False

    def grab(self):
        gw = self.win.get_window()
        seat = gw.get_display().get_default_seat() if gw else None
        if seat:
            seat.grab(gw, Gdk.SeatCapabilities.KEYBOARD, False, None, None, None, None)
        return False

    def broken(self, *_):
        self.grabbed = False   # the next real focus asks again
        return False

    def closed(self, *_):
        self.closing = True
        self.display.close()
        Gtk.main_quit()
        return True

    def disconnected(self, _d):
        if self.closing:
            return
        # gtk-vnc calls an end of stream an error too ("Server closed the connection"): once the screen was up, it is
        # the other side ending, whose reason lib.py gets from far.py
        if self.up:
            self.code = 2
            # its own line, which lib.py adds to "HOST closed the connection": a protocol error here ends it too
            print(self.error or "no reason", file=sys.stderr, flush=True)
        else:
            self.code = 1
            print(f"The screen couldn't be shown: {self.error or 'the connection closed'}", file=sys.stderr, flush=True)
        Gtk.main_quit()

    def fail(self, msg):
        self.error = self.error or msg

    def server_text(self, _d, text):
        self.sync.from_server(text)
        self.clip.set_text(text, -1)

    def local_text(self, clip, _event):
        # Read when it changes, not polled: a copy here reaches the other computer at once, as with TigerVNC
        clip.request_text(self.send_text)

    def send_text(self, _clip, text):
        text = self.sync.to_send(text)
        if text and self.display.is_open():
            self.display.client_cut_text(text)


def main(argv):
    p = argparse.ArgumentParser(prog="view.py")
    p.add_argument("socket")
    p.add_argument("--title", default="Screen")
    a = p.parse_args(argv)
    GLib.set_prgname(APP_ID)
    Gtk.Window.set_default_icon_name("video-display")
    if not Gtk.init_check(None)[0]:
        print("No desktop to open a window on (WAYLAND_DISPLAY)", file=sys.stderr)
        return 1
    view = View(os.path.abspath(a.socket), a.title)
    Gtk.main()
    return view.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
