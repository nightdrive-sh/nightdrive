// Directions from the Maps view (#6020): the phone's own Apple Maps or Google Maps takes you there, as Maps has no guidance as you
// go. The first time it asks which; the choice is the device's, and the arrow beside Directions changes it. They are plain
// links the user taps, which the iOS app hands on and the phone opens in that app. Only the point goes in them: no name,
// so neither learns which place is Home.
import { sheet } from "./api.js";
import { glyph } from "./glyph.js";

const KEY = "nightdrive.maps.directions";
const at = p => `${p.lat.toFixed(6)},${p.lng.toFixed(6)}`;
export const APPS = {
  apple: { name: "Apple Maps", url: p => `https://maps.apple.com/?daddr=${at(p)}` },
  google: { name: "Google Maps", url: p => `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(at(p))}` },
};
const chosen = () => { const k = localStorage.getItem(KEY); return Object.hasOwn(APPS, k || "") ? k : ""; };
const OUT = 'target="_blank" rel="noopener noreferrer"';

export function directionsHtml(p) {
  const app = APPS[chosen()], inside = `${glyph("route")}<span>Directions</span>`;
  if (!app) return `<button class="pill main" data-do="directions">${inside}</button>`;
  return `<a class="pill main" href="${app.url(p)}" ${OUT} aria-label="Directions in ${app.name}">${inside}</a>
    <button class="pill mv-which" data-do="directions" aria-label="Choose another app for directions">${glyph("chevron-down")}</button>`;
}

// then(): the choice was made, so the card's button is that one's
export function choose(p, then) {
  const now = chosen();
  const s = sheet(`<div class="row"><span class="sec">Directions in</span></div>
    ${Object.entries(APPS).map(([k, a]) => `<a class="pill mv-app${k === now ? " main" : ""}" data-app-key="${k}" href="${a.url(p)}" ${OUT}><span>${a.name}</span>${
      k === now ? glyph("check") : ""}</a>`).join("")}`, { cls: "small" });
  s.el.addEventListener("click", e => {
    const k = e.target.closest("[data-app-key]")?.dataset.appKey;
    if (!k) return;
    try { localStorage.setItem(KEY, k); } catch { /* private: asked again */ }
    setTimeout(() => { s.close(); then(); }, 0);        // after the link's own tap has gone through
  });
}
