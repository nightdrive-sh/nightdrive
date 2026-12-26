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
    "copy.js": "export const copyButton = () => '<button></button>';",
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

    def test_command_alone_on_its_line(self):
        """It is a block with a copy button (#6031); in a sentence, a list or a table, short, or in a fence it stays"""
        cmd = "systemctl --user restart a.service"
        block = f'<div class="pre cmd"><pre><code>{cmd}</code></pre><button></button></div>'
        self.assertEqual(render([f"Run:\n`{cmd}`\nthen", f"`{cmd}`."]), [f"<p>Run:</p>{block}<p>then</p>", block])
        for text in (f"Run `{cmd}` now", "`tasks show`", "`docs/a/very/long/path/without-spaces.md`", f"- `{cmd}`",
                     f"| `{cmd}` |\n| --- |\n| x |", f"`{cmd}` and `{cmd}`"):
            self.assertNotIn("<button", render([text])[0], text)
        self.assertEqual(render([f"```\n`{cmd}`\n```"])[0].count("<button"), 1)

    def test_lines_of_a_note_stay_counted(self):
        self.assertIn('data-line="3"', self.based("`systemctl --user restart a.service`\n\ntext\n- [ ] box"))

    def based(self, text):
        global PROG
        was, PROG = PROG, PROG.replace("markdown(t)", "markdown(t, 0)")
        try:
            return render([text])[0]
        finally:
            PROG = was


if __name__ == "__main__":
    unittest.main()
