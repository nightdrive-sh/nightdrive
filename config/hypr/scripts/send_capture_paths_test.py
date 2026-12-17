"""send-capture: which selected paths Ask Claude may offer (#5156's review). Its helpers only_files and uri_paths are
taken out of the script and run in bash on made-up files: no clipboard, window or Quickshell is touched."""
import os
import re
import subprocess
import tempfile
import unittest

CMD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "send-capture")


def helpers():
    src = open(CMD, encoding="utf-8").read()
    out = []
    # only_files is one line, uri_paths a block ending in a "}" of its own
    for pattern in (r"^only_files\(\) \{[^\n]*\}$", r"^uri_paths\(\) \{.*?^\}$"):
        m = re.search(pattern, src, re.S | re.M)
        assert m, pattern
        out.append(m.group(0))
    return "\n".join(out)


class Paths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, ".ssh"))
        open(os.path.join(self.home, ".ssh", "id_ed25519"), "w").close()
        self.doc = os.path.join(self.tmp, "report.pdf")
        open(self.doc, "w").close()
        os.makedirs(os.path.join(self.tmp, "folder"))

    def run_sh(self, pipeline, stdin):
        # cwd is the fake home: a relative path there is what must never be offered
        p = subprocess.run(["bash", "-c", helpers() + "\n" + pipeline], input=stdin, capture_output=True, text=True,
                           cwd=self.home, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [line for line in p.stdout.split("\n") if line]

    def test_only_absolute_regular_files(self):
        got = self.run_sh("only_files", f"{self.doc}\n.ssh/id_ed25519\n{self.tmp}/folder\n/nope\n")
        self.assertEqual(got, [self.doc])

    def test_uri_with_newline_left_out(self):
        # a file named "a<newline>.ssh/id_ed25519": two lines once decoded, the second relative
        uris = f"file://{self.tmp}/a%0A.ssh/id_ed25519\r\nfile://{self.doc}\r\nhttps://example.com/x\r\n"
        self.assertEqual(self.run_sh("uri_paths | only_files", uris), [self.doc])

    def test_uri_decodes_utf8(self):
        name = os.path.join(self.tmp, "kesä tiedosto.txt")
        open(name, "w").close()
        uri = "file://" + self.tmp + "/kes%C3%A4%20tiedosto.txt\n"
        self.assertEqual(self.run_sh("uri_paths | only_files", uri), [name])


if __name__ == "__main__":
    unittest.main()
