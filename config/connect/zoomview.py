"""The other computer's screen at a chosen size in view.py's window (#5065): scrolled and panned when it is larger than
the window, and a small bar to change the size while looking.

The picture always fills its widget (farview.py), so the size is set by the widget's: the display sits in a Gtk.Layout
(scrollable, black around it) at the size its zoom gives (scale.py), centred when smaller than the window. Fit gives it the window's size, as view.py did before.

Moving the pointer to an edge of the window pans the picture that way (the wheel goes to the other computer, so it
can't scroll here). With a screen made there for the window (asked, #5071) there is nothing to pan: the window's size
goes to the other computer instead, once it has settled, and its picture comes back that large. Resting it on the middle of the top edge brings the bar down: Fit, − and +, and Auto. A key can't
do it: while the window has the keyboard, every key goes to the other computer. The choice is remembered for the
computer (scale.remember).
"""
import json
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import scale  # noqa: E402

EDGE = 24          # logical px from an edge where the pointer pans the picture
PAN_SPEED = 28     # px per tick at the very edge, less further in
TICK = 16          # ms between pan steps
REVEAL_EDGE = 3    # px from the top, in its middle third, where resting brings the bar
REVEAL_WAIT = 450  # ms of rest before it comes
SIZE_WAIT = 250    # ms the window keeps a size before the other computer's screen gets it
HIDE_WAIT = 900    # ms after the pointer leaves it before it goes

CSS = b"""
.connect-bar { background: rgba(24, 24, 28, 0.94); color: #e8e8ea; border-radius: 0 0 10px 10px;
               border: 1px solid rgba(255, 255, 255, 0.18); border-top: none; padding: 4px 8px; }
.connect-bar button { padding: 2px 10px; min-height: 0; }
.connect-bar label { padding: 0 8px; min-width: 64px; }
"""


def here_scales():
    """Hyprland's monitors here as {(x, y): scale}: GTK 3 knows only whole scale factors (2 for 1.25)."""
    try:
        mons = json.loads(subprocess.run(["hyprctl", "-j", "monitors"], capture_output=True, text=True,
                                         timeout=3).stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    return {(m.get("x"), m.get("y")): float(m.get("scale") or 1) for m in mons if isinstance(m, dict)}


class ZoomView:
    def __init__(self, display, choice, far, name, on_change=None, asked=""):
        """asked: the size (scale.screen()) of the screen made there for the window, "" for one of the computer's own."""
        self.asked = asked
        self.size_timer = 0
        self.d, self.choice, self.far, self.name = display, choice, far, name
        self.on_change = on_change or (lambda: None)
        self.scales = here_scales()
        self.here = 1.0
        self.monitor = None
        self.fb = (0, 0)          # the other screen's size, once known
        self.laid = None          # the last layout applied, so a size-allocate doesn't loop
        self.pan = (0, 0)         # the pan's direction and speed, while the pointer is at an edge
        self.pan_timer = self.reveal_timer = self.hide_timer = 0

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.layout = Gtk.Layout()
        self.layout.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                               | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.layout.put(display, 0, 0)
        self.layout.connect("draw", self.backdrop)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.add(self.layout)
        self.scroll.connect("size-allocate", lambda *_: (GLib.idle_add(self.relayout), self.size_later()))
        for w in (display, self.layout):
            w.connect("motion-notify-event", self.motion)
            w.connect("leave-notify-event", self.left)
        self.overlay = Gtk.Overlay()
        self.overlay.add(self.scroll)
        self.revealer = self.bar()
        self.overlay.add_overlay(self.revealer)
        self.overlay.set_overlay_pass_through(self.revealer, True)
        self.widget = self.overlay

    @staticmethod
    def backdrop(_w, cr):
        """Black around a picture smaller than the window: GtkLayout draws no CSS background of its own. Before the
        layout's own drawing, which puts the screen over it."""
        cr.set_source_rgb(0, 0, 0)
        cr.paint()
        return False

    # The bar

    def bar(self):
        box = Gtk.Box(spacing=4)
        box.get_style_context().add_class("connect-bar")
        def button(text, act):
            b = Gtk.Button(label=text)
            b.set_focus_on_click(False)   # the display keeps the keyboard, and with it the ⌘ keys
            b.connect("clicked", lambda *_: act())
            box.pack_start(b, False, False, 0)
            return b
        if not self.asked:   # a screen of the window's own always fits it
            button("Fit", lambda: self.set_choice("fit"))
        button("−", lambda: self.set_choice(scale.step(self.choice, self.here, False)))
        self.label = Gtk.Label()
        box.pack_start(self.label, False, False, 0)
        button("+", lambda: self.set_choice(scale.step(self.choice, self.here, True)))
        button("Auto", lambda: self.set_choice("auto"))
        ev = Gtk.EventBox()
        ev.add(box)
        ev.connect("enter-notify-event", lambda *_: self.cancel("hide_timer"))
        ev.connect("leave-notify-event", lambda *_: self.hide_later())
        r = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN, transition_duration=120)
        r.set_halign(Gtk.Align.CENTER)
        r.set_valign(Gtk.Align.START)
        r.add(ev)
        self.update_label()
        return r

    def update_label(self):
        c = "auto" if self.asked and self.choice == "fit" else self.choice
        self.label.set_text("Fit" if c == "fit" else f"Auto · {self.here:g}" if c == "auto" else f"Scale {c}")

    def set_choice(self, choice):
        self.choice = choice
        try:
            scale.remember(self.name, choice)
        except OSError:
            pass
        self.update_label()
        self.laid = None
        self.relayout()
        self.size_later()
        self.on_change()

    def show_bar(self):
        self.reveal_timer = 0
        self.overlay.set_overlay_pass_through(self.revealer, False)
        self.revealer.set_reveal_child(True)
        return False

    def hide_later(self):
        if self.revealer.get_reveal_child() and not self.hide_timer:
            self.hide_timer = GLib.timeout_add(HIDE_WAIT, self.hide_bar)

    def hide_bar(self):
        self.hide_timer = 0
        self.revealer.set_reveal_child(False)
        self.overlay.set_overlay_pass_through(self.revealer, True)
        return False

    def cancel(self, name):
        if getattr(self, name):
            GLib.source_remove(getattr(self, name))
            setattr(self, name, 0)

    # Size and place

    def framebuffer(self, w, h):
        self.fb = (w, h)
        self.laid = None
        self.relayout()

    def size_later(self):
        """The window's size or the choice changed: the screen made for it follows once that has settled."""
        if self.asked:
            self.cancel("size_timer")
            self.size_timer = GLib.timeout_add(SIZE_WAIT, self.ask)

    def ask(self):
        self.size_timer = 0
        a = self.scroll.get_allocation()
        if a.width > 1 and self.monitor is not None:
            size = scale.screen(a.width, a.height, self.here, self.choice)
            if size != self.asked:
                self.asked = size
                print(f"SIZE {size}", flush=True)   # lib.py sends it on to far.py
                self.laid = None
                self.relayout()
        return False

    def zoom(self):
        if self.asked:
            # Pixel for pixel; fitted while the new size is on its way, and in a window smaller than the least screen
            a = self.scroll.get_allocation()
            w, h = self.fb
            there = self.fb == scale.pixels(self.asked)
            return 1 / self.here if there and w / self.here <= a.width + 1 and h / self.here <= a.height + 1 else None
        return scale.zoom(self.choice, self.far, self.here)

    def natural(self):
        """The picture's size at its zoom, for the window's first size (None: fit, or not known yet)."""
        z = self.zoom()
        w, h = self.fb
        return (round(w * z), round(h * z)) if z and w and h else None

    def track_monitor(self, gdk_window):
        """This screen's scale, from the monitor the window is on now (it may move to another)."""
        mon = gdk_window.get_display().get_monitor_at_window(gdk_window) if gdk_window else None
        if mon is None or mon == self.monitor:
            return
        self.monitor = mon
        g = mon.get_geometry()
        self.here = self.scales.get((g.x, g.y)) or float(mon.get_scale_factor() or 1)
        self.update_label()
        self.size_later()
        self.laid = None
        self.relayout()

    def relayout(self):
        a = self.scroll.get_allocation()
        vw, vh = a.width, a.height
        w, h = self.fb
        z = self.zoom()
        if not z and w and h:
            z = min(vw / w, vh / h)   # fit: all of it, in its own shape
        cw, ch = (round(w * z), round(h * z)) if z else (vw, vh)
        key = (vw, vh, cw, ch)
        if key == self.laid or vw <= 1:
            return False
        self.laid = key
        self.d.set_size_request(max(1, cw), max(1, ch))
        self.layout.move(self.d, max(0, (vw - cw) // 2), max(0, (vh - ch) // 2))
        self.layout.set_size(max(cw, vw), max(ch, vh))
        return False

    # Pointer: pan at the edges, the bar at the top

    def motion(self, widget, event):
        at = widget.translate_coordinates(self.scroll, int(event.x), int(event.y))   # (x, y), or None
        if not at:
            return False
        x, y = at
        a = self.scroll.get_allocation()
        # Only toward where there is more to see: in Fit, or a picture smaller than the window, nothing pans
        self.pan = (self.edge(x, a.width, self.scroll.get_hadjustment()),
                    self.edge(y, a.height, self.scroll.get_vadjustment()))
        if self.pan != (0, 0) and not self.pan_timer:
            self.pan_timer = GLib.timeout_add(TICK, self.pan_step)
        at_top = y <= REVEAL_EDGE and a.width / 3 <= x <= a.width * 2 / 3
        if at_top and not self.revealer.get_reveal_child() and not self.reveal_timer:
            self.reveal_timer = GLib.timeout_add(REVEAL_WAIT, self.show_bar)
        elif not at_top:
            self.cancel("reveal_timer")
            if y > self.revealer.get_allocated_height() + EDGE:
                self.hide_later()
        return False   # the other computer gets it too

    @staticmethod
    def edge(pos, size, adj):
        """The pan's speed on one axis: below 0 toward its start, above toward its end, 0 where it can't move."""
        if pos < EDGE and adj.get_value() > adj.get_lower():
            return -PAN_SPEED * (EDGE - pos) / EDGE
        if pos > size - EDGE and adj.get_value() < adj.get_upper() - adj.get_page_size():
            return PAN_SPEED * (pos - (size - EDGE)) / EDGE
        return 0

    def pan_step(self):
        pan = []
        for adj, v in ((self.scroll.get_hadjustment(), self.pan[0]), (self.scroll.get_vadjustment(), self.pan[1])):
            top = adj.get_upper() - adj.get_page_size()
            nv = min(top, max(adj.get_lower(), adj.get_value() + v)) if v and top > 0 else adj.get_value()
            adj.set_value(nv)
            pan.append(v if nv not in (adj.get_lower(), top) else 0)   # at the end: nothing more that way
        self.pan = tuple(pan)
        if self.pan == (0, 0):
            self.pan_timer = 0
            return False
        return True   # it goes on while the pointer rests at the edge (no motion comes then), until the end

    def left(self, _w, _event):
        self.pan = (0, 0)
        self.cancel("reveal_timer")
        return False
