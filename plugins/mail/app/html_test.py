#!/usr/bin/env python3
"""A sender's HTML loads nothing in any of Mail's three views, and a hostile one costs no time (html.js, #4712).

Qt's rich text fetches an <img>'s src, a background="…" and CSS url(…) from the network, which tells the sender the
message was opened. Each case here got a request to a test server through the regular expressions html.js replaced
(<&#105;mg …>, "src"=…, b&#97;ckground=…, U+0085 for a space, a tag darkening put together), or is one of the plain
ones. Under Node, the output is read back with Python's HTML parser: only the kept tags and attributes, no style that
loads. In Quickshell (offscreen), every case is drawn as Thread.qml draws it, as text (links.js), on the dark page and
on paper, beside a local web server, which must get only the control's request; and Qt's engine must read a 100 kB
hostile message in under 100 ms (more on a slower machine, by its pace). Run with `.github/ci/check.py --test plugins/mail/app/html_test.py`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
NODE = shutil.which("node")
U = "{U}"     # the server's address, put in by each run
QT_MS = 100       # a 100 kB hostile message in Qt's engine, at least; more on a slower machine:
PACES = 10        # times the pace (ms of the test's plain work). An idle desktop here (Apple M2) takes ~16 and "tags"
                  # then ~54 ms, 3.3 paces; a CI container under the whole suite's load took up to 6.2 (#5061)

CASES = {
    "entity_name": f'<&#105;mg "src"="{U}/entity_name">',
    "quoted_attr": f'<table "background"="{U}/quoted_attr"><tr><td>x</td></tr></table>',
    "entity_attr": f'<table b&#97;ckground="{U}/entity_attr"><tr><td>x</td></tr></table>',
    "nel_space": f'<img\u0085src="{U}/nel_space"><table\u0085background="{U}/nel_table"><tr><td>x</td></tr></table>',
    "darken_joins": f'<im color=""g s color=""rc="{U}/darken_joins">',
    "split_tag": f'<im<img>g src="{U}/split_tag">',
    "img": f'<img src="{U}/img"><IMG SRC={U}/img_upper><img alt="Logo" src=\'{U}/img_alt\'>',
    "srcset": f'<img srcset="{U}/srcset 1x">',
    "body_background": f'<body background="{U}/body_background">x</body>',
    "td_background": f'<table><tr><td background="{U}/td_background">x</td></tr></table>',
    "style_url": f'<td style="background:url({U}/style_url)">x</td>',
    "style_entity": f'<div style="background-image:&#117;rl({U}/style_entity)">x</div>',
    "style_escape": f'<p style="background:\\75rl({U}/style_escape)">x</p>',
    "style_backslash": f'<table style="background: u\\rl({U}/style_backslash)"><tr><td>x</td></tr></table>',
    "style_paren": f'<span style="background:url&#40;{U}/style_paren)">x</span>',
    "list_image": f'<ul><li style="list-style:url({U}/list_image)">x</li></ul>',
    "link": f'<link rel=stylesheet href="{U}/link">',
    "style_tag": f'<style>@import "{U}/import"; body {{ background: url({U}/style_tag) }}</style>x',
    "unclosed_img": f'<p>x</p><img src=\'{U}/unclosed_img\'',
    "svg": f'<svg><image href="{U}/svg"/></svg>',
    "object": f'<object data="{U}/object"></object><video poster="{U}/video"></video>',
    "input": f'<input type=image src="{U}/input">',
    "linked_img": f'<a href="{U}/href"><img src="{U}/linked_img"></a>',
    "comment": f'<!-- <img src="{U}/comment"> -->x<!--> <b>y</b>',
}
# What may remain: these tags, these attributes, and a style that loads nothing
KEEP = set("a abbr address b big blockquote body br caption center cite code col colgroup dd del dfn div dl dt em font "
           "h1 h2 h3 h4 h5 h6 hr i ins kbd li nobr ol p pre q s samp small span strike strong sub sup table tbody td "
           "tfoot th thead tr tt u ul var".split())
ATTRS = set("align valign width height dir colspan rowspan border cellpadding cellspacing bgcolor color face size type "
            "start value nowrap style span href name".split())

# 100 kB each, every one a way a regular expression or a careless reader goes back over what it read
HOSTILE = {
    "img_alt": '<img alt="a" ',             # #4712's: 20 kB took 9 s, 40 kB 74 s in Qt
    "style": "<style",
    "comment": "<!--",
    "quote": "<a x='",
    "css_comment": '<p style="/*',
    "lt": "<",
    "amp": "&",
    "attrs": "<a b=c ",
    "end": "</",
    "tags": "<b><i>x</i></b>",
}

RUN_NODE = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const H = new Function(src + "; return { clean, text }")()
const ask = JSON.parse(fs.readFileSync(0, "utf8"))
const out = {}, took = {}
for (const [k, h] of Object.entries(ask.cases)) out[k] = { paper: H.clean(h, ""), dark: H.clean(h, "#89f"), text: H.text(h) }
for (const [k, h] of Object.entries(ask.hostile)) {
    const t = process.hrtime.bigint()
    H.clean(h, ""); H.clean(h, "#89f"); H.text(h)
    took[k] = Number(process.hrtime.bigint() - t) / 3e6
}
console.log(JSON.stringify({ out, took }))
"""


def hostile():
    return {k: (p * (100_000 // len(p) + 1))[:100_000] for k, p in HOSTILE.items()}


class Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def tags(html):
    p = Tags()
    p.feed(html)
    p.close()
    return p.tags


@unittest.skipUnless(NODE, "needs node")
class Node(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {k: v.replace(U, "http://127.0.0.1:9") for k, v in CASES.items()}
        cases.update({
            "kept": '<p align=center style="color: red; font-weight:bold">Hei&nbsp;<b>Jari</b> &amp; a < b</p>'
                    '<a href="https://x.example/?a=1&amp;b=2" target=_blank onclick="x()">link</a>'
                    '<font color="#123" face=Arial>f</font><table bgcolor=white><tr><td>x</td></tr></table>',
            "text": "<p>One</p><div>Two<br>three</div><style>p { }</style><script>x()</script>&auml; &lt;b&gt;",
            "proto": "<constructor><toString style='constructor:x;color:red'>x",
        })
        run = subprocess.run([NODE, "-e", RUN_NODE, str(HERE / "html.js")], capture_output=True, text=True,
                             input=json.dumps({"cases": cases, "hostile": hostile()}), timeout=60)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.res = json.loads(run.stdout)
        cls.out = cls.res["out"]

    def test_only_kept_tags_and_attributes(self):
        for name, views in self.out.items():
            for view in ("paper", "dark"):
                for tag, attrs in tags(views[view]):
                    with self.subTest(name=name, view=view, tag=tag):
                        self.assertIn(tag, KEEP)
                        self.assertLessEqual(set(attrs), ATTRS)
                        if "href" in attrs:
                            self.assertEqual(tag, "a")
                        self.assertNotRegex(attrs.get("style", ""), r"(?i)url|image|import|\\")

    def test_the_cases_lose_what_loads(self):
        # The tags written in the cases' text stay text: escaped, never a tag
        self.assertEqual(self.out["entity_name"]["paper"], '&lt;&#105;mg "src"="http://127.0.0.1:9/entity_name"&gt;')
        self.assertEqual(self.out["entity_attr"]["paper"], "<table><tr><td>x</td></tr></table>")
        self.assertEqual(self.out["darken_joins"]["dark"], "")
        self.assertEqual(self.out["img"]["paper"], "[Logo]")
        self.assertEqual(self.out["style_url"]["paper"], "<td>x</td>")
        self.assertEqual(self.out["comment"]["paper"], "x <b>y</b>")
        self.assertEqual(self.out["unclosed_img"]["paper"], "<p>x</p>")

    def test_what_mail_needs_stays(self):
        paper, dark = self.out["kept"]["paper"], self.out["kept"]["dark"]
        self.assertIn('<p align="center" style="color:red;font-weight:bold">Hei&nbsp;<b>Jari</b> &amp; a &lt; b</p>', paper)
        self.assertIn('<a href="https://x.example/?a=1&amp;b=2">link</a>', paper)
        self.assertIn('<font color="#123" face="Arial">f</font>', paper)
        self.assertIn('<table bgcolor="white">', paper)
        # The dark page: no sender's colours, links in the accent
        self.assertIn('<p align="center" style="font-weight:bold">', dark)
        self.assertIn('<a href="https://x.example/?a=1&amp;b=2" style="color:#89f">link</a>', dark)
        self.assertIn('<font face="Arial">f</font><table>', dark)

    def test_object_names_are_no_tags(self):
        self.assertEqual(self.out["proto"]["paper"], "x")

    def test_text_version(self):
        self.assertEqual(self.out["text"]["text"], "One\n\nTwo\nthree\n\nä <b>")
        self.assertEqual(self.out["entity_name"]["text"], '<img "src"="http://127.0.0.1:9/entity_name">')

    def test_hostile_message_is_quick(self):
        for name, ms in self.res["took"].items():
            with self.subTest(name=name):
                self.assertLess(ms, 100)


SHELL = """
import QtQuick
import Quickshell
import "%(html)s" as Html
import "%(links)s" as Links
import "%(lines)s" as LineHeight
ShellRoot {
    id: root
    readonly property var cases: %(cases)s
    readonly property var hostile: %(hostile)s
    property var views: []
    Component { id: view; TextEdit { textFormat: TextEdit.RichText; width: 600 } }
    Timer {
        running: true; interval: 1
        onTriggered: {
            const took = {}
            // The machine's own pace, measured on work that isn't html.js's: a slow or busy one (a CI runner) lifts
            // both alike, while a regular expression going back over what it read lifts only html.js's (#5061)
            const plain = "<p>Hello, a plain line of a letter &amp; more.</p>\n".repeat(20000)
            let pace = 1e9
            for (let r = 0; r < 5; r++) {
                const t = Date.now()
                for (let i = 0; i < 3; i++)
                    plain.replace(/<[^>]*>/g, "").replace(/&amp;/g, "&").split("\n").map(x => x.trim()).join(" ").toLowerCase()
                pace = Math.min(pace, (Date.now() - t) / 3)
            }
            console.warn("PACE " + pace)
            // The best of three, as the pace: a busy machine's stray slow moment isn't html.js's
            for (const [k, h] of Object.entries(hostile)) {
                took[k] = 1e9
                for (let r = 0; r < 3; r++) {
                    const t = Date.now()
                    Html.clean(h, ""); Html.clean(h, "#89f"); Html.text(h)
                    took[k] = Math.min(took[k], (Date.now() - t) / 3)
                }
            }
            // As Thread.qml draws a message: its text with links (links.js), the dark page and the paper
            for (const h of Object.values(cases)) {
                for (const t of [Links.rich(Html.text(h), "#89f", "#888"), Html.clean(h, "#89f"), Html.clean(h, "")])
                    root.views.push(view.createObject(root, { text: LineHeight.whole(t, LineHeight.READ) }))
            }
            // The control: a picture Qt does fetch, so a server that heard nothing heard it right
            root.views.push(view.createObject(root, { text: '<img src="%(url)s/control">' }))
            console.warn("TOOK " + JSON.stringify(took))
            done.start()
        }
    }
    Timer { id: done; interval: 1500; onTriggered: Qt.quit() }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Qt(unittest.TestCase):
    def serve(self):
        """A web server that only notes what is asked of it: (its address, the paths)"""
        asked = []

        class Note(BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)
                self.send_error(404)

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Note)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", asked

    def test_three_views_load_nothing_and_read_quickly(self):
        url, asked = self.serve()
        cases = {k: v.replace(U, url) for k, v in CASES.items()}
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(SHELL % {
                "html": (HERE / "html.js").as_uri(), "links": (HERE / "links.js").as_uri(),
                "lines": (REPO / "config/quickshell/kit/LineHeight.js").as_uri(),
                "cases": json.dumps(cases), "hostile": json.dumps(hostile()), "url": url})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"TOOK (\{.*\})", log)
        if not found:
            raise AssertionError("html.js didn't run:\n" + log)
        self.assertEqual(asked, ["/control"])
        # By the machine's pace (GitHub's took 126 ms for "tags", #5061). What the test is for, a reader going back
        # over what it read, costs seconds: #4712's took 9 s
        pace = float(re.search(r"PACE ([\d.]+)", log).group(1))
        limit = max(QT_MS, PACES * pace)
        for name, ms in json.loads(found.group(1)).items():
            with self.subTest(name=name):
                self.assertLess(ms, limit, f"pace {pace} ms, the limit {PACES} paces")


if __name__ == "__main__":
    unittest.main()
