#!/usr/bin/env python3
"""Garage's own keys, and what its shared ones ask of garage-ctl (#5698), beside appkeys_test.py. garage-ctl is a stand-in
that lists three made-up machines and writes down what it is asked. APPKEYS_ROOT: another checkout's app."""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

HERE = os.environ.get("APPKEYS_ROOT") or ROOT
CTL = "plugins/garage/app/VmCtl.qml"
STUB = """#!/bin/sh
case $1 in
    list) cat "$HOME/vms.json" ;;
    images) echo '[]' ;;
    *) echo "$*" >> "$HOME/calls" ;;
esac
"""


def vm(name, state, snapshots):
    return {"name": name, "state": state, "running": state != "stopped", "shown": False, "mem": 2048, "cpus": 2, "disk": 20,
            "used": 5, "iso": "", "ssh": 2300, "user": "test", "error": "",
            "snapshots": [{"tag": "s%d" % i, "name": "snap%d" % i, "date": "2026-10-0%dT12:00:00" % (i + 1), "size": 1 << 20}
                          for i in range(snapshots)]}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    def open(self, *vms):
        path = Path(HERE, CTL)
        ctl = path.read_text().replace('Quickshell.shellDir + "/../bin/garage-ctl"', 'Quickshell.env("HOME") + "/.local/bin/garage-ctl"')
        self.app = appkeys.App("plugins/garage/app", lambda home, env: (home / "vms.json").write_text(json.dumps(vms)),
                               stubs={"garage-ctl": STUB}, root=HERE, stand_ins={CTL: ctl})
        self.addCleanup(self.app.close)
        self.app.until(lambda s: len(s["nav"]) >= len(vms) and any("ssh " in t for t in s["texts"]) or not vms)

    def asked(self, *keys):
        """What garage-ctl was asked by the keys."""
        calls = self.app.home / "calls"
        calls.unlink(missing_ok=True)
        self.app.press(*keys)
        return calls.read_text().splitlines() if calls.exists() else []

    def on(self):
        """The machine whose page shows."""
        return next(t[4:] for t in self.app.state()["texts"] if t.startswith("ssh "))

    def snapshot(self):
        return self.app.state()["lists"][0]["current"]

    def in_list(self):
        return "SnapshotList" in self.app.state()["focus"]

    def test_power(self):
        # The same from the page and from its snapshots, where ⏎ restores. In this order: the window takes a paused
        # machine as paused before the list says so
        keys = (("Return", "display runs"), ("o", "display runs"), ("p", "clip runs --clipboard"),
                ("shift+p", "type runs --clipboard"), ("Space", "pause runs"), ("s", "stop runs"), ("shift+s", "kill runs"))
        for way, there in (([], keys), (["Tab"], keys[1:])):
            self.open(vm("runs", "running", 2))
            self.app.press(*way)
            for key, call in there:
                with self.subTest(key=key, way=way):
                    self.assertEqual(self.asked(key), [call])
            self.app.close()

    def test_free(self):
        # Keys of the shared meanings that Garage leaves alone, and letters with ⌘
        self.open(vm("runs", "running", 2))
        for way in ([], ["Tab"]):
            self.assertEqual(self.asked(*way, "v", "ctrl+v", "shift+Insert", "ctrl+c", "ctrl+Insert", "ctrl+s", "ctrl+p", "x", "/"), [])
            self.assertEqual(self.app.state()["panels"], [])

    def test_start(self):
        self.open(vm("still", "stopped", 2))
        self.assertEqual(self.asked("Tab", "s"), ["start still"])

    def test_snapshots(self):
        self.open(vm("still", "stopped", 3), vm("other", "stopped", 1))
        self.app.press("l", "j")
        self.assertEqual((self.in_list(), self.snapshot()), (True, 1))
        for key, panel in (("Return", "AppConfirm"), ("c", "AppPrompt"), ("r", "AppPrompt"), ("d", "AppConfirm"),
                           ("meta+BackSpace", "AppConfirm"), ("t", "AppPrompt")):
            with self.subTest(key=key):
                s = self.app.press(key)
                self.assertEqual(s["panels"], [panel])
                self.assertTrue(key == "t" or any("snap1" in x for x in [*s["texts"], s["typed"]]), s["texts"])
                self.assertEqual(self.app.press("Escape")["panels"], [])
                self.assertEqual((self.in_list(), self.snapshot()), (True, 1))
        self.assertEqual(self.asked("Return", "Return"), ["restore still s1"])
        self.assertTrue(self.in_list())
        for key in ("h", "Left", "Escape", "Tab"):
            self.app.press(key)
            self.assertFalse(self.in_list(), key)
            self.app.press("Tab")
            self.assertTrue(self.in_list(), key)

    def test_machines(self):
        self.open(vm("first", "stopped", 2), vm("second", "stopped", 2), vm("bare", "stopped", 0))
        self.app.press("Tab", "ctrl+Down")
        self.assertEqual((self.on(), self.in_list()), ("second", True))     # its snapshots keep the keys
        self.app.press("ctrl+Down")
        self.assertEqual((self.on(), self.in_list()), ("bare", False))      # it has none
        self.app.press("k")
        self.assertEqual(self.on(), "second")
        self.app.press("Tab", "1")
        self.assertEqual((self.on(), self.in_list()), ("first", False))
        for key in ("r", "d", "meta+BackSpace"):
            s = self.app.press(key)
            self.assertEqual(s["panels"], ["AppPrompt"], key)
            self.app.press("Escape")
        # Over Settings ⌘, closes it
        self.assertEqual(self.app.press("ctrl+,")["panels"], ["SettingsPanel"])
        self.assertEqual(self.app.press("ctrl+,")["panels"], [])

    def test_narrow(self):
        self.open(vm("first", "stopped", 2), vm("second", "stopped", 2))
        self.app.resize(560)
        there = lambda: bool(self.app.state()["nav"])       # the list of machines shows
        for key in ("Return", "l", "Right"):
            for back in ("h", "Left", "Escape"):
                self.app.press(back)
                self.assertTrue(there(), back)
                self.assertEqual(self.asked(key), [])
                self.assertFalse(there(), key)
        self.app.press("ctrl+b", "j", "Return")
        self.assertEqual((self.on(), there()), ("second", False))
        self.app.press("ctrl+b", "1")
        self.assertEqual((self.on(), there()), ("first", False))

    def test_none(self):
        self.open()
        self.assertEqual(self.asked("s", "shift+s", "t", "p", "shift+p", "Space", "Return", "r", "d", "Tab", "l", "j", "h", "1", "ctrl+,"), [])
        self.assertEqual(self.app.state()["panels"], [])
        self.assertNotIn("Error", self.app.output())
        self.app.press("Tab")
        self.assertFalse(self.in_list())        # a machine that comes gets its keys
        self.assertEqual(self.app.press("n")["panels"], ["NewVmPanel"])


if __name__ == "__main__":
    unittest.main()
