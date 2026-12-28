#!/usr/bin/env python3
"""The default excludes' new lines in a list written before them (#6191): added once below the line they belong with,
the rest untouched, and never again once the person has taken them out. Run as `nightdrive update` runs it."""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import testenv  # noqa: E402
TMP = testenv.isolate("backup-new-excludes-test-")
import conf  # noqa: E402
import leftout  # noqa: E402

STEAM, ARM = "$HOME/.local/share/Steam", "$HOME/.local/share/Steam-ARM64"


class NewExcludes(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(conf.CONFIG_DIR, ignore_errors=True)
        shutil.rmtree(conf.STATE_DIR, ignore_errors=True)
        os.makedirs(conf.CONFIG_DIR)

    def update(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "new_excludes.py")], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def after(self, text):
        """The list once an update has gone over it (bytes in, bytes out)."""
        conf.EXCLUDES.write_bytes(text)
        self.update()
        return conf.EXCLUDES.read_bytes()

    def test_old_default(self):
        new = conf.EXCLUDES_DEFAULT.read_text()
        old = new.replace(ARM + "\n", "")
        self.assertNotEqual(old, new)
        self.assertEqual(self.after(old.encode()).decode(), new)
        self.assertEqual(self.update(), "")
        self.assertEqual(conf.EXCLUDES.read_text(), new)

    def test_own_lines_stay(self):
        s, a = STEAM.encode(), ARM.encode()
        self.assertEqual(self.after(b"# \xe4 mine\r\n" + s + b"\r\n\r\n/x\xff  \r\n"),
                         b"# \xe4 mine\r\n" + s + b"\r\n" + a + b"\r\n\r\n/x\xff  \r\n")

    def test_last_line_without_newline(self):
        self.assertEqual(self.after(b"/x\n" + STEAM.encode()).decode(), "/x\n%s\n%s" % (STEAM, ARM))

    def test_there_already(self):
        # By hand at the end, as a full path, or within a wider pattern
        for line in (ARM, conf.HOME.as_posix() + "/.local/share/Steam-ARM64/", STEAM + "*"):
            with self.subTest(line):
                shutil.rmtree(conf.STATE_DIR, ignore_errors=True)
                text = ("%s\n/x\n%s\n" % (STEAM, line)).encode()
                self.assertEqual(self.after(text), text)
                # …and taken out later, it stays out
                text = (STEAM + "\n/x\n").encode()
                self.assertEqual(self.after(text), text)

    def test_taken_out_stays_out(self):
        text = (STEAM + "\n").encode()
        self.assertIn(ARM.encode(), self.after(text))
        self.assertEqual(self.after(text), text)

    def test_taken_out_of_a_new_install(self):
        conf.ensure_excludes()
        self.assertTrue(leftout.excluded(str(conf.HOME / ".local/share/Steam-ARM64/x"),
                                         leftout.patterns(conf.EXCLUDES.read_text())))
        text = conf.EXCLUDES.read_text().replace(ARM + "\n", "").encode()
        self.assertEqual(self.after(text), text)

    def test_without_steams_line(self):
        for text in (b"/x\n", b"# " + STEAM.encode() + b"\n", STEAM.encode() + b"/steamapps\n"):
            self.assertEqual(self.after(text), text)

    def test_kept_on_purpose(self):
        for text in ("%s\n!%s\n" % (STEAM, ARM), "!%s/\n%s\n" % (ARM, STEAM)):
            self.assertEqual(self.after(text.encode()).decode(), text)

    def test_no_list(self):
        self.assertEqual(self.update(), "")
        self.assertFalse(conf.EXCLUDES.exists())
        self.assertFalse(conf.STATE_DIR.exists())

    def test_link_and_mode_stay(self):
        own = os.path.join(TMP, "own.txt")
        with open(own, "w") as f:
            f.write(STEAM + "\n")
        os.chmod(own, 0o644)
        conf.EXCLUDES.symlink_to(own)
        self.assertIn(ARM, self.update())
        self.assertTrue(conf.EXCLUDES.is_symlink())
        self.assertEqual(os.stat(own).st_mode & 0o777, 0o644)

    def test_every_new_line_is_in_the_default(self):
        lines = conf.EXCLUDES_DEFAULT.read_text().splitlines()
        for pair in conf.EXCLUDES_NEW:
            for line in pair:
                self.assertIn(line, lines)


if __name__ == "__main__":
    unittest.main()
