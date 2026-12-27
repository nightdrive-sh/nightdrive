"""A game controller on the desktop (#5757): made-up device files in /sys's shape and an evdev device of the tests' own, no
real controller, window or key. What each control does and says, who has it as a game starts and ends, and the reading of
a Bluetooth and a cabled one."""
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import gamepad  # noqa: E402
import games  # noqa: E402
import layouts  # noqa: E402
import mapping  # noqa: E402
import pad  # noqa: E402
import service  # noqa: E402
import wl  # noqa: E402

E = gamepad.ecodes
XBOX = next(d for d in layouts.load() if d.pad)
BLUETOOTH = {"ABS_X": (0, 65535), "ABS_Y": (0, 65535), "ABS_Z": (0, 65535), "ABS_RZ": (0, 65535), "ABS_GAS": (0, 1023),
             "ABS_BRAKE": (0, 1023), "ABS_HAT0X": (-1, 1), "ABS_HAT0Y": (-1, 1)}
CABLE = {"ABS_X": (-32768, 32767), "ABS_Y": (-32768, 32767), "ABS_RX": (-32768, 32767), "ABS_RY": (-32768, 32767), "ABS_Z": (0, 1023),
         "ABS_RZ": (0, 1023), "ABS_HAT0X": (-1, 1), "ABS_HAT0Y": (-1, 1)}


class FakeDevice:
    """evdev's InputDevice, as far as Reader uses it"""

    def __init__(self, axes=BLUETOOTH):
        self.axes, self.waiting, self.down, self.fd, self.at = axes, [], [], -1, {}
        self.busy = self.grabbed = self.gone = False
        self.opened = 0

    def __call__(self, path):
        self.opened += 1
        return self

    def active_keys(self):
        return self.down

    def capabilities(self):
        return {E.EV_ABS: [(E.ecodes[n], types.SimpleNamespace(min=lo, max=hi, value=self.at.get(n, 0 if lo == 0 and hi < 9999 else (lo + hi) // 2))) for n, (lo, hi) in self.axes.items()]}

    def grab(self):
        if self.busy:
            raise OSError("busy")
        self.grabbed = True

    def close(self):
        self.grabbed = False

    def read(self):
        if self.gone:
            raise OSError("no such device")
        out, self.waiting = self.waiting, []
        return out

    def send(self, name, value):
        kind = {"A": E.EV_ABS, "B": E.EV_KEY, "K": E.EV_KEY, "S": E.EV_SYN}[name[0]]
        self.waiting.append(types.SimpleNamespace(type=kind, code=E.SYN_DROPPED if kind == E.EV_SYN else E.ecodes[name], value=value))


class FakeDesk:
    def __init__(self):
        self.did, self.locked = [], False

    def open(self):
        return True

    def key(self, name):
        self.did.append(name)

    def scroll(self, dx, dy):
        self.did.append((dx, dy))

    def stir(self):
        pass


class FakeGames(games.Games):
    def __init__(self):
        self.windows_now, self.steam_now = [], ""
        super().__init__(windows=lambda: self.windows_now, library=lambda: [], steam=lambda: self.steam_now, where=lambda: None)

    def runs(self, now, *windows):
        self.windows_now, self.looks = list(windows), [now]


@unittest.skipUnless(gamepad.evdev, "needs python3-evdev")
class PadTest(unittest.TestCase):
    def setUp(self):
        self.device, self.desk, self.games = FakeDevice(), FakeDesk(), FakeGames()
        self.there, self.signals, self.started, self.now = [], [], [], 100.0
        self.pad = pad.Pad(XBOX, self.desk, lambda t, d: self.signals.append((t, d)), self.started.append, find=lambda match: list(self.there),
                           reader=lambda p, c: gamepad.Reader(p, c, self.device), watched=self.games)
        self.pad.set_actions(mapping.actions(XBOX, {}))

    def go(self, seconds=1.0):
        """The loop's rounds, as service.py has them"""
        end = self.now + seconds
        self.pad.look(self.now)
        while self.now < end:
            for _, read in self.pad.files():
                read(self.now)
            self.pad.tick(self.now)
            if self.pad.due(self.now):
                self.pad.look(self.now)
            self.now += 0.01

    def held(self):
        self.there = ["event7"]
        self.go()
        self.assertEqual((self.pad.state, self.device.grabbed), ("held", True))

    def press(self, *names, seconds=0.05):
        for n in names:
            for v in (1, 0):
                self.device.send(n, v)
                self.go(seconds)

    def test_the_done_when(self):
        """Games and something in it, windows, Deck and the volume"""
        self.held()
        self.press("KEY_HOMEPAGE")
        self.assertIn("games", self.started.pop()[-1])
        self.pad.in_games = False
        self.device.send("ABS_Y", 65535)
        self.go(0.1)
        self.device.send("ABS_Y", 32768)
        self.go(0.1)
        self.press("BTN_SOUTH", "BTN_EAST")
        self.assertEqual(self.desk.did, ["down", "enter", "escape"])
        self.press("BTN_TR", "BTN_TL")
        self.assertIn("window(1)", self.started[0][-1])
        self.assertIn("window(-1)", self.started[1][-1])
        self.started.clear()
        self.press("BTN_NORTH")
        self.device.send("ABS_HAT0X", 1)
        self.go(0.05)
        self.device.send("ABS_HAT0X", 0)
        self.device.send("ABS_HAT0Y", -1)
        self.go(0.05)
        self.device.send("ABS_HAT0Y", 0)
        self.go(0.05)
        self.assertEqual([a[-1].split()[-1] for a in self.started], ["toggle", "next", "up"])
        self.assertEqual([t for t, _ in self.signals], ["xbox." + c for c in ("guide", "ls", "a", "b", "rb", "lb", "x", "right", "up")])

    def test_the_xbox_button_held(self):
        self.held()
        self.device.send("BTN_MODE", 1)
        self.go(0.5)
        self.assertEqual((self.started, self.signals), ([], []), "not known yet which it is")
        self.assertLess(self.pad.wait(self.now), 0.3, "it wakes for it")
        self.go(0.4)
        self.assertEqual([a[-2:] for a in self.started], [["games", "big-picture"]])
        self.device.send("BTN_MODE", 0)
        self.go(0.5)
        self.assertEqual((len(self.started), [t for t, _ in self.signals]), (1, ["xbox.hold"]), "one or the other")
        self.pad.set_actions(mapping.actions(XBOX, {"xbox.guide": "desktop.launcher", "xbox.hold": ""}))
        self.press("BTN_MODE")
        self.assertEqual(self.started.pop(), ["qs", "ipc", "call", "launcher", "toggle"], "the user's own")
        self.press("BTN_MODE", seconds=1)
        self.assertEqual(len(self.started), 1, "nothing for the hold")

    def test_big_picture_in_another_language(self):
        self.assertTrue(games.game_of([{"class": "steam", "title": "Steam – Big-Picture-Modus"}], []))
        self.assertTrue(self.games.tells(games.TITLE, "55d2,Steam – Big-Picture-Modus".encode()))

    def test_big_picture_takes_it_while_the_button_is_down(self):
        self.held()
        self.device.send("BTN_MODE", 1)
        self.go(0.8)
        self.games.runs(self.now, {"class": "steam", "title": "Steam Big Picture Mode"})
        self.go(0.1)
        self.assertEqual((self.pad.state, self.pad.holds), ("owner", {}))

    def test_a_game_gets_it_untouched_and_gives_it_back(self):
        self.held()
        self.games.runs(self.now, {"class": "steam_app_42", "title": "A game"})
        self.go(0.05)
        self.assertEqual((self.pad.state, self.device.grabbed, self.pad.readers), ("owner", False, {}))
        opened, self.started[:], self.signals[:] = self.device.opened, [], []
        self.press("KEY_HOMEPAGE", "BTN_SOUTH")
        self.go(5)
        self.assertEqual((self.started, self.signals, self.desk.did, self.device.opened), ([], [], [], opened), "not even opened")
        self.device.waiting.clear()
        self.games.runs(self.now)
        self.go(0.3)
        self.assertEqual(self.pad.state, "waiting")
        self.go()
        self.assertEqual(self.pad.state, "held")

    def test_a_game_that_ran_before_it_connected(self):
        self.games.windows_now = [{"class": "gamescope", "title": ""}]
        self.there = ["event7"]
        self.go()
        self.assertEqual((self.pad.state, self.device.opened), ("owner", 0))

    def test_what_is_down_or_anothers_is_waited_for(self):
        for busy in (True, False):
            self.device.busy, self.device.down = busy, [] if busy else [E.BTN_SOUTH]
            self.there = ["event7"]
            self.go(2)
            self.assertEqual(self.pad.state, "waiting")
            self.assertGreater(self.pad.wait(self.now), 0, "not over and over at once")
            self.device.busy, self.device.down = False, []
            self.go()
            self.assertEqual(self.pad.state, "held")
            self.there = []
            self.go(0.1)
            self.assertEqual((self.pad.state, self.device.grabbed, self.pad.wait(self.now)), ("absent", False, None))

    def test_a_trigger_or_the_d_pad_held_as_a_game_ends(self):
        for at in ({"ABS_GAS": 1000}, {"ABS_HAT0Y": -1}):
            self.device.at, self.there = at, ["event7"]
            self.go(2)
            self.assertEqual((self.pad.state, self.started), ("waiting", []))
            self.device.at = {}
            self.go()
            self.assertEqual(self.pad.state, "held")
            self.there = []
            self.go(0.1)

    def test_an_action_it_cant_do_ends_nothing(self):
        self.held()
        self.assertTrue(mapping.problem(XBOX.controls["a"], "claude.run"))
        self.pad.set_actions({"a": "claude.run"})
        self.press("BTN_SOUTH")
        self.assertEqual((self.started, self.signals[0][0]), ([], "xbox.a"))

    def test_games_has_its_own_buttons_while_it_is_open(self):
        self.held()
        self.press("BTN_TR", "KEY_HOMEPAGE", "BTN_TR", "BTN_EAST", "BTN_NORTH", "BTN_SELECT", "BTN_TR")
        plain, _, wrapped, page, _, last = self.started
        self.assertEqual((wrapped[4:], last), (["rb", *plain], plain))
        self.assertEqual(page[4], "x", "B may have left only a game's page: Games is asked still")

    def test_out_of_reach_while_a_stick_is_held(self):
        self.held()
        self.device.send("ABS_Y", 65535)
        self.device.send("ABS_RZ", 65535)
        self.go(0.1)
        self.device.gone = True
        self.go(0.1)
        n = len(self.desk.did)
        self.go(2)
        self.assertEqual((len(self.desk.did), self.desk.did[-1]), (n, (0, 0)), "it doesn't go on by itself")

    def test_a_held_direction_and_the_volume_repeat(self):
        self.held()
        self.device.send("ABS_X", 0)
        self.go(1.0)
        self.assertEqual(self.desk.did, ["left"] * 6)
        self.device.send("ABS_X", 32768)
        self.device.send("ABS_HAT0Y", 1)
        self.go(1.0)
        self.assertEqual(len(self.started), 6)
        self.device.send("ABS_HAT0Y", 0)
        self.go(1.0)
        self.assertEqual((len(self.desk.did), len(self.started)), (6, 6))
        self.assertEqual([d.get("direction") for t, d in self.signals if t == "xbox.ls"], ["left"], "one signal for a push")

    def test_the_right_stick_scrolls_by_how_far_it_is(self):
        def scrolled(value):
            self.desk.did.clear()
            self.device.send("ABS_RZ", value)
            self.go(0.5)
            self.device.send("ABS_RZ", 32768)
            self.go(0.1)
            self.assertEqual(self.desk.did[-1], (0, 0))
            return sum(dy for _, dy in self.desk.did)
        self.held()
        full, half = scrolled(65535), scrolled(49152)
        self.assertAlmostEqual(full, pad.SPEED / 2, delta=60)
        self.assertAlmostEqual(half, full / 4, delta=20)
        self.assertLess(scrolled(0), 0)
        self.assertIsNone(self.pad.wait(self.now) if self.games.wait(self.now) is None else None)

    def test_nothing_is_typed_into_the_lock(self):
        self.held()
        self.desk.locked = True
        self.press("KEY_HOMEPAGE", "BTN_SOUTH", "BTN_TR", "BTN_NORTH")
        self.assertEqual((len(self.started), self.desk.did), (1, []), "Deck still plays")
        self.assertIn("ctl toggle", self.started[0][-1])

    def test_one_press_as_two_keys(self):
        self.held()
        self.press("BTN_MODE", "KEY_HOMEPAGE")
        self.assertEqual(len(self.started), 1)
        self.go()
        self.press("BTN_MODE")
        self.assertEqual(len(self.started), 2)

    def test_lost_events_let_everything_go(self):
        self.held()
        self.device.send("ABS_X", 0)
        self.device.send("ABS_HAT0Y", 1)
        self.go(0.1)
        self.device.send("SYN", 0)
        self.go(0.1)
        n = len(self.desk.did), len(self.started)
        self.go(1)
        self.assertEqual((len(self.desk.did), len(self.started)), n)

    def test_the_triggers_and_a_cabled_ones_axes(self):
        for axes, left, stick in ((BLUETOOTH, "ABS_BRAKE", "ABS_Z"), (CABLE, "ABS_Z", "ABS_RX")):
            d = FakeDevice(axes)
            r = gamepad.Reader("x", list(XBOX.controls.values()), d)
            for v in (300, 600, 400, 500, 100, 600):
                d.send(left, v)
            got = [(e[0], e[1]["id"]) for e in r.read()]
            self.assertEqual(got, [("press", "lt"), ("release", "lt"), ("press", "lt")], "once a pull, however it trembles")
            d.send(stick, axes[stick][1])
            self.assertEqual([(e[1]["id"], e[2:]) for e in r.read()], [("rs", (1.0, 0.0))])

    def test_every_control_is_read(self):
        for c in XBOX.controls.values():
            for k in c.get("keys", ()):
                self.assertIn(k, E.ecodes)
            self.assertTrue(c.get("keys") or c.get("axes") or c["id"] == "hold", c["id"])


@unittest.skipUnless(gamepad.evdev, "needs python3-evdev")
class ServiceTest(unittest.TestCase):
    """Beside the rest of the service, and without MIDI"""

    def test_the_loop_with_no_midi(self):
        presses, end = queue.Queue(), socket.socketpair()
        device = FakeDevice()
        ours, other = socket.socketpair()
        device.fd = ours.fileno()
        device.read = lambda: (ours.recv(1), FakeDevice.read(device))[1]
        s = service.Service(None, layouts.load(), send=lambda t, d: None, start=presses.put, desk=wl.Desk(where=lambda: None),
                            pads={"find": lambda match: ["event7"], "reader": lambda p, c: gamepad.Reader(p, c, device), "watched": FakeGames()})
        loop = threading.Thread(target=s.run, args=(end[0],))
        loop.start()
        try:
            for _ in range(200):
                if device.grabbed:
                    break
                time.sleep(0.02)
            device.send("BTN_MODE", 1)
            other.send(b"x")
            self.assertEqual(presses.get(timeout=5)[1:], ["games", "big-picture"], "held: the loop wakes for it by itself")
            with open(service.state_path()) as f:
                self.assertEqual([(d["id"], d["state"]) for d in json.load(f)["devices"]], [("xbox", "held"), ("launchkey-mk3", "unread")])
        finally:
            end[1].send(b"x")
            loop.join(5)
            s.close()
            for x in (*end, ours, other):
                x.close()
        self.assertFalse(device.grabbed)


class Finding(unittest.TestCase):
    def test_the_controllers_among_the_devices(self):
        with tempfile.TemporaryDirectory() as root:
            south = f"{1 << 0x130 % 64:x} 0 0 0 0"      # the fifth word from the end
            for n, (name, vendor, keys, where) in enumerate([
                    ("Xbox Wireless Controller", "045e", south, "misc/uhid"), ("Xbox Wireless Controller Keyboard", "045e", "ffff", "misc/uhid"),
                    ("Microsoft X-Box 360 pad 0", "28de", south, "input"), ("PowerA X-Box One pad", "20d6", south, "misc/usb"),
                    ("Wireless Controller", "054c", south, "misc/uhid"), ("keyd virtual keyboard", "0fac", "ffff", "input")]):
                d = os.path.join(root, "sys/devices/virtual", where, f"input{n}/event{n}/device")
                os.makedirs(os.path.join(d, "id"))
                os.makedirs(os.path.join(d, "capabilities"))
                for f, text in (("name", name), ("id/vendor", vendor), ("capabilities/key", keys)):
                    with open(os.path.join(d, f), "w") as out:
                        out.write(text + "\n")
                os.makedirs(os.path.join(root, "class"), exist_ok=True)
                os.symlink(os.path.dirname(d), os.path.join(root, f"class/event{n}"))
            self.assertEqual(gamepad.find(XBOX.pad["match"], os.path.join(root, "class"), "/dev/input"), ["/dev/input/event0", "/dev/input/event3"],
                             "not its keyboard, Steam's copy or a PlayStation's")


class GamesTest(unittest.TestCase):
    LIBRARY = [{"id": "steam:7", "name": "Dirt Town", "source": "steam"}, {"id": "desktop:cold", "name": "Cold Start", "source": "desktop"}]

    def test_which_window_is_a_games(self):
        for window, name in (({"class": "steam_app_7", "title": "x"}, "Dirt Town"), ({"class": "steam_app_9", "title": "Other"}, "Other"),
                             ({"class": "steam", "title": "Steam Big Picture Mode"}, "Steam Big Picture Mode"), ({"class": "steam", "title": "Steam"}, ""),
                             ({"class": "Cold", "title": ""}, "Cold Start"), ({"class": "dt", "title": "DIRT TOWN", "xwayland": True}, "DIRT TOWN"),
                             ({"class": "firefox", "title": "Dirt Town"}, ""), ({"class": "kitty", "title": ""}, "")):
            self.assertEqual(games.game_of([{"pid": 0, **window}], self.LIBRARY), name, window)

    def test_steams_process_is_followed_to_its_end(self):
        g = FakeGames()
        g.steam_now = "7"
        g.open(10.0)
        self.assertTrue(g.name)
        self.assertEqual(g.wait(10.0), games.STEAMS)
        g.steam_now = ""
        g.tick(13.0)
        self.assertEqual((g.name, g.wait(13.0)), ("", None))

    def test_a_title_that_comes_late(self):
        g = FakeGames()
        g.library = lambda: self.LIBRARY
        g.open(10.0)
        self.assertFalse(g.tells(b"windowtitlev2", b"55,~ : spinner"))
        self.assertTrue(g.tells(b"windowtitlev2", b"55,Dirt Town"))
        self.assertTrue(g.tells(b"openwindow", b"55,1,x,"))
        g.windows_now = None
        g.look(20.0)
        self.assertEqual(g.wait(20.0), games.LOOKS[-1], "no answer: asked again")

    def test_no_answer_isnt_no_game(self):
        g = FakeGames()
        g.windows_now = [{"class": "gamescope", "title": "g"}]
        g.open(10.0)
        g.windows_now, g.looks = None, [11.0]
        g.tick(11.0)
        self.assertEqual(g.name, "g")
        g.windows_now = []
        g.tick(12.1)
        self.assertEqual(g.name, "")


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class DeskLua(unittest.TestCase):
    def test_the_window_beside(self):
        script = """
        local function w(a, x, floating) return { address = a, mapped = true, floating = floating or false, at = { x = x, y = 0 }, size = { x = 10, y = 10 } } end
        local one, two, three, four, gone = w("c", 0), w("b", 50), w("a", 50), w("d", -5, true), w("e", 1)
        gone.mapped = false
        two.group = { members = { two, three } }; three.group = two.group
        local active, focused = nil, {}
        local function find(win) for _, o in ipairs({ one, two, three, four }) do if "address:" .. o.address == win then return o end end end
        hl = { get_active_special_workspace = function () end, get_active_workspace = function () return { id = 1 } end,
               get_active_window = function () return active end, get_workspace_windows = function () return { four, three, gone, two, one } end,
               dispatch = function (d) if d then active = d; focused[#focused + 1] = d.address end end,
               get_window = find,
               dsp = { focus = function (t) return find(t.window) end,
                       window = { alter_zorder = function () end } } }
        dofile(arg[2])   -- NIGHTDRIVE_RAISE, which Hyprland's config has loaded
        local desk = dofile(arg[1])
        for _ = 1, 5 do desk.window(1) end
        for _ = 1, 2 do desk.window(-1) end
        print(table.concat(focused, " "))
        """
        with tempfile.NamedTemporaryFile("w", suffix=".lua") as f:
            f.write(script)
            f.flush()
            here = os.path.dirname(os.path.realpath(__file__))
            r = subprocess.run(["lua", f.name, os.path.join(here, "desk.lua"), os.path.join(here, "../../../config/hypr/window-raise.lua")],
                               capture_output=True, text=True)
        self.assertEqual((r.stdout.strip(), r.stderr), ("c b a d c d a", ""))


if __name__ == "__main__":
    unittest.main()
