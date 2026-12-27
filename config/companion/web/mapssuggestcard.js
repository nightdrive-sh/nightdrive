// The buttons that suggest a stop on the open route, and the suggested stop's card (mapssuggest.js, #6115), as the window's tiles (SuggestTile.qml, ChargeTile.qml): how
// far on the way it is, what it takes more, whether it is open when one gets there, and with a charger the charge. The words are the window's
// own (shared/Suggest.js, Charge.js). Markup only: mapswayview.js hears the taps.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { data } from "./mapsdata.js";
import * as S from "./mapssuggest.js";
import * as W from "./mapsway.js";
import { hhmm } from "./region.js";
import * as M from "./shared/MapMath.js";

const [Rules, C] = await Promise.all([import("./shared/Suggest.js"), import("./shared/Charge.js")]).catch(() => []);
const imperial = () => !!data.settings?.imperial;
const far = metres => M.distance(metres, imperial());

export function kindsHtml() {
  const a = S.now(), all = S.kinds();
  if (!all.length) return "";
  const button = k => { const on = a.busy && a.kind === k; return `<button class="pill" data-idea="kind" data-id="${esc(k.id)}" aria-label="${on ? "Stop looking" : `Suggest a ${esc(k.one)} on the way`}">${
    glyph(on ? "loader-circle" : k.glyph, on ? "turn" : "")}<span>${esc(k.label)}</span></button>`; };
  const words = a.busy ? `Looking for a ${a.kind.one} on the way…` : a.trouble;
  const raise = a.raise ? `<p class="mw-line">${glyph("ev-charger")}<span>Enough with more charge at your stops: ${
    esc(a.plan.stops.map(s => `${s.name} to ${s.leave} %`).join(", "))}. <button data-idea="all">Update</button></span></p>` : "";
  return `<div class="ms-kinds" role="group" aria-label="Suggest a stop">${all.map(button).join("")}</div>${words ? `<p class="mw-said${a.busy ? "" : " bad"}" role="status">${esc(words)}</p>` : ""}${raise}`;
}

export const line = (text, cls = "") => text ? `<p class="ms-line ${cls}">${esc(text)}</p>` : "";
export const fact = (title, text, cls = "") => `<div><small>${title}</small><b class="${cls}">${esc(text)}</b></div>`;
// Change's, of a suggested stop or of a charger on the route (mapsstopcard.js)
export function rowsHtml(a) {
  if (!a.listed) return "";
  if (a.busy === "change") return '<p class="mw-said">Finding other chargers…</p>';
  if (!a.others.length) return `<p class="mw-said">${a.stops ? "No other chargers here get you there" : "No others found here"}</p>`;
  return `<div class="ms-others" role="group" aria-label="Instead of ${esc(a.place.name)}">${a.others.map((o, i) => `<button class="mw-jam" data-idea="pick" data-i="${i}">${
    glyph(a.kind.glyph, o.kw === undefined ? "" : `mn-${o.state}`)}<span><b>${esc(o.name)}</b><small>${
    esc(a.stops ? `${o.kw} kW · ${C.free(o)}` : Rules.note(o, hhmm))}</small></span><em>${esc(a.stops ? C.more(o.more) : Rules.detail(o))}</em></button>`).join("")}</div>`;
}
export function ideaHtml() {
  const a = S.now(), p = a.place, k = a.kind, power = p.kw !== undefined, many = a.stops?.length || 0, off = a.busy ? " disabled" : "";
  const under = (power ? [many > 1 ? `Stop ${a.stops.indexOf(p) + 1} of ${many}` : "", p.brief || (p.operators || []).join(", ")] : [p.kind, p.brief]).filter(t => t && t !== p.name).join(" · ");
  const facts = a.stops ? [fact("On arrival", `${p.arrive} %`, C.low(p.arrive, W.now().car.least_stop) ? "low" : ""), fact("Leaving", `${p.leave} %`), fact("Charging", `~${M.duration(p.seconds)}`), fact("Distance", far(p.metres))]
    : [fact("From the start", M.duration(p.arrive)), fact("Distance", far(p.metres)), fact("Extra time", a.busy === "pick" ? "…" : Rules.extra(p))];
  const turn = (what, d, icon, name) => `<button class="pill" data-idea="${what}"${a.busy || !S.beyond(d) ? " disabled" : ""}>${glyph(a.busy === what ? "loader-circle" : icon, a.busy === what ? "turn" : "")}<span>${name}</span></button>`;
  return `<div class="mv-grip"></div>
    <div class="mv-top"><div><h3>${esc(p.name)}</h3><p>${glyph(k.glyph)}${esc([k.label, under].filter(Boolean).join(" · "))}</p></div>
      <button class="af-tool" data-idea="details" aria-label="${power ? "Plugs, prices and opening hours" : "Opening hours, phone and website"}">${glyph("info")}</button>
      <button class="af-tool" data-idea="close" aria-label="Close the suggestion">${glyph("x")}</button></div>
    ${power ? line([C.said(p), p.price].filter(Boolean).join(" · "), `mn-${p.state}`) : line(Rules.hours(p, hhmm), p.open ? "mn-free" : "")}
    ${p.charge ? line(Rules.beside(p, k, imperial()), "said") : ""}${p.had === undefined ? "" : line(Rules.filled(p), "said")}
    <div class="ms-facts">${facts.join("")}</div>
    <div class="mv-acts ms-acts"><button class="pill main" data-idea="accept"${off}>${glyph(a.busy === "pick" ? "loader-circle" : "check", a.busy === "pick" ? "turn" : "")}<span>Accept</span></button>
      <button class="pill" data-idea="change" aria-expanded="${a.listed}"${off}>${glyph("arrow-left-right")}<span>Change</span></button></div>
    ${rowsHtml(a)}
    <div class="mv-acts ms-acts">${turn("earlier", -1, "arrow-left", "Earlier")}${turn("later", 1, "arrow-right", "Later")}</div>
    ${many > 1 ? `<button class="pill ms-all" data-idea="all"${off}>${glyph("plus")}<span>Accept all ${many} charging stops</span></button>` : ""}
    ${a.trouble ? line(a.trouble) : ""}`;
}
