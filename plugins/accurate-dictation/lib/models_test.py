#!/usr/bin/env python3
"""models.sh: a download that breaks off is tried again, and a model with any file missing is noticed and completed.
Runs it in a throwaway home with a made-up voxtype-onnx that behaves as Voxtype 1.1.0 was seen to (#4573)."""

import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "models.sh"
P = "parakeet-tdt-0.6b-v3"
FILES = {
    P: ["encoder-model.onnx", "encoder-model.onnx.data", "decoder_joint-model.onnx", "vocab.txt", "config.json"],
    P + "-int8": ["encoder-model.int8.onnx", "decoder_joint-model.int8.onnx", "vocab.txt", "config.json"],
    "large-v3-turbo": ["ggml-large-v3-turbo.bin"],
}

# Takes a Parakeet model for ready by its vocab, decoder and any encoder file, as the real one does; else fetches the
# files missing, in order. $HOME/cuts has the names to break off at, one line a time.
VOXTYPE = f"""#!/usr/bin/python3 -I
import os, sys
from pathlib import Path
FILES = {FILES!r}
home = Path(os.environ["HOME"])
model = sys.argv[sys.argv.index("--model") + 1]
models = home / ".local/share/voxtype/models"
d = models / model if model.startswith("parakeet") else models
d.mkdir(parents=True, exist_ok=True)
log = open(home / "log", "a")
log.write("run " + model + "\\n")
have = os.listdir(d)
if "vocab.txt" in have and any(f.startswith("decoder") for f in have) and any(f.startswith("encoder") for f in have):
    sys.exit(0)
cuts = (home / "cuts").read_text().split()
for f in FILES[model]:
    if (d / f).exists():
        continue
    if cuts and cuts[0] in (f, "always"):
        if cuts[0] != "always":
            (home / "cuts").write_text("\\n".join(cuts[1:]))
        sys.exit(1)
    log.write("get " + f + "\\n")
    (d / f).write_text("new")
"""


class Models(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.models = self.home / ".local/share/voxtype/models"
        self.script(".local/bin/voxtype-onnx", VOXTYPE)
        self.script("bin/sleep", '#!/bin/sh\necho "sleep $1" >>"$HOME/log"\n')

    def script(self, path, text):
        f = self.home / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(0o755)

    def path(self, model, name):
        return self.models / model / name if model.startswith("parakeet") else self.models / name

    def fill(self):
        for model, names in FILES.items():
            for name in names:
                f = self.path(model, name)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("new")

    def run_it(self, *cuts):
        (self.home / "cuts").write_text("\n".join(cuts))
        (self.home / "log").write_text("")
        env = {"HOME": str(self.home), "PATH": f"{self.home}/bin:{os.environ['PATH']}", "TMPDIR": str(self.home),
               "NIGHTDRIVE_TEST_MODEL_SHA256": hashlib.sha256(b"new").hexdigest()}
        r = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(list(self.home.glob("tmp.*")), [], "the throwaway config is left behind")
        self.assertEqual(list(self.models.rglob("*.aside")), [])
        return r, (self.home / "log").read_text().splitlines()

    def assert_whole(self):
        for model, names in FILES.items():
            for name in names:
                self.assertTrue(self.path(model, name).exists(), f"{model}/{name}")

    def test_everything_there_runs_nothing(self):
        self.fill()
        r, log = self.run_it()
        self.assertEqual((r.returncode, r.stdout, log), (0, "", []))

    def test_goes_on_after_a_break_in_any_file(self):
        for model, names in FILES.items():
            for name in names:
                with self.subTest(model=model, name=name):
                    self.setUp()
                    r, log = self.run_it(name)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assert_whole()
                    self.assertEqual([line for line in log if line.startswith("sleep")], ["sleep 5"])
                    self.assertEqual(r.stdout.count("broke off"), 1)

    def test_any_missing_file_is_fetched(self):
        for model, names in FILES.items():
            for name in names:
                with self.subTest(model=model, name=name):
                    self.setUp()
                    self.fill()
                    self.path(model, name).unlink()
                    r, log = self.run_it()
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assert_whole()
                    self.assertEqual([line for line in log if line.startswith("run")], ["run " + model])
                    self.assertIn("get " + name, log)

    def test_gives_up_and_says_how_to_go_on(self):
        r, log = self.run_it("always")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(log, ["run " + P, "sleep 5", "run " + P, "sleep 15", "run " + P, "sleep 30", "run " + P])
        self.assertIn("goes on from where it stopped", r.stderr.splitlines()[-1])

    def test_a_failed_try_leaves_the_model_as_it_was(self):
        # Dictation may be running on the model: a try without network must not take its vocab.txt
        self.fill()
        self.path(P + "-int8", "config.json").unlink()
        self.path(P + "-int8", "encoder-model.int8.onnx").unlink()
        r, _ = self.run_it("always")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.path(P + "-int8", "vocab.txt").read_text(), "new")

    def test_a_file_with_another_checksum_is_removed(self):
        # Every file of each model, Parakeet's too (#4847), not only Whisper's (#4810)
        for model, names in FILES.items():
            for name in names:
                with self.subTest(model=model, name=name):
                    self.setUp()
                    self.fill()
                    self.path(model, name).write_text("tampered")
                    r, _ = self.run_it()
                    self.assertEqual(r.returncode, 1)
                    self.assertIn("checksum differs", r.stderr)
                    self.assertIn(name, r.stderr)
                    # Whisper's is the plugin's own; Parakeet's are plain dictation's too, and stay
                    self.assertEqual(self.path(model, name).exists(), model.startswith("parakeet"))

    def test_the_pinned_sums_are_the_ones_used(self):
        # Without the tests' own sum, the file must match the pinned one: "new" doesn't
        self.fill()
        env = {"HOME": str(self.home), "PATH": f"{self.home}/bin:{os.environ['PATH']}", "TMPDIR": str(self.home)}
        r = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn(P + "/encoder-model.onnx", r.stderr)

if __name__ == "__main__":
    unittest.main()
