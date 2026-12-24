"""Podcasts on the page (#5741): the home's card with how many are new; New episodes by day, Up Next moved by its grip,
a podcast's page and an episode's over the list, each a step back; a menu's Add to Up Next and Mark as played with Undo;
a search and Subscribe; For you, whose cards Claude's suggestions come on (#5742). With the app's player (bridge 8, a stand-in here) an episode plays from its row, the bar and Now
playing follow it, seek and skip; one playing on another device says where; offline only the downloaded ones play. In a
browser (no bridge) nothing plays. The demo's server in a headless Chromium driven through DevTools; PODCASTS_SHOTS=DIR
keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webpodcasts_test.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import podcastsview_demo  # noqa: E402
import server  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

# The app's player as bridge 8 has it (protocol.md › The app), and what the app adds to /api/podcasts: its downloads,
# settings and whether it is offline (window.appSays); a change it alone knows is only noted (window.did)
BRIDGE = r"""
window.appSays = { host: "iPhone", downloads: {}, coming: {}, offline: false, sync: null,
                   settings: { back: 15, on: 30, downloads: true, backs: [5, 10, 15, 30], ons: [10, 15, 30, 45, 60] } };
window.did = [];
const asked = window.fetch.bind(window);
window.fetch = async (path, o) => {
  const u = String(path);
  if (u === "/api/podcasts/act") {
    const b = JSON.parse(o.body);
    window.did.push(b);
    if (["download", "undownload", "settings"].includes(b.do)) {
      if (b.do === "download") window.appSays.coming[b.episode] = 0.4;
      if (b.do === "settings") Object.assign(window.appSays.settings, b);
      return new Response('{"ok":true}');
    }
  }
  const r = await asked(path, o);
  if (!/^\/api\/podcasts(\?|$)/.test(u)) return r;
  return new Response(JSON.stringify({ ...await r.json(), ...window.appSays, ...(window.nowIs || {}) }));
};
window.nightdrive = { app: "ios", version: 8, device: "iPhone", podcasts: (() => {
  let s = { id: "", playing: false, loading: false, at: 0, length: 0 };
  const emit = more => setTimeout(() => dispatchEvent(new CustomEvent("nightdrive-podcasts", { detail: { ...s, ...more } })), 0);
  window.podEmit = (m, more) => { Object.assign(s, m); emit(more); };
  return { look: emit, play(id) { s = { id, playing: true, loading: false, at: 1040, length: 2820 }; emit(); },
    pause() { s.playing = false; emit(); }, resume() { s.playing = true; emit(); }, toggle() { s.playing = !s.playing; emit(); },
    seek(to) { s.at = to; emit(); }, skip(by) { s.at += by; emit(); } };
})() };
"""

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, bridge 1|0, shots or ""
DRIVE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, BRIDGE, SHOTS] = process.argv;
let list = [];
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch { }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools"); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(), errors = [];
ws.onmessage = m => { const d = JSON.parse(m.data);
  if (d.method === "Runtime.exceptionThrown") errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result?.result?.value;
const until = async (e, ms = 6000) => { for (let t = 0; t < ms; t += 50) { if (await ev(e)) return true; await sleep(50); } return false; };
const shot = async name => {
  if (!SHOTS) return;
  await sleep(500);
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/${name}-${W}x${H}${BRIDGE === "1" ? "" : "-browser"}.png`, Buffer.from(r.result.data, "base64"));
};
const APP = BRIDGE === "1", PHONE = +W < 600, out = {};
const click = s => ev(`document.querySelector(${JSON.stringify(".podcasts " + s)})?.click() ?? null`);
const text = s => ev(`document.querySelector(${JSON.stringify(".podcasts " + s)})?.textContent.trim() ?? null`);
const seen = s => ev(`(() => { const el = document.querySelector(${JSON.stringify(".podcasts " + s)}); return !!el && el.getClientRects().length > 0; })()`);
const titles = () => ev(`[...document.querySelectorAll(".podcasts .pd-list .pd-row b")].map(b => b.textContent).join("|")`);
const row = t => `[...document.querySelectorAll(".podcasts .pd-list .pd-row")].find(r => r.querySelector("b").textContent === ${JSON.stringify(t)})`;
const pick = async s => { if (PHONE) { await click(".af-names"); await sleep(250); } await click(`[data-section="${s}"]`); await sleep(100); };
const menu = async (t, label) => { await ev(`${row(t)}.querySelector(".pd-more").click()`);
  return ev(`(() => { const b = [...document.querySelectorAll(".pd-menu .af-row")].find(b => b.querySelector("span").textContent === ${JSON.stringify(label)}); b?.click(); return !!b; })()`); };
const head = () => text(".af-name");

await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: SHOTS ? 2 : 1, mobile: true });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `for (const k of ["here", "away"]) localStorage.setItem("companion.side." + k, "hidden");` });
if (APP) await cmd("Page.addScriptToEvaluateOnNewDocument", { source: process.env.BRIDGE_JS });
await cmd("Page.enable"); await cmd("Runtime.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`/new/.test(document.querySelector('[data-tile="podcasts"] .tile-state')?.textContent || "")`);
out.card = await ev(`document.querySelector('[data-tile="podcasts"] .tile-state').textContent`);
out.dims = await ev(`document.querySelector('[data-tile="podcasts"]').classList.contains("needs-computer")`);
await ev(`document.querySelector('[data-tile="podcasts"]').click()`);
await until(`document.querySelectorAll(".podcasts .pd-row").length > 5`);
out.days = await ev(`[...document.querySelectorAll(".podcasts .af-day")].slice(0, 2).map(d => d.textContent).join("|")`);
out.first = await titles();
out.count = await text(".af-count");
out.plays = await seen(".pd-play");
out.bar = await seen(".pd-mini");
await shot("new");

if (APP) {
  // From its row, the bar with it, and Now playing
  await ev(`${row("The last wooden ferry")}.querySelector(".pd-play").click()`);
  out.playing = await until(`!!document.querySelector('.podcasts .pd-row.playing .pd-play[aria-label^="Pause "]')`);
  out.left = await ev(`${row("The last wooden ferry")}.querySelector(".pd-left").textContent`);
  await ev(`podEmit({ at: 1640 })`);
  out.ticked = await until(`${row("The last wooden ferry")}.querySelector(".pd-left").textContent === "20 min left"`);
  // The bar changes under a finger (loading, then playing): what is touched stays the same element, so the tap counts
  await ev(`window.touched = [...document.querySelectorAll(".podcasts .pd-mini button")]; podEmit({ loading: true })`);
  await until(`document.querySelector(".podcasts .pd-mini .pd-big.wait")`);
  await ev(`podEmit({ loading: false })`);
  await until(`!document.querySelector(".podcasts .pd-mini .pd-big.wait")`);
  out.kept = await ev(`touched.length > 2 && touched.every(b => b.isConnected)`);
  await click(".pd-mini .pd-open");
  await until(`document.querySelector(".podcasts .pd-now.up")`);
  out.times = [await text(".pd-at"), await text(".pd-rest")].join(" ");
  await shot("now");
  await click('.pd-now [data-act="on"]');
  out.skipped = await until(`document.querySelector(".podcasts .pd-at").textContent === "27:50"`);
  await ev(`(() => { const s = document.querySelector(".podcasts .pd-seek"); s.value = 600; s.dispatchEvent(new Event("input", { bubbles: true })); s.dispatchEvent(new Event("change", { bubbles: true })); })()`);
  out.sought = await until(`document.querySelector(".podcasts .pd-at").textContent === "10:00"`);
  await click('.pd-now [data-act="now-episode"]');
  out.fromNow = await until(`document.querySelector(".podcasts .af-name").textContent === "Episode" && document.querySelector(".podcasts .pd-now").hidden`);
  await ev("history.back()");
  await until(`document.querySelectorAll(".podcasts .pd-row").length > 5`);
  out.afterNow = await head();
  await ev(`document.querySelector('.podcasts .pd-mini [data-act="now"]').click()`);
  out.paused = await until(`!document.querySelector(".podcasts .pd-row.playing")`);
  // On another device a moment ago
  await ev(`fetch("/api/podcasts").then(r => r.json()).then(d => { window.nowIs = { now: { ...d.now, by: "laptop", at: Date.now(), place: 1200 } }; podEmit({ id: "" }, { changed: true }); })`);
  out.elsewhere = await until(`document.querySelector(".podcasts .pd-mini .pd-else")?.textContent.includes("On laptop")`);
  // Offline: one of them here
  await ev(`(() => { appSays.offline = true; appSays.downloads = { [${row("Is it done yet?")}.dataset.ep]: 9e6 }; podEmit({}, { changed: true }); })()`);
  await until(`document.querySelectorAll(".podcasts .pd-row.away").length > 3`);
  out.offline = [await text(".af-count"), await ev(`${row("Is it done yet?")}.classList.contains("away")`), await ev(`!!${row("Is it done yet?")}.querySelector(".pd-file.here")`)];
  await shot("offline");
  await ev(`(() => { appSays.offline = false; podEmit({}, { changed: true }); })()`);
  await until(`!document.querySelector(".podcasts .pd-row.away")`);
}

// An episode's page and its podcast's, a step back each; the list where it was
await ev(`(() => { const l = document.querySelector(".podcasts .pd-list"); l.scrollTop = 120; })()`);
const scrolled = await ev(`document.querySelector(".podcasts .pd-list").scrollTop`);
await ev(`${row("Why the Moon is leaving us")}.querySelector("b").click()`);
await until(`!!document.querySelector(".podcasts .pd-ep")`);
await sleep(600);
out.episode = [await head(), await text(".pd-ep h3"), await text(".pd-ep .pd-about")];
out.buttons = await ev(`[...document.querySelectorAll(".podcasts .pd-ep .pd-btns .pill")].map(b => b.querySelector("span")?.textContent || b.ariaLabel).join("|")`);
await shot("episode");
if (APP) {
  await click('.pd-ep [data-act="file"]');
  out.downloading = await until(`document.querySelector('.podcasts .pd-ep [data-act="file"] span').textContent === "Downloading"`);
}
await click(".pd-from");
await until(`document.querySelector(".podcasts .af-name").textContent === "Podcast" && document.querySelector(".podcasts .pd-who h3")?.textContent === "Slow Orbit"`);
await sleep(600);
out.podcast = await titles();
await shot("podcast");
await click(".af-head [data-back]");
out.backOne = await until(`document.querySelector(".podcasts .af-name").textContent === "Episode"`);
await sleep(600);
await click(".af-head [data-back]");
out.backTwo = await until(`document.querySelector(".podcasts .af-name").textContent === "New episodes"`);
await sleep(600);
out.scroll = Math.abs(await ev(`document.querySelector(".podcasts .pd-list").scrollTop`) - scrolled) < 2;

// An open episode's page follows what is done to it, though it leaves every list; forward to a page left does nothing
await ev(`${row("The zip")}.querySelector("b").click()`);
await until(`document.querySelector(".podcasts .pd-ep h3")?.textContent.startsWith("The zip")`);
await sleep(600);
await ev(`fetch("/api/podcasts").then(r => r.json()).then(d => { const e = d.new.find(e => e.title.startsWith("The zip")); return import("/podcastsdata.js").then(m => m.act("played", { episode: e.id })); })`);
out.pagePlayed = await until(`/Played/.test(document.querySelector(".podcasts .pd-ep").textContent)`);
await ev(`fetch("/api/podcasts").then(r => r.json()).then(d => import("/podcastsdata.js").then(m => m.act("unplayed", { episode: document.querySelector(".podcasts .pd-ep").dataset.ep || document.querySelector(".podcasts [data-ep]").dataset.ep })))`);
out.pageUnplayed = await until(`!/Played/.test(document.querySelector(".podcasts .pd-ep").textContent)`);
await click(".af-head [data-back]");
await until(`document.querySelector(".podcasts .af-name").textContent === "New episodes"`);
await sleep(600);
await ev("history.forward()");
await sleep(600);
out.forward = [await head(), await ev("history.state.pod || 0")];

// Its menu: Up Next, then heard and undone
out.menuAdd = await menu("Fog", "Add to Up Next");
await sleep(300);
out.menuPlayed = await menu("The zip", "Mark as played");
out.heard = await until(`!(${row("The zip")})`);
await until(`!!document.querySelector(".toast-act")`);
await ev(`document.querySelector(".toast-act").click()`);
out.undone = await until(`!!(${row("The zip")})`);

// Up Next, its second dragged over the first
await pick("queue");
await until(`document.querySelectorAll(".podcasts .pd-grip").length === 4`);
out.queue = await titles();
await shot("queue");
const at = JSON.parse(await ev(`JSON.stringify([...document.querySelectorAll(".podcasts .pd-grip")].slice(0, 2).map(g => { const r = g.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }))`));
await until(`document.elementFromPoint(${at[1]})?.closest(".pd-grip")`);     // the menu it was picked from has faded off it
const mouse = (type, p) => cmd("Input.dispatchMouseEvent", { type, x: p[0], y: p[1], button: "left", buttons: 1, clickCount: 1 });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: false });
await mouse("mousePressed", at[1]); await mouse("mouseMoved", [at[1][0], (at[0][1] + at[1][1]) / 2]); await mouse("mouseMoved", at[0]);
await sleep(150);
await mouse("mouseReleased", at[0]);
await sleep(500);
out.moved = await titles();

// Search, a podcast not subscribed to, Subscribe
await pick("search");
await ev(`(() => { const f = document.querySelector(".podcasts .pd-find"); f.elements.q.value = "moss"; f.requestSubmit(); })()`);
await until(`document.querySelectorAll(".podcasts .pd-found").length === 1`);
await shot("search");
await click(".pd-found");
await until(`!!document.querySelector('.podcasts [data-act="subscribe"]')`);
out.found = await titles();
await click('[data-act="subscribe"]');
out.subscribed = await until(`!!document.querySelector('.podcasts [data-act="unsubscribe"]')`);
await sleep(600);
await click('[data-act="unsubscribe"]');
out.unsubscribed = await until(`!!document.querySelector('.podcasts [data-act="subscribe"]')`);
// For you: what one is into, a card for each, its newest episode played before subscribing, then Subscribe and Undo
if (PHONE) { await click(".af-head [data-back]"); await sleep(700); }
await pick("foryou");
await shot("foryou-empty");
out.ideas = await ev(`document.querySelectorAll(".podcasts .pd-ideas .pill").length`);
await ev(`(() => { const f = document.querySelector(".podcasts .pd-say"); f.elements.q.value = "something  calm"; f.requestSubmit(); })()`);
out.asking = await until(`/Claude looks/.test(document.querySelector(".podcasts .af-empty")?.textContent)`);
await until(`document.querySelectorAll(".podcasts .pd-sug").length === 2`);
out.cards = await ev(`[...document.querySelectorAll(".podcasts .pd-sug-top b, .podcasts .pd-try b")].map(b => b.textContent).join("|")`);
await shot("foryou");
if (APP) {
  await click('.pd-sug [data-act="play"]');
  out.heardFirst = await until(`!!document.querySelector('.podcasts .pd-sug .pd-play.on')`);
  await ev(`podEmit({ playing: false })`);
}
await click('.pd-sug [data-act="sug-subscribe"]');
out.sugSubscribed = await until(`!!document.querySelector('.podcasts .pd-sug [data-act="sug-unsubscribe"]')`);
await click('.pd-sug [data-act="sug-unsubscribe"]');
out.sugBack = await until(`!document.querySelector('.podcasts .pd-sug [data-act="sug-unsubscribe"]')`);
await click('.pd-sug .pd-try b');
await until(`document.querySelector(".podcasts .af-name").textContent === "Episode"`);
out.sugEpisode = await text(".pd-ep h3");
await sleep(600);
await click(".af-head [data-back]");
await until(`document.querySelectorAll(".podcasts .pd-sug").length === 2`);
await sleep(600);
await click('.pd-sug .pd-btns [data-act="sug-all"]');
out.sugPage = await until(`document.querySelector(".podcasts .pd-who h3")?.textContent === "Moss and Lichen"`);
await sleep(600);
if (!PHONE) { await pick("podcasts"); await sleep(500); }
out.deepPick = PHONE ? null : [await head(), await ev("history.state.pod || 0")];
if (PHONE) { await click(".af-head [data-back]"); await sleep(700); await pick("podcasts"); await until(`!!document.querySelector(".podcasts .pd-card")`);
  out.grid = await ev(`document.querySelectorAll(".podcasts .pd-card").length`); await shot("podcasts"); }
if (APP) { await pick("settings"); await until(`!!document.querySelector(".podcasts .pd-set")`); await shot("settings");
  await click('[data-set="back"][data-n="10"]'); out.settings = await until(`document.querySelector('.podcasts [data-set="back"].on')?.dataset.n === "10"`); }
out.asked = await ev(`JSON.stringify((window.did || []).map(d => d.do))`);
// Out of the view, however deep
await ev(`document.querySelector(".podcasts").dispatchEvent(new CustomEvent("leave"))`);
out.left_ = await until(`!document.querySelector(".podcasts:not(.leaving)") && !history.state?.podcasts`);
out.errors = errors;
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class PodcastsPageTest(unittest.TestCase):
    def setUp(self):
        server.Handler.state = server.State(True)
        server.Handler.state.podcasts = podcastsview_demo.Demo()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.httpd.daemon_threads = True
        server.Handler.port = self.httpd.server_address[1]
        for run in (self.httpd.serve_forever, server.Handler.state.loop):
            threading.Thread(target=run, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def drive(self, width, height, bridge=True):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", "--mute-audio",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height),
                                    "1" if bridge else "0", os.environ.get("PODCASTS_SHOTS", "")],
                                   capture_output=True, text=True, timeout=120, env=dict(os.environ, BRIDGE_JS=BRIDGE))
            finally:
                browser.terminate()
                browser.wait(10)
        self.assertEqual(0, p.returncode, p.stderr)
        out = json.loads(p.stdout)
        if os.environ.get("PODCASTS_SHOTS"):
            print(json.dumps(out, indent=1, ensure_ascii=False))
        return out

    def common(self, out):
        self.assertTrue(out["pagePlayed"] and out["pageUnplayed"])
        self.assertEqual(["New episodes", 0], out["forward"])
        self.assertEqual([], out["errors"])
        self.assertRegex(out["card"], r"^\d+ new$")
        self.assertRegex(out["days"], r"^(Today|Yesterday)\|(Yesterday|[A-Z][a-z]+day)$")      # by the hour it is run at
        self.assertTrue(out["first"].startswith("The last wooden ferry|Why the Moon is leaving us|"), out["first"])
        self.assertEqual(["Episode", "Why the Moon is leaving us", "Thirty-eight millimetres a year. It adds up."], out["episode"])
        self.assertEqual("Why the Moon is leaving us|A telescope in a salt mine|The quiet planets", out["podcast"])
        for k in ("backOne", "backTwo", "scroll", "menuAdd", "menuPlayed", "heard", "undone", "subscribed", "unsubscribed", "left_", "asking", "sugSubscribed", "sugBack", "sugPage"):
            self.assertTrue(out[k], (k, out))
        self.assertEqual("Why the Moon is leaving us|Is it done yet?|The atlas with a missing sea|Fog", out["queue"])
        self.assertEqual("Is it done yet?|Why the Moon is leaving us|The atlas with a missing sea|Fog", out["moved"])
        self.assertEqual("On a north wall|Under the snow", out["found"])
        self.assertEqual((4, "Moss and Lichen|On a north wall|One Lamp On|The baker's window"), (out["ideas"], out["cards"]))
        self.assertEqual("On a north wall", out["sugEpisode"])

    def app(self, out):
        self.common(out)
        self.assertFalse(out["dims"])
        self.assertTrue(out["plays"] and out["bar"])
        self.assertEqual("30 min left", out["left"])
        self.assertEqual("27:20 −19:40", out["times"])
        for k in ("heardFirst", "playing", "ticked", "kept", "skipped", "sought", "fromNow", "paused", "elsewhere", "downloading", "settings"):
            self.assertTrue(out[k], (k, out))
        self.assertEqual("New episodes", out["afterNow"])
        self.assertEqual(["Offline · the downloaded ones play", False, True], out["offline"])
        self.assertEqual("Play|In Up Next|Download|More", out["buttons"])

    def test_phone(self):
        out = self.drive(402, 874)
        self.app(out)
        self.assertEqual(5, out["grid"])

    def test_ipad(self):
        out = self.drive(1194, 834)
        self.app(out)
        self.assertEqual(["Podcasts", 0], out["deepPick"])

    def test_browser(self):
        out = self.drive(1194, 834, bridge=False)
        self.common(out)
        self.assertTrue(out["dims"])
        self.assertFalse(out["plays"] or out["bar"])
        self.assertEqual("In Up Next|More", out["buttons"])


if __name__ == "__main__":
    unittest.main()
