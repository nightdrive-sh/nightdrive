"""A screen of the window's own on the other computer (#5071): runs there, beside far.py, which is sent with it.

`nightdrive connect` shows the other computer's desktop on a headless output of its Hyprland, as large as the window
and at the viewing computer's scale, so its apps lay themselves out for the window instead of being a scaled picture of
a screen of another size. The computer's own screens keep their size, scale and place.

- The workspace shown on the focused screen moves there, and back when the look ends, shown again on the screen it
  came from; that screen meanwhile shows another of its workspaces (an empty one when it has no other).
- A workspace chosen while looking (its number in the top bar, ⌘Tab, a window brought forward) would take the focus to
  the computer's own screen, out of the viewer's sight: it comes here too, and goes home at the end.
- Someone at the computer itself isn't locked in: the screen is right of the rightmost one, so their mouse leaves it
  over that edge, and the workspace they then work in stays with them. The two share one pointer and keyboard focus.
- A floating window that would reach past this smaller screen is moved and shrunk into it, and put back at the end.

Two files of the share say what there is, for a reload of Hyprland's config and for the next share's sweep (far.py) when
this one was killed outright: ID.screen ("NAME WxH@60 XxY SCALE", read by config/hypr/connect-display.lua, which gives
the rule again at each reload) and ID.home (JSON: the workspaces' own screens, the floating windows' places).
"""
import json
import os
import re
import select
import socket
import time

PREFIX = "HEADLESS-CONNECT-"   # config/hypr/connect-display.lua and Quickshell's MainScreen know it by this
SIZE_RE = re.compile(r"^(\d{3,4})x(\d{3,4})@(\d(?:\.\d{1,6})?)$")
MAX_SIDE, SCALES = 8192, (0.5, 4)
MAKE_WAIT = 8       # s for Hyprland to give the new output its size
LEAVE_WAIT = 30     # s to go on taking it away while Hyprland doesn't answer (busy, the computer just awake)
SETTLE = 0.3        # s more before wayvnc captures it (plugins/vnc-display/lib/headless.py: it dies on an earlier one)
CROSSING = 200      # logical px from the shared edge within which a pointer there came over it, not by a jump
APART = 20000       # logical px between two looks' screens, so one growing never overlaps the other
GAP = 8             # logical px kept around a floating window moved into view


def parse(text):
    """"WxH@SCALE" in the output's own pixels as (w, h, scale), or None."""
    m = SIZE_RE.match(text or "")
    if not m:
        return None
    w, h, s = int(m[1]), int(m[2]), float(m[3])
    return (w, h, s) if 320 <= w <= MAX_SIDE and 200 <= h <= MAX_SIDE and SCALES[0] <= s <= SCALES[1] else None


def lua(text):
    return '"' + re.sub(r'[\\"\x00-\x1f]', lambda m: f"\\{ord(m[0]):03d}", text) + '"'


def selector(wid, name):
    """A workspace for Hyprland's dispatchers: its number, or its name when it has none."""
    return str(int(wid)) if wid > 0 else lua("name:" + name)


def logical(m):
    """A monitor's size in logical px."""
    w, h = m["width"], m["height"]
    if m.get("transform", 0) % 2 == 1:
        w, h = h, w
    return round(w / (m.get("scale") or 1)), round(h / (m.get("scale") or 1))


def fitted(box, size, reserved):
    """A floating window's [x, y, w, h], from its screen's corner, inside a screen of this logical size."""
    left, top, right, bottom = reserved
    x0, y0, x1, y1 = left + GAP, top + GAP, size[0] - right - GAP, size[1] - bottom - GAP
    w, h = min(box[2], max(100, x1 - x0)), min(box[3], max(100, y1 - y0))
    return [max(x0, min(box[0], x1 - w)), max(y0, min(box[1], y1 - h)), w, h]


class Screen:
    def __init__(self, run, env, base, size=None):
        """run(cmd, env): its output as text. base: the share's files' path without their ending."""
        self.run, self.env, self.base, self.size = run, env, base, size
        self.name = PREFIX + os.path.basename(base)[:8]
        self.pos = None
        self.source = ""      # the screen whose workspace came here first
        self.homes = {}       # workspace id -> the screen it came from
        self.floats = {}      # window address -> {"was": its box before, "set": the one given here}
        self.focus = self.name
        self.shown = None     # (id, name) of the workspace on it
        self.again = 0        # when to look once more: a config reload moves workspaces a moment after it
        self.back = None      # a shown workspace something moved away: to come back
        self.creating = False
        self.events = None
        self.rest = b""

    # Hyprland

    def get(self, what):
        try:
            data = json.loads(self.run(["hyprctl", "-j", *what.split()], self.env) or "[]")
        except ValueError:
            return []
        return [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []

    def eval(self, code):
        return self.run(["hyprctl", "eval", code], self.env).strip() == "ok"

    def monitors(self):
        return {m.get("name", ""): m for m in self.get("monitors")}

    def socket(self, name):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(2)
        s.connect(os.path.join(self.env.get("XDG_RUNTIME_DIR", ""), "hypr", self.env["HYPRLAND_INSTANCE_SIGNATURE"],
                               name))
        return s

    def listen(self):
        try:
            self.events = self.socket(".socket2.sock")
        except OSError:
            self.events = None

    def pointer(self):
        """Where the pointer is, asked on Hyprland's own socket: a hyprctl takes so long that a mouse is far by then."""
        try:
            with self.socket(".socket.sock") as s:
                s.sendall(b"cursorpos")
                m = re.match(rb"\s*(-?\d+),\s*(-?\d+)", s.recv(100))
        except OSError:
            return None
        return (int(m[1]), int(m[2])) if m else None

    # The files

    def write(self, ext, text):
        fd = os.open(self.base + ext + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(self.base + ext + ".tmp", self.base + ext)

    def save(self):
        self.write(".home", json.dumps({"source": self.source, "homes": self.homes, "floats": self.floats}))

    def load(self):
        try:
            with open(self.base + ".home") as f:
                j = json.load(f)
            self.source = str(j["source"])
            self.homes = {int(k): str(v) for k, v in j["homes"].items()}
            self.floats = dict(j["floats"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    # Its size and place

    def place(self, mons):
        """Right of the desk's rightmost screen, its top at that one's, or further right of another look's. Once that
        one goes this takes its place: only there the mouse gets over to the desk."""
        desk = [m for n, m in mons.items() if not n.startswith(PREFIX)]
        last = max(desk, key=lambda m: m["x"] + logical(m)[0], default=None)
        if not last:
            return self.pos or (0, 0)
        x, y = last["x"] + logical(last)[0], last["y"]
        taken = {m["x"] for n, m in mons.items() if n.startswith(PREFIX) and n != self.name}
        while x in taken:
            x += APART
        return (x, y)

    def rule(self, mons):
        self.pos = self.place(mons)
        w, h, s = self.size
        self.write(".screen", f"{self.name} {w}x{h}@60 {self.pos[0]}x{self.pos[1]} {s:g}\n")
        # A workspace of its own to come up on (a named one, so no number of the desk's is taken), gone once another is
        # shown
        return self.eval(f'hl.monitor({{ output = "{self.name}", mode = "{w}x{h}@60", scale = {s:g}, '
                         f'position = "{self.pos[0]}x{self.pos[1]}" }}) '
                         f'hl.workspace_rule({{ workspace = "name:{self.name}", monitor = "{self.name}", default = true }})')

    def right(self, m):
        return (m["width"], m["height"]) == self.size[:2] and abs(m["scale"] - self.size[2]) < 0.01 \
            and (m["x"], m["y"]) == self.pos

    def make(self):
        """The output, with the focused screen's workspace on it. "" or why not (then nothing is left of it)."""
        mons = self.monitors()
        src = next((m for m in mons.values() if m.get("focused") and not m["name"].startswith("HEADLESS-")), None) \
            or next((m for m in mons.values() if not m["name"].startswith("HEADLESS-")), None)
        if not src:
            return "no screen of its own to take the workspace from"
        self.source = src["name"]
        was = {n: m for n, m in mons.items() if not n.startswith("HEADLESS-")}
        self.listen()
        self.save()
        if not self.rule(mons):
            self.forget()
            return "its Hyprland is another version, or its config isn't Lua"
        self.creating = True   # until it is seen: an end meanwhile waits for it, to take it away
        self.run(["hyprctl", "output", "create", "headless", self.name], self.env)
        end = time.monotonic() + MAKE_WAIT
        while True:
            time.sleep(0.15)
            mons = self.monitors()
            m = mons.get(self.name)
            self.creating = self.creating and not m
            if m and self.right(m):
                break
            if time.monotonic() > end:
                self.leave()
                return "its Hyprland didn't give the new screen its size"
            if m:
                self.rule(mons)   # a headless output comes at a size of its own; an older Nightdrive's reload drops the rule
        if any(n in mons and (mons[n]["x"], mons[n]["y"]) != (o["x"], o["y"]) for n, o in was.items()):
            self.leave()
            return "its config places its screens by itself, and they would move"   # position = "auto"
        if m.get("dpmsStatus") is False:
            self.eval(f'hl.dispatch(hl.dsp.dpms({{ action = "on", monitor = "{self.name}" }}))')
        ws = (mons.get(self.source) or src).get("activeWorkspace") or {}
        if ws.get("id"):
            self.take(ws["id"], ws.get("name", ""), self.source, True)
        self.focus = self.name
        self.again = time.monotonic() + 1.5
        time.sleep(SETTLE)
        return ""

    def resize(self, size):
        if size == self.size:
            return
        self.size = size
        mons = self.monitors()
        if not mons:
            self.again = time.monotonic() + 1   # no answer: the next look gives it
            return
        self.rule(mons)
        time.sleep(0.2)
        self.fit()

    # Workspaces

    def take(self, wid, name, home, focus):
        """Workspace wid here and shown, its home remembered."""
        if home != self.name:
            self.homes.setdefault(wid, home)
            self.save()   # before it moves: a kill in between still finds it
        sel = selector(wid, name)
        # Focused first where it is: moved while its screen has the focus, it comes shown and with the focus. Moved
        # otherwise (the viewer's pointer had the focus back here) it came hidden, and an empty one was gone
        first = (f'local a = hl.get_active_workspace() if not (a and a.id == {int(wid)}) then '
                 f'hl.dispatch(hl.dsp.focus({{ workspace = {sel} }})) end ') if focus else ""
        self.eval(first + f'hl.dispatch(hl.dsp.workspace.move({{ workspace = {sel}, monitor = "{self.name}" }})) '
                  f'local m = hl.get_monitor("{self.name}") '
                  f'if m and not (m.active_workspace and m.active_workspace.id == {int(wid)}) then '
                  f'{show(wid, name)} end')
        self.drain()
        if focus:
            self.focus = self.name
        self.shown = (wid, name)
        self.fit()

    def fit(self):
        """The shown workspace's floating windows inside this screen; from where they were, so a larger window gives
        them their place back."""
        m = self.monitors().get(self.name)
        if not m:
            return
        here, changed, code = (m.get("activeWorkspace") or {}).get("id"), False, []
        for c in self.get("clients"):
            if (c.get("workspace") or {}).get("id") != here or not c.get("floating") or c.get("fullscreen") \
                    or not re.match(r"^0x[0-9a-f]+$", str(c.get("address"))):
                continue
            box = [c["at"][0] - m["x"], c["at"][1] - m["y"], *c["size"]]
            known = self.floats.get(c["address"])
            was = known["was"] if known and known["set"] == box else box   # moved by hand since: where it is now
            to = fitted(was, logical(m), m.get("reserved") or [0, 0, 0, 0])
            if known and (to == was or known["set"] != box):
                del self.floats[c["address"]]
                changed = True
            if to != was:
                self.floats[c["address"]] = {"was": was, "set": to}
                changed = True
            if to != box:
                code.append(put(c["address"], m, to))
        if changed:
            self.save()
        if code:
            self.eval(" ".join(code))

    # While it is looked at

    def fileno(self):
        return self.events.fileno()

    def read(self):
        """Hyprland's events: False once the screen is gone."""
        try:
            data = self.events.recv(65536)
        except OSError:
            data = b""
        if not data:   # Hyprland ended, and wayvnc with it
            self.events.close()
            self.events = None
            return True
        lines = (self.rest + data).split(b"\n")
        self.rest = lines.pop()
        look, left = False, None
        for ln in lines:
            kind, _, arg = ln.decode(errors="replace").partition(">>")
            if kind == "configreloaded":
                self.again = time.monotonic() + 1   # after what a reload's own script does (display.lua)
            if kind == "moveworkspace" and self.shown:
                name, _, mon = arg.rpartition(",")
                if name == self.shown[1]:
                    self.back = self.shown if mon != self.name else None
            if kind == "focusedmon":
                # Followed event by event: the viewer's next pointer move has the focus back here before we look
                mon = arg.partition(",")[0]
                if self.focus == self.name and mon != self.name:
                    left = (mon, self.pointer())
                elif mon.startswith(PREFIX) and mon != self.name:
                    left = None   # another look's beginning passed through here: its, not our viewer's
                self.focus = mon
            look = look or kind in ("focusedmon", "workspace", "moveworkspace", "configreloaded", "monitoradded",
                                    "monitorremoved")
        return self.look(left) if look else True

    def drain(self):
        """Drops the events our own moving about made (the focus going there and back), which would count as the
        viewer's. What else came among them is seen by the look a moment later."""
        self.rest = b""
        while self.events and select.select([self.events], [], [], 0)[0]:
            try:
                if not self.events.recv(65536):
                    break   # read() sees the end too
            except OSError:
                break
        self.again = self.again or time.monotonic() + 0.5

    def tick(self):
        if self.again and time.monotonic() > self.again:
            self.again = 0
            return self.look()
        return True

    def look(self, left=None):
        """Puts right what changed: its size (a reload), the workspace shown here moved off by a rule, one chosen that
        is on the computer's own screen (left: the one the focus went to from here, and where the
        pointer was then)."""
        mons = self.monitors()
        m = mons.get(self.name)
        if not m:
            return not mons   # none at all: hyprctl didn't answer, not a screen removed
        if not self.right(m) or self.place(mons) != self.pos:
            self.rule(mons)
        there = mons.get(left[0]) if left and not left[0].startswith("HEADLESS-") else None
        ws = (there.get("activeWorkspace") or {}) if there else {}
        if self.back:
            wid, name = self.back
            self.back = None
            at = next((w.get("monitor") for w in self.get("workspaces") if w.get("id") == wid), None)
            if at and at != self.name:
                self.take(wid, name, at, self.focus == self.name)
                return True
        elif ws.get("id") and not (self.crossed(there, left[1]) and not self.chosen(ws["id"], left[1])):
            self.take(ws["id"], ws.get("name", ""), left[0], True)
            return True
        mine = m.get("activeWorkspace") or {}
        if mine.get("id") and (not self.shown or self.shown[0] != mine["id"]):
            self.shown = (mine["id"], mine.get("name", ""))
            self.fit()
        return True

    def crossed(self, mon, at):
        """The focus went to the computer's own screen with the mouse over the edge between them: someone there. A
        workspace or a window chosen warps the pointer to a middle, or leaves it here."""
        edge = mon["x"] + logical(mon)[0]
        return at is not None and edge == self.pos[0] and edge - CROSSING <= at[0] <= edge + 1   # cursorpos rounds

    def chosen(self, wid, at):
        """The pointer is in the middle of a window there: warped to it as it was brought forward, a narrow one at the
        edge too."""
        return any(abs(c["at"][0] + c["size"][0] / 2 - at[0]) <= 2 and abs(c["at"][1] + c["size"][1] / 2 - at[1]) <= 2
                   for c in self.get("clients") if (c.get("workspace") or {}).get("id") == wid)

    # The end

    def leave(self):
        """Every workspace home and the output gone. While Hyprland doesn't answer it is tried again: a screen left
        there keeps the workspace out of sight. False when it stayed: its files stay too, for the next share's sweep."""
        end = time.monotonic() + LEAVE_WAIT
        while True:
            mons = self.monitors()
            if self.name in mons:
                try:
                    self.home(mons, mons[self.name])
                except (KeyError, TypeError, ValueError):
                    pass   # Hyprland itself moves what is left on an output that goes
                self.run(["hyprctl", "output", "remove", self.name], self.env)
                mons = self.monitors()
            if mons and self.name not in mons and not self.creating or self.ended():
                self.forget()
                return True
            if time.monotonic() > end:
                return False
            self.creating = False
            time.sleep(1)

    def ended(self):
        """Hyprland itself is gone, and every output with it."""
        try:
            self.socket(".socket.sock").close()
        except (FileNotFoundError, ConnectionRefusedError):
            return True
        except OSError:
            pass
        return False

    def home(self, mons, m):
        """The workspaces to their own screens, the one shown here shown there, the floating windows where they were."""
        desk = [n for n in mons if not n.startswith("HEADLESS-")]
        active = (m.get("activeWorkspace") or {}).get("id")
        boxes = {c.get("address"): c for c in self.get("clients")}
        rows = [w for w in self.get("workspaces") if w.get("monitor") == self.name
                and not str(w.get("name", "")).startswith(("special:", PREFIX))]
        rows.sort(key=lambda w: w["id"] == active)   # the shown one last: it is what its screen then shows
        code = []
        for w in rows:
            to = next((n for n in (self.homes.get(w["id"]), self.source, *desk) if n in mons), None)
            if not to:
                continue   # no screen at all: Hyprland keeps it
            code.append(f'hl.dispatch(hl.dsp.workspace.move({{ workspace = {selector(w["id"], w["name"])}, '
                        f'monitor = {lua(to)} }}))')
            if w["id"] == active:
                # Shown at once when the focus was here. Else someone works at the computer: it stays behind their
                # windows, but takes the place of an empty workspace
                code.append(f'local m = hl.get_monitor({lua(to)}) local a = m and m.active_workspace '
                            f'if a and a.id ~= {int(active)} and a.windows == 0 then '
                            f'{show(active, w["name"])} end')
            for addr, f in self.floats.items():
                c = boxes.get(addr)
                if c and (c.get("workspace") or {}).get("id") == w["id"] \
                        and [c["at"][0] - m["x"], c["at"][1] - m["y"], *c["size"]] == f["set"]:
                    code.append(put(addr, mons[to], f["was"]))
        if code:
            self.eval(" ".join(f"do {c} end" for c in code))

    def forget(self):
        for ext in (".screen", ".home", ".screen.tmp", ".home.tmp"):
            try:
                os.remove(self.base + ext)
            except OSError:
                pass


def show(wid, name):
    """The Lua that shows a workspace on monitor m without the focus: a selector in Hyprland 0.57, a table in 0.56."""
    sel = lua(str(int(wid)) if wid > 0 else "name:" + name)
    return (f'if not pcall(function () m:set_workspace({sel}) end) then '
            f'pcall(function () m:set_workspace({{ workspace = {sel} }}) end) end')


def put(addr, mon, box):
    """The Lua that gives a floating window its box [x, y, w, h], from mon's corner."""
    w = f'window = "address:{addr}"'
    return (f'hl.dispatch(hl.dsp.window.resize({{ x = {int(box[2])}, y = {int(box[3])}, exact = true, {w} }})) '
            f'hl.dispatch(hl.dsp.window.move({{ x = {int(mon["x"] + box[0])}, y = {int(mon["y"] + box[1])}, '
            f'exact = true, {w} }}))')


def sweep(run, env, base):
    """A share killed outright left its screen: its workspaces go home and it goes. False when it couldn't be."""
    if os.path.exists(base + ".screen") or os.path.exists(base + ".home"):
        s = Screen(run, env, base)
        s.load()
        return s.leave()
    return True
