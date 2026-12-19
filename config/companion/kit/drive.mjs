// The web side of the kit's comparison page (compare.py): Companion's demo page in a headless Chromium, driven
// through its DevTools protocol. Over the page, once its modules are loaded, the web twins draw specimen.json's
// content (appframe.js's frame, its head, app.css's pills, floatsearch.js's field), and each part is saved as
// OUT/web-<part>.png, the whole as web-frame.png: the same parts and names as Specimen.qml's.
// argv: the page's port, DevTools' port, OUT, width, height, specimen.json's path
import { readFileSync, writeFileSync } from "node:fs";

const [, , PORT, CDP, OUT, W, H, DATA] = process.argv;
const SCALE = 2;              // as compare.py's QT_SCALE_FACTOR, so both sides have the same pixels
const MOBILE_MAX = 1024;      // a phone's and a tablet's width: the page as a touch screen has it

let list = [];
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch { }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools"); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => {
  const r = await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails));
  return r.result?.result?.value;
};
const until = async (e, ms = 10000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };

await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: SCALE, mobile: +W <= MOBILE_MAX });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
if (!await until(`!!document.querySelector(".top") && document.fonts.status === "loaded"`)) { console.error("the page didn't load"); process.exit(2); }
await sleep(800);

// The specimen over the page, in the page's own column (body's padding: the safe area's)
const data = JSON.parse(readFileSync(DATA, "utf8"));
await ev(`(async () => {
  const d = ${JSON.stringify(data)};
  const { frameHtml, frame, setHead } = await import("/appframe.js");
  const { searchHtml } = await import("/floatsearch.js");
  const { glyph } = await import("/glyph.js");
  const { esc } = await import("/api.js");
  const row = r => '<button class="af-row' + (r.selected ? ' on' : '') + '">' + glyph(r.glyph) + '<span>' + esc(r.label) +
    '</span><b>' + esc(r.count || "") + '</b></button>';
  const pill = b => '<button class="pill' + (b.strong ? ' main' : '') + (b.quiet ? ' quiet' : '') + '">' + glyph(b.glyph) +
    '<span>' + esc(b.label) + '</span></button>';
  const box = document.createElement("div");
  box.id = "kit-spec";
  box.style.cssText = "position:fixed;inset:0;z-index:9999;background:var(--bg);display:flex;flex-direction:column;" +
    "padding:max(16px, env(safe-area-inset-top)) 16px 16px";
  const a = d.head.action;
  box.innerHTML = frameHtml({ title: d.title, label: d.title,
    actions: '<button class="pill main af-add">' + glyph(a.glyph) + '<span>' + esc(a.label) + '</span></button>',
    body: '<div class="af-list" style="display:flex;flex-direction:column;gap:18px;padding-top:8px">' +
      '<div id="kit-buttons" style="display:flex;gap:8px;flex-wrap:wrap;align-self:flex-start;white-space:nowrap">' + d.buttons.map(pill).join("") + '</div>' +
      '<div class="af-float" style="height:90px">' + searchHtml({ placeholder: d.search, label: d.search }) + '</div></div>' });
  document.body.append(box);
  const root = box.querySelector(".af-app");
  root.querySelector(".af-rows").innerHTML = d.rows.map(row).join("") + '<div class="af-sec">' + esc(d.section) + '</div>' +
    d.tags.map(row).join("");
  setHead(root, esc(d.head.title), esc(d.head.subtitle));
  frame(root);
})()`);
await sleep(600);

async function shot(name, sel) {
  const r = await ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null;
    const b = e.getBoundingClientRect(); return b.width && b.height && b.right > 0 && b.left < innerWidth ?
      { x: Math.max(0, b.left), y: Math.max(0, b.top), width: Math.min(b.right, innerWidth) - Math.max(0, b.left),
        height: Math.min(b.bottom, innerHeight) - Math.max(0, b.top) } : null; })()`);
  if (!r) return false;
  const p = await cmd("Page.captureScreenshot", { format: "png", clip: { ...r, scale: 1 } });
  writeFileSync(`${OUT}/web-${name}.png`, Buffer.from(p.result.data, "base64"));
  return true;
}

const seen = {};
seen.frame = await shot("frame", "#kit-spec");
for (const [name, sel] of [["head", "#kit-spec .af-head"], ["buttons", "#kit-buttons"], ["search", "#kit-spec .af-find"]]) seen[name] = await shot(name, sel);
// Narrow, the sidebar is a drawer: open for its own picture
await ev(`(() => { const a = document.querySelector("#kit-spec .af-app"); if (a.classList.contains("narrow")) a.classList.add("still", "drawer"); })()`);
await sleep(100);
seen.sidebar = await shot("sidebar", "#kit-spec .af-side");
seen.narrow = await ev(`document.querySelector("#kit-spec .af-app").classList.contains("narrow")`);
console.log(JSON.stringify(seen));
process.exit(0);
