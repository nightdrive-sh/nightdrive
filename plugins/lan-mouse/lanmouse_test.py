#!/usr/bin/env python3
"""Lan Mouse's plugin (#5272) with stand-ins for Lan Mouse, systemd, the journal and the rules:
`.github/ci/check.py --test plugins/lan-mouse/lanmouse_test.py`.

- `cli list` and the watchdog's state make the status the menu, the bar and Claude read;
- Start makes its two rules at a place and removes only its own;
- the watchdog's log reading: crossings, stuck releases, a crashed portal;
- crossing with ⌘, Hyper and ⇧ held (#5282): the plugin presses no keys of its own, and on a model of Hyprland's
  capture and the Mac's side the Mac ends with no modifier down and gets every key, where #5272's taps on arrival left
  ⌘ down and lost the rest.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import start_at  # noqa: E402
import status as st  # noqa: E402

WATCHDOG = os.path.join(HERE, "bin", "lanmouse-watchdog")
LIST = """id 0: Jari---MacBook.local:4242 (right) active: true, ips: {192.0.2.7}
id 3: unknown:4242 (left) active: false, ips: {}
something else Lan Mouse may print
"""


class Status(unittest.TestCase):
    def test_list(self):
        peers = st.parse_list(LIST)
        self.assertEqual(peers, [
            {"id": 0, "host": "Jari---MacBook.local", "port": 4242, "side": "right", "active": True},
            {"id": 3, "host": "", "port": 4242, "side": "left", "active": False},
        ])

    def test_build_running_on_peer(self):
        state = st.parse_state("on=0\nat=1796000000\nlost=0\ngave_up=0\nbad=x\n")
        s = st.build(True, st.parse_list(LIST), state, {"mode": "manual", "place": ""})
        self.assertEqual(s["power"], "on")
        self.assertEqual(s["on_peer"], 0)
        self.assertEqual(s["crossed_at"], 1796000000)
        self.assertEqual([(p["name"], p["here"]) for p in s["peers"]],
                         [("Jari---MacBook", True), ("A computer without a name", False)])
        # Addresses are not in it: the menu doesn't show them and Claude needn't have them
        self.assertNotIn("192.0.2.7", json.dumps(s))
        self.assertEqual(s["trouble"], "")

    def test_stopped_holds_no_pointer(self):
        s = st.build(False, [], st.parse_state("on=0\nat=5\nlost=1\n"), {"mode": "login", "place": ""})
        self.assertEqual((s["power"], s["on_peer"], s["crossed_at"], s["trouble"]), ("off", None, None, ""))

    def test_trouble(self):
        self.assertEqual(st.build(True, [], st.parse_state("lost=1"), {})["trouble"], "capture_lost")
        self.assertEqual(st.build(True, [], st.parse_state("lost=1\ngave_up=9"), {})["trouble"], "gave_up")

    def test_release_keys(self):
        """The way back from the other computer (#5404): upstream's default, or config.toml's own release_bind."""
        self.assertEqual(st.release_keys(""), "left ⌃ ⇧ ⌘ ⌥")
        self.assertEqual(st.release_keys('[[clients]]\nposition = "left"\n'), "left ⌃ ⇧ ⌘ ⌥")
        self.assertEqual(st.release_keys('release_bind = ["KeyRightCtrl", "KeyRightShift"]'), "right ⌃ ⇧")
        self.assertEqual(st.release_keys('release_bind = ["KeyLeftCtrl", "KeyF12"]'), "left ⌃ F12")
        # A config it can't read, or a bind that isn't a list of names, is upstream's default
        self.assertEqual(st.release_keys("release_bind = [1, 2"), "left ⌃ ⇧ ⌘ ⌥")
        self.assertEqual(st.release_keys("release_bind = 3"), "left ⌃ ⇧ ⌘ ⌥")
        s = st.build(True, st.parse_list(LIST), st.parse_state(""), {}, release="right ⌃ ⇧")
        self.assertEqual(s["release_keys"], "right ⌃ ⇧")
        self.assertIn("right ⌃ ⇧ together", st.text(s))
        self.assertEqual(st.build(False, [], st.parse_state(""), {})["release_keys"], "left ⌃ ⇧ ⌘ ⌥")


class StartAt(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.calls = []
        self.next_id = 0
        self.gone = set()

    def rules(self, args):
        self.calls.append(args)
        if args[0] == "remove":
            if args[1] in self.gone:
                raise RuntimeError(f"rules: no rule {args[1]}")
            return "{}"
        self.next_id += 1
        return json.dumps({"id": f"r{self.next_id}"})

    def test_place_makes_two_rules(self):
        choice = start_at.apply(self.home, "work", "/home/u/.local/bin/lanmouse", self.rules)
        self.assertEqual(choice, {"mode": "place", "place": "work", "rules": ["r1", "r2"], "made": 2})
        on, off = self.calls
        self.assertEqual(on[:6], ["add", "place.current", "--if", "place eq work", "--login", "--run"])
        self.assertEqual(on[6], "/home/u/.local/bin/lanmouse start")
        self.assertEqual(off[:6], ["add", "place.current", "--if", "was eq work", "--if", "place ne work"])
        self.assertIn("/home/u/.local/bin/lanmouse stop", off)
        self.assertEqual(start_at.load(self.home)["place"], "work")

    def test_an_older_leave_rule_is_made_again_at_login(self):
        """Made before the phone's leavings (#5790): only that rule is made again, and once."""
        start_at.save(self.home, {"mode": "place", "place": "work", "rules": ["ra", "rb"]})
        start_at.refresh(self.home, "lanmouse", self.rules)
        self.assertEqual([c[:2] for c in self.calls], [["add", "place.current"], ["remove", "rb"]])
        self.assertIn("was eq work", self.calls[0])
        self.assertEqual(start_at.load(self.home), {"mode": "place", "place": "work", "rules": ["ra", "r1"], "made": 2})
        start_at.refresh(self.home, "lanmouse", self.rules)
        self.assertEqual(len(self.calls), 2)

    def test_an_older_rule_that_couldnt_go_goes_at_the_next_login(self):
        start_at.save(self.home, {"mode": "place", "place": "work", "rules": ["ra", "rb"]})

        def busy(args):
            if args[0] == "remove":
                raise RuntimeError("busy")
            return self.rules(args)
        with self.assertRaises(RuntimeError):
            start_at.refresh(self.home, "lanmouse", busy)
        self.assertEqual(start_at.load(self.home)["rules"], ["ra", "r1", "rb"])
        self.calls.clear()
        start_at.refresh(self.home, "lanmouse", self.rules)
        self.assertEqual((self.calls, start_at.load(self.home)["rules"]), ([["remove", "rb"]], ["ra", "r1"]))

    def test_another_choice_removes_only_its_own(self):
        start_at.apply(self.home, "work", "lanmouse", self.rules)
        self.gone.add("r1")   # removed by hand meanwhile
        self.calls.clear()
        choice = start_at.apply(self.home, "login", "lanmouse", self.rules)
        self.assertEqual(self.calls, [["remove", "r1"], ["remove", "r2"]])
        self.assertEqual(choice, {"mode": "login", "place": "", "rules": [], "made": 2})

    def test_a_failed_add_leaves_nothing_untracked(self):
        start_at.apply(self.home, "work", "lanmouse", self.rules)
        real = self.rules

        def second_add_fails(args):
            if args[0] == "add" and "was eq home" in args:
                raise RuntimeError("rules: can't write rules.json")
            return real(args)
        with self.assertRaises(RuntimeError):
            start_at.apply(self.home, "home", "lanmouse", second_add_fails)
        # The old rules are gone, the new "on at home" rule is kept to be removed later, and the menu says by hand
        self.assertEqual(start_at.load(self.home), {"mode": "manual", "place": "", "rules": ["r3"], "made": 2})
        self.calls.clear()
        start_at.apply(self.home, "manual", "lanmouse", self.rules)
        self.assertEqual(self.calls, [["remove", "r3"]])

    def test_unreadable_choice_is_by_hand(self):
        os.makedirs(os.path.dirname(start_at.path(self.home)))
        with open(start_at.path(self.home), "w") as f:
            f.write("{nope")
        self.assertEqual(start_at.load(self.home), {"mode": "manual", "place": "", "rules": [], "made": 1})


def journal(*lines, t=1796000000.0):
    """`journalctl -o short-unix` lines, 10 ms apart unless a line gives its own offset as (seconds, text)."""
    out = []
    for i, line in enumerate(lines):
        dt, text = line if isinstance(line, tuple) else (i * 0.01, line)
        out.append(f"{t + dt:.6f} host lan-mouse[42]: {text}")
    return "\n".join(out) + "\n"


CROSSING = [
    "[INFO lan_mouse::service] entering client 0 ...",
    "[INFO lan_mouse::capture] client 0 acknowledged the connection!",
    "[INFO lan_mouse::capture] client 0 acknowledged the connection!",
    "[INFO lan_mouse::capture] releasing capture: left remote client device region",
    "[INFO lan_mouse::service] leaving client 0 ...",
    "[INFO lan_mouse::capture] client 0 acknowledged the connection!",
]


class Detect(unittest.TestCase):
    def detect(self, text, **env):
        with tempfile.NamedTemporaryFile("w", suffix=".log") as f:
            f.write(text)
            f.flush()
            res = subprocess.run([WATCHDOG, "--test", f.name], capture_output=True, text=True,
                                 env={**os.environ, **{k: str(v) for k, v in env.items()}}, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr)
        return [line.split(" ", 1)[1] for line in res.stdout.splitlines()]

    def test_crossing(self):
        # The peer's acknowledgements are no crossing
        self.assertEqual(self.detect(journal(*CROSSING)), ["enter 0", "leave 0"])

    def test_stuck_release(self):
        lines = [(i * 0.04, "releasing capture: left remote client device region") for i in range(80)]
        self.assertEqual(self.detect(journal(*lines)), ["stuck 60"])

    def test_burst_of_normal_crossings(self):
        lines = [(i * 0.008, "releasing capture: left remote client device region") for i in range(41)]
        self.assertEqual(self.detect(journal(*lines)), [])

    def test_portal_and_capture(self):
        text = journal("xdg-desktop-portal.service: Failed with result 'core-dump'.", "input capture exited")
        # One crash, one restart: the second line falls in the cooldown
        self.assertEqual(self.detect(text), ["portal xdg-desktop-portal.service"])


# Crossing with modifiers held (#5282), on a model of the three programs between this keyboard and the Mac:
# - Hyprland with input-capture:capture_modifiers off (src/managers/input/InputManager.cpp, onKeyboardKey and
#   onKeyboardMod): while captured a key goes to the captured keyboard; a modifier change makes its keyboard the active
#   one (SeatManager::setKeyboard), and a new active keyboard replaces the captured keyboard (CInputCaptureResource::
#   updateKeymap, CEis::resetKeyboard) with one that emulates only from the next crossing on: libeis drops its keys.
#   A modifier held before the capture starts isn't passed on.
# - Lan Mouse (src/capture.rs, release_capture): on leaving it sends a release for every key it passed on as held and
#   clears the modifiers.
# - The Mac (input-emulation/src/macos.rs, update_modifiers): left and right of a modifier are one flag; Caps Lock
#   (Hyper here) toggles its lock on a press.
LEFTMETA, RIGHTMETA, LEFTSHIFT, RIGHTSHIFT, LEFTCTRL, LEFTALT, RIGHTALT, CAPSLOCK, KEY_A = 125, 126, 42, 54, 29, 56, 100, 58, 30
MAC_FLAGS = {LEFTMETA: "cmd", RIGHTMETA: "cmd", LEFTSHIFT: "shift", RIGHTSHIFT: "shift", LEFTCTRL: "ctrl", 97: "ctrl",
             LEFTALT: "alt", RIGHTALT: "alt"}
MODIFIERS = set(MAC_FLAGS) | {CAPSLOCK}


class Mac:
    def __init__(self):
        self.flags, self.typed = set(), []

    def key(self, code, value):
        if code == CAPSLOCK:
            if value:
                self.flags ^= {"capslock"}
        elif code in MAC_FLAGS:
            (self.flags.add if value else self.flags.discard)(MAC_FLAGS[code])
        elif value:
            self.typed.append(code)

    def clear_modifiers(self):
        self.flags.clear()


class Desk:
    """This computer's Hyprland and Lan Mouse, with the Mac on the right."""

    def __init__(self):
        self.mac = Mac()
        self.active = "keyd"          # Hyprland's active keyboard: keyd's virtual one has every physical key
        self.captured = self.emulating = False
        self.held = set()             # what Lan Mouse passed on as held

    def cross(self):
        self.captured = self.emulating = True

    def leave(self):
        for code in sorted(self.held):
            self.mac.key(code, 0)
        self.held.clear()
        self.mac.clear_modifiers()
        self.captured = self.emulating = False

    def key(self, code, value, keyboard="keyd"):
        if self.captured and self.emulating:
            (self.held.add if value else self.held.discard)(code)
            self.mac.key(code, value)
        if code in MODIFIERS and keyboard != self.active:
            self.active = keyboard
            if self.captured:
                self.emulating = False


class CrossingWithModifiersHeld(unittest.TestCase):
    def test_held_at_the_edge_leaves_the_mac_clear(self):
        """⌘, Hyper and ⇧ held while crossing and let go of at the edge: the Mac has none down, there and after."""
        desk = Desk()
        for code in (LEFTMETA, CAPSLOCK, LEFTSHIFT):
            desk.key(code, 1)
        desk.cross()
        for code in (LEFTSHIFT, CAPSLOCK, LEFTMETA):
            desk.key(code, 0)
        self.assertEqual(desk.mac.flags, set())
        desk.key(KEY_A, 1)
        desk.key(KEY_A, 0)
        self.assertEqual(desk.mac.typed, [KEY_A])
        # ⌘ pressed and held over there comes back with the pointer: Lan Mouse lets go of it on leaving
        desk.key(RIGHTMETA, 1)
        self.assertEqual(desk.mac.flags, {"cmd"})
        desk.leave()
        self.assertEqual(desk.mac.flags, set())

    def test_a_keyboard_of_its_own_left_cmd_down(self):
        """#5272's taps on arrival, from a virtual keyboard: the first ⌘ press got there, its release and every key
        after it didn't (Jari's ⌘-click and dead keys on 16.12.2026). So the plugin has none."""
        desk = Desk()
        desk.cross()
        for code, value in ((LEFTMETA, 1), (LEFTSHIFT, 1), (LEFTSHIFT, 0), (LEFTMETA, 0)):
            desk.key(code, value, keyboard="nightdrive-lan-mouse-modifiers")
        desk.key(KEY_A, 1)
        self.assertEqual((desk.mac.flags, desk.mac.typed), ({"cmd"}, []))

    def test_the_plugin_makes_no_keyboard(self):
        """No input device of its own (uinput, wtype, ydotool) and no helper beside the watchdog: a key from another
        keyboard while the pointer is over there does what the test above shows."""
        found = []
        for folder in ("bin", "lib"):
            for name in sorted(os.listdir(os.path.join(HERE, folder))):
                path = os.path.join(HERE, folder, name)
                if not os.path.isfile(path):
                    continue
                with open(path) as f:
                    for n, line in enumerate(f, 1):
                        code = line.split("#", 1)[0]
                        for word in ("uinput", "UInput", "evdev", "wtype", "ydotool", "coproc"):
                            if word in code:
                                found.append(f"{folder}/{name}:{n}: {word}")
        self.assertEqual(found, [])

    def test_watchdog_follows_a_crossing(self):
        """The watchdog itself, with the journal and systemd stood in for: the state follows the crossing and back."""
        tmp = tempfile.mkdtemp()
        fake = os.path.join(tmp, "bin")
        os.makedirs(fake)
        with open(os.path.join(tmp, "journal"), "w") as f:
            f.write(journal(*CROSSING))
        for name, body in {"journalctl": f"#!/bin/bash\ncat '{tmp}/journal'\n", "systemctl": "#!/bin/bash\nexit 0\n"}.items():
            with open(os.path.join(fake, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(fake, name), 0o755)
        env = {"PATH": fake + os.pathsep + os.environ["PATH"], "HOME": tmp, "XDG_RUNTIME_DIR": tmp,
               "NIGHTDRIVE_SIGNALS": "/bin/false"}
        res = subprocess.run([WATCHDOG], capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual((res.returncode, res.stderr), (0, ""))
        with open(os.path.join(tmp, "nightdrive-lan-mouse.state")) as f:
            state = st.parse_state(f.read())
        self.assertEqual((state["on"], state["at"]), (-1, 1796000000))   # back here, at the leave's second


if __name__ == "__main__":
    unittest.main()
