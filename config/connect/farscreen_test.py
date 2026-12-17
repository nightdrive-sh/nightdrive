#!/usr/bin/env python3
"""The screen nightdrive connect makes on the other computer for its window (#5071): `.github/ci/check.py --test
config/connect/farscreen_test.py`. farscreen.py against a made-up Hyprland, which keeps monitors, workspaces and windows
and does the few dispatches it is given. Checked: the workspace that comes and goes back, one chosen while looking, a
mouse at the computer itself left alone, floating windows fitted and put back, a reload that drops the size, a killed
share's screen swept, and a Hyprland that can't make one."""

import json
import os
import re
import socket
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import farscreen  # noqa: E402

SID = "0123abcd0123abcd"
NAME = "HEADLESS-CONNECT-0123abcd"


class Hypr:
    """One screen, 3840x2160 at 1.25, with workspaces 1 (shown: a tiled and a floating window) and 2."""

    def __init__(self):
        self.mons = {"DP-1": self.monitor("DP-1", 3840, 2160, 1.25, 0, 0, 1, True)}
        self.spaces = {1: "DP-1", 2: "DP-1"}
        self.names = {}
        self.wins = {"0xa": [1, False, 12, 48, 3048, 1668], "0xb": [1, True, 2000, 900, 900, 700],
                     "0xc": [2, False, 12, 48, 3048, 1668]}
        self.lua, self.keeps_size, self.auto = True, True, False
        self.deaf = 0   # how many times hyprctl now fails to answer
        self.ours, self.theirs = socket.socketpair()

    @staticmethod
    def monitor(name, w, h, scale, x, y, ws, focused=False):
        return {"name": name, "width": w, "height": h, "scale": scale, "x": x, "y": y, "focused": focused,
                "activeWorkspace": {"id": ws, "name": str(ws)}, "reserved": [0, 36, 0, 0], "transform": 0,
                "dpmsStatus": True}

    def event(self, text):
        self.theirs.sendall(text.encode() + b"\n")

    def show(self, mon, ws):
        self.mons[mon]["activeWorkspace"] = {"id": ws, "name": self.names.get(ws, str(ws))}

    def focus(self, mon):
        for n, m in self.mons.items():
            if n == mon and not m["focused"]:
                self.event(f"focusedmon>>{n},{m['activeWorkspace']['name']}")
            m["focused"] = n == mon

    def go(self, ws):
        """What a workspace's key or its number in the bar does."""
        mon = self.spaces.setdefault(ws, next(n for n, m in self.mons.items() if m["focused"]))
        self.show(mon, ws)
        self.focus(mon)

    def move(self, ws, mon):
        old = self.spaces[ws]
        if old == mon:
            return
        was_shown = self.mons[old]["activeWorkspace"]["id"] == ws
        self.spaces[ws] = mon
        dx, dy = (self.mons[mon][k] - self.mons[old][k] for k in ("x", "y"))
        for w in self.wins.values():
            if w[0] == ws:
                w[2] += dx
                w[3] += dy
        if was_shown:
            rest = [w for w, m in self.spaces.items() if m == old and w > 0]
            if not rest:
                rest = [next(n for n in range(1, 99) if n not in self.spaces)]
                self.spaces[rest[0]] = old
            self.show(old, rest[0])
            if self.mons[old]["focused"]:
                self.show(mon, ws)
                self.focus(mon)
        self.event(f"moveworkspace>>{ws},{mon}")

    def run(self, cmd, env, timeout=5):
        if self.deaf:
            self.deaf -= 1
            return ""
        if cmd[:2] == ["hyprctl", "eval"]:
            return self.eval(cmd[2])
        if cmd[:3] == ["hyprctl", "output", "create"]:
            self.spaces[-5], self.names[-5] = cmd[4], "name"
            self.mons[cmd[4]] = self.monitor(cmd[4], 1920, 1080, 1, 3072, 0, -5)
        elif cmd[:3] == ["hyprctl", "output", "remove"]:
            self.mons.pop(cmd[3], None)
        elif cmd[-1] == "monitors":
            return json.dumps(list(self.mons.values()))
        elif cmd[-1] == "workspaces":
            return json.dumps([{"id": w, "name": NAME if w < 0 else self.names.get(w, str(w)), "monitor": m}
                               for w, m in self.spaces.items()])
        elif cmd[-1] == "clients":
            return json.dumps([{"address": a, "workspace": {"id": w[0]}, "floating": w[1], "fullscreen": 0,
                                "at": w[2:4], "size": w[4:6]} for a, w in self.wins.items()])
        return ""

    def eval(self, code):
        if not self.lua:
            return "error: eval is only for a Lua config"
        for m in re.finditer(r'hl\.monitor\(\{ output = "(\S+)", mode = "(\d+)x(\d+)@60", scale = ([\d.]+), '
                             r'position = "(-?\d+)x(-?\d+)"', code):
            if m[1] in self.mons and self.keeps_size:
                self.mons[m[1]].update(width=int(m[2]), height=int(m[3]), scale=float(m[4]), x=int(m[5]), y=int(m[6]))
                if self.auto:   # Hyprland puts a screen without a place of its own right of those that have one
                    self.mons["DP-1"]["x"] = int(m[5]) + int(int(m[2]) / float(m[4]))
        m = re.search(r"a\.id == (-?\d+)\) then hl\.dispatch\(hl\.dsp\.focus\(\{ workspace = (\d+) ", code)
        if m and not any(x["focused"] and x["activeWorkspace"]["id"] == int(m[1]) for x in self.mons.values()):
            self.go(int(m[2]))
        for m in re.finditer(r'workspace\.move\(\{ workspace = (\d+), monitor = "(\S+)" ', code):
            self.move(int(m[1]), m[2])
        for m in re.finditer(r'hl\.get_monitor\("(\S+)"\).*?set_workspace\("(\d+)"\)', code):
            a = self.mons[m[1]]["activeWorkspace"]["id"]
            if m[1] == NAME or not any(w[0] == a for w in self.wins.values()):
                self.show(m[1], int(m[2]))
        for kind, x, y, a in re.findall(r'window\.(resize|move)\(\{ x = (-?\d+), y = (-?\d+), exact = true, '
                                        r'window = "address:(\w+)"', code):
            i = 4 if kind == "resize" else 2
            self.wins[a][i:i + 2] = [int(x), int(y)]
        return "ok"


class Looked(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = os.path.join(self.tmp.name, SID)
        self.h = Hypr()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.h.ours.close)
        self.addCleanup(self.h.theirs.close)
        farscreen.SETTLE = 0
        farscreen.MAKE_WAIT = 0.5
        farscreen.LEAVE_WAIT = 3

    def screen(self, size="2400x1400@2"):
        s = farscreen.Screen(self.h.run, {"HYPRLAND_INSTANCE_SIGNATURE": "x"}, self.base, farscreen.parse(size))
        s.listen = lambda: setattr(s, "events", self.h.ours)
        self.at = None
        s.pointer = lambda: self.at
        s.ended = lambda: False
        return s

    def made(self, **kw):
        s = self.screen(**kw)
        self.assertEqual(s.make(), "")
        return s

    def where(self):
        return {n: m["activeWorkspace"]["id"] for n, m in self.h.mons.items()}

    def files(self):
        return sorted(f[len(SID):] for f in os.listdir(self.tmp.name))

    def test_only_checked_sizes(self):
        self.assertEqual(farscreen.parse("2400x1400@1.333333"), (2400, 1400, 1.333333))
        for bad in ("", "2400x1400", "10x10@2", "2400x1400@9", "9000x900@1", '2400x1400@2"', "2400x1400@0.1", None):
            self.assertIsNone(farscreen.parse(bad), bad)

    def test_the_workspace_comes_and_goes_home(self):
        desk = dict(self.h.mons["DP-1"])
        before = {a: list(w) for a, w in self.h.wins.items()}
        s = self.made()
        m = self.h.mons[NAME]
        self.assertEqual((m["width"], m["height"], m["scale"], m["x"], m["y"]), (2400, 1400, 2, 3072, 0))
        self.assertEqual(self.where(), {"DP-1": 2, NAME: 1})
        self.assertTrue(m["focused"])
        for k in ("width", "height", "scale", "x", "y"):   # the computer's own screen doesn't change
            self.assertEqual(self.h.mons["DP-1"][k], desk[k])
        with open(self.base + ".screen") as f:   # config/hypr/connect-display.lua's
            self.assertEqual(f.read(), f"{NAME} 2400x1400@60 3072x0 2\n")
        s.leave()
        self.assertEqual(self.where(), {"DP-1": 1})
        self.assertEqual(self.h.wins, before)
        self.assertEqual(self.files(), [])

    def test_a_floating_window_is_fitted_and_grows_back(self):
        s = self.made()
        # 1200x700 logical, the bar 36 of them: 2000,900 900x700 is past both edges
        self.assertEqual(self.h.wins["0xb"][2:], [3072 + 292, 44, 900, 648])
        s.resize(farscreen.parse("6400x3600@2"))
        self.assertEqual(self.h.wins["0xb"][2:], [3072 + 2000, 900, 900, 700])
        s.resize(farscreen.parse("2400x1400@2"))
        self.h.wins["0xb"][2:4] = [3072 + 100, 44]   # moved by hand while looking: it stays so
        s.leave()
        self.assertEqual(self.h.wins["0xb"][2:], [100, 44, 900, 648])

    def test_a_workspace_chosen_while_looking_comes_too(self):
        s = self.made()
        self.h.go(2)
        self.h.focus(NAME)   # the viewer's pointer moves on at once and has the focus back: still theirs
        self.assertTrue(s.read())
        self.assertEqual(self.where()[NAME], 2)
        self.assertTrue(self.h.mons[NAME]["focused"])
        s.leave()
        self.assertEqual(self.where(), {"DP-1": 2})
        self.assertEqual([self.h.spaces[w] for w in (1, 2)], ["DP-1", "DP-1"])

    def test_someone_at_the_computer_keeps_the_workspace_there(self):
        s = self.made()
        self.at = (3060, 400)   # their mouse came over the edge between the two
        self.h.focus("DP-1")
        self.assertTrue(s.read())
        self.assertEqual(self.where(), {"DP-1": 2, NAME: 1})
        s.leave()   # they are working: what was looked at goes behind theirs
        self.assertEqual(self.where(), {"DP-1": 2})
        self.assertEqual(self.h.spaces[1], "DP-1")

    def test_another_look_beginning_is_not_a_choice(self):
        s = self.made()
        self.h.event("focusedmon>>DP-1,2")   # farscreen.py's own steps for the other one
        self.h.event("focusedmon>>HEADLESS-CONNECT-ffff0000,2")
        self.assertTrue(s.read())
        self.assertEqual(self.where()[NAME], 1)

    def test_a_reload_gets_its_size_back(self):
        s = self.made()
        self.h.mons[NAME].update(width=1920, height=1080, scale=1)
        self.h.event("configreloaded>>")
        self.assertTrue(s.read())
        self.assertEqual((self.h.mons[NAME]["width"], self.h.mons[NAME]["scale"]), (2400, 2))

    def test_a_workspace_a_rule_took_back_returns(self):
        s = self.made()
        self.h.move(1, "DP-1")   # as a reload does with a persistent one (display.lua's SIDE_WORKSPACE)
        self.assertTrue(s.read())
        self.assertEqual(self.where()[NAME], 1)

    def test_gone_when_removed_there_or_never_made(self):
        s = self.made()
        self.h.mons.pop(NAME)
        self.h.event(f"monitorremoved>>{NAME}")
        self.assertFalse(s.read())
        s.leave()
        self.assertEqual(self.files(), [])

    def test_a_hyprland_that_cant(self):
        self.h.lua = False
        self.assertIn("isn't Lua", self.screen().make())
        self.assertEqual((self.where(), self.files()), ({"DP-1": 1}, []))
        self.h.lua, self.h.keeps_size = True, False
        self.assertIn("didn't give", self.screen().make())
        self.assertEqual((self.where(), self.files()), ({"DP-1": 1}, []))

    def test_a_killed_shares_screen_is_swept(self):
        before = {a: list(w) for a, w in self.h.wins.items()}
        self.made()   # and nothing more of it: SIGKILL
        farscreen.sweep(self.h.run, {"HYPRLAND_INSTANCE_SIGNATURE": "x"}, self.base)
        self.assertEqual((self.where(), self.h.wins, self.files()), ({"DP-1": 1}, before, []))

    def test_a_hyprland_slow_to_answer_still_loses_the_screen(self):
        for deaf in (1, 3):
            s = self.made()
            self.h.deaf = deaf
            self.assertTrue(s.leave())
            self.assertEqual((self.where(), self.files()), ({"DP-1": 1}, []), deaf)
        s = self.made()
        self.h.deaf = 1
        s.resize(farscreen.parse("1600x900@1"))   # no answer: not put over the computer's own screen
        self.assertEqual(self.h.mons[NAME]["x"], 3072)
        self.h.deaf = 99
        farscreen.LEAVE_WAIT = 0
        self.assertFalse(s.leave())
        self.assertEqual(self.files(), [".home", ".screen"])   # what the next share's sweep goes by
        self.h.deaf = 0
        self.assertTrue(farscreen.sweep(self.h.run, {"HYPRLAND_INSTANCE_SIGNATURE": "x"}, self.base))
        self.assertEqual((self.where(), self.files()), ({"DP-1": 1}, []))

    def test_a_desk_that_would_move_gets_no_screen(self):
        self.h.auto = True
        self.assertIn("they would move", self.screen().make())
        self.assertEqual((self.where(), self.files()), ({"DP-1": 1}, []))

    def test_beside_the_desk_once_another_look_ends(self):
        other = "HEADLESS-CONNECT-ffff0000"
        self.h.mons[other] = self.h.monitor(other, 2400, 1400, 2, 3072, 0, 7)
        s = self.made()
        self.assertEqual(self.h.mons[NAME]["x"], 3072 + farscreen.APART)
        self.h.mons.pop(other)
        self.h.event(f"monitorremoved>>{other}")
        self.assertTrue(s.read())
        self.assertEqual(self.h.mons[NAME]["x"], 3072)   # where the mouse gets over to the desk

    def test_a_narrow_window_at_the_edge_is_chosen_not_crossed_to(self):
        s = self.made()
        self.h.wins["0xc"] = [2, True, 2722, 100, 350, 600]
        self.at = (2897, 400)   # its middle, 175 px from the edge: warped there
        self.h.go(2)
        self.assertTrue(s.read())
        self.assertEqual(self.where()[NAME], 2)

    def test_a_name_is_never_code(self):
        self.assertEqual(farscreen.selector(3, 'x" })) os.exit('), "3")
        self.assertEqual(farscreen.lua('a"b\\c'), '"a\\034b\\092c"')


if __name__ == "__main__":
    unittest.main()
