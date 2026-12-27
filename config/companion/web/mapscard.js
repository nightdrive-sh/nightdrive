// A place's card in the Maps view (#6020), as the desktop's PlaceCard.qml: its name and kind, what OpenStreetMap knows of it (hours, phone,
// website …), only what it has, and its buttons. Markup only: maps.js hears the taps.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { hhmm } from "./region.js";
import * as H from "./shared/Hours.js";

const time = t => hhmm(t === "24:00" ? "00:00" : t);
function dayWords(spans) {
  if (!spans.length) return "Closed";
  return spans.map(s => s[0] === "00:00" && s[1] === "24:00" ? "Open 24 hours" : s.map(time).join(" – ")).join(", ");
}
export function hoursHtml(h, open) {
  if (!h) return "";
  const cls = h.now ? h.now.open ? " ok" : " shut" : "", words = `<b class="mv-now${cls}">${esc(H.words(h, time))}</b>`;
  if (!h.week) return `<div class="mv-fact">${glyph("clock")}<span>${words}</span></div>`;
  return `<button class="mv-fact" data-do="hours" aria-expanded="${open}">${glyph("clock")}<span>${words}</span>${glyph(open ? "chevron-up" : "chevron-down", "mv-fold")}</button>
    ${open ? `<div class="mv-week">${h.week.map((d, i) => `<span${i ? "" : ' class="today"'}>${d.day}</span><span${i ? "" : ' class="today"'}>${esc(dayWords(d.spans))}</span>`).join("")}
      ${h.holiday && h.now ? "<em>Holiday hours may differ.</em>" : ""}</div>` : ""}`;
}
const fact = (g, text) => text ? `<div class="mv-fact">${glyph(g)}<span>${esc(text)}</span></div>` : "";
// A link the user taps, which the app hands to the phone, the mail or the browser
const link = (g, text, to, more = "") => text ? `<a class="mv-fact" href="${esc(to)}"${more}>${glyph(g)}<span>${esc(text)}</span></a>` : "";
const OUT = ' target="_blank" rel="noopener noreferrer"';
const WHEEL = { yes: "Wheelchair accessible", limited: "Partly wheelchair accessible", no: "Not wheelchair accessible" };

// What the card shows of a found place that is saved: its own name, and then the whole address, as the found one leaves out what its
// name says
export const titled = (p, mine) => !mine || mine.name === p.name ? p : { ...p, name: mine.name, address: p.full?.length ? p.full : p.address };
export const addressOf = p => (p.full?.length ? p.full : p.address || []).join(", ") || `${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`;

// mine: the saved one or the Location it is, or null; state: { busy, trouble, hours (the week shows) }; extra: more of its facts, acts: its first
// buttons (mapswayview.js placeActs), both as HTML
export function cardHtml(found, mine, { busy, trouble, hours }, extra = "", acts = "") {
  const p = titled(found, mine), d = found.details || {}, saved = !!mine?.saved, home = !saved && !!mine?.which;
  const kind = [saved && "Favourite", p.kind || (busy ? "Loading…" : ""), d.cuisine].filter(Boolean).join(" · ");
  const site = d.website || "";
  const edit = home ? ["address", "pencil", "Change address"] : saved ? ["edit", "pencil", "Edit"] : ["edit", "star", "Save"];
  // A point tapped, not known yet what it is: saved now, it would stay without its kind and address
  const wait = busy && !mine && !p.kind && !(p.address || []).length;
  return `<div class="mv-grip"></div>
    <div class="mv-top"><div><h3>${esc(p.name)}</h3><p>${saved ? glyph("star") : ""}${esc(kind)}</p></div>
      <button class="af-tool" data-do="close" aria-label="Close">${glyph("x")}</button></div>
    <div class="mv-acts">${acts}
      <button class="pill mv-which" data-do="${edit[0]}" aria-label="${edit[2]}"${wait ? " disabled" : ""}>${glyph(edit[1])}<span>${edit[2]}</span></button></div>
    <div class="mv-facts">
      ${trouble ? `<p class="mv-trouble">${esc(trouble)}</p>` : ""}
      ${fact("pencil-line", saved ? mine.note : "")}
      ${extra}${hoursHtml(d.hours, hours)}
      <button class="mv-fact" data-do="copy" aria-label="Copy the address">${glyph("map-pin")}<span>${esc((p.address || []).join(", ") || addressOf(p))}</span>${glyph("copy", "mv-fold")}</button>
      ${(d.phones || []).map(n => link("phone", n, "tel:" + n.replace(/[^\d+*#]/g, ""))).join("")}
      ${link("globe", site.replace(/^https?:\/\/(www\.)?/i, "").replace(/[/?#].*$/, ""), site, OUT)}
      ${link("mail", d.email, "mailto:" + d.email)}
      ${fact("accessibility", WHEEL[d.wheelchair])}${fact("wifi", d.wifi ? "Wi-Fi" : "")}${fact("info", d.description)}
      ${home ? `<button class="mv-fact mv-remove" data-do="noaddress">${glyph("trash-2")}<span>Remove the address</span></button>` : ""}
    </div>`;
}
