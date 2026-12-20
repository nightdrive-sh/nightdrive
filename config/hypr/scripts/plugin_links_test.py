#!/usr/bin/env python3
"""An app links the desktop's shared parts, never copies them (#5518): `.github/ci/check.py --test
config/hypr/scripts/plugin_links_test.py`.

Forge's TouchScroll.qml was a copy from before it told when the user scrolled, so Claude's thread there never let go of
its end: whatever changed threw a reader back down. plugin-check now finds such a copy; every app in the repo passes."""
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    loader = importlib.machinery.SourceFileLoader("plugin_check", os.path.join(HERE, "plugin-check"))
    spec = importlib.util.spec_from_loader("plugin_check", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class AppLinks(unittest.TestCase):
    def setUp(self):
        self.pc = load()

    def test_every_app_in_the_repo_links_them(self):
        apps = [(pid, d) for pid, d, src in self.pc.folders() if src == "repo" and os.path.isdir(os.path.join(d, "app"))]
        self.assertIn("forge", [pid for pid, _ in apps])
        for _, d in apps:
            self.pc.check_app_links(d, "repo")
        self.assertEqual(self.pc.findings, [])

    def test_a_copy_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "app"))
            with open(os.path.join(tmp, "app", "TouchScroll.qml"), "w", encoding="utf-8") as f:
                f.write("import QtQuick\nWheelHandler {}\n")
            # A link to the right file passes, also beside the copy
            os.symlink(os.path.join(self.pc.REPO, "config/quickshell/Theme.qml"), os.path.join(tmp, "app", "Theme.qml"))
            self.pc.check_app_links(tmp, "repo")
        self.assertEqual(len(self.pc.findings), 1, self.pc.findings)
        self.assertIn("TouchScroll.qml", self.pc.findings[0])

    def test_an_external_plugin_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "app"))
            open(os.path.join(tmp, "app", "Theme.qml"), "w").close()
            self.pc.check_app_links(tmp, "external")
        self.assertEqual(self.pc.findings, [])


if __name__ == "__main__":
    unittest.main()
