"""The desktop's code shared with the page (sharedjs.py, #4198): Tasks' Status.js, Kinds.js and NewTask.js served as ES
modules a browser imports, with the same functions as the window's, and Icons.qml's code points; the server answers
them under shared/ and nothing else from outside web/.

    .github/ci/check.py --test config/companion/lib/sharedjs_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import sharedjs  # noqa: E402

NODE = shutil.which("node")


class Module(unittest.TestCase):
    def test_a_library_becomes_a_module(self):
        got = sharedjs.module(".pragma library\n\nconst A = 1\nfunction f(x) {\n    const inner = 2\n    return x\n}\n"
                              "var all = []\nfunction f(y) {}\n")
        self.assertNotIn("\n.pragma", "\n" + got)
        self.assertTrue(got.rstrip().endswith("export { A, f, all };"))

    def test_glyphs(self):
        got = sharedjs.glyphs('    readonly property var map: ({\n        "activity": 57400,\n        "bell-dot": 58411,\n')
        self.assertEqual(json.loads(got.split("=", 1)[1].strip().rstrip(";")), {"activity": 57400, "bell-dot": 58411})

    def test_every_file_is_there(self):
        self.assertEqual(set(sharedjs.available()), set(sharedjs.FILES))
        self.assertIsNone(sharedjs.served("shared/nope.js"))

    @unittest.skipUnless(NODE, "needs node to import the modules")
    def test_node_imports_them_as_the_window_uses_them(self):
        with tempfile.TemporaryDirectory() as d:
            for name in sharedjs.FILES:
                with open(os.path.join(d, os.path.basename(name).replace(".js", ".mjs")), "wb") as f:
                    f.write(sharedjs.served(name))
            prog = """
            const S = await import(process.argv[1] + "/Status.mjs"), K = await import(process.argv[1] + "/Kinds.mjs");
            const N = await import(process.argv[1] + "/NewTask.mjs"), G = await import(process.argv[1] + "/glyphs.mjs");
            const t = { id: "a", done: false, ready: true, session: "", due: "" };
            const st = S.state(t, [], {}, {});
            console.log(JSON.stringify([st.kind, S.needsYou(t, st, "2026-12-02T12:00"), K.label("bug"),
                                        N.due({}, "2026-12-02"), G.glyphs["bell-dot"] > 0]));
            """
            p = subprocess.run([NODE, "--input-type=module", "-e", prog, d], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout), ["ready", True, "Bug", {"day": "2026-12-02", "time": ""}, True])


class Served(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        server.Handler.state = server.State(demo=True)
        server.Handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{server.Handler.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def get(self, path):
        req = urllib.request.Request(self.base + path, headers={"Host": f"127.0.0.1:{server.Handler.port}"})
        return urllib.request.urlopen(req, timeout=10)

    def test_shared_files_as_modules(self):
        with self.get("/shared/Status.js") as r:
            self.assertTrue(r.headers["Content-Type"].startswith("text/javascript"))
            self.assertEqual(r.read(), sharedjs.served("shared/Status.js"))

    def test_nothing_else_outside_web(self):
        for path in ("/shared/../../lib/server.py", "/shared/Thread.qml"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get(path)
            self.assertEqual(e.exception.code, 404, path)

    def test_the_icon_font(self):
        with self.get("/fonts/lucide") as r:
            self.assertEqual(r.headers["Content-Type"], "font/ttf")


if __name__ == "__main__":
    unittest.main()
