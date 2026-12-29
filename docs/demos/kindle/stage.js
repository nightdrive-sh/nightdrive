// The frame round the Kindle's page: the switches and notes, the size, and e-ink's flash. The page in the frame has its
// own state and tells of it after each drawing; they talk by messages, as two files from file:// can't reach each other.
"use strict";
const $ = id => document.getElementById(id);
const q = new URLSearchParams(location.search);
const WAYS = {
  a: ["Front page", "suggested", `<p>The start answers “what now” in one look: the clock, the weather, the next event, the house, the top story and what plays. <b>Each thing is the door to its own view</b>, so the eye and the finger go to the same place. The five words at the foot are the same in every view, a tap from any to any.</p>
    <p><b>Why this one:</b> it gives most for one look, and a device picked up now and then is mostly one look. Lists keep the page's full width, and the foot is only words, so nothing there has to be redrawn when a number changes.</p>
    <p><b>Its price:</b> the fullest page of the three, too small to read from across the room.</p>`],
  b: ["Thumb index", "", `<p>The start is a clock for the shelf, readable from across the room. The views are <b>tabs down the right edge</b>, where the thumb of the right hand already is, each with one number.</p>
    <p><b>Its price:</b> the tabs take 15 % of every page's width, serve the left hand badly, and are redrawn when a number changes. Best if it mostly stands on a shelf; its clock could be a's sleeping page.</p>`],
  c: ["Always on top", "", `<p>No start to go back to: the clock, the weather and four cards stay at the top, <b>and only the part under them changes</b>. It opens on Today.</p>
    <p><b>Its price:</b> almost a quarter of the screen repeats itself. Home needs two pages, Reader has four stories a page in place of five, and the cover is smaller.</p>`],
};
const VIEWS = [["start", "Now"], ["home", "Home"], ["reader", "Reader"], ["deck", "Deck"], ["today", "Today"]];
const STATES = [["ok", "As usual"], ["offline", "No connection"], ["quiet", "Nothing plays"]];
const FULL_EVERY = 6;       // a page turn flashes this seldom, as a Kindle's own; another view always does
let now = { way: "a", view: "start", state: "ok" };
let real = q.has("real"), flash = true, turns = 0, last = "";
// The screen's own pixels to an inch; a MacBook Pro's until it is fitted
let ppi = +q.get("ppi") || +localStorage.getItem("kindle-ppi") || 254;

function size() {
  const fit = Math.min((innerHeight - 40) / 1996, ($("left").clientWidth - 40) / 1382);
  // Real: 300 of the Kindle's pixels are an inch, and an inch here is ppi / devicePixelRatio
  document.documentElement.style.setProperty("--k", real ? ppi / devicePixelRatio / 300 : fit);
  document.body.classList.toggle("real", real);
  $("ppi").textContent = `${ppi} ppi`;
}

const buttons = (list, key, on) => list.map(([v, name]) => `<button data-${key}="${v}" class="${v === on ? "on" : ""}">${name}</button>`).join("");
function notes() {
  $("notes").innerHTML = `<h2>Nightdrive on a Kindle</h2><p>Paperwhite 3: 6″, 1072 × 1448, 16 greys. Tap the screen itself; the edges turn pages.</p>
    <h3>The start and the way to move</h3><div class="row ways">${Object.entries(WAYS).map(([k, [name, tag]]) =>
      `<button data-way="${k}" class="${k === now.way ? "on" : ""}">${k.toUpperCase()} · ${name}<em>${tag}</em></button>`).join("")}</div>
    <div style="margin-top:12px">${WAYS[now.way][2]}</div>
    <h3>View</h3><div class="row">${buttons(VIEWS.filter(([v]) => now.way !== "c" || v !== "start"), "view", now.view)}</div>
    <h3>State</h3><div class="row">${buttons(STATES, "state", now.state)}</div>
    <h3>Size</h3><div class="row">${buttons([["fit", "Large"], ["real", "Real size"]], "size", real ? "real" : "fit")}</div>
    <h3>E-ink</h3><div class="row"><button data-flash class="${flash ? "on" : ""}">Flash as it redraws</button></div>
    <p id="last" style="margin-top:8px">${last}</p>`;
}

const wait = ms => new Promise(r => setTimeout(r, ms));
async function redraw() {
  const f = $("flash");
  f.className = "black"; await wait(140);
  f.className = "white"; await wait(110);
  f.className = "";
}
const send = set => $("device").contentWindow.postMessage({ set }, "*");
const say = { view: "Drew the whole screen, with a flash", page: "Drew the whole screen, no flash" };

addEventListener("message", e => {
  if (e.source !== $("device").contentWindow) return;
  if (e.data.key) return key(e.data.key);
  if (!e.data.kindle) return;
  const { kindle: kind, share, ...state } = e.data;
  const full = kind === "view" || (kind === "page" && ++turns % FULL_EVERY === 0);
  last = kind === "part" ? `Drew ${Math.max(1, Math.round(share * 100))} % of the screen, no flash` : say[full ? "view" : "page"];
  now = state;
  if (full && flash && !q.has("still")) redraw();
  notes();
});

function key(k) {
  k = k.toLowerCase();
  if (WAYS[k]) send({ way: k });
  else if (VIEWS[k - 1]) send({ view: VIEWS[k - 1][0] });
  else if (k === "arrowleft" || k === "arrowright") send({ turn: k === "arrowleft" ? -1 : 1 });
  else if (k === "s") send({ state: STATES[(STATES.findIndex(([v]) => v === now.state) + 1) % STATES.length][0] });
  else if (k === "r") { real = !real; size(); notes(); }
  else if (k === "f") { flash = !flash; notes(); }
  else if (k === "n") { $("notes").hidden = !$("notes").hidden; size(); }
}
addEventListener("keydown", e => { if (!e.metaKey && !e.ctrlKey && !e.altKey) key(e.key); });
addEventListener("click", e => {
  const d = e.target.closest("button")?.dataset;
  if (!d) return;
  if (d.way) send({ way: d.way });
  else if (d.view) send({ view: d.view });
  else if (d.state) send({ state: d.state });
  else if (d.size) { real = d.size === "real"; size(); notes(); }
  else if (d.ppi) { ppi += +d.ppi; localStorage.setItem("kindle-ppi", ppi); size(); }
  else if ("flash" in d) { flash = !flash; notes(); }
});
addEventListener("resize", size);

if (q.get("notes") === "off") $("notes").hidden = true;
size();
notes();
$("device").src = "device/index.html" + location.search;
