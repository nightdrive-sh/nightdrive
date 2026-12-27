// The © button in the map's lower right corner in the Maps view, behind which is whose data shows (#6132), as the desktop's window has it
// (MapFoot.qml, which says whose terms these are): open at first without a tap, folded after five seconds or as the map is moved or tapped,
// and open again for a moment when a source not shown before comes.
import { glyph } from "./glyph.js";
import * as M from "./mapsmap.js";
import { creditHtml as charging } from "./mapscharging.js";
import * as MapMath from "./shared/MapMath.js";

const OPEN_MS = 5000;
const link = (url, text) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`;
// The link to fix the map is FOSSGIS's own wish
const ROUTE = `Route: ${link("https://github.com/valhalla/valhalla", "Valhalla")}, ${link("https://www.fossgis.de", "FOSSGIS")} · ${link("https://www.openstreetmap.org/fixthemap", "Fix the map")}`;

export const html = `<div class="mv-credit"><div class="mv-credits" id="mv-credits"><span class="mv-jams-credit" hidden></span><span class="mv-ev-credit" hidden>${charging}</span><span class="mv-way-credit" hidden>${ROUTE}</span>
  <span>© ${link("https://www.openstreetmap.org/copyright", "OpenStreetMap")} · ${link("https://openmaptiles.org", "OpenMapTiles")} · ${link("https://openfreemap.org", "OpenFreeMap")}</span></div>
  <button class="mv-copy" aria-label="Whose data the map shows" aria-controls="mv-credits">${glyph("copyright") || "©"}</button></div>`;

let el = null, body = null, open = false, clock = 0, drawn = false, sizes = null;
let at = null;                 // where the map was as it opened, or as the view's own move left it
let seen = new Set(), jams = "";

export function begin(given) {
  end();
  body = given;
  el = body.querySelector(".mv-credit");
  seen = new Set();
  jams = "";
  drawn = false;
  turn(true);
  at = null;                   // the map's view is still the last opening's
  el.querySelector(".mv-copy").addEventListener("click", () => { stop(); turn(!open); });
  document.addEventListener("click", away, true);
  sizes = new ResizeObserver(place);
  for (const e of [body, ...body.querySelectorAll(".mv-found, .mv-card, .mv-list")]) sizes.observe(e);
}
export function end() {
  if (!el) return;
  stop();
  document.removeEventListener("click", away, true);
  sizes.disconnect();
  el = body = null;
}

function stop() { clearTimeout(clock); clock = 0; }
// Not while the places' menu or drawer is over the map: it hasn't been seen yet
function fold() { stop(); clock = setTimeout(() => el.closest(".af-app.drawer") ? fold() : turn(false), OPEN_MS); }
function turn(on) {
  if (!on) stop();
  if (on) at = M.map.view;
  open = on;
  el.classList.toggle("open", on);
  el.querySelector(".mv-copy").setAttribute("aria-expanded", on);
}
// A tap elsewhere closes what the user opened. On the click, not the press: the search's rows move as it goes, and the tap would be another's
function away(e) { if (open && drawn && !clock && !el.contains(e.target)) turn(false); }

// How high the sheet at the map's foot is, which the button stands on
function place() {
  const high = s => body.querySelector(s).offsetHeight;
  body.style.setProperty("--sheet", `${high(".mv-card") || high(".mv-list")}px`);
  // A phone on its side, typing: no room for them beside the field unless asked for
  if (open && (clock || !drawn) && body.matches(".low:has(.mv-found:not([hidden]))")) turn(false);
}

// What the map tells (mapsmap.js)
export function heard(said) {
  if (!el) return;
  if (said.drawn && !drawn) { drawn = true; if (open) fold(); }
  if (said.asked || said.mark || said.charger || said.service || said.traffic || said.way !== undefined) turn(false);
  // Not every word of the user's hand is a move: a map made lower by the keyboard tells its view too
  if (said.view && (said.by || !at)) at = said.view;
  else if (said.view && open && !MapMath.same(at, said.view)) turn(false);
}

// Whose data shows now: ev and way whether the charging points and a route are on the map, traffic its sources' line, "" for none
export function draw({ ev, way, traffic }) {
  const row = (name, on) => { const e = el.querySelector(name); e.hidden = !on; return e; };
  row(".mv-ev-credit", ev);
  row(".mv-way-credit", way);
  const j = row(".mv-jams-credit", traffic);
  if (traffic !== jams) j.innerHTML = jams = traffic;
  const fresh = [...el.querySelectorAll(".mv-credits > :not([hidden]) a")].map(a => a.href).filter(h => !seen.has(h));
  const first = !seen.size;
  for (const h of fresh) seen.add(h);
  // One the user opened stays, without a clock; until the map is drawn it is open anyway
  if (fresh.length && !first && drawn && (!open || clock)) { turn(true); fold(); }
  place();
}
