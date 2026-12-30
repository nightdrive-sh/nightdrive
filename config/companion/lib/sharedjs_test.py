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

    def test_every_name_of_a_line_is_exported(self):
        got = sharedjs.top_names('var A = 6, B = [1, C = 2], D = f("x, E = 1", 3), F=2 // G = 1, H = 2\n'
                                 "function g(a, b = 1) {\n    var inner = 1, more = 2\n}\nconst h = (a, b = 1) => a, I = 3\n"
                                 "var LIST = [\n    1, 2\n]\n")
        self.assertEqual(got, ["A", "B", "D", "F", "g", "h", "I", "LIST"])

    @unittest.skipUnless(NODE, "needs node to import the modules")
    def test_studios_sounds_as_the_page_uses_them(self):
        """The control surface (#5727): the libraries find each other, and no name is missing between them"""
        with tempfile.TemporaryDirectory() as d:
            for name in sharedjs.FILES:
                if sharedjs.FILES[name].startswith(sharedjs.STUDIO_APP):
                    with open(os.path.join(d, os.path.basename(name)), "wb") as f:
                        f.write(sharedjs.served(name))
            with open(os.path.join(d, "package.json"), "w") as f:
                f.write('{"type": "module"}')
            prog = """
            const load = n => import(process.argv[1] + "/" + n + ".js");
            const [Rows, Scope, Handles, Presets, Steps, Words, Fm, Sampled] = await Promise.all(["synthrows", "scope",
              "curvehandles", "presets", "wavesteps", "knobwords", "fm_presets", "sampled"].map(load));
            const bad = [];
            for (const p of Presets.LIST) {
              const m = Rows.mapped(p.synth);
              for (const r of Rows.ROWS) {
                for (const k of r.knobs) if (/NaN|undefined/.test(k.text(m))) bad.push(p.name + " " + k.k);
                if (Scope.hasCurve(r.id) && Scope.curve(r.id, m, 300, 4, 2).some(v => !isFinite(v))) bad.push(p.name + " " + r.id);
                for (const h of Handles.points(r.id)) {
                  const at = Handles.at(r.id, h.id, m, 4, 2);
                  const o = at ? Handles.moved(r.id, h.id, m, h.x ? 0.1 : null, h.y ? 0.1 : null, 4, 2) : {};
                  if (at && !isFinite(at.t + at.v) || Object.values(o).some(v => !isFinite(v))) bad.push(p.name + " " + h.id);
                }
              }
              if (Scope.wave(m, 300, 100, 4, 2).some(v => !isFinite(v))) bad.push(p.name + " wave");
            }
            console.log(JSON.stringify([bad, Presets.nearest(Presets.LIST[2].synth), Steps.step(Presets.LIST[2].synth, "wave"),
              Words.words({ kind: "fm", k: "tone" }, {}, 0.3, 0), Fm.LIST.length, Sampled.FAMILIES.length * Sampled.EACH]));
            """
            p = subprocess.run([NODE, "--input-type=module", "-e", prog, d], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout), [[], {"name": "Bass", "exact": True}, 2,
                                                    {"label": "Tone", "value": "30"}, 8, 128])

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
                with open(os.path.join(d, os.path.basename(name)), "wb") as f:
                    f.write(sharedjs.served(name))
            with open(os.path.join(d, "package.json"), "w") as f:
                f.write('{"type": "module"}')
            prog = """
            const S = await import(process.argv[1] + "/Status.js"), K = await import(process.argv[1] + "/Kinds.js");
            const N = await import(process.argv[1] + "/NewTask.js"), G = await import(process.argv[1] + "/glyphs.js");
            const t = { id: "a", done: false, ready: true, session: "", due: "" };
            const st = S.state(t, [], {}, {});
            console.log(JSON.stringify([st.kind, S.needsYou(t, st, "2026-12-02T12:00"), K.label("bug"),
                                        N.due({}, "2026-12-02"), G.glyphs["bell-dot"] > 0]));
            """
            p = subprocess.run([NODE, "--input-type=module", "-e", prog, d], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout), ["ready", True, "Bug", {"day": "2026-12-02", "time": ""}, True])

    @unittest.skipUnless(NODE, "needs node to import the modules")
    def test_a_working_duration_is_never_nan(self):
        """The task page gave Status.duration the model's now, cli.py's "YYYY-MM-DDTHH:MM": "Working · NaN h" (#4988).
        A time that isn't ms gives "", and the page says only Working"""
        with tempfile.TemporaryDirectory() as d:
            for name in ("Status.js", "Background.js", "Order.js", "Search.js", "Nest.js", "PlainLine.js"):
                with open(os.path.join(d, name), "wb") as f:
                    f.write(sharedjs.served("shared/" + name))
            with open(os.path.join(d, "package.json"), "w") as f:
                f.write('{"type": "module"}')
            prog = """
            const S = await import(process.argv[1] + "/Status.js");
            const at = Date.UTC(2026, 11, 10, 9, 0);
            console.log(JSON.stringify([S.duration(at, at + 180000), S.duration(at, at + 3900000),
                S.duration(at, "2026-12-10T11:03"), S.duration("20261210T070522Z", at), S.duration(0, at),
                S.duration(undefined, at), S.duration(NaN, at)]));
            """
            p = subprocess.run([NODE, "--input-type=module", "-e", prog, d], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout), ["3 min", "1 h 5 min", "", "", "", "", ""])

    def test_an_import_becomes_an_es_import(self):
        got = sharedjs.module('.pragma library\n.import "AskClaudeTools.js" as Tools\n\nfunction read(s) {}\n')
        self.assertIn('import * as Tools from "./AskClaudeTools.js";', got)
        self.assertNotIn(".import", got)

    @unittest.skipUnless(NODE, "needs node to import the modules")
    def test_ask_claudes_reading_as_the_page_uses_it(self):
        # the page's Ask Claude view (askdata.js, #4397): the toast's own reading of a turn, its unsure mark taken off
        with tempfile.TemporaryDirectory() as d:
            for name in ("AskClaudeEvents.js", "AskClaudeTools.js", "AskClaudeUnsure.js", "AskClaudeCards.js"):
                with open(os.path.join(d, name), "wb") as f:
                    f.write(sharedjs.served("shared/" + name))
            with open(os.path.join(d, "package.json"), "w") as f:
                f.write('{"type": "module"}')
            prog = """
            const E = await import(process.argv[2] + "/AskClaudeEvents.js"), U = await import(process.argv[2] + "/AskClaudeUnsure.js");
            const C = await import(process.argv[2] + "/AskClaudeCards.js");
            const s = { entries: [], live: "", busy: false, dictated: false, unsure: false, turnAt: 0,
              add(e) { this.entries.push(e) }, update(p, c) { this.entries = this.entries.map(e => p(e) ? Object.assign({}, e, c(e)) : e) },
              flush() { if (!this.live) return; const t = this.live.trim(); this.live = ""; this.unsure = U.unsure(t);
                        this.add({ kind: "text", text: U.strip(t) }) },
              newTurn() {}, reloadCards() {}, checkChanges() {}, ended() {} };
            const lines = [{ type: "nightdrive_turn", prompt: "Call Ville", at: 1, dictated: true },
              { type: "stream_event", event: { type: "content_block_start", content_block: { type: "tool_use", id: "t", name: "mcp__nightdrive__contacts_find" } } },
              { type: "assistant", message: { content: [{ type: "tool_use", id: "t", input: { query: "Ville" } }] } },
              { type: "user", message: { content: [{ type: "tool_result", tool_use_id: "t", is_error: false }] } },
              { type: "stream_event", event: { type: "content_block_delta", delta: { type: "text_delta", text: "[?] Which Ville?" } } },
              { type: "stream_event", event: { type: "content_block_stop" } },
              { type: "nightdrive_end", status: "done", at: 2 }];
            for (const l of lines) E.read(s, JSON.stringify(l));
            console.log(JSON.stringify([s.entries.map(e => e.kind), s.entries[1].text, s.entries[1].state, s.entries[2].text,
                                        U.look(s.entries, s.dictated, s.unsure), C.domain("https://www.freesound.org/x")]));
            """
            with open(os.path.join(d, "run.mjs"), "w") as f:
                f.write(prog)
            p = subprocess.run([NODE, os.path.join(d, "run.mjs"), d], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout), [["you", "step", "text", "results"], "Looking up a contact: Ville",
                                                    "done", "Which Ville?", "unsure", "freesound.org"])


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
