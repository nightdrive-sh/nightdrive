"""A Reader story's text in Companion (web/readerart.js, reader.css, #5481): one that had to be fetched comes in a block
at a time, each a little after the one before, and one already fetched (the story opened again) shows at once; with
Reduce motion nothing moves. The page's own modules and rules in headless Chromium, its fetch answered by the page.

    .github/ci/check.py --test config/companion/lib/readerreveal_test.py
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

# The story is opened, its text answered a moment later; then it is opened again, from the page's cache. Each time the
# blocks' animation and delay are read: "name/delay" per block, "|" between the two opens.
PAGE = """<!doctype html><link rel="stylesheet" href="/reader.css"><div id="pane"></div><p id="out"></p>
<script type="module">
const article = { blocks: [{ t: "p", h: "One" }, { t: "h", h: "Two" }, { t: "p", h: "Three" }], image: null };
window.fetch = () => new Promise(ok => setTimeout(() => ok({ json: async () => article }), 300));
const { showArticle, stop } = await import("/readerart.js");
const { data } = await import("/readerdata.js");
const st = { id: "s1", feed: "f", title: "A story", published: Date.now() / 1000, later: false, saved: false };
data.items.push(st);
const pane = document.getElementById("pane");
const look = () => [...pane.querySelectorAll(".ra-text > *")]
  .map(e => { const c = getComputedStyle(e); return c.animationName + "/" + c.animationDelay; }).join(",");
showArticle(pane, st);
await new Promise(ok => setTimeout(ok, 600));
const first = look();
stop();
showArticle(pane, st);
document.getElementById("out").textContent = "seen:" + first + "|" + look() + ":end";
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
class ReaderRevealTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=WEB))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def seen(self, *flags):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = subprocess.run([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", *flags,
                                  "--virtual-time-budget=5000", f"--user-data-dir={tmp}/profile", "--dump-dom",
                                  f"http://127.0.0.1:{self.httpd.server_port}/t.html"],
                                 capture_output=True, text=True, timeout=60).stdout
        got = re.search(r">seen:(.*?)\|(.*?):end<", out)
        self.assertIsNotNone(got, out[-2000:])
        return got.group(1).split(","), got.group(2).split(",")

    def test_a_fetched_text_comes_a_block_at_a_time(self):
        fetched, cached = self.seen()
        self.assertEqual(fetched, ["ra-in/0s", "ra-in/0.07s", "ra-in/0.14s"])
        self.assertEqual(cached, ["none/0s"] * 3)

    def test_still_with_reduce_motion(self):
        fetched, cached = self.seen("--force-prefers-reduced-motion")
        self.assertEqual(fetched, ["none/0s"] * 3)
        self.assertEqual(cached, ["none/0s"] * 3)


if __name__ == "__main__":
    unittest.main()
