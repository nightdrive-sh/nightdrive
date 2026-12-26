#!/usr/bin/env python3
"""How Notes reads lists and tables (Markdown.js, MarkdownTable.js; #2056, #3209): `python3 config/quickshell/kit/markdown_test.py`. A numbered list goes on
counting after a list nested in it (it started again at 1), lists nest at several levels, bullets and numbers mixed,
task boxes keep their order for TaskBoxes.qml, a blank line between items keeps one list, and "7." starts at 7. A
#tag is a link to its notes, where lib/tags.py reads one (#2016). Code is in the look's monospace (#4040). refLinks makes a
task's #N a link, outside code, links and addresses (#4148).

Markdown.js is QML's JavaScript, so it runs in Quickshell (offscreen): the HTML it makes is read back here as an
outline of what Qt shows, and the bug's case is also checked against Qt's own numbering (its document as Markdown)."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Each case's HTML, and Qt's own Markdown of it (a TextEdit's document switched from rich text to Markdown)
RUNNER = """
import QtQuick
import Quickshell
import "%s" as Markdown
import "%s" as TaskNumber
ShellRoot {
    TextEdit { id: edit; textFormat: TextEdit.RichText }
    Timer {
        running: true; interval: 1
        onTriggered: {
            const c = { primary: Qt.rgba(0, 0, 1, 1), accent: "green", line: "gray", dim: "gray", title: "white", mono: "JetBrains Mono" }
            const out = {}
            for (const [name, md] of Object.entries(%s)) {
                // The numbers case first gets Tasks' #N as ref: links (refLinks, #4148), lift its commands as blocks
                // (liftCommands, #4153)
                const src = name === "numbers" ? Markdown.refLinks(md, TaskNumber.PATTERN)
                          : name === "lift" ? Markdown.liftCommands(md) : name === "lines" ? Markdown.liftLines(md) : md
                const html = Markdown.html(src, c)
                edit.textFormat = TextEdit.RichText
                edit.text = html
                edit.textFormat = TextEdit.MarkdownText
                out[name] = { html: html, qt: edit.text, md: src, refsOnly: Markdown.refsOnly(html) }
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

CASES = {
    # A task's #N is a link in a reply, but not in code, a link or an address, nor inside a word or a colour (#4148)
    "numbers": "See #4118:n and (#3295), **#4147**. Not `#12`, [#13](https://a.b/#14), https://a.b/c#15, page#16, #1234567, #719800.",
    # The bug: "3." after a nested list was drawn as 1.
    "nested": "1. First\n2. Second\n   - a\n   - b\n3. Third",
    "levels": ("1. One\n   - bullet\n     1. deep\n     2. deeper\n        - deepest\n   - bullet two\n"
               "2. Two\n   1. sub\n   2. sub two\n3. Three"),
    # A plain item in each list keeps them lists: one of boxes alone is a table (only_boxes)
    "boxes": "- [ ] first\n  - [x] nested done\n  - nested\n    1. [ ] numbered box\n- [ ] last\n- end",
    "only_boxes": "- [ ] one\n- [x] two",
    "mixed_boxes": "- [ ] one\n- plain",
    "two_spaces": "1. One\n  - two spaces nest too\n2. Two",
    "tab": "- top\n\t- under a tab\n- next",
    "blank": "1. a\n\n2. b\n\n3. c",
    "start": "Text\n\n7. seven\n8. eight",
    "kinds": "1. one\n2. two\n- bullet\n- bullet",
    "back_out": "- a\n  - b\n    - c\n- d",
    "continued": "1. item\n   more of it\n2. next",
    "paragraph_ends": "1. a\n2. b\n\nAfter\n\n1. new",
    # #2016: tags as lib/tags.py reads them
    "tags": "#idea and #työ/koti, task #2016, page#part, `#code`, [#in a link](https://a.b/#x) (#paren)",
    # ClaudeReply.refs' links (#4117): an app's own names; a file's link stays its text
    "refs": "Draft [d3](ref:d3) and [a file](notes/x.md)",
    # An app whose Claude reads what strangers write: no link but its own names (#5133)
    "only_refs": ("[the thread](ref:thread%3A1) [your bank](https://evil.example/?d=482913) <https://evil.example/a> "
                  "https://evil.example/b [write](mailto:petri@evil.example) ![x](https://evil.example/c.png) #tag "
                  "[two\nlines](https://evil.example/e) <a href=\"https://evil.example/f\">raw</a> [x](REF:https://evil.example/g) "
                  "[see https://evil.example/j now](ref:thread%3A2) [ https://evil.example/k](https://ok.example)\n\n- [ ] boxed\n\n"
                  "| [cell](https://evil.example/h) |\n| --- |\n| [**b**](https://evil.example/i) |"),
    # #3209: pipe tables, aligned, with Markdown in their cells
    "table": ("Before\n| Task | What | Try |\n| :--- | :---: | ---: |\n| #1 | **bold** | `./play --skip` |\n"
              "| [site](https://a.b) | `a \\| b` and a\\|b | |\nshort | row\n\nAfter"),
    "not_table": "a | b\n\n| x |\n| --- | --- |\n\n---",
    # #4775: emphasis marks inside an address stay in its href; a label keeps its own; a file: link is its text alone
    # A one-letter span closes at its own marks, not the next span's (#5600)
    "one_letter": "**A** keeps the waves; **B** is calmer. *x* or *y*, ~~a~~ and ~~b~~",
    "link_marks": "See https://example.com/_foo_ and [**bold** label](https://a.b/x_y_z) or [f](file:///etc/passwd)",
    # #4040: code in the look's monospace, not fontconfig's
    "code": "Run `fc-match monospace` here.\n\n```\nlet a = 1\n```",
    # #4153: a command written inline in Claude's question becomes a block (a copy button); short code, a fence's
    # and a table's stay; the sentence's mark right after a lifted command goes with it (#4179), a short one's stays
    "lift": ("Did you run `sudo rpm -e kernel-fairydust-7.2.12` (the old one), with `-e` or `tasks show`?\n"
             "It is in `sudo dnf install kernel-devel`.\n"
             "```\n`echo inside a fence here`\n```\n| `a command in a table cell` |"),
    # #6031: in a reply only a command alone on its line
    "lines": ("Run:\n`systemctl --user restart a.service`.\nNot `sudo dnf install kernel-devel` here, nor\n`tasks show`\n"
              "```\n`echo inside a fence here`\n```"),
}


class Outline(HTMLParser):
    """The HTML's lists as lines: "1. text" or "- text", two spaces a level; an <ol>'s items numbered from its start,
    as Qt numbers them (a list's items count on whatever is nested between them)."""

    def __init__(self):
        super().__init__()
        self.lines, self.lists = [], []

    def handle_starttag(self, tag, attrs):
        if tag in ("ol", "ul"):
            self.lists.append([tag, int(dict(attrs).get("start", 1)) - 1])
        elif tag == "li":
            kind = self.lists[-1]
            kind[1] += 1
            marker = f"{kind[1]}." if kind[0] == "ol" else "-"
            self.lines.append("  " * (len(self.lists) - 1) + marker + " ")
        elif tag == "br" and self.lists:
            self.lines[-1] += " / "

    def handle_endtag(self, tag):
        if tag in ("ol", "ul"):
            self.lists.pop()

    def handle_data(self, data):
        if self.lists and self.lines:          # an item's text, or the newlines between tags
            self.lines[-1] += data
        elif data.strip():
            self.lines.append(data)


def outline(html):
    parser = Outline()
    parser.feed(html)
    # Each line's indent kept, its text's spaces as one
    return [re.match(r" *", line).group() + " ".join(line.split()) for line in parser.lines]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Lists(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "Markdown.js").as_uri(), (HERE / "TaskNumber.js").as_uri(), json.dumps(CASES)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Markdown.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def lines(self, name):
        return outline(self.out[name]["html"])

    def test_numbering_goes_on_after_a_nested_list(self):
        self.assertEqual(self.lines("nested"), ["1. First", "2. Second", "  - a", "  - b", "3. Third"])
        # Qt's own numbers, where the bug was: its Markdown writes the top level's as they are drawn
        qt = re.findall(r"^(\d+)\.\s+(\w+)", self.out["nested"]["qt"], re.M)
        self.assertEqual(qt, [("1", "First"), ("2", "Second"), ("3", "Third")])

    def test_several_levels_mixed(self):
        self.assertEqual(self.lines("levels"), [
            "1. One", "  - bullet", "    1. deep", "    2. deeper", "      - deepest", "  - bullet two",
            "2. Two", "  1. sub", "  2. sub two", "3. Three"])

    def test_task_boxes_nested(self):
        self.assertEqual(self.lines("boxes"), [
            "- ☐ first", "  - ☑ nested done", "  - nested", "    1. ☐ numbered box", "- ☐ last", "- end"])
        # In the order ListEdit.boxes counts them, which a click ticks by (TaskBoxes.qml)
        self.assertEqual(re.findall(r'href="box:(\d+)"', self.out["boxes"]["html"]), ["0", "1", "2", "3"])

    def test_a_list_of_boxes_alone_has_no_bullets(self):
        # The box is the item's mark (#3881); a list with any plain item keeps its bullets
        # (Qt draws list-style-type: none as a disc, so such a list is a table with the indent as its first column)
        self.assertNotIn("<ul", self.out["only_boxes"]["html"])
        self.assertEqual(self.out["only_boxes"]["html"].count("<tr>"), 2)
        self.assertIn("<ul>", self.out["mixed_boxes"]["html"])

    def test_two_spaces_nest_under_a_number(self):
        self.assertEqual(self.lines("two_spaces"), ["1. One", "  - two spaces nest too", "2. Two"])

    def test_tab_nests(self):
        self.assertEqual(self.lines("tab"), ["- top", "  - under a tab", "- next"])

    def test_blank_lines_keep_one_list(self):
        self.assertEqual(self.lines("blank"), ["1. a", "2. b", "3. c"])

    def test_list_starts_at_its_first_number(self):
        self.assertEqual(self.lines("start"), ["Text", "7. seven", "8. eight"])

    def test_kind_changing_starts_a_new_list(self):
        self.assertEqual(self.lines("kinds"), ["1. one", "2. two", "- bullet", "- bullet"])
        self.assertEqual(self.out["kinds"]["html"].count("<ul>"), 1)

    def test_back_out_several_levels(self):
        self.assertEqual(self.lines("back_out"), ["- a", "  - b", "    - c", "- d"])

    def test_indented_line_continues_its_item(self):
        self.assertEqual(self.lines("continued"), ["1. item / more of it", "2. next"])

    def test_paragraph_ends_the_list(self):
        self.assertEqual(self.lines("paragraph_ends"), ["1. a", "2. b", "After", "1. new"])

    def test_hash_tags_are_links(self):
        self.assertEqual(re.findall(r'href="tag:([^"]+)"', self.out["tags"]["html"]), ["idea", "työ/koti", "paren"])

    def test_ref_links_and_no_file_links(self):
        html = self.out["refs"]["html"]
        self.assertEqual(re.findall(r'href="([^"]+)"', html), ["ref:d3"])
        self.assertIn("a file", html)

    def test_only_refs_are_links_where_asked(self):
        html = self.out["only_refs"]["refsOnly"]
        self.assertEqual(re.findall(r'href="([^"]+)"', html), ["ref:thread%3A1", "ref:thread%3A2"])
        self.assertEqual(html.count("<a "), html.count("</a>"))
        self.assertNotIn("box:", html)
        self.assertNotIn("<img", html)
        self.assertIn("your bank (https://evil.example/?d=482913)", html)      # where it would have led, in sight

    def test_emphasis_stays_out_of_link_addresses(self):
        html = self.out["link_marks"]["html"]
        self.assertEqual(re.findall(r'href="([^"]+)"', html), ["https://example.com/_foo_", "https://a.b/x_y_z"])
        self.assertIn(">https://example.com/_foo_</a>", html)
        self.assertIn('<span style="font-weight:600">bold</span> label</a>', html)
        self.assertNotIn("file:", html)

    def test_one_letter_emphasis(self):
        html = self.out["one_letter"]["html"]
        self.assertIn('<span style="font-weight:600">A</span> keeps the waves; <span style="font-weight:600">B</span>', html)
        self.assertIn("<i>x</i> or <i>y</i>", html)
        self.assertIn("<s>a</s> and <s>b</s>", html)
        self.assertNotIn("*", html)

    def cells(self, name):
        rows = re.findall(r"<tr>(.*?)</tr>", self.out[name]["html"])
        return [[re.sub(r"<[^>]*>", "", cell).replace("\u2060", "")
                 for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row)] for row in rows]

    def test_table_rows_and_cells(self):
        self.assertEqual(self.cells("table"), [
            ["Task", "What", "Try"], ["#1", "bold", "./play --skip"], ["site", "a | b and a|b", ""],
            ["short", "row", ""]])
        html = self.out["table"]["html"]
        self.assertEqual(html.count("<table"), 1)
        self.assertIn("<p>Before</p>", html)
        self.assertIn("<p>After</p>", html)

    def test_table_alignment_and_header(self):
        head = re.search(r"<thead>(.*?)</thead>", self.out["table"]["html"]).group(1)
        self.assertEqual(re.findall(r'<th align="(\w+)"', head), ["left", "center", "right"])

    def test_table_cells_keep_their_markdown(self):
        html = self.out["table"]["html"]
        self.assertIn('<span style="font-weight:600">bold</span>', html)
        self.assertIn('<a href="https://a.b"', html)
        # A hyphen in code doesn't break the line: "--skip" stays whole in a narrow column
        self.assertIn("-\u2060-\u2060skip", html)

    def test_not_a_table(self):
        html = self.out["not_table"]["html"]
        self.assertNotIn("<table", html.replace('<table width="100%"', ""))   # a pipe, or a separator that doesn't fit
        self.assertIn("<hr>", html)

    def test_code_in_the_looks_monospace(self):
        html = self.out["code"]["html"]
        self.assertIn("<code style=\"font-family:'JetBrains Mono'; ", html)
        self.assertIn("<pre style=\"font-family:'JetBrains Mono'; ", html)

    def test_inline_commands_lifted_as_blocks(self):
        self.assertEqual(self.out["lift"]["md"],
                         "Did you run \n```\nsudo rpm -e kernel-fairydust-7.2.12\n```\n (the old one), with `-e` or"
                         " `tasks show`?\nIt is in \n```\nsudo dnf install kernel-devel\n```\n\n```\n`echo inside a fence here`\n```\n| `a command in a table cell` |")

    def test_lone_command_lines(self):
        self.assertEqual(self.out["lines"]["md"],
                         "Run:\n```\nsystemctl --user restart a.service\n```\nNot `sudo dnf install kernel-devel` here, nor\n"
                         "`tasks show`\n```\n`echo inside a fence here`\n```")

    def test_task_numbers_as_ref_links(self):
        html = self.out["numbers"]["html"]
        self.assertEqual(re.findall(r'<a href="ref:%23(\d+)"[^>]*>#(\d+)</a>', html),
                         [("4118", "4118"), ("3295", "3295"), ("4147", "4147")])
        self.assertIn("#12</code>", html)
        self.assertIn('<a href="https://a.b/#14"', html)
        self.assertIn('<a href="https://a.b/c#15"', html)
        self.assertIn("page#16", html)
        self.assertIn("#1234567", html)
        self.assertIn("#719800", html)       # a colour, not a number (#6058)

    def test_tags_balance(self):
        for name, result in self.out.items():
            html = result["html"]
            for tag in ("ol", "ul", "li"):
                opened = len(re.findall(rf"<{tag}[ >]", html))
                self.assertEqual(opened, html.count(f"</{tag}>"), f"{name}: <{tag}>")


if __name__ == "__main__":
    unittest.main()
