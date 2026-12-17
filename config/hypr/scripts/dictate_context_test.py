"""Tests for dictate-context (#3813): dictated words fitted to the text before the cursor.

fit() and the capital rules are tested with a small dictionary of their own, so hunspell's needn't be installed. The
Nightdrive app's answer comes from a stand-in qs on PATH, and the window in front from a stand-in hyprctl; AT-SPI is
never reached for a process named qs.
"""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictate-context")
_loader = importlib.machinery.SourceFileLoader("dictate_context", SCRIPT)
_spec = importlib.util.spec_from_loader("dictate_context", _loader)
dc = importlib.util.module_from_spec(_spec)
_loader.exec_module(dc)

WORDS = ({"fox", "the", "and", "monday", "a"}, {"Monday", "John", "English"})


def fit(text, prev):
    return dc.fit(text, prev, WORDS)


class Fit(unittest.TestCase):
    def test_after_a_word_a_space_and_a_small_letter(self):
        self.assertEqual(fit("Fox jumps.", "The quick brown"), " fox jumps.")

    def test_after_a_comma(self):
        self.assertEqual(fit("Ja sitten", "Ensin tämä,"), " ja sitten")

    def test_after_a_space_only_the_letter(self):
        self.assertEqual(fit("Fox jumps.", "The quick brown "), "fox jumps.")

    def test_sentence_start_unchanged(self):
        for prev in ("Done.", "Done. ", "Really?", "Wow!  ", "Line\n", "Done.\"", "Note:"):
            self.assertEqual(fit("Fox jumps.", prev), "Fox jumps.", prev)

    def test_unknown_or_empty_unchanged(self):
        self.assertEqual(fit("Fox jumps.", None), "Fox jumps.")
        self.assertEqual(fit("Fox jumps.", ""), "Fox jumps.")

    def test_after_a_closing_quote_mid_sentence(self):
        self.assertEqual(fit("And more", 'he said "yes"'), ' and more')

    def test_proper_nouns_and_i_keep_their_capital(self):
        self.assertEqual(fit("I think so", "and then"), " I think so")
        self.assertEqual(fit("I'm here", "and then"), " I'm here")
        self.assertEqual(fit("John came", "and then"), " John came")
        self.assertEqual(fit("NASA said", "and then"), " NASA said")
        self.assertEqual(fit("McDonald", "and then"), " McDonald")

    def test_a_word_known_in_lower_case_is_lowered(self):
        self.assertEqual(fit("Monday it is", "on"), " monday it is")   # both forms in the dictionary: lower wins
        self.assertEqual(fit("A dog", "there was"), " a dog")

    def test_unknown_words_are_lowered(self):
        self.assertEqual(fit("Sitten lähdettiin", "ja"), " sitten lähdettiin")

    def test_nothing_heard_unchanged(self):
        self.assertEqual(fit("  ", "word"), "  ")

    def test_words_with_a_space_already(self):
        self.assertEqual(fit(" Fox", "brown"), " fox")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class AppAnswer(unittest.TestCase):
    """A Nightdrive app's window in front: its `dictation before` answer is the text before the cursor"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.mkdir(self.bin)
        exe = os.path.join(self.tmp, "app", "qs")
        os.makedirs(os.path.dirname(exe))
        os.symlink(shutil.which("sleep"), exe)
        self.proc = subprocess.Popen([exe, "30"])
        time.sleep(0.05)
        self.tool("hyprctl", f'echo \'{{"class": "org.quickshell", "pid": {self.proc.pid}}}\'')

    def tearDown(self):
        self.proc.kill()
        self.proc.wait()
        shutil.rmtree(self.tmp)

    def tool(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write("#!/bin/bash\n" + body + "\n")
        os.chmod(path, 0o755)

    def run_fit(self, answer, text="Fox jumps."):
        self.tool("qs", f"[[ \"$*\" == *'call dictation before' ]] && printf '%s\\n' {answer!r}")
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.tmp}
        return subprocess.run([SCRIPT, "fit"], input=text, capture_output=True, text=True, env=env, timeout=10).stdout

    def test_mid_sentence(self):
        self.assertTrue(self.run_fit(">The quick brown").startswith(" fox"))

    def test_field_start(self):
        self.assertEqual(self.run_fit(">"), "Fox jumps.")

    def test_no_field(self):
        self.assertEqual(self.run_fit(""), "Fox jumps.")

    def test_before_prints_the_text(self):
        self.tool("qs", "printf '%s\\n' '>Hello there'")
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.tmp}
        out = subprocess.run([SCRIPT, "before"], capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual((out.returncode, out.stdout), (0, "Hello there\n"))


if __name__ == "__main__":
    unittest.main()
