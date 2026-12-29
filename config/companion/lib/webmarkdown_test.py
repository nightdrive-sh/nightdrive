"""The page's Markdown (web/markdown.js), run in node: a link's address keeps its _ and *, which mark only its text
and the words around it (#4781), a bare address is a link that ends where the address does (web/weblinks.js, #6205; the desktop's kit/WebAddress.js, #6206),
and code spans stay as they are.

    .github/ci/check.py --test config/companion/lib/webmarkdown_test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sharedjs  # noqa: E402

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
STUBS = {
    "api.js": 'export const esc = s => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")'
              '.replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/\'/g, "&#39;");',
    "copy.js": "export const copyButton = () => '<button></button>';",
    "package.json": '{"type": "module"}',
}
PROG = r"""
const { markdown } = await import(process.argv[1] + "/markdown.js");
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(t => markdown(t))));
"""


def render(texts):
    with tempfile.TemporaryDirectory() as d:
        for name in ("markdown.js", "weblinks.js"):
            shutil.copy(os.path.join(WEB, name), d)
        os.mkdir(os.path.join(d, "shared"))
        for name in ("WebAddress.js", "CodeBlock.js"):
            with open(os.path.join(d, "shared", name), "wb") as f:
                f.write(sharedjs.served("shared/" + name))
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

    def test_a_block_under_a_lists_item(self):
        """#6216: the indent the list gave it is neither shown nor copied (copy.js takes the block's text); the code's
        own stays. The rule's own cases: kit/codeblock_test.py"""
        def block(code):
            return f'<div class="pre"><pre><code>{code}</code></pre><button></button></div>'
        self.assertIn(block("sudo dnf upgrade"), render(["1. Run:\n\n   ```bash\n   sudo dnf upgrade\n   ```\n2. Then"])[0])
        self.assertIn(block("for a in b:\n    c(a)\n\nd()"),
                      render(["- Run:\n  ```\n  for a in b:\n      c(a)\n\n  d()\n  ```"])[0])

    def test_a_numbered_list_goes_on(self):
        """#6217: after a code block or a paragraph the numbers go on, as on the desktop; one that begins at 1 does so"""
        def starts(text):
            return re.findall(r"<ol[^>]*>", render([text])[0])
        going = ["<ol>", '<ol start="2">', '<ol start="3">']
        block = "\n\n   ```bash\n   ls\n   ```\n"
        self.assertEqual(starts(f"1. a{block}2. b{block}3. c{block}"), going)
        self.assertEqual(starts(f"1. a{block}\nThen this:\n\n2. b{block}\n   And this\n\n3. c"), going)
        self.assertEqual(starts("1. a\n2. b\n\nAnother:\n\n1. c\n2. d"), ["<ol>", "<ol>"])
        self.assertEqual(starts("- a\n  3) b\n  4) c"), ['<ol start="3">'])
        self.assertEqual(render(["2 a\n\n- 2. b"])[0], "<p>2 a</p><ul><li>2. b</li></ul>")

    def test_lines_of_a_note_stay_counted(self):
        self.assertIn('data-line="3"', self.based("`systemctl --user restart a.service`\n\ntext\n- [ ] box"))

    def based(self, text):
        global PROG
        was, PROG = PROG, PROG.replace("markdown(t)", "markdown(t, 0)")
        try:
            return render([text])[0]
        finally:
            PROG = was


def link(url, words=None):
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{words or url}</a>'


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class BareAddress(unittest.TestCase):
    """#6205: an address written as it is"""
    def is_link(self, text, url, before="", after=""):
        self.assertEqual(render([text])[0], f"<p>{before}{link(url)}{after}</p>", text)

    def test_a_list_of_sources(self):
        urls = [f"https://example.com/{n}" for n in ("a", "b-c", "d/e.html")]
        self.assertEqual(render(["Sources:\n" + "\n".join(urls)])[0], "<p>Sources:<br>" + "<br>".join(map(link, urls)) + "</p>")
        self.assertEqual(render(["- " + urls[0]])[0], f"<ul><li>{link(urls[0])}</li></ul>")
        self.assertIn(f"<td>{link(urls[0])}</td>", render([f"| a |\n| --- |\n| {urls[0]} |"])[0])

    def test_the_sentence_keeps_its_marks(self):
        for mark in (".", ",", ";", ":", "!", "?", "...", "?!", ")", ").", "]", "…"):
            self.is_link("See https://a.b/c" + mark, "https://a.b/c", "See ", mark)
        self.is_link('"https://a.b/c"', "https://a.b/c", "&quot;", "&quot;")
        self.is_link("'https://a.b/c'", "https://a.b/c", "&#39;", "&#39;")
        self.is_link("(https://a.b/c)", "https://a.b/c", "(", ")")

    def test_its_own_brackets(self):
        url = "https://en.wikipedia.org/wiki/Mercury_(planet)"
        self.is_link(url, url)
        self.is_link(f"(see {url}).", url, "(see ", ").")
        self.assertEqual(render([f"[M]({url})"])[0], f"<p>{link(url, 'M')}</p>")

    def test_its_own_characters(self):
        self.is_link("https://a.b/?a=1&b=2", "https://a.b/?a=1&amp;b=2")
        for url in ("https://a.b/_c_d_e", "https://a.b/_c_", "https://a.b/*c*d", "https://a.b/~c/#d", "http://a.b:80/", "https://a.b/ä", "https://ääni.fi/"):
            self.is_link(f"_x_ {url} _y_", url, "<i>x</i> ", " <i>y</i>")
        self.is_link("https://a.b/it's", "https://a.b/it&#39;s")

    def test_inside_bold_and_italic(self):
        self.is_link("**https://a.b/c**", "https://a.b/c", "<b>", "</b>")
        self.is_link("**See https://a.b/c_d.**", "https://a.b/c_d", "<b>See ", ".</b>")
        self.is_link("_https://a.b/c_d_", "https://a.b/c_d", "<i>", "</i>")

    def test_in_angle_brackets(self):
        self.is_link("<https://a.b/c?d=1&e=2.>", "https://a.b/c?d=1&amp;e=2.")

    def test_linked_once(self):
        self.assertEqual(render(["[https://a.b](https://a.b)"])[0], f"<p>{link('https://a.b')}</p>")
        self.assertEqual(render(["[see https://a.b now](https://c.d)"])[0], f"<p>{link('https://c.d', 'see https://a.b now')}</p>")

    def test_code_stays(self):
        for text in ("`https://a.b`", "```\nhttps://a.b\n```", "`curl -fsSL https://a.b/install.sh`"):
            self.assertNotIn("<a ", render([text])[0], text)

    def test_what_is_none(self):
        for text in ("ftp://a.b", "file:///etc/passwd", "javascript:alert(1)", "xhttps://a.b", "https://", "https://.", "https://…", "https:// a"):
            self.assertNotIn("<a ", render([text])[0], text)

    def test_nothing_gets_out_of_the_address(self):
        (got,) = render(['https://a.b/"onclick="x https://a.b/<script>'])
        self.assertEqual(got.count("<a "), 2)
        self.assertNotIn("<script", got)
        self.assertIn(link("https://a.b/") + "&quot;onclick=&quot;x", got)


if __name__ == "__main__":
    unittest.main()
