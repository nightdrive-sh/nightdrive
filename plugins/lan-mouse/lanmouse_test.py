#!/usr/bin/env python3
"""Lan Mouse's plugin (#5272) with stand-ins for Lan Mouse, systemd, the journal and the rules:
`.github/ci/check.py --test plugins/lan-mouse/lanmouse_test.py`.

- `cli list` and the watchdog's state make the status the menu, the bar and Claude read;
- Start makes its two rules at a place and removes only its own;
- the watchdog's log reading: crossings, the peer's acknowledgement, stuck releases, a crashed portal;
- a crossing with ⌘ held: the watchdog has the modifiers released once the peer acknowledged it, and on a model of the
  Mac's side (lan-mouse's input-emulation/src/macos.rs) the click that follows is a plain click.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import modifiers  # noqa: E402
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
        self.assertEqual(choice, {"mode": "place", "place": "work", "rules": ["r1", "r2"]})
        on, off = self.calls
        self.assertEqual(on[:6], ["add", "place.current", "--if", "place eq work", "--login", "--run"])
        self.assertEqual(on[6], "/home/u/.local/bin/lanmouse start")
        self.assertEqual(off[:4], ["add", "place.leave", "--if", "place eq work"])
        self.assertIn("/home/u/.local/bin/lanmouse stop", off)
        self.assertEqual(start_at.load(self.home)["place"], "work")

    def test_another_choice_removes_only_its_own(self):
        start_at.apply(self.home, "work", "lanmouse", self.rules)
        self.gone.add("r1")   # removed by hand meanwhile
        self.calls.clear()
        choice = start_at.apply(self.home, "login", "lanmouse", self.rules)
        self.assertEqual(self.calls, [["remove", "r1"], ["remove", "r2"]])
        self.assertEqual(choice, {"mode": "login", "place": "", "rules": []})

    def test_a_failed_add_leaves_nothing_untracked(self):
        start_at.apply(self.home, "work", "lanmouse", self.rules)
        real = self.rules

        def second_add_fails(args):
            if args[0] == "add" and args[1] == "place.leave":
                raise RuntimeError("rules: can't write rules.json")
            return real(args)
        with self.assertRaises(RuntimeError):
            start_at.apply(self.home, "home", "lanmouse", second_add_fails)
        # The old rules are gone, the new "on at home" rule is kept to be removed later, and the menu says by hand
        self.assertEqual(start_at.load(self.home), {"mode": "manual", "place": "", "rules": ["r3"]})
        self.calls.clear()
        start_at.apply(self.home, "manual", "lanmouse", self.rules)
        self.assertEqual(self.calls, [["remove", "r3"]])

    def test_unreadable_choice_is_by_hand(self):
        os.makedirs(os.path.dirname(start_at.path(self.home)))
        with open(start_at.path(self.home), "w") as f:
            f.write("{nope")
        self.assertEqual(start_at.load(self.home), {"mode": "manual", "place": "", "rules": []})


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
        # The release comes once per crossing, after the peer took it; a leave's acknowledgement is no crossing
        self.assertEqual(self.detect(journal(*CROSSING)), ["enter 0", "acked 0", "leave 0"])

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


# The Mac's side, after lan-mouse's input-emulation/src/macos.rs: a modifier key's press and release set and clear its
# flag, Modifiers sets the whole state, and a click carries the flags as they are
NUM = {"KEY_LEFTMETA": 125, "KEY_LEFTSHIFT": 42, "KEY_LEFTCTRL": 29, "KEY_LEFTALT": 56, "KEY_RIGHTALT": 100}
MAC_FLAGS = {125: "cmd", 126: "cmd", 42: "shift", 54: "shift", 29: "ctrl", 97: "ctrl", 56: "alt", 100: "altgr"}


class Mac:
    def __init__(self):
        self.flags = set()

    def key(self, code, value):
        flag = MAC_FLAGS.get(code)
        if flag:
            (self.flags.add if value else self.flags.discard)(flag)

    def modifiers(self, depressed):
        self.flags = set(depressed)

    def click(self):
        return sorted(self.flags)


class FakeDevice:
    def __init__(self, mac):
        self.mac, self.events = mac, []

    def write(self, kind, code, value):
        self.events.append((code, value))
        self.mac.key(code, value)

    def syn(self):
        pass


class CrossingWithModifierHeld(unittest.TestCase):
    def test_watchdog_releases_after_the_peer_acknowledges(self):
        """The watchdog itself, with the journal, systemd and the modifier keyboard stood in for."""
        tmp = tempfile.mkdtemp()
        fake = os.path.join(tmp, "bin")
        os.makedirs(fake)
        got = os.path.join(tmp, "released")
        with open(os.path.join(tmp, "journal"), "w") as f:
            f.write(journal(*CROSSING))
        scripts = {
            "journalctl": f"#!/bin/bash\ncat '{tmp}/journal'\n",
            "systemctl": "#!/bin/bash\nexit 0\n",
            "helper": f"#!/bin/bash\nwhile read -r l; do echo \"$l\" >> '{got}'; done\n",
        }
        for name, body in scripts.items():
            with open(os.path.join(fake, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(fake, name), 0o755)
        env = {"PATH": fake + os.pathsep + os.environ["PATH"], "HOME": tmp, "XDG_RUNTIME_DIR": tmp,
               "LANMOUSE_MODIFIERS": os.path.join(fake, "helper"), "NIGHTDRIVE_SIGNALS": "/bin/false"}
        res = subprocess.run([WATCHDOG], capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr)
        for _ in range(50):   # the helper ends after the watchdog, as its pipe closes
            if os.path.exists(got):
                break
            time.sleep(0.05)
        with open(got) as f:
            self.assertEqual(f.read().split(), ["release", "1796000000"])   # with the crossing's time
        with open(os.path.join(tmp, "nightdrive-lan-mouse.state")) as f:
            self.assertEqual(st.parse_state(f.read())["on"], -1)   # back here after the leave

    def codes(self):
        return [[NUM[k] for k in g] for g in modifiers.GROUPS]

    def test_click_after_crossing_with_cmd_held_is_plain(self):
        mac = Mac()
        # ⌘ held while crossing: the capture's first modifier state says so, and its release stays on this side
        mac.modifiers({"cmd"})
        self.assertEqual(mac.click(), ["cmd"])   # without the plugin: a ⌘-click
        modifiers.release(FakeDevice(mac), self.codes(), sleep=lambda s: None)
        self.assertEqual(mac.click(), [])

    def test_hyper_parts_and_shift(self):
        mac = Mac()
        mac.modifiers({"cmd", "ctrl", "alt", "shift", "altgr"})
        modifiers.release(FakeDevice(mac), self.codes(), sleep=lambda s: None)
        self.assertEqual(mac.click(), [])

    def test_never_a_modifier_alone(self):
        """A lone Super opens Windows' Start menu and GNOME's overview, a lone Alt a menu bar: each one's press and
        release has another key pressed between them, and Alt never meets Shift (Windows' layout switch)."""
        device = FakeDevice(Mac())
        modifiers.release(device, self.codes(), sleep=lambda s: None)
        held, between = [], {}
        for code, value in device.events:
            if value:
                for k in held:
                    between.setdefault(k, set()).add(code)
                held.append(code)
            else:
                self.assertTrue(between.get(code) or any(code in v for k, v in between.items() if k != code),
                                f"key {code} pressed and let go of alone")
                held.remove(code)
            alt_shift = {NUM["KEY_LEFTALT"], NUM["KEY_LEFTSHIFT"]}
            self.assertFalse(alt_shift <= set(held), "Alt and Shift held together")
        self.assertEqual(held, [])
        self.assertNotIn("KEY_CAPSLOCK", modifiers.KEYS)   # the Mac would toggle its lock

    def test_bounce_back_presses_nothing(self):
        """Lan Mouse logs enter, acknowledged and leave within 10 ms on a return: by the time the helper reads the
        state the pointer is back, and nothing is pressed (on this computer, where the keys would land)."""
        tmp = tempfile.mkdtemp()
        state = os.path.join(tmp, "state")
        with open(state, "w") as f:
            f.write("on=-1\nat=1796000001\nlost=0\ngave_up=0\n")
        self.assertFalse(modifiers.still_there(state, "1796000000"))
        with open(state, "w") as f:
            f.write("on=0\nat=1796000000\nlost=0\ngave_up=0\n")
        self.assertTrue(modifiers.still_there(state, "1796000000"))
        self.assertFalse(modifiers.still_there(state, "1796000005"))   # a later crossing: its own release comes
        self.assertFalse(modifiers.still_there(os.path.join(tmp, "none"), "1796000000"))


if __name__ == "__main__":
    unittest.main()
