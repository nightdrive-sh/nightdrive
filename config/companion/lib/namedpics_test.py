"""The pictures Claude names in a conversation (namedpics.py, #6024): which paths count, the same in the desktop's
JavaScript and here; what comes with a conversation's lines; and that the server gives only those, made smaller, and no
other file: one not named there, another conversation's, a symlink, a path with "..", a file that is no picture.

    .github/ci/check.py --test config/companion/lib/namedpics_test.py
"""
import http.client
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import zlib
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import namedpics  # noqa: E402
import picsize  # noqa: E402
import server  # noqa: E402
import sharedjs  # noqa: E402

NODE = shutil.which("node")
MAGICK = shutil.which("magick")
CID = "0f8fbd8e-0000-4000-8000-000000000001"

TEXTS = [
    "Before and after: /tmp/n3890/before-crop.png and after-crop.png.",
    "`/tmp/a/x.png`, (~/Pictures/y.JPG) ~/Pictures/z.jpg \"/srv/q.webp\"; w.gif: v.svg",
    "/tmp/recorder-icons/icons.png",
    "A bare name.png first, https://example.com/x.png, notes/x.png, /tmp/x.txt and x.pdf",
    "/tmp/a/one.png /tmp/a/one.png one.png /tmp/b/../c/two.bmp /x.png",
    "**/tmp/a/bold.png** [x](/tmp/a/link.png) “/tmp/a/quoted.png” /tmp/a/ääkköset.png ääni.png",
    "/tmp/a.b/c.d.png... then e.f.png, -g.png\n/tmp/new\u00a0line.png\tlast.jpeg",
    "", "no paths at all", "~/x.png ~other/y.png /tmp//double.png",
]


def png(w=1200, h=900, colour=b"\x80\x40\xc0"):
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress((b"\0" + colour * w) * h)) + part(b"IEND", b""))


def said(text, role="assistant", **more):
    return {"role": role, "kind": "text", "text": text, **more}


class Rule(unittest.TestCase):
    @unittest.skipUnless(NODE, "needs node")
    def test_the_same_paths_as_the_desktop(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "n.mjs").write_bytes(sharedjs.served("shared/NamedPictures.js"))
            p = subprocess.run([NODE, "--input-type=module", "-e",
                                'const N = await import(process.argv[1]); console.log(JSON.stringify(JSON.parse(process.argv[2])'
                                '.map(t => N.find(t, "~").map(p => p.path))));', Path(d, "n.mjs").as_uri(), json.dumps(TEXTS)],
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(p.stderr, "")
        self.assertEqual(json.loads(p.stdout), [list(namedpics.find(t)) for t in TEXTS])

    @unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
    def test_the_same_in_quickshell(self):
        """Its JavaScript engine isn't Node's: the window's thumbnails come from this one"""
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(sharedjs.FILES["shared/NamedPictures.js"], d)
            Path(d, "shell.qml").write_text(
                'import QtQuick\nimport Quickshell\nimport "NamedPictures.js" as N\nShellRoot { Timer { running: true; interval: 200; onTriggered: {\n'
                f'console.warn("RESULT " + JSON.stringify({json.dumps(TEXTS)}.map(t => N.find(t, "~").map(p => p.path)))); Qt.quit() }} }} }}')
            env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "DBUS_"))}
            os.mkdir(os.path.join(d, "run"), 0o700)
            env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1", HOME=d, XDG_RUNTIME_DIR=os.path.join(d, "run"))
            p = subprocess.run(["qs", "-p", d], env=env, capture_output=True, text=True, timeout=30)
        got = [line.split("RESULT ", 1)[1] for line in (p.stdout + p.stderr).splitlines() if "RESULT " in line]
        self.assertTrue(got, p.stdout + p.stderr)
        self.assertEqual(json.loads(got[0]), [list(namedpics.find(t)) for t in TEXTS])

    @unittest.skipUnless(NODE, "needs node")
    def test_ask_claudes_are_asked_for_with_each_answer(self):
        """One made, or made anew, after an earlier answer named it (web/asknamed.js)"""
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "shared"))
            Path(d, "package.json").write_text('{"type": "module"}')
            Path(d, "shared/NamedPictures.js").write_bytes(sharedjs.served("shared/NamedPictures.js"))
            shutil.copy(os.path.join(server.WEB, "asknamed.js"), d)
            p = subprocess.run([NODE, "--input-type=module", "-e", """
                let now = [], calls = 0; const out = [];
                globalThis.fetch = async () => { calls++; return { status: 200, json: async () => ({ pictures: now }) }; };
                const A = await import(process.argv[1]), texts = [];
                const draw = () => texts.map((t, i) => A.namedIn("c", i, t, () => {}).map(p => p.url));
                const say = async (t, url) => { texts.push(t); now = url ? [{ path: "/tmp/x.png", name: "x.png", url }] : [];
                  draw(); await new Promise(r => setTimeout(r, 5)); out.push(draw()); };
                await say("I'll save it to /tmp/x.png", ""); await say("Saved: /tmp/x.png", "v1"); await say("Redone: /tmp/x.png", "v2");
                draw(); await new Promise(r => setTimeout(r, 5));
                console.log(JSON.stringify([out, calls]));""", Path(d, "asknamed.js").as_uri()], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.stderr, "")
        self.assertEqual(json.loads(p.stdout), [[[[]], [["v1"], ["v1"]], [["v2"], ["v2"], ["v2"]]], 3])

    def test_what_counts(self):
        self.assertEqual(namedpics.find(TEXTS[0]), ("/tmp/n3890/before-crop.png", "/tmp/n3890/after-crop.png"))
        self.assertEqual(namedpics.find(TEXTS[3]), ())


class Files(unittest.TestCase):
    """The server over conversations of its own, with files in a throwaway folder"""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.dir)
        self.pic = self.dir / "shot.png"
        self.pic.write_bytes(png())
        self.state = server.State(True)
        self.thread = [said(f"See {self.pic}")]
        self.state.tasks.said[4102] = self.thread
        handler = type("Bound", (server.Handler,), {"state": self.state})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.port = handler.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def get(self, path, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=40)
        try:
            c.request("GET", path, headers={"Host": host} if host else {})
            r = c.getresponse()
            return r.status, r.getheader("Content-Type"), r.read()
        finally:
            c.close()

    def json(self, path):
        return json.loads(self.get(path)[2])

    def pics(self, path="/api/tasks/4102/thread"):
        return [e.get("pics") for e in self.json(path)["thread"]]

    def refused(self, path):
        code, ctype, body = self.get(path)
        self.assertEqual((code, ctype), (404, "application/json"), path)
        self.assertNotIn(b"PNG", body)

    def named(self, path):
        """Only path named in the task's thread: the pictures its line comes with, and its ID asked for anyway"""
        self.thread[:] = [said(f"See {path}")]
        self.assertEqual(self.pics(), [None], path)
        self.refused(f"/api/named/{namedpics.key(str(path))}?of=task:4102")

    def test_a_picture_comes_with_its_line(self):
        self.thread += [said(f"Mine: {self.pic}", role="user"), said(f"Read: {self.pic}", kind="tool"),
                        said(f"A report on {self.pic}", **{"from": {"kind": "task"}}), said("shot.png alone")]
        got = self.pics()
        self.assertEqual([bool(p) for p in got], [True, False, False, False, False])
        self.assertEqual([set(p) for p in got[0]], [{"name", "url"}])
        self.assertNotIn(str(self.dir), got[0][0]["url"])           # an ID, not a path
        self.assertNotIn("pics", self.thread[0])                    # the lines as read are left as they were

    def test_one_sent_with_your_message(self):
        """#6091: small in your bubble, its place known before it loads"""
        odd = self.dir / "a b.png"
        odd.write_bytes(png(40, 30))
        self.thread[:] = [said(f"Look\n\n[Image: {self.pic}]\n\n[Image: {odd}]\n\n[Image: {self.dir}/gone.png]", role="user"),
                          said(f"[Image: {self.pic}]", role="user", **{"from": {"kind": "task"}}),
                          said(f"[File: {self.pic}]", role="user")]
        got = self.pics()
        self.assertEqual([[(p["path"], p["name"], p["w"], p["h"]) for p in g or []] for g in got],
                         [[(str(self.pic), "shot.png", 1200, 900), (str(odd), "a b.png", 40, 30)], [], []])
        self.state.named.known.clear()
        self.assertEqual(self.get(got[0][1]["url"])[0], 200)

    def test_nothing_else_by_a_sent_ones_mark(self):
        link = self.dir / "link.png"
        link.symlink_to(self.pic)
        for path in (link, f"{self.dir}/x/../shot.png", "/etc/passwd"):
            self.thread[:] = [said(f"[Image: {path}]", role="user")]
            self.assertEqual(self.pics(), [None], path)
            self.refused(f"/api/named/{namedpics.key(str(path))}?of=task:4102")

    @unittest.skipUnless(MAGICK, "needs ImageMagick")
    def test_smaller_for_the_phone(self):
        url = self.pics()[0][0]["url"]
        for more, size in (("", "640 480"), ("&big=1", "1200 900")):
            code, ctype, body = self.get(url + more)
            self.assertEqual((code, ctype), (200, "image/webp"))
            p = subprocess.run([MAGICK, "identify", "-format", "%w %h", "webp:-"], input=body, capture_output=True)
            self.assertEqual(p.stdout.decode(), size)
        self.pic.write_bytes(png(300, 7000))        # a long page: its width kept, to read zoomed in
        _, _, body = self.get(self.pics()[0][0]["url"] + "&big=1")
        p = subprocess.run([MAGICK, "identify", "-format", "%w %h", "webp:-"], input=body, capture_output=True)
        self.assertEqual(p.stdout.decode(), "300 7000")

    def test_written_again_it_has_a_new_address(self):
        old = self.pics()[0][0]["url"]
        self.pic.write_bytes(png(20, 20))
        self.assertNotEqual(self.pics()[0][0]["url"], old)

    def test_after_a_restart_the_conversation_is_read_again(self):
        url = self.pics()[0][0]["url"]
        self.state.named.known.clear()
        self.assertEqual(self.get(url)[0], 200)

    def test_only_what_the_conversation_names(self):
        other = self.dir / "other.png"
        other.write_bytes(png(10, 10))
        ident = self.pics()[0][0]["url"].split("/")[-1].split("?")[0]
        self.assertEqual(self.get(f"/api/named/{ident}?of=task:4102")[0], 200)
        self.state.tasks.said[4101] = [said(f"See {other}")]
        self.json("/api/tasks/4101/thread")
        for path in (f"/api/named/{namedpics.key(str(other))}?of=task:4102", f"/api/named/{ident}?of=task:4101",
                     f"/api/named/{ident}?of=pm:nightdrive", f"/api/named/{ident}?of=session:demo-mail", f"/api/named/{ident}?of=ask:{CID}",
                     f"/api/named/{ident}?of=session:gone", f"/api/named/{ident}?of=ask:../x", f"/api/named/{ident}", f"/api/named/{ident}?of=",
                     f"/api/named/{quote(str(self.pic), safe='')}?of=task:4102", f"/api/named{self.pic}?of=task:4102",
                     f"/api/named/..%2F..%2Fetc%2Fpasswd?of=task:4102", "/api/named/?of=file:/etc"):
            with self.subTest(path):
                self.refused(path)

    def test_behind_companions_access(self):
        self.assertEqual(self.get(self.pics()[0][0]["url"], host="evil.example")[0], 403)

    def test_no_symlink_leads_out(self):
        link, folder = self.dir / "link.png", self.dir / "folder"
        link.symlink_to(self.pic)
        folder.symlink_to(self.dir)
        self.named(link)
        self.named(folder / "shot.png")

    def test_no_dots_lead_out(self):
        (self.dir / "in").mkdir()
        self.named(f"{self.dir}/in/../shot.png")

    def test_only_pictures(self):
        for name, data in (("key.png", b"-----BEGIN KEY-----"), ("doc.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
                           ("empty.png", b""), ("text.png", b"text:/etc/passwd")):
            (self.dir / name).write_bytes(data)
            self.named(self.dir / name)
        (self.dir / "dir.png").mkdir()
        self.named(self.dir / "dir.png")
        os.mkfifo(self.dir / "pipe.png")
        self.named(self.dir / "pipe.png")
        with mock.patch.object(namedpics, "READ_MAX", 100):
            self.named(self.pic)

    def test_one_that_is_gone(self):
        url = self.pics()[0][0]["url"]
        self.pic.unlink()
        self.refused(url)
        self.assertEqual(self.pics(), [None])

    def test_swapped_for_a_link_after_it_was_named(self):
        url = self.pics()[0][0]["url"]
        real = self.dir / "real.png"
        self.pic.rename(real)
        self.pic.symlink_to(real)
        self.refused(url)

    def test_without_imagemagick_as_it_is(self):
        with mock.patch.object(namedpics.shutil, "which", return_value=None):
            self.assertEqual(namedpics.picture(str(self.pic)), (self.pic.read_bytes(), "image/png"))
            (self.dir / "x.bmp").write_bytes(b"BM" + b"\0" * 60)
            self.assertIsNone(namedpics.picture(str(self.dir / "x.bmp")))

    def test_home(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.dir)}):
            self.thread[:] = [said("See ~/shot.png")]
            self.assertEqual(self.get(self.pics()[0][0]["url"])[0], 200)

    def test_every_conversation(self):
        self.state.tasks.said["pm:nightdrive"] = [said(f"See {self.pic}")]
        self.assertEqual(self.get(self.pics("/api/pm/nightdrive/thread")[0][0]["url"])[0], 200)
        with mock.patch.object(self.state.sessions, "log", return_value=[said(f"See {self.pic}")]):
            url = self.json("/api/sessions/demo-mail/log")[0]["pics"][0]["url"]
            self.state.named.known.clear()
            self.assertEqual(self.get(url)[0], 200)

    def test_a_question(self):
        q = {"request": "r", "questions": [{"question": f"Which: {self.pic}?", "options": []}, {"question": "And?", "options": []}]}
        got = self.state.named.sessions([{"id": "demo-mail", "question": q}, {"id": "demo-deck"}])
        pics = [x.get("pics") for x in got[0]["question"]["questions"]]
        self.assertEqual([bool(p) for p in pics], [True, False])
        self.assertNotIn("pics", q["questions"][0])
        self.state.named.known.clear()
        with mock.patch.object(self.state.sessions, "question", return_value=q):
            self.assertEqual(self.get(pics[0][0]["url"])[0], 200)

    def test_ask_claude(self):
        def delta(text):
            return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}}
        folder = Path(self.state.ask.dir, CID)
        folder.mkdir(parents=True)
        half = len(str(self.pic)) // 2
        secret = self.dir / "read.png"
        secret.write_bytes(png(10, 10))
        events = [{"type": "nightdrive_turn", "prompt": f"Look at {secret}", "at": 1}, delta("See " + str(self.pic)[:half]),
                  delta(str(self.pic)[half:]), {"type": "stream_event", "event": {"type": "content_block_stop"}},
                  {"type": "user", "message": {"content": [{"type": "tool_result", "content": f'{secret} "text_delta"'}]}}]
        (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        got = self.json(f"/api/named?of=ask:{CID}")["pictures"]
        self.assertEqual([(p["path"], p["name"]) for p in got], [(str(self.pic), "shot.png")])
        self.assertEqual(self.get(got[0]["url"])[0], 200)
        self.refused(f"/api/named/{namedpics.key(str(secret))}?of=ask:{CID}")
        # a request's own pictures: the conversation's copies, by their names alone (#6091)
        (folder / "attachments").mkdir()
        (folder / "attachments/p.png").write_bytes(png(60, 40))
        files = [{"name": n, "size": 1, "type": "image"} for n in ("p.png", "gone.png", "../events.jsonl")] + [{"name": "n.txt", "type": "text"}, 3]
        with open(folder / "events.jsonl", "a") as f:
            f.write(json.dumps({"type": "nightdrive_turn", "prompt": "And this", "at": 2, "attachments": files}) + "\n")
        sent = self.json(f"/api/ask?id={CID}&from=0")["lines"][-1]["attachments"]
        self.assertEqual([isinstance(a, dict) and a.get("pic", {}).get("w") for a in sent], [60, None, None, None, False])
        self.state.named.known.clear()
        self.assertEqual(self.get(sent[0]["pic"]["url"])[0], 200)
        self.refused("/api/named?of=ask:0f8fbd8e-0000-4000-8000-000000000009")


class Size(unittest.TestCase):
    """picsize.py: the sizes the page keeps a place by"""

    @unittest.skipUnless(MAGICK, "needs ImageMagick")
    def test_every_kind(self):
        for out in (["png:-"], ["jpeg:-"], ["gif:-"], ["bmp:-"], ["webp:-"], ["-define", "webp:lossless=true", "webp:-"],
                    ["-alpha", "set", "-channel", "A", "-evaluate", "set", "50%", "webp:-"]):
            data = subprocess.run([MAGICK, "-size", "301x200", "plasma:", *out], capture_output=True, check=True).stdout
            self.assertEqual(picsize.size(data), (301, 200), out)

    def test_a_photo_held_upright(self):
        def jpeg(turn, end):
            tiff = {"<": b"II*\0", ">": b"MM\0*"}[end] + struct.pack(end + "IHHHIHH", 8, 1, 0x0112, 3, 1, turn, 0)
            exif = b"Exif\0\0" + tiff
            return (b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif
                    + b"\xff\xff\xc0" + struct.pack(">HBHHB", 8, 8, 3024, 4032, 0))
        for end in "<>":
            self.assertEqual([picsize.size(jpeg(t, end)) for t in (1, 3, 6, 8)], [(4032, 3024)] * 2 + [(3024, 4032)] * 2)

    def test_what_says_no_size(self):
        whole = png(5, 5)
        for data in (b"", b"text", whole[:20], b"\xff\xd8\xff\xe0\xff\xff", b"BM", b"RIFF\0\0\0\0WEBPVP8 ", png(0, 5)):
            self.assertIsNone(picsize.size(data))


if __name__ == "__main__":
    unittest.main()
