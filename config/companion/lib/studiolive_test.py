"""Studio's control surface over the network (studiolive.py, #5726): the real request handler with a made-up Studio at the
socket. The stream gives the song whole and then its changes, says when Studio closes and has it again once it is back;
a POST goes on through its page's own connection and gets Studio's answer, or 409, 400 and 503 when it can't; nobody
but the owner gets in, nor a POST without X-Companion; the page gone, its connection to Studio closes (which ends the
drag there: remote_test.py). The demo's made-up song takes the same requests.

    .github/ci/check.py --test config/companion/lib/studiolive_test.py
"""
import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import studiolive  # noqa: E402
import studiolive_demo  # noqa: E402

ME = {"Tailscale-User-Login": "me@example.com"}


class Studio:
    """The window's end: tells a song, answers what it is asked by `answer`, keeps what came"""

    def __init__(self, path, name="One"):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(path)
        self.sock.listen()
        self.path, self.name = path, name
        self.got, self.conns, self.gone = [], [], threading.Event()
        self.answer = lambda m: {}
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            self.conns.append(c)
            self.say({"ev": "state", "era": 3, "parts": {"song": {"name": self.name}, "picked": 1}}, c)
            threading.Thread(target=self._read, args=(c,), daemon=True).start()

    def _read(self, c):
        try:
            for line in c.makefile("r"):
                m = json.loads(line)
                self.got.append(m)
                a = self.answer(m)
                if a is not None:
                    self.say(dict({"ev": "answer", "id": m["id"]}, **a), c)
        except OSError:
            pass
        self.gone.set()

    def say(self, m, c=None):
        for x in [c] if c else self.conns:
            x.sendall((json.dumps(m) + "\n").encode())

    def close(self):
        self.sock.close()
        for c in self.conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            c.close()
        if os.path.exists(self.path):
            os.unlink(self.path)


class Page:
    def __init__(self, port, headers=ME):
        self.port, self.headers = port, headers
        self.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.conn.request("GET", "/api/studio/live", headers=headers)
        self.r = self.conn.getresponse()
        self.client = None

    def event(self):
        name, data = self.r.readline().decode().strip(), self.r.readline().decode().strip()
        self.r.readline()
        data = json.loads(data[len("data:"):].strip() or "null")
        if name == "event: state":
            self.client = data["client"]
        return name[len("event: "):], data

    def post(self, headers=None, **body):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        c.request("POST", "/api/studio/live", json.dumps(dict({"client": self.client}, **body)),
                  headers if headers is not None else dict(self.headers, **{"X-Companion": "1"}))
        r = c.getresponse()
        got = json.loads(r.read())
        c.close()
        return r.status, got

    def close(self):
        # The answer has no length, so the response holds the socket itself: both close
        self.conn.close()
        self.r.close()


class Case(unittest.TestCase):
    def serve(self, live, demo=False):
        state = types.SimpleNamespace(demo=demo, devices=None, studiolive=live)
        owner = types.SimpleNamespace(get=lambda: ME["Tailscale-User-Login"])
        handler = type("H", (server.Handler,), {"state": state, "owner": owner})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_port
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd.server_port

    def page(self, port, **kw):
        p = Page(port, **kw)
        self.addCleanup(p.close)
        return p


class Live(Case):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="sl")
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "s.sock")
        for k, v in (("RETRY", 0.05), ("ANSWER", 1.0)):
            p = mock.patch.object(studiolive, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.live = studiolive.Live(self.path)
        self.port = self.serve(self.live)

    def studio(self, name="One"):
        s = Studio(self.path, name)
        self.addCleanup(s.close)
        return s

    def test_stream_and_changes(self):
        studio = self.studio()
        p = self.page(self.port)
        self.assertEqual(p.event(), ("state", {"client": p.client, "open": True, "era": 3,
                                               "parts": {"song": {"name": "One"}, "picked": 1}}))
        studio.say({"ev": "state", "era": 3, "parts": {"picked": 2}})
        self.assertEqual(p.event(), ("change", {"era": 3, "parts": {"picked": 2}}))
        studio.say({"ev": "state", "era": 4, "parts": {}})
        self.assertEqual(p.event(), ("change", {"era": 4, "parts": {}}))
        studio.say({"ev": "levels", "levels": {"1": 0.5}, "peak": 0.6})
        self.assertEqual(p.event(), ("levels", {"levels": {"1": 0.5}, "peak": 0.6}))
        studio.say({"ev": "say", "text": "Nothing was recorded"})
        self.assertEqual(p.event(), ("say", {"text": "Nothing was recorded"}))
        ops = [{"op": "pick", "track": 2}]
        self.assertEqual(p.post(era=4, ops=ops, held=True, more="x"), (200, {"ok": True}))
        self.assertEqual(studio.got, [{"id": 1, "era": 4, "ops": ops, "held": True}])

    def test_answers(self):
        studio = self.studio()
        p = self.page(self.port)
        p.event()
        studio.answer = lambda m: {"error": "The song changed meanwhile", "stale": True}
        self.assertEqual(p.post(era=1, ops=[]), (409, {"error": "The song changed meanwhile", "stale": True}))
        studio.answer = lambda m: {"error": "No such kit"}
        self.assertEqual(p.post(era=3, ops=[]), (400, {"error": "No such kit"}))
        came = len(studio.got)
        self.assertEqual(p.post(era=3, ops=[{"op": "synth", "track": 1, "values": {"wave": float("nan")}}])[0], 400)
        self.assertEqual(len(studio.got), came)
        studio.answer = lambda m: None
        self.assertEqual(p.post(era=3, ops=[])[0], 503)
        p.client = "made-up"
        self.assertTrue(p.post(era=3, ops=[])[1]["gone"])
        p.client = ["x"]
        self.assertEqual(p.post(era=3, ops=[])[0], 409)

    def test_studio_closes_and_comes_back(self):
        p = self.page(self.port)
        self.assertFalse(p.event()[1]["open"])
        self.assertEqual(p.post(era=3, ops=[])[0], 503)
        studio = self.studio()
        self.assertEqual(p.event()[1]["parts"]["song"]["name"], "One")
        # Closed with a change on its way: its POST hears at once, not after ANSWER
        studio.answer = lambda m: studio.close()
        started = time.monotonic()
        self.assertEqual(p.post(era=3, ops=[])[0], 503)
        self.assertLess(time.monotonic() - started, 0.8)
        self.assertEqual(p.event(), ("state", {"client": p.client, "open": False, "era": None, "parts": {}}))
        self.studio("Two")
        self.assertEqual(p.event()[1]["parts"]["song"]["name"], "Two")

    def test_a_page_gone_lets_go(self):
        studio = self.studio()
        p, other = self.page(self.port), self.page(self.port)
        p.event()
        other.event()
        self.assertNotEqual(p.client, other.client)
        p.post(era=3, ops=[], held=True)
        p.close()
        # The server hears of it at its next words to the page
        for _ in range(20):
            studio.say({"ev": "state", "era": 3, "parts": {"picked": 1}}, studio.conns[0])
            if studio.gone.wait(0.1):
                break
        self.assertTrue(studio.gone.is_set())
        end = time.monotonic() + 3
        while len(self.live.streams) > 1 and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual(list(self.live.streams), [other.client])
        self.assertEqual(other.post(era=3, ops=[])[0], 200)

    def test_only_the_owner(self):
        self.studio()
        for headers in ({}, {"Tailscale-User-Login": "other@example.com"}):
            self.assertEqual(self.page(self.port, headers=headers).r.status, 403)
        p = self.page(self.port)
        p.event()
        self.assertEqual(p.post(headers=ME, era=3, ops=[])[0], 403)
        self.assertEqual(p.post(headers={"X-Companion": "1"}, era=3, ops=[])[0], 403)

    def test_only_the_newest_waits(self):
        s = studiolive.Stream()
        for n in range(500):
            s.told(1, {"sound": n})
            s.loud(n)
        self.assertEqual([e for e, _ in s.next()], ["state", "levels"])
        for n in range(500):
            s.told(1, {"sound": n})
        self.assertEqual(s.next(), [("change", {"era": 1, "parts": {"sound": 499}})])
        self.assertEqual(s.next(0.01), [("ping", None)])


class DemoSong(Case):
    def test_plays_along(self):
        port = self.serve(studiolive_demo.Demo(), demo=True)
        p = self.page(port, headers={})
        era = p.event()[1]["era"]
        for v in (0.4, 0.6):
            self.assertEqual(p.post(era=era, held=True, ops=[{"op": "synth", "track": 2, "values": {"cutRest": v}}])[0], 200)
            self.assertEqual(p.event()[1]["parts"]["sound"]["synth"]["cutRest"], v)
        self.assertEqual(p.post(era=era, held=False)[0], 200)
        self.assertEqual(p.post(era=era, ops=[{"op": "button", "name": "undo"}])[0], 200)
        got = {}
        while "sound" not in got:
            got = p.event()[1]["parts"]
        self.assertNotIn("cutRest", got["sound"]["synth"])
        self.assertFalse(got["song"]["undo"])
        self.assertEqual(p.post(era=era, ops=[{"op": "pick", "track": 1}])[0], 409)
        self.assertEqual(p.post(era=era + 1, ops=[{"op": "pick", "track": 9}])[0], 400)

    def test_presets_and_beats(self):
        have = studiolive_demo.presets()
        # Every one of Studio's own is found, with its extras over the defaults
        self.assertEqual((len(have["synth"]), len(have["fm"]), len(studiolive_demo.programs())), (14, 8, 128))
        self.assertEqual((have["synth"]["Bass"]["sub"], have["synth"]["Bass"]["mono"], have["synth"]["Keys"]["sub"]), (0.5, True, 0))
        demo = studiolive_demo.Demo()
        p = self.page(self.serve(demo, demo=True), headers={})
        era = p.event()[1]["era"]
        self.assertEqual(p.post(era=era, ops=[{"op": "preset", "track": 2, "name": "Acid"}])[0], 200)
        self.assertEqual(p.event()[1]["parts"]["sound"]["synth"]["resonance"], 0.85)
        p.post(ops=[{"op": "button", "name": "play"}])
        while p.event()[1]["parts"].get("transport", {}).get("beat", 0) < 2:
            pass
        p.post(ops=[{"op": "button", "name": "stop"}])
        self.assertIsNone(demo.ticking)


class Open(Case):
    def test_opens_studio_outside_the_service(self):
        with tempfile.TemporaryDirectory() as d:
            live = studiolive.Live(os.path.join(d, "s.sock"))
            port = self.serve(live)
            post = lambda: self.ask(port)  # noqa: E731
            with mock.patch.object(studiolive, "BIN", d), mock.patch.object(studiolive.subprocess, "Popen") as run, \
                    mock.patch.object(studiolive.shutil, "which", return_value="/usr/bin/systemd-run"):
                self.assertEqual((post()[0], live.installed()), (400, False))
                for n in ("nightstudio", "nightstudio-engine"):
                    with open(os.path.join(d, n), "w") as f:
                        os.fchmod(f.fileno(), 0o755)
                self.assertEqual((post(), live.installed()), ((200, {"ok": True}), True))
                argv = run.call_args[0][0]
                self.assertEqual((argv[0], argv[-2:]), ("systemd-run", [os.path.join(d, "nightstudio"), "open"]))
                run.side_effect = OSError("no")
                self.assertEqual(post()[0], 500)

    @staticmethod
    def ask(port):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("POST", "/api/studio/open", "", dict(ME, **{"X-Companion": "1"}))
        r = c.getresponse()
        got = json.loads(r.read())
        c.close()
        return r.status, got


if __name__ == "__main__":
    unittest.main()
