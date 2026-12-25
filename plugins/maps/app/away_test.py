#!/usr/bin/env python3
"""A web view whose window was out of sight comes back with its picture, not black (#5990).

QtWebEngine frees the view's texture as the window goes (QQuickWindow's sceneGraphAboutToStop) and takes a new one only
with the page's next picture, so a page at rest has to be asked for one. Everywhere: each web view in the repo asks. In
the sandbox, where a workspace can be left without touching anyone's desk, the real thing too:

    nightdrive gpu run -- nightdrive sandbox exec python3 -I /home/nd/nightdrive/plugins/maps/app/away_test.py

It needs a Quickshell that can make a web view (0.3.2-4 on). testwin doesn't show the fault: a window there changes
screens on its way out of sight, for which QtWebEngine draws the page again.
"""
import json
import os
import re
import subprocess
import tempfile
import time
import unittest

APP = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(os.path.join(APP, "../../.."))
SANDBOX = os.path.expanduser("~") == "/home/nd" and REPO == "/home/nd/nightdrive"


class EachWebView(unittest.TestCase):
    def test_asks_for_a_picture_as_its_window_goes(self):
        views = []
        for top in ("config", "plugins"):
            for folder, _, names in os.walk(os.path.join(REPO, top)):       # the links to the kit aren't followed
                for name in names:
                    path = os.path.join(folder, name)
                    if name.endswith(".qml") and not os.path.islink(path):
                        with open(path, encoding="utf-8") as f:
                            text = f.read()
                        if re.search(r"^\s*WebEngineView\s*\{", text, re.M):
                            views.append(os.path.relpath(path, REPO))
                            self.assertTrue("function onSceneGraphAboutToStop()" in text,
                                            f"{views[-1]}: black after another workspace (see WebMap.qml)")
        self.assertIn("plugins/maps/app/WebMap.qml", views)


@unittest.skipUnless(SANDBOX, "switches workspaces: only in the sandbox (how: this file's first lines)")
class BackFromAnotherWorkspace(unittest.TestCase):
    def ipc(self, *args):
        return subprocess.run(["qs", "ipc", "-p", APP, "call", "maps", *args], capture_output=True, text=True).stdout

    def workspace(self, n):
        subprocess.run(["hyprctl", "dispatch", f"hl.dsp.focus({{ workspace = {n} }})"], check=True, capture_output=True)

    def picture(self):
        """The map's middle, as raw RGB"""
        with tempfile.NamedTemporaryFile(suffix=".png") as f:
            subprocess.run(["grim", "-o", "WAYLAND-1", f.name], check=True)
            return subprocess.run(["magick", f.name, "-gravity", "center", "-crop", "30%x30%+300+0", "+repage",
                                   "-depth", "8", "rgb:-"], check=True, capture_output=True).stdout

    def test_the_same_picture(self):
        self.workspace(2)
        app = subprocess.Popen(["qs", "-p", APP], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(app.wait)
        self.addCleanup(app.terminate)
        end = time.monotonic() + 20
        while time.monotonic() < end:
            said = self.ipc("where")
            if said.startswith("{") and json.loads(said)["drawn"]:
                break
            time.sleep(0.5)
        else:
            self.skipTest("the map wasn't drawn: no net, or a Quickshell without web views (older than 0.3.2-4)")
        time.sleep(2)
        before = self.picture()
        self.assertTrue(any(before), "black before it was left")
        for away in (0.5, 3):
            with self.subTest(seconds=away):
                self.workspace(1)
                time.sleep(away)
                self.workspace(2)
                time.sleep(1)       # past the slide
                self.assertTrue(self.picture() == before, "another picture on return")


if __name__ == "__main__":
    unittest.main()
