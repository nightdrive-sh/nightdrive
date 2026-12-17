"""engines.py and cli.py: reading translate-shell's raw reply, the direction, and the user's own engine."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli      # noqa: E402
import config   # noqa: E402
import engines  # noqa: E402

# What `trans -dump fi:en kolinaa` printed, shortened: the reply between the transfer's chunk sizes
DUMP = """2f0
[[["rattle","kolinaa",null,null,3]],[["noun",["clatter","rattle","eau de Cologne"],[],"kolina",1]],"fi"]
0
"""


class ParseDump(unittest.TestCase):
    def test_translation_and_other_words(self):
        self.assertEqual(engines.parse_dump(DUMP), ("rattle", ["clatter", "eau de Cologne"]))

    def test_sentence_parts_are_joined(self):
        raw = json.dumps([[["Good morning. ", "Hyvää huomenta."], ["Thanks.", "Kiitos."]], None, "fi"])
        self.assertEqual(engines.parse_dump(raw), ("Good morning. Thanks.", []))

    def test_not_a_reply(self):
        self.assertIsNone(engines.parse_dump("Did you mean: kolina\n"))
        self.assertIsNone(engines.parse_dump("[[]]"))


class Direction(unittest.TestCase):
    def test_guess_and_overrides(self):
        pair = ["fi", "en"]
        self.assertEqual(cli.direction("kolinaa", None, None, pair), ("fi", "en", True))
        self.assertEqual(cli.direction("rattling", None, None, pair), ("en", "fi", True))
        self.assertEqual(cli.direction("kolinaa", None, "fi", pair), ("en", "fi", False))
        self.assertEqual(cli.direction("kolinaa", "sv", "de", pair), ("sv", "de", False))
        # A pair the guess doesn't know starts from its first language
        self.assertEqual(cli.direction("god morgon", None, None, ["sv", "en"]), ("sv", "en", True))


class TranslateShell(unittest.TestCase):
    """A fake `trans` on PATH logs its arguments: a text starting with an address must never reach it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        folder = Path(self.tmp.name)
        self.log = folder / "log"
        fake = folder / "trans"
        fake.write_text(f"#!/bin/sh\n{{ printf '%s\\n' \"$@\"; echo ---; cat; }} >> '{self.log}'\necho rattle\n")
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        self.path = os.environ["PATH"]
        os.environ["PATH"] = f"{folder}{os.pathsep}{self.path}"
        self.spec = {"type": "trans", "name": "Google Translate"}

    def tearDown(self):
        os.environ["PATH"] = self.path
        self.tmp.cleanup()

    def test_addresses_never_reach_trans(self):
        for text in ("file:///etc/passwd", "  FILE:///home/me/.ssh/id_ed25519", "https://example.com/",
                     "Http://example.com", "\n\thttps://example.com/ there"):
            with self.subTest(text=text):
                with self.assertRaises(config.Problem):
                    engines.translate("google", self.spec, text, "en", "fi")
        self.assertFalse(self.log.exists())

    def test_text_goes_whole_as_one_argument_without_a_browser(self):
        # One argument: Google gets the lines together, and trans looks only at the start for an address
        text = "a sentence wrapped\nhttps://example.com over two lines"
        self.assertEqual(engines.translate("google", self.spec, text, "en", "fi")["translation"], "rattle")
        args = self.log.read_text().split("---\n")[0]
        self.assertIn("-no-browser", args.split("\n"))
        self.assertTrue(args.endswith("--\n" + text + "\n"))


class BrokenVenv(unittest.TestCase):
    def test_a_venv_left_by_an_older_python_names_the_command_that_rebuilds_it(self):
        spec = {"type": "nllb", "name": "NLLB"}
        with tempfile.TemporaryDirectory() as tmp:
            old = config.VENV, config.MODELS
            config.VENV, config.MODELS = Path(tmp) / "venv", Path(tmp) / "models"
            try:
                (config.MODELS / "nllb").mkdir(parents=True)
                (config.MODELS / "nllb" / "model.bin").touch()
                for python in (None, "echo \"ModuleNotFoundError: No module named 'ctranslate2'\" >&2; exit 1"):
                    if python:
                        fake = config.VENV / "bin" / "python"
                        fake.parent.mkdir(parents=True)
                        fake.write_text("#!/bin/sh\n" + python + "\n")
                        fake.chmod(0o755)
                    with self.assertRaisesRegex(config.Problem, "translate engine install nllb"):
                        engines.translate("nllb", spec, "moi", "fi", "en")
            finally:
                config.VENV, config.MODELS = old


class OwnEngine(unittest.TestCase):
    def test_command_gets_text_on_stdin_or_in_argv(self):
        spec = {"type": "command", "command": ["tr", "a-z", "A-Z"]}
        self.assertEqual(engines.translate("up", spec, "moi", "fi", "en")["translation"], "MOI")
        spec = {"type": "command", "command": ["printf", "%s", "{from}>{to}:{text}"]}
        self.assertEqual(engines.translate("echo", spec, "moi", "fi", "en")["translation"], "fi>en:moi")

    def test_user_engines_are_read_and_bad_ones_left_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "engines.d"
            folder.mkdir()
            (folder / "mine.json").write_text('{"name": "Mine", "type": "command", "command": ["cat"]}')
            (folder / "broken.json").write_text("{nope")
            (folder / "odd.json").write_text('{"type": "teleport"}')
            old, config.USER_ENGINES = config.USER_ENGINES, folder
            try:
                found = config.engines()
            finally:
                config.USER_ENGINES = old
        self.assertTrue(found["mine"]["own"])
        self.assertNotIn("broken", found)
        self.assertNotIn("odd", found)
        self.assertIn("opus-mt", found)


if __name__ == "__main__":
    os.environ.setdefault("LC_ALL", "C.UTF-8")
    unittest.main()
