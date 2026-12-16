#!/usr/bin/env python3
"""Hyper + a letter opens one app (#4620): App shortcuts' choice, else your own config's, else the default, and app-keys
and the key list name the one that opens. hyper-keys.lua runs in plain Lua against a small stand-in for Hyprland's hl,
app-keys and shortcuts in a throwaway home. Run: .github/ci/check.py --test config/hypr/hyper_keys_test.py"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Hyprland's side: every binding of a key stays and runs, a handle removes its own, unbind all of the key's
HL = """
package.path = arg[1] .. "/?.lua"
local binds, submap = {}, ""
hl = {}
hl.bind = function (keys, action, opts)
    local b = { keys = keys:upper():gsub("%s", ""), action = action, submap = submap }
    b.remove = function (self) for i, x in ipairs(binds) do if x == self then table.remove(binds, i) return end end end
    table.insert(binds, b)
    return b
end
hl.unbind = function (keys)
    keys = keys:upper():gsub("%s", "")
    for i = #binds, 1, -1 do if binds[i].keys == keys then table.remove(binds, i) end end
end
local function in_submap(fn) submap = "s"; fn(); submap = "" end
local H = require("hyper-keys")
local raw = hl.bind
hl.bind = function (...) return H.bind(raw, ...) end
for key, app in pairs(H.chosen) do if app ~= "-" then raw("MOD3 + " .. key, app) end end
hl.bind("MOD3 + B", "browser")
hl.bind("MOD3 + D", "forge")
hl.bind("SUPER + D", "drawer")
hl.bind("MOD3 + RETURN", "home-terminal")
local ok = pcall(H.own, function () %s end)
for _, b in ipairs(binds) do print(b.keys .. b.submap .. "=" .. b.action) end
if not ok then print("failed") end
"""

CORE = """# Keys

## Apps
  Hyper B / ⌘ ⇧ Enter  Browser
  Hyper F            Files

## Windows
  ⌘ W                Close
"""


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class HyperKeys(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "LC_ALL": "C.UTF-8", "XDG_DATA_DIRS": tmp.name + "/none"}
        forge = self.home / "forge"
        self.write("forge/SHORTCUTS.md", "## Forge\n  Hyper D            3D printing (Forge)\n")
        self.write(".config/hypr/SHORTCUTS.md", CORE)
        self.write(".cache/nightdrive/plugins", "forge\n")
        self.write(".local/state/nightdrive/plugins.d/active", f"forge\t{forge}\n")
        self.write(".local/share/applications/dash.desktop",
                   "[Desktop Entry]\nType=Application\nName=Dashboard\nExec=true\nIcon=dash\n")
        (self.home / ".config/hypr/scripts").symlink_to(HERE / "scripts")

    def write(self, path, text):
        p = self.home / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def choose(self, text):
        self.write(".local/state/nightdrive/app-keys", text)

    def load(self, own=""):
        """The bindings left once `own` (Lua) has run as your local.lua."""
        self.write("t.lua", HL.replace("%s end)", own + " end)"))
        r = subprocess.run(["lua", str(self.home / "t.lua"), str(HERE)], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split()

    def run_script(self, *args):
        r = subprocess.run([str(self.home / ".config/hypr/scripts" / args[0]), *args[1:]], capture_output=True,
                           text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def key(self, k):
        return next((x for x in json.loads(self.run_script("app-keys", "--json"))["keys"] if x["key"] == k), None)

    def lines(self):
        out = self.run_script("shortcuts")
        self.assertNotIn("<!--", out)
        return [" ".join(ln.split()) for ln in out.splitlines() if "Hyper" in ln or "Enter" in ln]

    def test_defaults(self):
        self.assertEqual(self.load(), ["MOD3+B=browser", "MOD3+D=forge", "SUPER+D=drawer", "MOD3+RETURN=home-terminal"])
        self.assertEqual(self.key("D")["default"]["name"], "3D printing")
        self.assertEqual(self.lines(), ["Hyper B / ⌘ ⇧ Enter Browser", "Hyper F Files", "Hyper D 3D printing (Forge)"])

    def test_own_wins(self):
        self.assertEqual(self.load('hl.bind("mod3+d", "dash", { description = "Dashboard" }) hl.bind("MOD3 + B", "x")'),
                         ["SUPER+D=drawer", "MOD3+RETURN=home-terminal", "MOD3+D=dash", "MOD3+B=x"])
        d = self.key("D")
        self.assertEqual((d["default"]["name"], d["default"]["from"], d["default"]["app"], d["set"]),
                         ("Dashboard", "Your config", "dash.desktop", False))
        self.assertEqual(self.lines(), ["⌘ ⇧ Enter Browser", "Hyper F Files", "Hyper B Your own key", "Hyper D Dashboard"])

    def test_own_enter_replaces_default(self):
        # Hyper Enter's default terminal (home) gives way to your own line, another folder: one terminal opens (#5271)
        self.assertEqual(self.load('hl.bind("MOD3 + Return", "projects-terminal")')[-1:], ["MOD3+RETURN=projects-terminal"])
        self.assertNotIn("MOD3+RETURN=home-terminal", self.load('hl.bind("MOD3 + Return", "projects-terminal")'))
        self.assertIsNone(self.key("RETURN"))

    def test_own_line_names_it(self):
        self.write(".config/hypr/SHORTCUTS.local.md", "\n## Personal\n  Hyper D            Dashboard\n")
        self.load('hl.bind("MOD3 + D", "dash")')
        self.assertEqual((self.key("D")["default"]["name"], self.key("D")["default"]["from"]), ("Dashboard", "Personal"))
        self.assertEqual(self.lines()[2:], ["Hyper D Dashboard"])

    def test_choice_wins_over_both(self):
        self.choose("D\tdash.desktop\n")
        own = 'hl.unbind("MOD3 + D") hl.bind("MOD3 + D", "mine", { description = "Mine" })'
        self.assertEqual(self.load(own), ["MOD3+D=dash.desktop", "MOD3+B=browser", "SUPER+D=drawer", "MOD3+RETURN=home-terminal"])
        d = self.key("D")
        self.assertEqual((d["app"]["name"], d["default"]["name"]), ("Dashboard", "Mine"))   # what it goes back to
        self.assertEqual([ln for ln in self.lines() if "Hyper D" in ln], ["Hyper D Dashboard"])

    def test_press_and_release_stay(self):
        self.assertEqual(self.load('hl.bind("MOD3 + D", "down") hl.bind("MOD3 + D", "up", { release = true })'),
                         ["MOD3+B=browser", "SUPER+D=drawer", "MOD3+RETURN=home-terminal", "MOD3+D=down",
                          "MOD3+D=up"])

    def test_submap_is_another_key(self):
        self.assertIn("MOD3+D=forge", self.load('in_submap(function () hl.bind("MOD3 + D", "x") end)'))
        self.assertEqual(self.key("D")["default"]["name"], "3D printing")

    def test_unbound(self):
        self.assertEqual(self.load('hl.unbind("MOD3 + D")'), ["MOD3+B=browser", "SUPER+D=drawer", "MOD3+RETURN=home-terminal"])
        self.assertIsNone(self.key("D"))
        self.assertNotIn("Hyper D", " ".join(self.lines()))
        self.load()   # and back, once the line is gone
        self.assertEqual(self.key("D")["default"]["name"], "3D printing")

    def test_failing_file(self):
        self.assertEqual(self.load('hl.bind("MOD3 + D", "dash") error("x")')[-2:], ["MOD3+D=dash", "failed"])
        self.assertEqual(self.key("D")["default"]["from"], "Your config")


if __name__ == "__main__":
    unittest.main()
