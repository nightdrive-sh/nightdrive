#!/usr/bin/env python3
"""Claude's screenshot_save (#5543): the area it takes, the file in Screenshots, the card's rows, and no picture with a
window Claude never sees (a password manager) in it. hyprctl, grim, slurp, xdg-user-dir and gio are stubs; the rule of
which windows are never seen is claude-write's own."""
import json, os, shutil, stat, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "screenshot-save")
PNG = "\\x89PNG\\r\\n\\x1a\\n\\x00\\x00\\x00\\rIHDR\\x00\\x00\\x07\\xd0\\x00\\x00\\x04\\xb0"   # 2000x1200

STUBS = {
    "hyprctl": 'cat "$STUB_HYPR/$2"',
    "grim": f'echo "grim $*" >> "$STUB_LOG"; printf \'{PNG}\' > "${{@: -1}}"',
    "slurp": 'eval "${STUB_SLURP:-echo 10 10 100 100}"',
    "xdg-user-dir": 'echo "$STUB_PICTURES"',
    "gio": 'echo "gio $*" >> "$STUB_LOG"; rm -f "${@: -1}"',
}


def monitor(id, name, x, ws):
    return {"id": id, "name": name, "x": x, "y": 0, "width": 2000, "height": 1200, "scale": 1, "transform": 0,
            "activeWorkspace": {"name": ws}, "specialWorkspace": {"name": ""}}


def window(cls, x, ws="1", mon=0, title="t"):
    return {"class": cls, "title": title, "mapped": True, "hidden": False, "visible": True, "at": [x, 40],
            "size": [400, 300], "workspace": {"name": ws}, "floating": False, "monitor": mon, "pinned": False,
            "fullscreen": 0}


class ScreenshotSave(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="shotsave")
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        for name, body in STUBS.items():
            path = os.path.join(bin_dir, name)
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp, "log")
        self.pictures = os.path.join(self.tmp, "Pictures")
        self.hypr({"monitors": [monitor(0, "eDP-1", 0, "1"), monitor(1, "DP-2", 2000, "2"),
                                monitor(2, "HEADLESS-AGENT-1", -40000, "9")],
                   "clients": [window("firefox", 10)], "cursorpos": {"x": 50, "y": 60}})
        self.env = {"PATH": bin_dir + ":" + os.environ["PATH"], "HOME": self.tmp, "STUB_HYPR": self.tmp,
                    "STUB_LOG": self.log, "STUB_PICTURES": self.pictures}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hypr(self, answers):
        for what, answer in answers.items():
            with open(os.path.join(self.tmp, what), "w") as f:
                json.dump(answer, f)

    def run_(self, *args, **env):
        return subprocess.run([SCRIPT, *args], env={**self.env, **env}, capture_output=True, text=True, timeout=10)

    def grim(self):
        with open(self.log) as f:
            return [line.split()[1:-1] for line in f if line.startswith("grim ")]

    def saved(self):
        folder = os.path.join(self.pictures, "Screenshots")
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def test_screen_is_every_display_of_the_users(self):
        p = self.run_("save", "screen", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        # Not testwin's far-off screen: grim's picture spans the user's two displays only (#5137)
        self.assertEqual(self.grim(), [["-g", "0,0", "4000x1200", "-t", "png"]])
        self.assertEqual(out["what"], "every display (2)")
        self.assertEqual((out["width"], out["height"]), (2000, 1200))
        self.assertEqual(self.saved(), [out["name"]])
        self.assertTrue(out["path"].startswith(os.path.join(self.pictures, "Screenshots/")))

    def test_a_display_by_name(self):
        p = self.run_("save", "dp-2", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.grim(), [["-g", "2000,0", "2000x1200", "-t", "png"]])
        self.assertEqual(json.loads(p.stdout)["what"], "the display DP-2")

    def test_an_unknown_display_names_the_others(self):
        p = self.run_("save", "HDMI-9", "--json")
        self.assertEqual(p.returncode, 1)
        self.assertIn("eDP-1, DP-2", p.stderr)
        self.assertNotIn("HEADLESS", p.stderr)

    def test_a_password_manager_on_screen_stops_it(self):
        self.hypr({"clients": [window("firefox", 10), window("1password", 2100, ws="2", mon=1)]})
        p = self.run_("save", "screen", "--json")
        self.assertEqual(p.returncode, 1)
        self.assertIn("never sees", p.stderr)
        self.assertEqual(self.saved(), [])
        self.assertFalse(os.path.exists(self.log))
        # …and the card says so before anything is asked
        self.assertEqual(self.run_("save", "screen", "--check").returncode, 1)

    def test_a_private_window_elsewhere_doesnt(self):
        # On the other display, or a workspace not shown: not in the picture of eDP-1
        self.hypr({"clients": [window("firefox", 2100, ws="2", mon=1, title="Private Browsing"),
                               window("1password", 10, ws="5")]})
        p = self.run_("save", "eDP-1", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_pick_takes_the_users_region(self):
        p = self.run_("save", "pick", "--json", STUB_SLURP="echo screenshot-region 100 200 300 50")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.grim(), [["-g", "100,200", "300x50", "-t", "png"]])
        self.assertEqual(json.loads(p.stdout)["what"], "a region")

    def test_pick_over_a_password_manager_takes_none(self):
        self.hypr({"clients": [window("org.keepassxc.KeePassXC", 10)]})
        p = self.run_("save", "pick", "--json", STUB_SLURP="echo screenshot-region 100 100 50 50")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(self.saved(), [])

    def test_pick_cancelled(self):
        p = self.run_("save", "pick", "--json", STUB_SLURP="exit 1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("picked nothing", p.stderr)

    def test_card_and_asks(self):
        p = self.run_("save", "eDP-1", "--check")
        self.assertEqual(json.loads(p.stdout)["Picture"], "The display eDP-1")
        self.assertEqual(self.run_("save", "screen", "--asks").stdout.strip(), "yes")
        self.assertFalse(os.path.exists(self.log))

    def test_two_in_one_second_dont_overwrite(self):
        a = json.loads(self.run_("save", "screen", "--json").stdout)
        b = json.loads(self.run_("save", "screen", "--json").stdout)
        self.assertNotEqual(a["path"], b["path"])

    def test_undo_trashes_only_that_picture(self):
        out = json.loads(self.run_("save", "screen", "--json").stdout)
        self.assertEqual(self.run_("unsave", out["path"], "--sha", "0" * 64).returncode, 1)
        self.assertEqual(self.saved(), [out["name"]])
        p = self.run_("unsave", out["path"], "--sha", out["sha"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.saved(), [])
        # Gone already: nothing to undo, not an error
        self.assertEqual(self.run_("unsave", out["path"], "--sha", out["sha"]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
