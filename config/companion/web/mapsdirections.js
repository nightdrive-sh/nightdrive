// Directions from the Maps view (#6020): the phone's own Apple Maps or Google Maps takes you there, as Maps has no guidance as you
// go. The first time it asks which; the choice is the device's, and the arrow beside Directions changes it. They are plain
// links the user taps, which the iOS app hands on and the phone opens in that app. Only the point goes in them: no name,
// so neither learns which place is Home. An open route (mapsway.js) goes with its stops, from where the phone is: with a start
// given they would only show the way, not guide. Apple tells no limit to the stops (iOS 18.4 on); Google takes nine, and three in a browser
// without its app. A route of Maps' has eight at most. Neither takes a way to keep to.
import { esc, sheet } from "./api.js";
import { glyph } from "./glyph.js";

const KEY = "nightdrive.maps.directions";
const at = p => `${p.lat.toFixed(6)},${p.lng.toFixed(6)}`;
export const WEB_STOPS = 3;
const MODES = { car: ["driving", "driving"], bike: ["cycling", "bicycling"], foot: ["walking", "walking"] };
const ends = r => ({ stops: r.places.slice(1, -1).map(at), to: at(r.places.at(-1)), mode: MODES[r.mode] || MODES.car });
function appleRoute(r) {
  const { stops, to, mode } = ends(r);
  return `https://maps.apple.com/directions?destination=${to}${stops.map(s => `&waypoint=${s}`).join("")}&mode=${mode[0]}`;
}
function googleRoute(r) {
  const { stops, to, mode } = ends(r);
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(to)}${stops.length ? `&waypoints=${encodeURIComponent(stops.join("|"))}` : ""}&travelmode=${mode[1]}`;
}
// p: a place, or a route
export const APPS = {
  apple: { name: "Apple Maps", url: p => p.places ? appleRoute(p) : `https://maps.apple.com/?daddr=${at(p)}` },
  google: { name: "Google Maps", url: p => p.places ? googleRoute(p) : `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(at(p))}` },
};
const chosen = () => { const k = localStorage.getItem(KEY); return Object.hasOwn(APPS, k || "") ? k : ""; };
const OUT = 'target="_blank" rel="noopener noreferrer"';

// quiet: beside a main button of the card's own
export function directionsHtml(p, { quiet = false } = {}) {
  const app = APPS[chosen()], inside = `${glyph("navigation")}<span>Directions</span>`, cls = quiet ? "pill" : "pill main";
  if (!app) return `<button class="${cls}" data-do="directions">${inside}</button>`;
  return `<a class="${cls}" href="${esc(app.url(p))}" ${OUT} aria-label="Directions in ${app.name}">${inside}</a>
    <button class="pill mv-which" data-do="directions" aria-label="Choose another app for directions">${glyph("chevron-down")}</button>`;
}

// then(): the choice was made, so the card's button is that one's
export function choose(p, then) {
  const now = chosen();
  const s = sheet(`<div class="row"><span class="sec">Directions in</span></div>
    ${Object.entries(APPS).map(([k, a]) => `<a class="pill mv-app${k === now ? " main" : ""}" data-app-key="${k}" href="${esc(a.url(p))}" ${OUT}><span>${a.name}</span>${
      k === now ? glyph("check") : ""}</a>`).join("")}`, { cls: "small" });
  s.el.addEventListener("click", e => {
    const k = e.target.closest("[data-app-key]")?.dataset.appKey;
    if (!k) return;
    try { localStorage.setItem(KEY, k); } catch { /* private: asked again */ }
    setTimeout(() => { s.close(); then(); }, 0);        // after the link's own tap has gone through
  });
}
