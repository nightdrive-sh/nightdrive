#!/usr/bin/python3
"""nightdrive connect's window (#5059): another computer's screen over a Unix socket.

  view.py SOCKET [--title TEXT] [--scale auto|fit|N] [--far-scale N] [--name HOST] [--own WxH@SCALE]

--scale: how large (scale.py; auto: its apps as large as this computer's), changed in the window and then remembered
for HOST (zoomview.py: panned at the window's edges, its bar at the top edge's middle). --far-scale: the other screen's.

A native Wayland window (GTK 3 and gtk-vnc, Fedora's gtk-vnc2), not TigerVNC's X11 one, for two reasons:
- it scales: the other computer's apps as large as this one's (#5065), or a 4K screen fit to the window, where
  TigerVNC showed it pixel for pixel;
- while the pointer is over it (and it has the keyboard), the ⌘ keys this desktop binds go to the other computer, as
  over a VM's window: it asks for Wayland's keyboard-shortcuts-inhibit (GTK 3 makes that request for a keyboard grab)
  as the pointer comes in, and drops it as the pointer leaves, so moving it away (the bar, another window) gives the
  keys back. A window focused by keys gets it too: Hyprland moves the pointer into it. Hyprland's binds marked dont_inhibit stay here (⌘ + a number or an arrow, ⌘⇧F
  full screen, ⌘⇧T float), so the way out is the same keys as from a VM. An X11 window can't do this: Hyprland has
  no xwayland-keyboard-grab.

--own: the screen looked at was made there for this window, at this size (#5071, farscreen.py): each new size of the
window, once settled, is a line SIZE WxH@SCALE on stdout, which lib.py sends there, and the picture then comes that large.

The clipboard goes both ways as text. The other computer's own screens always keep their size.

Exit 0: the user closed the window. 2: the other side closed the connection (lib.py then reads why from far.py).
1: an error, its one line on stderr.
"""
import argparse
import os
import socket
import sys

import gi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipsync import ClipSync  # noqa: E402
import scale  # noqa: E402
from zoomview import ZoomView  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")   # not implied by Gtk: unpinned, Gdk 4 loads and GtkVnc then fails
gi.require_version("GtkVnc", "2.0")
from gi.repository import Gdk, GLib, Gtk, GtkVnc  # noqa: E402

APP_ID = "nightdrive-connect"   # the Wayland app_id: a window rule can know it
SETTLE = 150                    # ms the pointer stays in or out before the grab follows (inhibit())
FIT = 0.85                      # of the screen here, for the window's first size when it floats


class View:
    def __init__(self, path, title, choice="auto", far=1.0, name="", own=""):
        self.code = 0
        self.closing = False
        self.up = False           # the screen came: an end after it is the far side's, not a failure here
        self.error = ""           # gtk-vnc's error, said when it disconnects
        self.sync = ClipSync()    # which local texts go to the other computer, and when
        self.win = Gtk.Window(title=title)
        self.own = own
        self.win.set_default_size(*(self.first_size() if own else (1280, 720)))
        self.win.connect("delete-event", self.closed)
        d = self.display = GtkVnc.Display()
        d.set_scaling(True)
        d.set_keep_aspect_ratio(True)
        d.set_smoothing(True)
        d.set_allow_resize(False)
        d.set_pointer_grab(False)   # wayvnc's pointer is absolute: nothing to hold
        # gtk-vnc's own keyboard grab does the same, but from its enter/leave alone: ours (inhibit()) skips the crossings
        # a grab makes itself and waits for the pointer to settle, so a grab can never set off another
        d.set_keyboard_grab(False)
        # Its grab sequence (Ctrl+Alt by default) would take the pointer, which we never want, and eat those keys
        d.set_grab_keys(GtkVnc.GrabSequence.new([Gdk.KEY_Pause, Gdk.KEY_Scroll_Lock, Gdk.KEY_Sys_Req]))
        d.connect("vnc-initialized", self.initialized)
        # its screen's size changing there (a mode, a rotation): the picture's size here follows (#5065)
        d.connect("vnc-desktop-resize", lambda _d, w, h: self.zoom.framebuffer(w, h))
        d.connect("vnc-disconnected", self.disconnected)
        d.connect("vnc-error", lambda _d, msg: self.fail(msg))
        d.connect("vnc-auth-failure", lambda _d, msg: self.fail(f"it asked for a password ({msg})"))
        d.connect("vnc-auth-unsupported", lambda *_: self.fail("it wants a way of logging in this viewer doesn't have"))
        d.connect("vnc-server-cut-text", self.server_text)
        self.clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.clip.connect("owner-change", self.local_text)
        self.grabbed = False      # our keyboard grab (the inhibitor) stands
        self.inside = False       # the pointer is over the screen
        self.settle = 0           # the pending timeout that makes the grab follow self.inside
        self.win.connect("grab-broken-event", self.broken)
        self.zoom = ZoomView(d, choice, far, name, on_change=self.size_window, asked=own)
        # The whole picture's area, the black around a smaller picture too (the screen itself is a child window in it:
        # crossings into it are INFERIOR and don't count). The scale bar over it is outside: the keys come back there
        self.zoom.layout.connect("enter-notify-event", self.crossing, True)
        self.zoom.layout.connect("leave-notify-event", self.crossing, False)
        self.win.connect("configure-event", lambda *_: self.zoom.track_monitor(self.win.get_window()))
        self.win.add(self.zoom.widget)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.sock.connect(path)
        except OSError as e:
            raise SystemExit(f"Can't reach the screen's socket: {e.strerror}") from None
        d.open_fd(self.sock.fileno())
        self.win.show_all()
        # Wayland tells GTK 3 the window's monitor only once it is shown there, and moving it to another at the same
        # size sends no configure-event: looked at again each second (no hyprctl, only GDK's own answer)
        GLib.timeout_add_seconds(1, lambda: self.zoom.track_monitor(self.win.get_window()) or True)
        d.grab_focus()

    def initialized(self, d):
        self.up = True
        self.sync.ready()
        self.clip.request_text(self.send_text)   # what is copied here already, now that it can go
        self.zoom.framebuffer(d.get_width(), d.get_height())
        self.size_window()

    @staticmethod
    def first_size():
        """A floating window's first size, with a screen made for it: FIT of the screen here (a tile ignores it)."""
        mon = Gdk.Display.get_default().get_monitor(0)
        area = mon.get_workarea() if mon else None
        return (int(area.width * FIT), int(area.height * FIT)) if area else (1280, 720)

    def size_window(self):
        """The picture's size at its scale, or its shape when it fits, as large as fits here (a tile ignores it; a
        floating window keeps it)."""
        if self.own:
            return   # the screen follows the window, not the other way
        w, h = self.zoom.natural() or (self.display.get_width(), self.display.get_height())
        mon = self.win.get_display().get_monitor_at_window(self.win.get_window()) if self.win.get_window() else None
        if mon and w and h:
            area = mon.get_workarea()
            k = min(area.width * FIT / w, area.height * FIT / h, 1.0)
            self.win.resize(max(320, int(w * k)), max(200, int(h * k)))

    def crossing(self, _w, event, inside):
        """The pointer came in or left. Crossings a grab makes itself (mode GRAB/UNGRAB) don't count, nor those into
        the widget's own child windows (INFERIOR), and the grab follows only once the pointer has stayed SETTLE ms:
        asking for a grab on every focus-in once spun the window at full CPU, "not responding" (#5059)."""
        if event.mode != Gdk.CrossingMode.NORMAL or event.detail == Gdk.NotifyType.INFERIOR:
            return False
        self.inside = inside
        if self.settle:
            GLib.source_remove(self.settle)
        self.settle = GLib.timeout_add(SETTLE, self.inhibit)
        return False

    def inhibit(self):
        """A keyboard grab while the pointer is over it, which GTK 3 on Wayland turns into a shortcuts inhibitor on
        this window (the compositor applies it only while the window has the keyboard); none once it leaves."""
        self.settle = 0
        gw = self.win.get_window()
        seat = gw.get_display().get_default_seat() if gw else None
        if seat and self.inside != self.grabbed:
            if self.inside:
                seat.grab(gw, Gdk.SeatCapabilities.KEYBOARD, False, None, None, None, None)
            else:
                seat.ungrab()
            self.grabbed = self.inside
        return False

    def broken(self, *_):
        self.grabbed = False   # the pointer's next coming in asks again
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
    p.add_argument("--scale", default="auto", type=scale.parse)
    p.add_argument("--far-scale", default=1.0, type=float)
    p.add_argument("--name", default="")
    p.add_argument("--own", default="")
    a = p.parse_args(argv)
    GLib.set_prgname(APP_ID)
    Gtk.Window.set_default_icon_name("video-display")
    if not Gtk.init_check(None)[0]:
        print("No desktop to open a window on (WAYLAND_DISPLAY)", file=sys.stderr)
        return 1
    view = View(os.path.abspath(a.socket), a.title, a.scale, a.far_scale, a.name, a.own)
    Gtk.main()
    return view.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
