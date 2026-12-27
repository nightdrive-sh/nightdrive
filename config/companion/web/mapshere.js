// Where this device is, in the Maps view (#6022), as the desktop's Here.qml: read once for each press of its button, never
// followed, and gone from the map in ten minutes, or when the view closes. Only Nightdrive's iOS app tells it (bridge 9's
// `here`, protocol.md › The app): a browser and an older app have no button.
// It stays in the page: never kept, nor sent to the computer, the Hub or a map service as such. A search near it asks for the
// map around it, as anywhere else.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { data } from "./mapsdata.js";
import * as M from "./mapsmap.js";
import { offset } from "./shared/MapMath.js";

const app = window.nightdrive?.version >= 9 ? window.nightdrive.here || null : null;
const STAYS_MS = 10 * 60000;
const DOT_PX = 24;              // a finger on the dot
const ROUGH = 1000;             // m, the desktop's (lib/here.py): past it an area, without a dot, and nothing is near from it
const DENIED = "Nightdrive isn't allowed to see your location. In iOS's Settings, choose Location › While Using the App.";
const OFF = `Location Services are off on this ${window.nightdrive?.device || "device"}. Turn them on in iOS's Settings › Privacy & Security › Location Services.`;
const FAILED = "Your location wasn't found. Try again in a moment.";

let spot = null;                // { lng, lat, accuracy (m), rough, name: "", key: "" }, as the map's `maps.here` takes it
let said = null;                // { words, settings: whether iOS's Settings help }
let busy = false, turn = 0, readAt = 0, timer = 0, drawn, render = () => {};

export const can = !!app;
export const here = () => spot;
export const looking = () => busy;
// Whether a tap on the map, { lng, lat, zoom }, is on the dot
export function under(at) {
  return !!spot && !spot.rough && near(at, spot);
}
export function near(at, p) {
  const o = offset(at, p.lng, p.lat);
  return Math.hypot(o.x, o.y) < DOT_PX;
}

const about = metres => data.settings?.imperial ? Math.ceil(metres / 1609.344) + " miles" : Math.ceil(metres / 1000) + " km";

// host: { render, found(spot): to be gone to, failed(words), when who asked is a route }
export async function find(host) {
  clear();
  const mine = ++turn;
  render = host.render;
  busy = true;
  render();
  let a = null;
  try { a = await app.ask(); } catch { /* said below */ }
  if (mine !== turn) return;
  busy = false;
  readAt = Date.now();
  timer = setInterval(late, 30000);
  if ([a?.lat, a?.lon, a?.accuracy].every(Number.isFinite)) {
    const rough = a.accuracy > ROUGH;
    spot = { lng: a.lon, lat: a.lat, accuracy: a.accuracy, rough, name: "", key: "" };
    if (rough) said = { words: `Approximate location: somewhere in the circle, within ${about(a.accuracy)}.${
      a.precise === false ? " Precise Location is off for Nightdrive in iOS's Settings." : ""}`, settings: a.precise === false };
    host.found(spot);
  } else {
    said = a?.error === "denied" ? { words: DENIED, settings: true } : { words: a?.error === "off" ? OFF : FAILED, settings: false };
    host.failed?.(said.words);
  }
  render();
}
export function clear() {
  turn++;
  clearInterval(timer);
  spot = said = null;
  busy = false;
  draw();
}
// By the clock, as a timer stands still while the app is in the background
function late() { if ((spot || said) && Date.now() - readAt > STAYS_MS) { clear(); render(); } }
document.addEventListener("visibilitychange", late);

// The map's part; forget: the map was made anew
export function draw() { if (drawn !== spot) { drawn = spot; M.layer("here", spot); } }
export function forget() { drawn = undefined; }

// What there is to say of it, on a card over the map
export const html = () => !said ? "" : `<p>${esc(said.words)}</p><button class="af-tool" data-here="close" aria-label="Close">${glyph("x")}</button>${
  said.settings ? `<button class="pill" data-here="settings">${glyph("settings")}<span>Open Settings</span></button>` : ""}`;
export function click(what) {
  if (what === "settings") app.settings();
  if (what === "close") { said = null; render(); }
}
