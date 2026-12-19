"""New's order in Companion's Reader (web/readerdata.js, #5485): a story opened makes the computer rank its feed higher
and the story's own score 0, and the next look brought those scores, so New was sorted again under the reader and the
story read left it once closed. Now New keeps the order it had when the first story was opened, the read one in its
place, until the list is picked anew; a story that came meanwhile goes where its own score puts it. The page's own
module in headless Chromium, the computer's answers made up by the page.

    .github/ci/check.py --test config/companion/lib/readerorder_test.py
"""
import functools
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)

# The first look: a, b, c by their scores. Then c is opened; the next look has c read (0), a's feed lower than b's
# after the open, and a new story d. New's ids are read after each step: "|" between them.
PAGE = """<!doctype html><p id="out"></p>
<script type="module">
const item = (id, score) => ({ id, feed: "f" + id, title: id, published: 0, score, read: false, later: 0, saved: false });
const answers = [
  { version: "1", now: 1, feeds: [], items: [item("a", 3), item("b", 2), item("c", 1)] },
  { version: "2", now: 2, feeds: [], items: [item("a", 1), item("b", 2), { ...item("c", 0), read: true }, item("d", 5)] },
];
let n = 0;
window.fetch = async (path, opts) => ({ ok: true, json: async () => opts?.method === "POST" ? {} : answers[n++] });
const rd = await import("/readerdata.js");
const ids = () => rd.stories("new").map(x => x.id + (x.read ? "*" : "")).join(",");
const seen = [];
await rd.load(); seen.push(ids());
rd.opened("c"); seen.push(ids());
await rd.load(); seen.push(ids());
rd.leaveLater(); seen.push(ids());       // the story closed
rd.freshList(); seen.push(ids());        // New picked again
document.getElementById("out").textContent = "seen:" + seen.join("|") + ":end";
</script>"""


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/t.html":
            return super().do_GET()
        body = PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(CHROMIUM, "needs Chromium for a headless page")
class ReaderOrderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=WEB))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_new_keeps_its_order_after_an_open(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = subprocess.run([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                  "--virtual-time-budget=5000", f"--user-data-dir={tmp}/profile", "--dump-dom",
                                  f"http://127.0.0.1:{self.httpd.server_port}/t.html"],
                                 capture_output=True, text=True, timeout=60).stdout
        got = re.search(r">seen:(.*?):end<", out)
        self.assertIsNotNone(got, out[-2000:])
        first, opened, looked, closed, picked = got.group(1).split("|")
        self.assertEqual("a,b,c", first)
        self.assertEqual("a,b,c*", opened)              # read, dimmed in its place
        self.assertEqual("d,a,b,c*", looked)            # not b before a; d, new, by its own score
        self.assertEqual("d,a,b,c*", closed)            # closing keeps the read one
        self.assertEqual("d,b,a", picked)               # picked anew: the scores again, the read one gone


if __name__ == "__main__":
    unittest.main()
