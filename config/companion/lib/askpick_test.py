"""Ask Claude's view shows the newest conversation, the computer's or the Hub's (#5105, web/askpick.js, askdata.js).
The page showed the one it could reach: a computer woken for a moment put its days-old conversation (ffmpeg) in place
of the Hub's going on, and the Hub's came back as it slept. The page's own code runs here under node, with the
computer and the Hub made up behind its fetch, and its localStorage kept between two loads of the page.

    .github/ci/check.py --test config/companion/lib/askpick_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
sys.path.insert(0, str(HERE))
import sharedjs  # noqa: E402

NODE = shutil.which("node")

PURE = r"""
const P = await import(process.argv[1] + "/askpick.js");
const big = Array.from({ length: 40 }, (_, i) => ({ kind: "text", text: "x".repeat(100) + i }));
const cut = P.trim(big, 1500);
console.log(JSON.stringify({
  newer_hub: P.pick({ id: "c", at: 100 }, { id: "h", at: 200 }, "computer"),
  newer_computer: P.pick({ id: "c", at: 100, ended: 300 }, { id: "h", at: 200 }, "hub"),
  sealed: P.pick({ id: "c", at: 900, ended: 900, turn: 100 }, { id: "h", at: 200 }, "computer"),
  tie: [P.pick({ id: "c", at: 5 }, { id: "h", at: 5 }, "hub"), P.pick({ id: "c", at: 5 }, { id: "h", at: 5 }, "")],
  one: [P.pick(null, { id: "h", at: 1 }, "computer"), P.pick({}, null, "hub"), P.pick(null, null, "hub")],
  brief: [P.brief({ id: "h", at: 1, size: 9, running: true, prompt: "p" }), P.brief({})],
  cut: [cut.length < big.length, cut.at(-1).text.endsWith("39"), JSON.stringify(cut).length <= 1500],
}));
"""

# The page's askdata.js with api.js and off.js made up: the computer's state comes through emit(), its going off and
# coming back through setOff(), and fetch answers as the machine the app sends /api/ask… to (the Hub while it is off)
FLOW = r"""
import { readFileSync, writeFileSync } from "node:fs";
const [dir, keptFile, phase] = process.argv.slice(1);
const store = JSON.parse(readFileSync(keptFile, "utf8"));
globalThis.localStorage = { getItem: k => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); } };
globalThis.MACHINE_OFF = !["reload-on", "mid-turn"].includes(phase);
globalThis.document = { body: { classList: { contains: c => c === "machine-off" && globalThis.MACHINE_OFF,
                                             toggle() {}, remove() {} } } };
const DAY = 86400000, now = Date.now();
const turn = (prompt, answer, at) => [{ type: "nightdrive_turn", prompt, at },
  { type: "stream_event", event: { type: "content_block_delta", delta: { type: "text_delta", text: answer } } },
  { type: "stream_event", event: { type: "content_block_stop" } }, { type: "nightdrive_end", status: "done", at }];
const machines = {
  computer: { latest: "c-old", convs: { "c-old": { at: now - 2 * DAY, lines: turn("ffmpeg?", "I can't use ffmpeg", now - 2 * DAY) } } },
  hub: { latest: "h-1", convs: { "h-1": { at: now - 60000, lines: turn("add a task", "Added", now - 60000) } } },
};
const stateOf = m => { const c = m.convs[m.latest]; return c ? { id: m.latest, size: c.lines.length, at: c.at, running: !!c.running,
  status: c.running ? "" : "done", ended: c.running ? 0 : c.at, turn: c.turn ?? c.at } : {}; };
let off = globalThis.MACHINE_OFF, n = 0;
const posted = [];
const json = (body, status = 200) => ({ ok: status < 300, status, json: async () => body });
globalThis.fetch = async (url, opts = {}) => {
  const m = machines[off ? "hub" : "computer"], u = new URL(url, "http://x");
  if (u.pathname === "/api/ask/state") return off ? json({ ask: stateOf(m), limit: { used: 0, max: 30 }, hub: true }) : json({}, 404);
  if (u.pathname === "/api/ask/results") return json({ cards: [] });
  if (u.pathname === "/api/ask" && opts.method === "POST") {
    const body = JSON.parse(opts.body);
    posted.push({ to: off ? "hub" : "computer", fresh: body.fresh });
    const id = body.fresh ? `${off ? "h" : "c"}-new${++n}` : m.latest;
    m.convs[id] = { at: Date.now(), lines: (m.convs[id]?.lines || []).concat(turn(body.text, "ok: " + body.text, Date.now())) };
    m.latest = id;
    if (!off) api.emit({ ask: stateOf(m), host: "nightdrive" });
    return json(off ? { id, hub: true } : { id });
  }
  if (u.pathname === "/api/ask") {
    const c = m.convs[u.searchParams.get("id")];
    if (!c) return json({ error: "no such conversation" }, 404);
    const from = Number(u.searchParams.get("from"));
    return json({ id: u.searchParams.get("id"), lines: c.lines.slice(from), next: c.lines.length, more: false });
  }
  return json({}, 404);
};
const api = await import(dir + "/api.js"), offjs = await import(dir + "/off.js");
const D = await import(dir + "/askdata.js");
const settle = async () => { for (let i = 0; i < 6; i++) await new Promise(r => setTimeout(r, 5)); };
const look = () => ({ id: D.conv.id, said: D.conv.entries.filter(e => e.kind === "text").map(e => e.text),
                      elsewhere: D.elsewhere(), onHub: D.onHub() });
const out = {};
const computerOn = async () => { off = false; offjs.setOff(false); api.emit({ ask: stateOf(machines.computer), host: "nightdrive" }); await settle(); };
const computerOff = async () => { off = true; offjs.setOff(true); await settle(); };
if (phase === "flow") {
  await settle();
  out.hub = look();                                  // the computer off: the Hub's conversation
  await computerOn();
  out.woken = look();                                // the computer wakes with its old one: the Hub's stays
  await computerOff();
  out.asleep = look();
  await computerOn();
  await D.askClaude("play jazz");                    // a request with the Hub's shown goes to the computer, anew
  await settle();
  out.asked = look();
  api.emit({ ask: { id: "c-old", size: 4, at: now - 2 * DAY, turn: now - 2 * DAY }, host: "nightdrive" });
  await settle();
  out.stale_state = look();                          // a state looked at before the request's: still the new one
  api.emit({ ask: stateOf(machines.computer), host: "nightdrive" });
  await settle();
  await computerOff();
  out.newer_computer = look();                       // the computer's is the newest now: it stays as it sleeps
  await D.askClaude("what's due");                   // to the Hub, anew: the computer's can't go on there
  await settle();
  out.asked_hub = look();
} else if (phase === "hub-only") {
  await settle();
} else if (phase === "desk-newer") {
  await settle();
  machines.computer.convs["c-desk"] = { at: now, lines: turn("dim the lights", "Dimmed", now) };
  machines.computer.latest = "c-desk";
  await computerOn();
  out.desk = look();                                 // asked at the desk after the Hub: the computer's wins
} else if (phase === "sealed") {
  await settle();
  // the computer's old turn was cut off as it slept; woken, its end is written now, but it was asked days ago
  machines.computer.convs["c-old"].at = now;
  machines.computer.convs["c-old"].turn = now - 2 * DAY;
  await computerOn();
  out.sealed = look();
} else if (phase === "mid-turn") {
  off = false;
  machines.computer.convs["c-run"] = { at: now, running: true, lines: [{ type: "nightdrive_turn", prompt: "play", at: now },
    { type: "stream_event", event: { type: "content_block_start", content_block: { type: "tool_use", id: "t1", name: "deck_play_album" } } },
    { type: "stream_event", event: { type: "content_block_delta", delta: { type: "text_delta", text: "Playing" } } }] };
  machines.computer.latest = "c-run";
  api.emit({ ask: stateOf(machines.computer), host: "nightdrive" });
  await settle();
  out.running = D.conv.busy;
  await computerOff();                               // the computer sleeps in the turn: the view isn't left working
  out.left = { ...look(), busy: D.conv.busy, steps: D.conv.entries.filter(e => e.kind === "step").map(e => e.state) };
} else if (phase === "reload-on") {
  off = false;
  api.emit({ ask: stateOf(machines.computer), host: "nightdrive" });
  await settle();
  out.reloaded = look();                             // a page opened with the computer on: the Hub's, as kept
}
out.posted = posted;
writeFileSync(keptFile, JSON.stringify(store));
console.log(JSON.stringify(out));
process.exit(0);
"""

API = """export const store = { state: null, online: true };
const subs = [];
export function subscribe(fn) { subs.push(fn); }
export function toast() {}
export function emit(state) { store.state = state; for (const fn of subs) fn(state); }
"""
OFF = """export const inApp = true;
const listeners = [];
export function onOff(fn) { listeners.push(fn); }
export function setOff(off) { for (const fn of listeners) fn(off); }
"""


@unittest.skipUnless(NODE, "needs node to run the page's code")
class AskPick(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="askpick-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        for name in ("askdata.js", "askpick.js"):
            shutil.copy(WEB / name, self.dir)
        Path(self.dir, "api.js").write_text(API)
        Path(self.dir, "off.js").write_text(OFF)
        os.mkdir(os.path.join(self.dir, "shared"))
        for name in sharedjs.FILES:
            if name.startswith("shared/AskClaude"):
                Path(self.dir, name).write_bytes(sharedjs.served(name))
        self.kept = os.path.join(self.dir, "kept.json")
        Path(self.kept).write_text("{}")

    def node(self, prog, *args):
        p = subprocess.run([NODE, "--input-type=module", "-e", prog, self.dir, *args],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_the_newest_wins(self):
        got = self.node(PURE)
        self.assertEqual(got["newer_hub"], "hub")
        self.assertEqual(got["newer_computer"], "computer")
        self.assertEqual(got["sealed"], "hub")       # its end written on waking, its request older
        self.assertEqual(got["tie"], ["hub", "computer"])
        self.assertEqual(got["one"], ["hub", "", ""])
        self.assertEqual(got["brief"], [{"id": "h", "at": 1, "ended": 0, "turn": 0, "status": ""}, None])
        self.assertEqual(got["cut"], [True, True, True])

    def test_a_computer_woken_keeps_the_hubs_conversation(self):
        got = self.node(FLOW, self.kept, "flow")
        hub = {"id": "h-1", "said": ["Added"], "elsewhere": "", "onHub": True}
        self.assertEqual(got["hub"], hub)
        # the bug: "I can't use ffmpeg" took its place
        self.assertEqual(got["woken"], {**hub, "elsewhere": "hub", "onHub": False})
        self.assertEqual(got["asleep"], hub)
        # the request with the Hub's in view went to the computer as a new conversation, not on with the ffmpeg one
        self.assertEqual(got["posted"][0], {"to": "computer", "fresh": True})
        self.assertEqual(got["asked"], {"id": "c-new1", "said": ["ok: play jazz"], "elsewhere": "", "onHub": False})
        self.assertEqual(got["stale_state"], got["asked"])
        self.assertEqual(got["newer_computer"], {**got["asked"], "elsewhere": "computer", "onHub": True})
        self.assertEqual(got["posted"][1], {"to": "hub", "fresh": True})
        self.assertEqual(got["asked_hub"], {"id": "h-new2", "said": ["ok: what's due"], "elsewhere": "", "onHub": True})

    def test_a_cut_off_turn_sealed_on_waking_isnt_new(self):
        got = self.node(FLOW, self.kept, "sealed")
        self.assertEqual(got["sealed"], {"id": "h-1", "said": ["Added"], "elsewhere": "hub", "onHub": False})

    def test_a_turn_left_as_its_computer_sleeps_isnt_working_still(self):
        Path(self.kept).write_text(json.dumps({"nightdrive.ask": json.dumps({"hub": {"id": "h-1", "at": 1}})}))
        got = self.node(FLOW, self.kept, "mid-turn")
        self.assertTrue(got["running"])
        self.assertEqual(got["left"], {"id": "c-run", "said": ["Playing"], "elsewhere": "computer", "onHub": True,
                                       "busy": False, "steps": ["stop"]})

    def test_a_request_at_the_desk_after_the_hubs_wins(self):
        got = self.node(FLOW, self.kept, "desk-newer")
        self.assertEqual(got["desk"], {"id": "c-desk", "said": ["Dimmed"], "elsewhere": "", "onHub": False})

    def test_a_page_opened_with_the_computer_on_shows_the_hubs_as_kept(self):
        self.node(FLOW, self.kept, "hub-only")      # the page saw the Hub's, with the computer off
        kept = json.loads(Path(self.kept).read_text())
        self.assertIn("nightdrive.ask", kept)
        got = self.node(FLOW, self.kept, "reload-on")
        self.assertEqual(got["reloaded"], {"id": "h-1", "said": ["Added"], "elsewhere": "hub", "onHub": False})
        self.assertEqual(got["posted"], [])


if __name__ == "__main__":
    unittest.main()
