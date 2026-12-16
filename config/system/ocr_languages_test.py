#!/usr/bin/env python3
"""Text recognition's languages from the locale (#5267): config/system/ocr-languages with a made-up localectl,
tesseract and config folder in a throwaway one, so nothing of the machine's is read or changed. Run it with
`.github/ci/check.py --test config/system/ocr_languages_test.py`."""

import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocr-languages")


class OcrLanguages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.bin, self.conf = os.path.join(d, "bin"), os.path.join(d, "config")
        os.mkdir(self.bin)
        os.mkdir(self.conf)
        self.file = os.path.join(self.conf, "nightdrive", "ocr-languages")
        self.system("en_US.UTF-8")
        self.installed("eng", "osd")

    def tearDown(self):
        self.tmp.cleanup()

    def fake(self, name, out):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\ncat <<'EOF'\n" + out + "EOF\n")
        os.chmod(path, 0o755)

    def system(self, lang, **lc):
        extra = "".join(f"\n                 {k}={v}" for k, v in lc.items())
        self.fake("localectl", f"System Locale: LANG={lang}{extra}\n    VC Keymap: us\n")

    def installed(self, *langs):
        self.fake("tesseract", 'List of available languages in "/usr/share/tesseract/tessdata/" (2):\n'
                  + "".join(f"{l}\n" for l in langs))

    def region(self, text):
        with open(os.path.join(self.conf, "locale.conf"), "w") as f:
            f.write(text)

    def run_it(self, arg):
        env = dict(os.environ, PATH=self.bin + ":/usr/bin:/bin", XDG_CONFIG_HOME=self.conf)
        r = subprocess.run([SCRIPT, arg], env=env, capture_output=True, text=True, check=True)
        return r.stdout.split()

    def written(self):
        with open(self.file) as f:
            return f.read().strip()

    def test_english_only_stays_as_it_is(self):
        self.assertEqual(self.run_it("--packages"), [])
        self.run_it("--write")
        self.assertFalse(os.path.exists(self.file))

    def test_finnish_system(self):
        self.system("fi_FI.UTF-8")
        self.assertEqual(self.run_it("--packages"), ["tesseract-langpack-fin"])
        self.installed("eng", "fin", "osd")
        self.run_it("--write")
        self.assertEqual(self.written(), "eng+fin")

    def test_region_beside_english_messages(self):
        # Jari's case: en_US messages, Finnish times from Settings › Region
        self.region('LC_TIME="fi_FI.UTF-8"\n')
        self.assertEqual(self.run_it("--packages"), ["tesseract-langpack-fin"])

    def test_several_languages_once_each(self):
        self.system("sv_FI.UTF-8", LC_TIME="fi_FI.UTF-8", LC_NUMERIC="sv_SE.UTF-8", LC_PAPER="nb_NO.UTF-8")
        self.assertEqual(self.run_it("--packages"),
                         ["tesseract-langpack-swe", "tesseract-langpack-fin", "tesseract-langpack-nor"])

    def test_chinese_script_follows_the_territory(self):
        self.system("zh_TW.UTF-8", LC_TIME="zh_CN.UTF-8")
        self.assertEqual(self.run_it("--packages"), ["tesseract-langpack-chi_tra", "tesseract-langpack-chi_sim"])

    def test_writes_only_what_is_installed(self):
        # dnf skipped a pack (offline): nothing named that tesseract would refuse, tried again by the next update
        self.system("de_DE.UTF-8", LC_TIME="fi_FI.UTF-8")
        self.installed("eng", "fin")
        self.run_it("--write")
        self.assertEqual(self.written(), "eng+fin")
        os.remove(self.file)
        self.installed("eng")
        self.run_it("--write")
        self.assertFalse(os.path.exists(self.file))

    def test_users_file_is_left_alone(self):
        self.system("fi_FI.UTF-8")
        self.installed("eng", "fin")
        os.makedirs(os.path.dirname(self.file))
        with open(self.file, "w") as f:
            f.write("eng\n")
        self.assertEqual(self.run_it("--packages"), [])
        self.run_it("--write")
        self.assertEqual(self.written(), "eng")

    def test_commented_out_locale_is_not_one(self):
        self.region('# LC_TIME=de_DE.UTF-8\n#LC_PAPER=fi_FI.UTF-8\n')
        self.assertEqual(self.run_it("--packages"), [])

    def test_serbian_latin(self):
        self.system("sr_RS.UTF-8@latin", LC_TIME="sr_RS.UTF-8")
        self.assertEqual(self.run_it("--packages"), ["tesseract-langpack-srp_latn", "tesseract-langpack-srp"])

    def test_unknown_language_is_skipped(self):
        self.system("xx_YY.UTF-8")
        self.assertEqual(self.run_it("--packages"), [])


if __name__ == "__main__":
    unittest.main()
