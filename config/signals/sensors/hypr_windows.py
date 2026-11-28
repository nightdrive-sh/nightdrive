"""Windows and apps as signals, from Hyprland's socket2 lines (Dashboard #3766): what to send for each one, apart from
the socket so the tests can drive it. sensors/hyprland.py feeds it; windows.json has each signal's data.

  window.opened / window.closed  {app, class, title, workspace, address}
  app.opened / app.closed        {app, class}: an app's first window opened, its last one closed (by window class)
  window.focused (state)         {app, class, title, workspace}: the window with the keyboard, {} for none
  window.fullscreen (state)      {app, class, on}: the focused window went fullscreen or back
  window.urgent                  {app, class, title}: a window asks for attention (once per URGENT_EVERY s each)
  workspace.changed (state)      {workspace, monitor}: the focused workspace

A title can say much (a mail's subject, a private tab): its field belongs to Access › What's on screen (windows.json),
and a window Send to Claude leaves out (a password manager, a private browser window: private.py) has none at all, so
it never reaches the bus. A focused window's title changing passes at most once per TITLE_EVERY s, its latest at the
end, and a change only in leading symbols (a terminal's spinner) not at all, so a busy title doesn't fill the bus.
Hyprland follows a focused window's new title with activewindow and activewindowv2 too, so focus() tells a title-only
change by what changed, not by the line that brought it (#3807).
"""
import re, time

TITLE_EVERY = 2.0      # s between title-only changes of the focused window on the bus
URGENT_EVERY = 10.0    # s before the same window's urgent passes again (a chat flashing)
SPINNER = re.compile(r"^[\W_]+")


def addr(a):
    """socket2 gives an address without 0x, hyprctl with it."""
    a = (a or "").strip().lower()
    return a[2:] if a.startswith("0x") else a


class Windows:
    """send(topic, data, kind) sends; app_name(class) names an app; private(class, title) says whether a window's
    title stays off the bus; now() is the clock."""

    def __init__(self, send, app_name=None, private=None, now=None):
        self.send = send
        self.app_name = app_name or (lambda c: c)
        self.private = private or (lambda c, t: False)
        self.now = now or time.monotonic
        self.wins = {}            # address: {class, title, workspace}
        self.focused = None       # address, or None
        self.focus_sent = None    # the window.focused data last sent
        self.focus_addr = None    # whose it was
        self.title_due = None     # when a held-back title change goes, or None
        self.title_at = 0.0       # when the last title-only change went
        self.fullscreen = None
        self.urgent_at = {}
        self.workspace = None
        self.monitor = ""

    # --- What we start from: hyprctl's view, sent as states only ---------------------------------------------------

    def start(self, clients, active, workspace, monitor):
        """clients: hyprctl -j clients; active: activewindow's address; no opened/closed for what is already open."""
        self.wins = {addr(c.get("address")): {"class": c.get("class", ""), "title": c.get("title", ""),
                                               "workspace": (c.get("workspace") or {}).get("name", "")}
                     for c in clients if c.get("mapped", True)}
        self.focused = addr(active) or None
        self.focus_sent = self.focus_addr = None
        self.workspace, self.monitor = None, monitor or ""
        self.focus(force=True)
        self.workspace_is(workspace, monitor)

    # --- socket2's events --------------------------------------------------------------------------------------------

    def line(self, raw):
        """One line of socket2, EVENT>>DATA."""
        name, _, data = raw.rstrip("\n").partition(">>")
        handler = getattr(self, "on_" + name, None)
        if handler:
            handler(data)

    def on_openwindow(self, data):
        a, ws, cls, title = (data.split(",", 3) + ["", "", ""])[:4]
        a = addr(a)
        new_app = cls and not any(w["class"] == cls for w in self.wins.values())
        self.wins[a] = {"class": cls, "title": title, "workspace": ws}
        self.send("window.opened", self.public(a, workspace=True, address=True))
        if new_app:
            self.send("app.opened", {"app": self.app_name(cls), "class": cls})

    def on_closewindow(self, data):
        a = addr(data)
        w = self.wins.get(a)
        if w is None:
            return
        out = self.public(a, workspace=True, address=True)
        del self.wins[a]
        self.urgent_at.pop(a, None)
        self.send("window.closed", out)
        if w["class"] and not any(x["class"] == w["class"] for x in self.wins.values()):
            self.send("app.closed", {"app": self.app_name(w["class"]), "class": w["class"]})
        if a == self.focused:
            self.focused = None
            self.focus()

    def on_activewindowv2(self, data):
        a = addr(data.split(",")[0])
        self.focused = a if a in self.wins else None
        self.focus()

    def on_windowtitlev2(self, data):
        a, _, title = data.partition(",")
        a = addr(a)
        w = self.wins.get(a)
        if w is None or w["title"] == title:
            return
        w["title"] = title
        if a == self.focused:
            self.focus()

    def on_movewindowv2(self, data):
        a, _, rest = data.partition(",")
        w = self.wins.get(addr(a))
        if w is not None:
            w["workspace"] = rest.split(",", 1)[-1]
            if addr(a) == self.focused:
                self.focus()

    def on_fullscreen(self, data):
        on = data.strip() == "1"
        if on == self.fullscreen:
            return
        self.fullscreen = on
        w = self.wins.get(self.focused) or {"class": ""}
        self.send("window.fullscreen", {"app": self.app_name(w["class"]) if w["class"] else "", "class": w["class"],
                                        "on": on}, "state")

    def on_urgent(self, data):
        a = addr(data)
        if a not in self.wins:
            return
        t = self.now()
        if t - self.urgent_at.get(a, -URGENT_EVERY) < URGENT_EVERY:
            return
        self.urgent_at[a] = t
        out = self.public(a)
        self.send("window.urgent", out)

    def on_workspacev2(self, data):
        self.workspace_is(data.split(",", 1)[-1], self.monitor)

    def on_focusedmon(self, data):
        mon, _, ws = data.partition(",")
        self.workspace_is(ws, mon)

    def workspace_is(self, name, monitor):
        self.monitor = monitor or self.monitor
        if not name or name == self.workspace:
            return
        self.workspace = name
        self.send("workspace.changed", {"workspace": name, "monitor": self.monitor}, "state")

    # --- The focused window --------------------------------------------------------------------------------------------

    def public(self, a, workspace=False, address=False):
        """A window's data as it may go on the bus: no title for a private one."""
        w = self.wins[a]
        out = {"app": self.app_name(w["class"]) if w["class"] else "", "class": w["class"],
               "title": "" if self.private(w["class"], w["title"]) else w["title"]}
        if workspace:
            out["workspace"] = w["workspace"]
        if address:
            out["address"] = a
        return out

    def title_only(self, data):
        """Whether data is the window last sent with only its title changed."""
        sent = self.focus_sent
        return bool(sent and data) and self.focused == self.focus_addr and \
            {**data, "title": ""} == {**sent, "title": ""}

    def same_but_spinner(self, data):
        return SPINNER.sub("", data["title"]) == SPINNER.sub("", self.focus_sent["title"])

    def focus(self, force=False):
        data = self.public(self.focused, workspace=True) if self.focused in self.wins else {}
        if data == self.focus_sent and not force:
            return
        if not force and self.title_only(data):
            if self.same_but_spinner(data):
                return
            if self.now() - self.title_at < TITLE_EVERY:
                self.title_due = self.title_due or self.title_at + TITLE_EVERY
                return
            self.title_at = self.now()
        self.title_due = None
        self.focus_sent, self.focus_addr = data, self.focused
        self.send("window.focused", data, "state")

    def due(self):
        """When tick() has something to send, or None."""
        return self.title_due

    def tick(self):
        """Sends a held-back title once its time has come."""
        if self.title_due is not None and self.now() >= self.title_due:
            self.title_due = None
            self.title_at = self.now()
            data = self.public(self.focused, workspace=True) if self.focused in self.wins else {}
            if data != self.focus_sent and not (self.title_only(data) and self.same_but_spinner(data)):
                self.focus_sent, self.focus_addr = data, self.focused
                self.send("window.focused", data, "state")
