"""The page's manifest for the app's copy (webfiles.py, #4071): every file with its hash, the version changing with any
file's content and only then, and the demo server answering it on GET /api/app/manifest with the files it lists.

    .github/ci/check.py --test config/companion/lib/webfiles_test.py
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import sharedjs  # noqa: E402
import webfiles  # noqa: E402


class Manifest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.web = self.dir.name
        self.font = os.path.join(self.web, "..", os.path.basename(self.web) + "-font.ttf")
        self.write("index.html", "<!doctype html>")
        self.write("app.js", "export {};")
        with open(self.font, "wb") as f:
            f.write(b"font")
        self.files = webfiles.WebFiles(self.web, {"X-Test": "1"}, fonts={"inter": self.font})

    def tearDown(self):
        os.unlink(self.font)
        self.dir.cleanup()

    def write(self, name, text, mtime=None):
        path = os.path.join(self.web, name)
        with open(path, "w") as f:
            f.write(text)
        if mtime:
            os.utime(path, (mtime, mtime))

    def test_lists_files_and_fonts_with_hashes(self):
        m = self.files.manifest()
        self.assertEqual(m["index"], "index.html")
        self.assertEqual(m["headers"], {"X-Test": "1"})
        # and the desktop's files shared with the page (sharedjs.py), hashed and sized as they are served
        self.assertEqual(set(m["files"]), {"index.html", "app.js", "fonts/inter", *sharedjs.available()})
        for name in sharedjs.available():
            data = sharedjs.served(name)
            self.assertEqual((m["files"][name]["sha256"], m["files"][name]["size"]),
                             (hashlib.sha256(data).hexdigest(), len(data)), name)
        app = m["files"]["app.js"]
        self.assertEqual(app["sha256"], hashlib.sha256(b"export {};").hexdigest())
        self.assertEqual(app["size"], 10)
        self.assertTrue(app["type"].startswith(("text/javascript", "application/javascript")))
        self.assertEqual(m["files"]["fonts/inter"]["type"], "font/ttf")
        self.assertTrue(m["files"]["index.html"]["type"].startswith("text/html"))

    def test_version_follows_content_only(self):
        before = self.files.version()
        self.write("app.js", "export {};", mtime=1_000_000)       # touched, same content
        self.assertEqual(self.files.version(), before)
        self.write("app.js", "export {x};")
        self.assertNotEqual(self.files.version(), before)
        self.write("app.js", "export {};")
        self.assertEqual(self.files.version(), before)

    def test_new_and_hidden_files(self):
        before = self.files.version()
        self.write(".swp", "editor's")
        self.assertEqual(self.files.version(), before)
        self.write("new.css", "a{}")
        self.assertIn("new.css", self.files.manifest()["files"])
        self.assertNotEqual(self.files.version(), before)


class Served(unittest.TestCase):
    """The demo server: the manifest, and each file it lists at its own address with the hash it says."""

    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        server.Handler.state = server.State(demo=True)
        server.Handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def get(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.httpd.server_address[1]}{path}")
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read(), dict(r.headers)

    def test_manifest_matches_the_files(self):
        body, headers = self.get("/api/app/manifest")
        m = json.loads(body)
        self.assertIn("Content-Security-Policy", m["headers"])
        self.assertIn("Content-Security-Policy", headers)
        self.assertEqual(m["version"], server.Handler.state.build()["web"])
        for name in ("index.html", "app.js", "api.js", "app.css"):
            data, h = self.get("/" + name)
            self.assertEqual(hashlib.sha256(data).hexdigest(), m["files"][name]["sha256"], name)
            self.assertEqual(h["Content-Type"], m["files"][name]["type"], name)


if __name__ == "__main__":
    unittest.main()
