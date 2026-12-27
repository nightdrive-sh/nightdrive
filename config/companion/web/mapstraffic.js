// The traffic's disturbances in the Maps view (#6064), as the desktop's Traffic.qml and TrafficTile.qml: accidents, road works and closed roads
// as marks on the map, and what each is in a card. They come from the computer (GET /api/maps/traffic, lib/mapsview.py), which knows the countries' sources;
// here only what it makes of them is known: the kinds, whose the data is and where there is any come with the answer. Asked for while Maps is
// open and the page in sight; with the computer off the last ones show for half an hour, those over by then left out.
import { esc, store, timeout } from "./api.js";
import { glyph, glyphText } from "./glyph.js";
import { clock } from "./region.js";
import * as M from "./mapsmap.js";
import * as Info from "./shared/TrafficInfo.js";

const OFF = "nightdrive.maps.traffic", EVERY_MS = 120000, OLD_MS = 1800000, GET_MS = 45000;
let shows = localStorage.getItem(OFF) !== "off";
let host = null;               // { render, size, trouble(words) } while Maps is open
let known = null, asked = null, stamp = "", came = 0;       // the answer, the box it is of, and when it came
let tried = 0, busy = false, timer = 0, tells = false, told = "", pushed = {};

const fresh = () => !!known && Date.now() - came < OLD_MS;
export const on = () => shows && fresh();
const box = () => { const { wide, high } = host.size(); return Info.box(M.map.view, wide, high); };

async function read() {
  if (!host || !shows || busy || !M.map.view) return;
  const mine = host, b = box();
  busy = true;
  tried = Date.now();
  let words = "", got = null;
  try {
    const r = await fetch(`/api/maps/traffic?box=${b.map(v => v.toFixed(2)).join(",")}${known ? `&seen=${stamp}` : ""}`, { signal: timeout(GET_MS) });
    const said = await r.json();
    if (!r.ok) throw new Error(said.error);
    got = said;
    if (!got.same) { known = got; stamp = got.stamp; }
    asked = b;
    came = Date.now();
    words = Info.troubles(known.sources);
  } catch { words = store.online ? "Traffic information didn't load" : "Traffic information needs the computer, which isn't on"; }
  busy = false;
  if (mine !== host) return read();           // opened again meanwhile
  if (!shows) return;
  // A service that doesn't answer is told of once; without the computer the map works as before, and says so when the button is pressed
  if (tells) words ||= Info.abroad(known, M.map.view, mine.size().wide, mine.size().high);
  if (words && (tells || got && words !== told)) mine.trouble(words);
  told = words;
  tells = false;
  mine.render();
}
const due = () => { if (host && document.visibilityState === "visible" && Date.now() - tried > EVERY_MS - 1000) read(); };
document.addEventListener("visibilitychange", due);

export function begin(given) {
  host = given;
  pushed = {};
  told = "";
  clearInterval(timer);
  timer = setInterval(due, EVERY_MS);
  read();
}
export function close() { host = null; clearInterval(timer); }
export function forget() { pushed = {}; }            // the map was made anew
export function again() { read(); }
// The map rests somewhere
export function looked() { if (host && shows && !busy && M.map.view && Info.beyond(known, asked, box())) read(); }
export function toggle() {
  if (shows && !fresh()) { tells = true; return read(); }          // they didn't come: tried again, not hidden
  shows = !shows;
  try { localStorage.setItem(OFF, shows ? "" : "off"); } catch { /* private */ }
  tells = shows;
  host.render();
  read();
}

// Those on an open route (mapsway.js), whose answer has them too: they open where the map's own are hidden, or not known
let lent = null;
export function lend(given) { lent = given; }

const items = () => on() ? Info.current(known.items, came, Date.now()) : [];
export const find = id => items().find(i => i.id === id) || lent?.items.find(i => i.id === id) || null;
const kindsOf = () => [...(known?.kinds || []), ...(lent?.kinds || [])], sourceOf = i => [...(known?.sources || []), ...(lent?.sources || [])].find(s => s.id === i.source);
export const kindOf = i => kindsOf().find(k => k.id === i.kind) || { label: "", glyph: "info", tone: "quiet" };
const markOf = i => ({ id: i.id, kind: i.kind, at: i.at, lines: i.lines });
function push(name, given, key) {
  if (pushed[name] === key) return;
  pushed[name] = key;
  M.layer(name, given);
}
// To the map; → the open one as it is now, null when it is over
export function draw(open) {
  const all = items(), one = open && find(open.id);
  push("traffic", all.length ? { kinds: Object.fromEntries(known.kinds.map(k => [k.id, { glyph: glyphText(k.glyph), tone: k.tone }])), marks: all.map(markOf) } : null, all.length ? `${stamp} ${all.length}` : "");
  push("incident", one && markOf(one), one ? `${stamp} ${one.id}` : "");
  return one;
}

const link = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>`;
const credit = s => `${link(s.credit.url, s.credit.text)}, ${link(s.credit.licence_url, s.credit.licence)}`;
export const creditHtml = () => { const of = host && M.map.view && items().length ? Info.inBox(known.sources, box()) : []; return of.length ? `Traffic: ${of.map(credit).join(" · ")}` : ""; };

const form = { time: clock, day: (d, year) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(year && { year: "numeric" }) }) };
const fact = (g, html) => html ? `<div class="mv-fact">${glyph(g)}<span>${html}</span></div>` : "";
export function cardHtml(i) {
  const kind = kindOf(i), source = sourceOf(i), lang = i.language ? ` lang="${esc(i.language)}"` : "";
  return `<div class="mv-grip"></div>
    <div class="mv-top"><div><h3${lang}>${esc(i.title)}</h3><p class="mv-kind ${esc(kind.tone)}">${glyph(kind.glyph)}${esc(kind.label)}</p></div>
      <button class="af-tool" data-do="close" aria-label="Close">${glyph("x")}</button></div>
    <div class="mv-facts">
      ${fact("clock", esc(Info.whole(i, new Date(), form)))}${fact("gauge", esc(Info.severity(i)))}
      ${i.details ? `<div class="mv-fact">${glyph("info")}<span${lang}>${esc(i.details)}</span></div>` : ""}
      ${source ? `<p class="mv-source">Source: ${credit(source)}${i.link ? ` · ${link(i.link, "More")}` : ""}</p>` : ""}
    </div>`;
}
