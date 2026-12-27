// The routes saved in Maps on the computer (#6083), here to have in the car: its card has the places in their order, their letters are on
// the map, and Directions opens the route in Apple Maps or Google Maps with its stops (mapsdirections.js). They are made, changed and
// removed on the computer: the page finds no ways of its own.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { APPS, WEB_STOPS, directionsHtml } from "./mapsdirections.js";
import * as M from "./mapsmap.js";

const HOW = { car: ["car", "By car"], bike: ["bike", "By bike"], foot: ["footprints", "On foot"] };
const letter = i => String.fromCharCode(65 + i);
const stops = r => r.places.length - 2;
const many = r => stops(r) ? `${stops(r)} stop${stops(r) > 1 ? "s" : ""}` : "";

export const rowOf = r => ({ name: r.name, glyph: "route", kind: "Saved route", brief: many(r) });
export function cardHtml(r) {
  const [icon, how] = HOW[r.mode] || HOW.car, last = r.places.length - 1;
  const does = p => p.charge ? `Charge to ${Math.round(p.charge.to)} %${p.near ? `, ${p.near.name} beside it` : ""}` : "";
  return `<div class="mv-grip"></div>
    <div class="mv-top"><div><h3>${esc(r.name)}</h3><p>${glyph(icon)}${esc([how, many(r)].filter(Boolean).join(" · "))}</p></div>
      <button class="af-tool" data-do="close" aria-label="Close">${glyph("x")}</button></div>
    <div class="mv-acts">${directionsHtml(r)}</div>
    <p class="mv-source">From where you are, by the stops. ${APPS.google.name} and ${APPS.apple.name} find their own way between them, not the one picked in Maps.${
      stops(r) > WEB_STOPS ? ` In a browser, without its app, Google Maps may take only the first ${WEB_STOPS} stops.` : ""}</p>
    <ol class="mv-stops">${r.places.map((p, i) => `<li><b>${letter(i)}</b><span>${esc(p.name)}${
      does(p) && i && i < last ? `<small>${esc(does(p))}</small>` : ""}</span></li>`).join("")}</ol>`;
}

// Its places on the map, one mark for those at one point (Stops.js marks); null takes them away
let pushed = "";
export function draw(r) {
  const key = r ? JSON.stringify(r.places.map(p => [p.lat, p.lng])) : "";
  if (key === pushed) return;
  pushed = key;
  const out = [];
  for (const [i, p] of (r?.places || []).entries()) {
    const there = out.find(m => m.lat.toFixed(5) === p.lat.toFixed(5) && m.lng.toFixed(5) === p.lng.toFixed(5));
    if (there) there.letter += `, ${letter(i)}`; else out.push({ lat: p.lat, lng: p.lng, letter: letter(i), end: i > 0 && i === r.places.length - 1 });
  }
  M.layer("ends", r ? out : null);
}
export const forget = () => { pushed = ""; };           // the map was made anew
export const box = r => { const x = r.places.map(p => p.lng), y = r.places.map(p => p.lat); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]; };
