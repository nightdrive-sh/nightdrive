#!/usr/bin/env python3
"""missing-apps.sh (#4763): the desktop entries the Launcher leaves out of Apps, as their program isn't there. An
installed one stays, also when Exec names its program as a quoted path with a space; TryExec decides when there is one;
`env …` stays unparsed; an entry in an earlier directory hides the same id further on.

    .github/ci/check.py --test config/quickshell/missing_apps_test.py
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "missing-apps.sh"


def entry(exec_line, tryexec=None):
    lines = ["[Desktop Entry]", "Type=Application", "Name=Test", f"Exec={exec_line}"]
    if tryexec is not None:
        lines.append(f"TryExec={tryexec}")
    # A later group's Exec isn't the entry's
    return "\n".join(lines + ["", "[Desktop Action new]", "Exec=/nowhere/action", ""])


class MissingApps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.data = self.root / "data"          # XDG_DATA_HOME
        self.system = self.root / "system"      # XDG_DATA_DIRS
        self.bin = self.root / "bin"            # PATH
        self.opt = self.root / "opt" / "My Apps"
        for d in (self.home, self.data / "applications", self.system / "applications", self.bin, self.opt):
            d.mkdir(parents=True)
        self.tool = self.opt / "tool"
        self.make_program(self.tool)
        self.make_program(self.bin / "onpath")

    def tearDown(self):
        self.tmp.cleanup()

    def make_program(self, path):
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)

    def add(self, name, text, where=None):
        (where or self.data / "applications").joinpath(name).write_text(text)

    def missing(self):
        env = {"HOME": str(self.home), "XDG_DATA_HOME": str(self.data), "XDG_DATA_DIRS": str(self.system),
               "PATH": f"{self.bin}:/usr/bin:/bin"}
        p = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return sorted(p.stdout.split())

    def test_a_quoted_path_with_a_space_is_found(self):
        self.add("spaced.desktop", entry(f'"{self.tool}" %U'))
        self.assertEqual(self.missing(), [])

    def test_escapes_inside_the_quotes(self):
        odd = self.root / 'odd "q" $x'
        odd.mkdir()
        self.make_program(odd / "run")
        # \" and \$ in Exec's quoting; the value's own \\ before that, so each is written with two backslashes
        quoted = str(odd / "run").replace('"', '\\\\"').replace("$", "\\\\$")
        self.add("odd.desktop", entry(f'"{quoted}" --flag'))
        self.add("gone.desktop", entry(f'"{self.opt}/gone tool" %F'))
        self.assertEqual(self.missing(), ["gone.desktop"])

    def test_a_program_on_path_and_an_absolute_one(self):
        self.add("path.desktop", entry("onpath --new-window %u"))
        self.add("abs.desktop", entry(f"{self.bin}/onpath"))
        self.assertEqual(self.missing(), [])

    def test_a_truly_missing_program(self):
        self.add("missing.desktop", entry("no-such-program-4763 %U"))
        self.add("missing-abs.desktop", entry("/nowhere/at/all"))
        self.assertEqual(self.missing(), ["missing-abs.desktop", "missing.desktop"])

    def test_tryexec_decides(self):
        self.add("tried.desktop", entry("no-such-program-4763", tryexec="onpath"))
        self.add("untried.desktop", entry("onpath", tryexec="no-such-program-4763"))
        self.assertEqual(self.missing(), ["untried.desktop"])

    def test_env_stays(self):
        self.add("env.desktop", entry("env FOO=1 no-such-program-4763"))
        self.assertEqual(self.missing(), [])

    def test_an_earlier_directory_hides_a_later_one(self):
        self.add("same.desktop", entry("onpath"))
        self.add("same.desktop", entry("no-such-program-4763"), where=self.system / "applications")
        self.add("only.desktop", entry("no-such-program-4763"), where=self.system / "applications")
        self.assertEqual(self.missing(), ["only.desktop"])


if __name__ == "__main__":
    unittest.main()
