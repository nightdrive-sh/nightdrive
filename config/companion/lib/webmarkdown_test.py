"""The page's Markdown (web/markdown.js), run in node: a link's address keeps its _ and *, which mark only its text
and the words around it (#4781), and code spans stay as they are.

    .github/ci/check.py --test config/companion/lib/webmarkdown_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
STUBS = {
    "api.js": 'export const esc = s => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")'
              '.replace(/>/g, "&gt;").replace(/"/g, "&quot;");',
    "copy.js": "export const copyButton = () => '';",
    "package.json": '{"type": "module"}',
}
PROG = r"""
const { markdown } = await import(process.argv[1] + "/markdown.js");
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(t => markdown(t))));
"""


def render(texts):
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(os.path.join(WEB, "markdown.js"), d)
        for name, text in STUBS.items():
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        p = subprocess.run([NODE, "--input-type=module", "-e", PROG, d, json.dumps(texts)], capture_output=True,
                           text=True, timeout=60)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class Inline(unittest.TestCase):
    def test_marks_stay_out_of_an_address(self):
        a, b, c = render(["[a](https://x/_y_) and _z_", "**[bold _it_](https://x/*s*)**", "`_x_` [l](https://x/a_b)"])
        self.assertIn('href="https://x/_y_"', a)
        self.assertIn("and <i>z</i>", a)
        self.assertIn('<b><a href="https://x/*s*" target="_blank" rel="noopener noreferrer">bold <i>it</i></a></b>', b)
        self.assertIn("<code>_x_</code>", c)
        self.assertIn('href="https://x/a_b"', c)

    def test_not_a_link_is_text(self):
        (got,) = render(["[a](javascript:alert(1)) <b>"])
        self.assertNotIn("<a ", got)
        self.assertIn("&lt;b&gt;", got)


if __name__ == "__main__":
    unittest.main()
