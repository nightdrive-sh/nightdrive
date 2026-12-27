// The card of a charger the open route stops at (mapsstop.js, #6142), as the window's tile (ChargeTile.qml): how it is now, the charge on coming and leaving and the
// time it takes, another in its place, and off the route. Markup only: mapswayview.js hears the taps.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { data } from "./mapsdata.js";
import * as Stop from "./mapsstop.js";
import { fact, line, rowsHtml } from "./mapssuggestcard.js";
import * as W from "./mapsway.js";
import * as M from "./shared/MapMath.js";

const [Rules, C] = await Promise.all([import("./shared/Suggest.js"), import("./shared/Charge.js")]).catch(() => []);
const far = metres => M.distance(metres, !!data.settings?.imperial);
const known = (v, words) => v === null ? "–" : words(v);
const capital = t => t[0].toUpperCase() + t.slice(1);

export function stopHtml() {
  const a = Stop.now(), s = Stop.stop(), least = W.now().car?.least_stop, off = a.busy || !Stop.ready(), turns = !!a.busy || W.now().busy;
  const facts = [fact("On arrival", known(s.arrive, v => `${v} %`), s.arrive !== null && C.low(s.arrive, least) ? "low" : ""), fact("Leaving", `${s.leave} %`),
    fact("Charging", known(s.seconds, v => `~${M.duration(v)}`)), fact("Distance", known(s.metres, far))];
  return `<div class="mv-grip"></div>
    <div class="mv-top"><div><h3>${esc(s.name)}</h3><p>${glyph("ev-charger")}${esc([`Stop ${W.Stops.letter(a.i)}`, `${s.kw} kW`, s.brief].filter(t => t && t !== s.name).join(" · "))}</p></div>
      <button class="af-tool" data-idea="details" aria-label="Plugs, prices and opening hours">${glyph("info")}</button>
      <button class="af-tool" data-idea="close" aria-label="Back to the route">${glyph("x")}</button></div>
    ${line([C.said(s), s.price].filter(Boolean).join(" · "), `mn-${s.state}`)}
    ${s.near ? line(`${capital(Rules.named(s.near, s))}${s.near.metres === undefined ? "" : `, ${far(s.near.metres)} away`}`, "said") : ""}
    <div class="ms-facts">${facts.join("")}</div>
    <div class="mv-acts ms-acts"><button class="pill main" data-idea="change" aria-expanded="${a.listed}"${off ? " disabled" : ""}>${glyph(turns ? "loader-circle" : "arrow-left-right", turns ? "turn" : "")}<span>Change</span></button>
      <button class="pill" data-way="drop" data-i="${a.i}">${glyph("trash-2")}<span>Remove</span></button></div>
    ${rowsHtml({ ...a, others: a.others || [], stops: [], place: s, kind: { glyph: "ev-charger" } })}
    <div class="mv-acts ms-acts"><button class="pill" data-way="place" data-i="${a.i}">${glyph("search")}<span>Choose another place</span></button></div>`;
}
