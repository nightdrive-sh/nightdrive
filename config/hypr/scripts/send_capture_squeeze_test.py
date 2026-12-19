"""send-capture --squeeze (#5508): Hyper Space's window picture, saved by AskClaudeHotkey.qml as window.bmp, becomes
window.png and meta's shot only in the gathering it was taken for (its token): a later gathering's folder is never
given an earlier window's picture. Runs on a made-up folder in a throwaway XDG_RUNTIME_DIR: no window, clipboard or
Quickshell is touched."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

CMD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "send-capture")


@unittest.skipUnless(shutil.which("magick") and shutil.which("jq"), "needs ImageMagick (magick) and jq")
class Squeeze(unittest.TestCase):
    def setUp(self):
        self.run_dir = tempfile.mkdtemp()
        self.work = os.path.join(self.run_dir, "nightdrive", "send")
        os.makedirs(self.work)
        subprocess.run(["magick", "-size", "8x6", "xc:red", os.path.join(self.work, "window.bmp")], check=True)
        with open(os.path.join(self.work, "meta.json"), "w") as f:
            json.dump({"shot": False, "primary": 3}, f)
        with open(os.path.join(self.work, ".token"), "w") as f:
            f.write("1234\n")

    def tearDown(self):
        shutil.rmtree(self.run_dir)

    def squeeze(self, d, token):
        env = {"PATH": os.environ["PATH"], "HOME": self.run_dir, "XDG_RUNTIME_DIR": self.run_dir}
        return subprocess.run(["bash", CMD, "--squeeze", d, token], env=env, capture_output=True, text=True, timeout=30)

    def meta(self):
        with open(os.path.join(self.work, "meta.json")) as f:
            return json.load(f)

    def test_its_own_gathering_gets_the_png(self):
        p = self.squeeze(self.work, "1234")
        self.assertEqual(p.stdout.strip(), "ok", p.stderr)
        png = os.path.join(self.work, "window.png")
        with open(png, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
        self.assertTrue(self.meta()["shot"])
        self.assertEqual(self.meta()["primary"], 3)
        self.assertFalse(os.path.exists(os.path.join(self.work, "window.bmp")))
        self.assertEqual([n for n in os.listdir(self.work) if n.startswith((".window-", ".meta-"))], [])

    def test_a_later_gathering_is_left_alone(self):
        p = self.squeeze(self.work, "9999")        # an earlier press's token
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.work, "window.png")))
        self.assertFalse(self.meta()["shot"])

    def test_only_its_own_folder(self):
        other = os.path.join(self.run_dir, "elsewhere")
        shutil.copytree(self.work, other)
        p = self.squeeze(other, "1234")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(other, "window.png")))


if __name__ == "__main__":
    unittest.main()
