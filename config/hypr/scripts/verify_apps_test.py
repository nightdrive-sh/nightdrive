"""Tests for verify's app load (#4904): a broken QML line in an app is a finding with its file and line, and an app the
change doesn't touch isn't started.

The repo is a throwaway git one with two small apps sharing a kit through a link, as plugins/*/app do. The load test
needs qs (Quickshell), offscreen: it skips itself without it.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python3 -I leaves the test's folder out
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".github", "ci"))
import tests   # noqa: E402  (the throwaway home's environment, as verify gives it)
import verify_apps   # noqa: E402

SHELL = """import QtQuick
import Quickshell
import "kit"

ShellRoot {
    Widget {}
    Label {}
}
"""
WIDGET = "import QtQuick\n\nItem {\n    property int size: 2\n}\n"
LABEL = "import QtQuick\n\nText {\n    text: \"hi\"\n}\n"


class AppsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.write("config/quickshell/kit/Label.qml", LABEL)
        self.write("config/quickshell/kit/qmldir", "Label 1.0 Label.qml\n")
        for app in ("one", "two"):
            self.write(f"plugins/{app}/app/shell.qml", SHELL)
            self.write(f"plugins/{app}/app/Widget.qml", WIDGET)
            os.symlink("../../../config/quickshell/kit", os.path.join(self.root, f"plugins/{app}/app/kit"))
        self.write("plugins/nowindow/lib/x.py", "x = 1\n")   # a plugin without an app
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                               *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, path, text):
        os.makedirs(os.path.join(self.root, os.path.dirname(path)), exist_ok=True)
        with open(os.path.join(self.root, path), "w") as f:
            f.write(text)

    def test_apps(self):
        self.assertEqual(verify_apps.apps(self.root), ["plugins/one/app", "plugins/two/app"])

    def test_only_the_touched_app(self):
        self.assertEqual(verify_apps.touched(self.root, ["plugins/one/app/Widget.qml"]), ["plugins/one/app"])

    def test_the_kit_touches_every_app_using_it(self):
        self.assertEqual(verify_apps.touched(self.root, ["config/quickshell/kit/Label.qml"]),
                         ["plugins/one/app", "plugins/two/app"])

    def test_no_qml_none(self):
        self.assertEqual(verify_apps.touched(self.root, ["plugins/one/app/README.md", "plugins/nowindow/lib/x.py"]), [])

    def test_a_deleted_file_touches_its_app(self):
        self.git("rm", "-q", "plugins/two/app/Widget.qml")
        deleted = verify_apps.deleted_files(self.root, self.base)
        self.assertEqual(deleted, ["plugins/two/app/Widget.qml"])
        self.assertEqual(verify_apps.touched(self.root, [], deleted), ["plugins/two/app"])

    def test_a_deleted_shared_component_linked_by_itself(self):
        # apps link Theme.qml and the like file by file, not as a folder
        os.symlink("../../../config/quickshell/Shared.qml", os.path.join(self.root, "plugins/two/app/Shared.qml"))
        self.write("config/quickshell/Shared.qml", LABEL)
        self.git("add", "-A")
        self.git("commit", "-qm", "shared")
        base = self.git("rev-parse", "HEAD")
        self.git("rm", "-q", "config/quickshell/Shared.qml")
        self.assertEqual(verify_apps.touched(self.root, [], verify_apps.deleted_files(self.root, base)),
                         ["plugins/two/app"])

    def test_a_moved_file_is_gone_from_its_place(self):
        os.makedirs(os.path.join(self.root, "elsewhere"))
        self.git("mv", "plugins/one/app/Widget.qml", "elsewhere/Widget.qml")
        self.assertEqual(verify_apps.deleted_files(self.root, self.base), ["plugins/one/app/Widget.qml"])

    def test_the_users_own_commands_are_off_path(self):
        env = verify_apps.environment("/tmp/x", lambda h: {"PATH": os.path.expanduser("~/.local/bin") + ":/usr/bin"})
        self.assertEqual(env["PATH"], "/usr/bin")

    def test_where_names_the_repo_file(self):
        self.assertEqual(verify_apps.where(self.root, "plugins/one/app", "@kit/Label.qml[4:9]: Expected token"),
                         "config/quickshell/kit/Label.qml:4:9: Expected token")
        self.assertEqual(verify_apps.where(self.root, "plugins/one/app", "@Widget.qml[4:5]: x"),
                         "plugins/one/app/Widget.qml:4:5: x")

    @unittest.skipUnless(shutil.which("qs"), "qs (Quickshell) is not installed")
    def test_a_broken_line_is_found_and_an_untouched_app_isnt_loaded(self):
        self.write("plugins/one/app/Widget.qml", WIDGET.replace("size: 2", "size: 2 ||"))
        problems, loaded, unloaded = verify_apps.check(self.root, self.base, ["plugins/one/app/Widget.qml"],
                                                       tests.isolated_env, sandbox=False)
        self.assertEqual(unloaded, [])
        self.assertEqual(loaded, ["plugins/one/app"])
        self.assertTrue(problems and problems[0].startswith("app plugins/one/app: plugins/one/app/Widget.qml:5:"),
                        problems)

    @unittest.skipUnless(shutil.which("qs"), "qs (Quickshell) is not installed")
    def test_a_good_change_loads_clean(self):
        self.write("config/quickshell/kit/Label.qml", LABEL.replace('"hi"', '"hello"'))
        problems, loaded, _ = verify_apps.check(self.root, self.base, ["config/quickshell/kit/Label.qml"],
                                                tests.isolated_env, sandbox=False)
        self.assertEqual((problems, loaded), ([], ["plugins/one/app", "plugins/two/app"]))

    @unittest.skipUnless(shutil.which("qs"), "qs (Quickshell) is not installed")
    def test_a_panel_window_waits_for_the_sandbox(self):
        # offscreen has no layer shell, so such an app is said to be left unloaded rather than failed
        self.write("config/quickshell/kit/Label.qml", "import Quickshell\n\nPanelWindow {\n}\n")
        problems, loaded, unloaded = verify_apps.check(self.root, self.base, ["config/quickshell/kit/Label.qml"],
                                                       tests.isolated_env, sandbox=False)
        self.assertEqual((problems, loaded), ([], []))
        self.assertEqual([a for a, _ in unloaded], ["plugins/one/app", "plugins/two/app"])

    def test_verdict_of_a_hung_load_and_the_sandbox_marker(self):
        self.assertEqual(verify_apps.verdict(self.root, "plugins/one/app", "INFO: Launching\nverify-app: hung\n",
                                             False, True, None, timeout=5),
                         ["app plugins/one/app: didn't load in 5 s", "  INFO: Launching"])


if __name__ == "__main__":
    unittest.main()
