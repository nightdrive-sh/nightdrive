"""A conversation at its end stays there (web/toend.js, #4992): through lines that come, a line that grows after it
was drawn (a picture or a chip that loads), steps folded together, text that streams in and a log made shorter (a
keyboard, a taller field); it lets go only when scrolled up, and then nothing pulls it down and the ↓ shows. Your own
words sent take it to the end and keep it there while their picture loads. Runs toend.js in a headless Chromium, its
log 390 wide as a phone's.

    .github/ci/check.py --test config/companion/lib/toend_test.py
"""
import functools
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
WAIT_S = 30         # the page's run takes about a second

PAGE = r"""<!doctype html><html><head><style>
body { margin: 0; height: 700px; display: flex; flex-direction: column; }
.te-box { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
.log { flex: 1; min-height: 0; overflow-y: auto; width: 390px; }
.log > div { padding: 8px; font: 15px sans-serif; }
.te-go { position: absolute; bottom: 14px; visibility: hidden; } .te-go.on { visibility: visible; }
</style></head><body><div id="wrap" style="height: 600px; display: flex; flex-direction: column;"><div class="log"></div></div>
<pre id="out"></pre><img src="/wait" alt="">
<script>const fail = m => fetch("/done", { method: "POST", body: JSON.stringify({ error: String(m) }) });
addEventListener("error", e => fail(e.message));
addEventListener("unhandledrejection", e => fail(e.reason));</script>
<script type="module">
import { toEnd } from "./toend.js";
const log = document.querySelector(".log"), wrap = document.getElementById("wrap"), out = {};
const frames = n => new Promise(r => { const f = () => --n ? requestAnimationFrame(f) : setTimeout(r, 30); requestAnimationFrame(f); });
const gap = () => Math.round(log.scrollHeight - log.scrollTop - log.clientHeight);
const lines = n => Array.from({ length: n }, (_, i) => `<div>Line ${i}: some words of the conversation</div>`).join("");
const te = toEnd(log);
const note = async k => { await frames(3); out[k] = { gap: gap(), button: document.querySelector(".te-go").classList.contains("on") }; };

log.innerHTML = lines(30);
te.follow?.();
log.scrollTop = log.scrollHeight;       // as the views did before follow() (#4992): the test then fails there too
await note("first");
log.insertAdjacentHTML("beforeend", "<div>Tasks: add</div>");
await note("line");
// your words with a picture: the chip's picture loads after the log was taken to the end
log.insertAdjacentHTML("beforeend", '<div class="msg you"><span>Look</span><div class="pic" style="height: 20px"></div></div>');
log.scrollTop = log.scrollHeight;
await frames(2);
log.querySelector(".pic").style.height = "240px";
await note("picture");
// the steps folded into "2 steps", then a card that grows
log.innerHTML = lines(26) + "<div>2 steps</div>";
await note("fold");
log.insertAdjacentHTML("beforeend", '<div id="card">Message from session</div>');
await frames(2);
document.getElementById("card").style.height = "300px";
await note("card");
log.lastElementChild.firstChild.appendData(" and more words streaming in ".repeat(20));
await note("text");
// the keyboard: the log 300 shorter, no scroll
wrap.style.height = "300px";
await note("keyboard");
wrap.style.height = "600px";
await note("keyboard_gone");
// read back: scrolled up, nothing pulls it down, the ↓ shows
log.scrollTop -= 400;
await frames(2);
log.insertAdjacentHTML("beforeend", "<div>A line while reading back</div>");
await note("read_back");
// sent: to the end, and kept there as its picture loads
te.follow?.();
log.scrollTop = log.scrollHeight;
log.insertAdjacentHTML("beforeend", '<div><div class="pic2" style="height: 10px"></div></div>');
await frames(2);
log.querySelector(".pic2").style.height = "200px";
await note("sent");
fetch("/done", { method: "POST", body: JSON.stringify(out) });
</script></body></html>"""


@unittest.skipUnless(CHROMIUM, "needs Chromium for a headless page")
class ToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Runs the page with real frames (Chromium's virtual time draws none, so no ResizeObserver): its load holds
        on /wait until the page has POSTed its results to /done, and --dump-dom then returns."""
        tmp = tempfile.mkdtemp()
        shutil.copy(os.path.join(WEB, "toend.js"), tmp)
        with open(os.path.join(tmp, "icons.js"), "w") as f:
            f.write("export const icon = name => `<i>${name}</i>`;")
        with open(os.path.join(tmp, "index.html"), "w") as f:
            f.write(PAGE)
        done, got = threading.Event(), {}

        class Handler(SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path != "/wait":
                    return super().do_GET()
                done.wait(WAIT_S)
                self.send_response(204)
                self.end_headers()

            def do_POST(self):
                got["out"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(204)
                self.end_headers()
                done.set()

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=tmp))
        httpd.daemon_threads = True
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                run = subprocess.run([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                      f"--user-data-dir={profile}", "--window-size=390,800", "--dump-dom",
                                      f"http://127.0.0.1:{httpd.server_address[1]}/index.html"],
                                     capture_output=True, text=True, timeout=WAIT_S + 30)
        finally:
            httpd.shutdown()
            httpd.server_close()
            shutil.rmtree(tmp, ignore_errors=True)
        cls.out = got.get("out")
        cls.err = (cls.out or {}).get("error") or run.stderr[-1500:]
        if cls.out and "error" in cls.out:
            cls.out = None

    def at_end(self, k):
        self.assertIsNotNone(self.out, "the page didn't finish: " + self.err)
        self.assertLess(self.out[k]["gap"], 2, f"{k}: {self.out[k]}")
        self.assertFalse(self.out[k]["button"], f"{k}: the ↓ showed")

    def test_stays_at_end_through_every_change(self):
        for k in ("first", "line", "picture", "fold", "card", "text", "keyboard", "keyboard_gone"):
            self.at_end(k)

    def test_scrolled_up_is_left_alone(self):
        self.assertIsNotNone(self.out, "the page didn't finish: " + self.err)
        self.assertGreater(self.out["read_back"]["gap"], 300)
        self.assertTrue(self.out["read_back"]["button"])

    def test_sent_follows_its_picture(self):
        self.at_end("sent")


if __name__ == "__main__":
    unittest.main()
