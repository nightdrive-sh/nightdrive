"""The other computer's screen as a GTK 3 widget (#5074), in gtk-vnc's place: the picture rfb.py reads scaled to the
widget's size, and the pointer, its wheel and the keys sent there.

Signals: ready, resized (its picture's size there changed), text (copied there), closed (why).

Keys go by their place on the keyboard (the hardware's code), so the layout is the other computer's. GTK tells a held
key as presses with no release between: each is sent as a release and a press, as a key repeats here even when its
release is late on the way. Every held key is let go when the window loses the keyboard, or it would stay down there.
"""
import math
import time

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, GObject, Gtk  # noqa: E402

from rfb import Client  # noqa: E402
from stats import Stats  # noqa: E402
from xtkeys import qnum  # noqa: E402

EVDEV = 8          # a hardware keycode here is Linux's + 8
WHEEL = 1.5        # of a touchpad's scroll (GTK's unit: 10 px) to a step there, which is 15 px
UP, DOWN, LEFT, RIGHT = 8, 16, 32, 64   # the wheel's buttons in VNC's mask
MASK = Gdk.EventMask


class FarView(Gtk.DrawingArea):
    __gsignals__ = {"ready": (GObject.SignalFlags.RUN_LAST, None, ()),
                    "resized": (GObject.SignalFlags.RUN_LAST, None, ()),
                    "text": (GObject.SignalFlags.RUN_LAST, None, (str,)),
                    "closed": (GObject.SignalFlags.RUN_LAST, None, (str,))}

    def __init__(self, stats=False):
        super().__init__()
        self.client = None
        self.size = (0, 0)
        self.canvas = self.surface = None
        self.undrawn = []          # frames in the picture that the window hasn't drawn
        self.buttons = 0
        self.at = (0, 0)
        self.wheel = [0.0, 0.0]
        self.down = {}             # {hardware keycode: keysym} of the keys held
        self.stats = Stats() if stats else None
        self.set_can_focus(True)
        self.add_events(MASK.POINTER_MOTION_MASK | MASK.BUTTON_PRESS_MASK | MASK.BUTTON_RELEASE_MASK | MASK.SCROLL_MASK
                        | MASK.SMOOTH_SCROLL_MASK | MASK.KEY_PRESS_MASK | MASK.KEY_RELEASE_MASK
                        | MASK.ENTER_NOTIFY_MASK | MASK.LEAVE_NOTIFY_MASK | MASK.FOCUS_CHANGE_MASK)
        self.connect("draw", self.draw_picture)
        self.connect("motion-notify-event", self.moved)
        self.connect("button-press-event", self.pressed)
        self.connect("button-release-event", self.pressed)
        self.connect("scroll-event", self.scrolled)
        self.connect("key-press-event", self.key)
        self.connect("key-release-event", self.key)
        self.connect("focus-out-event", self.let_go)

    def open(self, sock, packed=False):
        self.client = Client(sock, self.posted, packed=packed)
        self.client.start()

    def close(self):
        if self.client:
            self.client.close()

    def is_open(self):
        return bool(self.client and self.client.up and not self.client.said)

    def copy(self, text):
        self.client.copy(text)

    # From rfb.py's threads to GTK's

    def posted(self, what, *args):
        # Above GTK's own drawing: a picture that is here is in the next drawing
        GLib.idle_add(self.told, what, args, priority=GLib.PRIORITY_HIGH_IDLE)

    def told(self, what, args):
        if what == "frame":
            self.frame(*args)
        elif what in ("ready", "size"):
            self.size = args
            self.emit("ready" if what == "ready" else "resized")
        elif what == "cursor":
            self.shape(*args)
        else:
            self.emit(what, *args)
        return False

    # The picture

    def frame(self, frame):
        if frame.canvas is not self.canvas:
            c = self.canvas = frame.canvas
            self.surface = cairo.ImageSurface.create_for_data(c.data, cairo.FORMAT_RGB24, c.w, c.h, c.stride)
            self.queue_draw()
        self.surface.mark_dirty()
        for f in self.undrawn:
            f.drawn.set()          # the window isn't being drawn now: only the newest is kept
        self.undrawn = [frame]
        if not self.get_mapped():
            self.drawn()
            return
        a = self.get_allocation()
        kx, ky = a.width / self.canvas.w, a.height / self.canvas.h
        more = 0 if kx == ky == 1 else 2   # px a smoothed pixel reaches
        seen, shown = self.get_window().get_visible_region(), False
        for x, y, w, h in frame.boxes():
            left, top = int(x * kx) - more, int(y * ky) - more
            box = (left, top, int((x + w) * kx) + more + 1 - left, int((y + h) * ky) + more + 1 - top)
            shown = shown or seen.contains_rectangle(cairo.RectangleInt(*box)) != cairo.REGION_OVERLAP_OUT
            self.queue_draw_area(*box)
        if not shown:
            self.drawn()   # panned out of the window (zoomview.py): GTK won't draw it, and the next needn't wait

    def drawn(self):
        for f in self.undrawn:
            f.drawn.set()
            if self.stats:
                self.stats.frame(f)
        self.undrawn.clear()

    def draw_picture(self, _w, cr):
        if not self.surface:
            return False
        began = time.monotonic()
        a = self.get_allocation()
        cr.scale(a.width / self.canvas.w, a.height / self.canvas.h)
        cr.set_source_surface(self.surface, 0, 0)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint()
        if self.stats:
            self.stats.drew(time.monotonic() - began)
        self.drawn()
        return False

    def shape(self, pixels, x, y, w, h):
        """Its pointer, drawn here at once as the mouse moves rather than there. Its pixels take the picture's scale."""
        gw = self.get_window()
        if not gw:
            return
        display = gw.get_display()
        if not w or not h:
            gw.set_cursor(Gdk.Cursor.new_for_display(display, Gdk.CursorType.BLANK_CURSOR))
            return
        theirs = cairo.ImageSurface.create_for_data(bytearray(pixels), cairo.FORMAT_ARGB32, w, h, w * 4)
        a = self.get_allocation()
        k = a.width / self.canvas.w if self.canvas and a.width > 1 else 1
        # Drawn to the size here first: GDK takes a pointer only at a whole scale, and divides by the one it is given
        # with its decimals cut off
        whole = self.get_scale_factor()
        lw, lh = max(1, math.ceil(w * k)), max(1, math.ceil(h * k))
        ours = cairo.ImageSurface(cairo.FORMAT_ARGB32, lw * whole, lh * whole)
        ours.set_device_scale(whole, whole)
        cr = cairo.Context(ours)
        cr.scale(k, k)
        cr.set_source_surface(theirs, 0, 0)
        cr.paint()
        gw.set_cursor(Gdk.Cursor.new_from_surface(display, ours, min(lw - 1, x * k), min(lh - 1, y * k)))

    # The pointer and the keys

    def there(self, x, y):
        a = self.get_allocation()
        w, h = self.size
        return (min(w - 1, max(0, int(x * w / max(1, a.width)))), min(h - 1, max(0, int(y * h / max(1, a.height)))))

    def moved(self, _w, event):
        if self.is_open():
            self.at = self.there(event.x, event.y)
            self.client.pointer(*self.at, self.buttons)
        return False   # zoomview.py pans and shows its bar by it too

    def pressed(self, _w, event):
        if not self.is_open() or event.button > 3:   # wayvnc knows no other buttons; 4-7 would turn the wheel
            return True
        self.grab_focus()
        if event.type == Gdk.EventType.BUTTON_PRESS:
            self.buttons |= 1 << event.button - 1
        elif event.type == Gdk.EventType.BUTTON_RELEASE:
            self.buttons &= ~(1 << event.button - 1)
        else:
            return True   # GTK's double and triple clicks come besides the presses themselves
        self.at = self.there(event.x, event.y)
        self.client.pointer(*self.at, self.buttons)
        self.sent()
        return True

    def scrolled(self, _w, event):
        if not self.is_open():
            return True
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            _ok, dx, dy = event.get_scroll_deltas()
            # A wheel's click is 1 of GTK's units and one step there; a touchpad's is finer and adds up to steps
            device = event.get_source_device()
            unit = WHEEL if device and device.get_source() == Gdk.InputSource.TOUCHPAD else 1.0
            for i, d in enumerate((dx / unit, dy / unit)):
                self.wheel[i] = d if self.wheel[i] * d < 0 else self.wheel[i] + d
            steps = []
            for i, (less, more) in enumerate(((LEFT, RIGHT), (UP, DOWN))):
                n = int(self.wheel[i])
                self.wheel[i] -= n
                steps += [more if n > 0 else less] * min(20, abs(n))
        else:
            steps = [{Gdk.ScrollDirection.UP: UP, Gdk.ScrollDirection.DOWN: DOWN, Gdk.ScrollDirection.LEFT: LEFT,
                      Gdk.ScrollDirection.RIGHT: RIGHT}[event.direction]]
        for s in steps:
            self.client.pointer(*self.at, self.buttons | s)
            self.client.pointer(*self.at, self.buttons)
        if steps:
            self.sent()
        return True

    def key(self, _w, event):
        if not self.is_open():
            return True
        code = event.hardware_keycode
        place = qnum(code - EVDEV)
        if not place:
            return True   # a key VNC has no number for: none, rather than another one there
        sym = Gdk.KEY_Tab if event.keyval == Gdk.KEY_ISO_Left_Tab else event.keyval   # it adds the ⇧ by itself
        held = self.down.pop(code, None)
        if held is not None:
            self.client.key(held, place, False)
        if event.type == Gdk.EventType.KEY_PRESS:
            self.down[code] = sym
            self.client.key(sym, place, True)
            self.sent()
        return True

    def sent(self):
        if self.stats:
            self.stats.sent()

    def let_go(self, *_):
        for code, sym in self.down.items():
            self.client.key(sym, qnum(code - EVDEV), False)
        self.down.clear()
        return False
