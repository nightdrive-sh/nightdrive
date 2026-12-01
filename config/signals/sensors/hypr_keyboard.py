"""The keyboard layout in use, from Hyprland's socket2 (Dashboard #3774): a handler of hyprland.py's.

  keyboard.layout (state) {layout}     activelayout>>KEYBOARD,LAYOUT: the layout's name as Hyprland gives it
                                       ("Finnish (Macintosh, ajatusviivat)", "English (US)")

Every keyboard device sends its own activelayout when the layout switches (the Mac's built-in one, keyd's virtual
one, an external one), so only a change of the name is sent. At the start the main keyboard's active_keymap is the
state, read through devices() (hyprctl devices), so `signals state` knows it without waiting for a switch.
"""


class Keyboard:
    def __init__(self, send, devices):
        self.send = send
        self.devices = devices    # () -> hyprctl -j devices, or None
        self.last = None

    def start(self, clients, active, workspace, monitor):
        kbs = (self.devices() or {}).get("keyboards") or []
        main = next((k for k in kbs if k.get("main")), kbs[0] if kbs else None)
        if main and main.get("active_keymap"):
            self.last = None      # Hyprland restarted: its layout is the state again
            self.changed(main["active_keymap"])

    def line(self, raw):
        name, _, data = raw.rstrip("\n").partition(">>")
        if name == "activelayout":
            # the keyboard's name may hold no comma, the layout's may ("Finnish (Macintosh, ajatusviivat)")
            self.changed(data.partition(",")[2])

    def changed(self, layout):
        layout = layout.strip()
        if layout and layout != self.last:
            self.last = layout
            self.send("keyboard.layout", {"layout": layout}, "state")

    def due(self):
        return None

    def tick(self):
        pass
