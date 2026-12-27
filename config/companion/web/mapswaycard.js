// The open route's card in the Maps view (#6114), as the desktop's sidebar has one (RoutePane.qml, RouteFolds.qml): how long and how far, its places,
// how it is gone, the ways found and what is on the picked one. Markup only: mapswayview.js hears the taps.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { data } from "./mapsdata.js";
import { WEB_STOPS, directionsHtml } from "./mapsdirections.js";
import { kindsHtml } from "./mapssuggestcard.js";
import * as Stop from "./mapsstop.js";
import * as T from "./mapstraffic.js";
import * as W from "./mapsway.js";
import * as M from "./shared/MapMath.js";

const MODES = { car: ["car", "Car", "By car"], bike: ["bike", "Bike", "By bike"], foot: ["footprints", "Walk", "On foot"] };
const device = window.nightdrive?.device || "device";
export const far = metres => M.distance(metres, !!data.settings?.imperial);
export const long = M.duration;
const counted = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;

// A place's right end: what the car has left there, as RoutePlaces
function left(c, i, last) {
  if (!c || !i) return "";
  const v = c.at[i], stop = c.there?.[i], end = i === last;
  if (v === null) return `<em class="bad" aria-label="Requires charging to get here">${glyph("battery-warning")}</em>`;
  return `<em${W.low(v, end) ? ' class="low"' : ""}>${stop ? `${v} → ${stop.to} %` : `~${v} %`}</em>`;
}
function placesHtml(r, c) {
  const last = r.places.length - 1, way = r.routes[r.index], many = r.places.length > 2;
  return `<div class="mw-places">${r.places.map((p, i) => {
    const its = Stop.is(i), part = many && i ? way?.parts[i - 1] : null;
    const under = [p?.charge && i && i < last && `Charge to ${Math.round(p.charge.to)} %`, p?.near?.name, part && `${long(part.seconds)}, ${far(part.metres)}`].filter(Boolean).join(" · ");
    return `<div class="mw-place" data-at="${i}"><button class="mw-go" data-way="${its ? "charger" : "place"}" data-i="${i}" aria-label="${i ? i === last ? "Destination" : `Stop ${W.Stops.letter(i)}` : "Start"}: ${esc(p?.name || "none")}. ${its ? "Its charging" : "Choose another"}">
      <b>${W.Stops.letter(i)}</b><span>${p ? esc(p.name) : i ? "Choose a destination" : "Choose a start"}${under ? `<small>${esc(under)}</small>` : ""}</span>${left(c, i, last)}</button>
      ${many ? `<button class="mw-x" data-way="drop" data-i="${i}" aria-label="Remove ${esc(p?.name || "")} from the route">${glyph("x")}</button><span class="mw-grip" aria-hidden="true">${glyph("grip-vertical")}</span>` : ""}</div>`;
  }).join("")}</div>`;
}
// A road's name needs no word before it
const via = w => !w.via ? "" : /^E?\s?\d/.test(w.via) ? `via ${w.via}` : w.via;
function wayHtml(w, what, i, on, time) {
  const c = W.charge(w), lacks = c && !W.lasts(c);
  return `<button class="mw-way${on ? " on" : ""}" data-way="${what}" data-i="${i}"${on === null ? "" : ` aria-pressed="${on}"`}><b>${esc(time)}</b><span>${esc([far(w.metres), via(w), w.toll && "toll", w.ferry && "ferry"].filter(Boolean).join(" · "))}</span>${
    lacks ? `<em class="bad" aria-label="Requires charging">${glyph("battery-warning")}</em>` : ""}</button>`;
}
const foldHtml = (id, open, icon, name, value) => `<button class="mw-fold" data-way="fold" data-id="${id}" aria-expanded="${open}">${glyph(icon)}<span>${esc(name)}</span>${value ? `<em>${esc(value)}</em>` : ""}${
  glyph(open ? "chevron-up" : "chevron-down", "mw-turn")}</button>`;
function othersHtml() {
  const o = W.others();
  if (!o) return "";
  const beside = s => Math.abs(s) < 30 ? "Same time" : `${s > 0 ? "+" : "−"}${long(Math.abs(s))}`;
  return foldHtml("ways", o.shown, "split", "Other ways", o.shown ? "without stops" : o.list.length || "") + (!o.shown ? "" : o.list.length
    ? o.list.map((x, i) => wayHtml(x.way, "other", i, null, beside(x.more))).join("") : `<p class="mw-said${o.trouble ? " bad" : ""}">${esc(o.trouble || "Finding other ways…")}</p>`);
}
// The electric car's charge, a line; when it isn't enough, how far it lasts: Charge proposes the stops (mapssuggest.js)
function chargeHtml(r, c) {
  if (!c) return "";
  const start = r.start ?? r.car.start, winter = r.winter ?? r.car.winter > 0, from = `from ${start} %${winter ? ", winter" : ""}`;
  if (W.lasts(c)) return `<p class="mw-line">${glyph("ev-charger")}<span>About ${c.at.at(-1)} % on arrival <small>${esc(from)}</small></span></p>`;
  return `<p class="mw-line bad">${glyph("battery-warning")}<span>Requires charging: ${c.out === null ? `about ${c.at.at(-1)} % on arrival` : `this charge lasts about ${esc(far(W.rough(c.out)))}`} <small>${esc(from)}</small></span></p>`;
}
function jamsHtml(open) {
  const j = W.jams();
  if (!j) return "";
  const said = j.trouble ? `<p class="mw-said">${esc(j.trouble)}</p>` : "";
  if (!j.items.length) return said;
  const first = T.kindOf(j.items[0]), rest = j.items.length - 1;
  return foldHtml("jams", open, first.glyph, `${first.label}${rest ? ` and ${rest} more` : ""}`, far(j.items[0].metres)) + (!open ? "" : j.items.map((i, n) => {
    const kind = T.kindOf(i);
    return `<button class="mw-jam ${esc(kind.tone)}" data-way="jam" data-i="${n}">${glyph(kind.glyph)}<span><b>${esc(kind.label)}</b><small${i.language ? ` lang="${esc(i.language)}"` : ""}>${esc(i.title)}</small></span><em>${esc(far(i.metres))}</em></button>`;
  }).join("")) + said;
}
function newsHtml() {
  const more = W.more();
  return more ? `<p class="mw-line warn">${glyph("clock")}<span>The way takes ${long(Math.abs(more))} ${more > 0 ? "more" : "less"} than when saved</span></p>` : "";
}
// The device found it, as the computer didn't answer: at the top, as what isn't there can't be missed
function awayHtml(r) {
  if (r.by !== "device") return "";
  const lacks = [r.mode === "car" && "accidents and road works", r.mode === "car" && data.settings?.car && "the charge left", r.pick && "the way you picked"].filter(Boolean);
  return `<p class="mw-line warn">${glyph("monitor-off")}<span>Your computer doesn't answer, so this ${esc(device)} found the way itself${
    lacks.length ? `, without ${lacks.join(", ").replace(/, ([^,]*)$/, " or $1")}` : ""}. <button data-way="again">Ask again</button></span></p>`;
}

// open: which of the folds is
export function cardHtml(open) {
  const r = W.now(), d = W.doc(), way = r.routes[r.index], c = W.charge(), stops = W.stops().length, whole = W.whole(), one = r.routes.length === 1;
  const told = way ? [far(way.metres), stops && counted(stops, "stop"), c?.charging && `${long(c.charging)} charging`].filter(Boolean).join(" · ") : r.trouble ? "" : r.busy ? "Finding a route…" : "";
  return `<div class="mv-grip"></div>
    <div class="mv-top"><button class="mw-head" data-way="head" aria-label="Show more or less of the route"><h3>${way ? esc(long(W.seconds(way))) : r.trouble ? "No route" : "Route"}<small>${esc(told)}</small></h3>
        <p>${glyph(MODES[r.mode][0])}${esc([d ? `${d.name}${W.altered() ? " · changed" : ""}` : MODES[r.mode][2], way && one && via(way)].filter(Boolean).join(" · "))}</p></button>
      <button class="af-tool" data-way="close" aria-label="Close the route">${glyph("x")}</button></div>
    <div class="mw-rest">
      ${r.trouble ? `<p class="mw-line bad">${glyph("info")}<span>${esc(r.trouble)} <button data-way="again">Try again</button></span></p>` : ""}${awayHtml(r)}
      ${whole ? `<div class="mv-acts">${directionsHtml({ places: r.places, mode: r.mode })}
        <button class="pill mv-which" data-way="save" aria-label="${d ? "Saved route: name, changes, remove" : "Save route"}">${glyph(d ? W.altered() ? "bookmark-plus" : "bookmark-check" : "bookmark")}</button></div>` : ""}
      ${placesHtml(r, c)}
      <div class="mw-tools"><button class="pill" data-way="add"${whole ? "" : " disabled"}>${glyph("plus")}<span>Add stop</span></button>
        <button class="pill mv-which" data-way="reverse" aria-label="Reverse route"${whole ? "" : " disabled"}>${glyph("arrow-up-down")}</button><span class="spacer"></span>
        <div class="mw-modes" role="group" aria-label="How you go">${W.MODES.map(m => `<button data-way="mode" data-mode="${m}" aria-label="${MODES[m][2]}" aria-pressed="${m === r.mode}">${glyph(MODES[m][0])}</button>`).join("")}</div></div>${way ? kindsHtml() : ""}
      ${one ? "" : r.routes.map((w, i) => wayHtml(w, "pick", i, i === r.index, long(W.seconds(w)))).join("")}
      ${way ? othersHtml() + newsHtml() + chargeHtml(r, c) + jamsHtml(open === "jams") : ""}
      ${whole ? `<p class="mv-source">Directions starts from where you are${stops ? " and goes by the stops" : ""}. Apple Maps and Google Maps find their own way there.${
        stops > WEB_STOPS ? ` In a browser, without its app, Google Maps may take only the first ${WEB_STOPS} stops.` : ""}</p>` : ""}
    </div>`;
}

// A place's own card: a route to it, or with one open, a stop there
export function placeActs(p) {
  const r = W.now();
  if (!r || !W.whole()) return `<button class="pill main" data-way="to">${glyph("route")}<span>Route</span></button>${directionsHtml(p, { quiet: true })}`;
  return `<button class="pill main" data-way="stop"${W.fits(p) ? "" : " disabled"}>${glyph("plus")}<span>Add stop</span></button>
    <button class="pill" data-way="to">${glyph("route")}<span>Route here</span></button>`;
}
