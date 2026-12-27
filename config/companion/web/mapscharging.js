// The charging points in the Maps view (#6021), as the desktop's Chargers.qml, ChargerFilter.qml and ChargerFacts.qml: those
// on the map while they are on, which of them show, and the picked one's card. Read again each minute while they show and
// the page is in sight: only what has changed is fetched (mapsafirnet.js). mapsnear.js has their list, maps.js the taps.
import { esc, sheet } from "./api.js";
import { glyph } from "./glyph.js";
import { COUNTRY, OUTLINE } from "./mapsafir.js";
import { charging, keptPoints } from "./mapsafirnet.js";
import { hoursHtml } from "./mapscard.js";
import { card, fit, KIND, layer, mark, named, PLUGS, POWERS, priced, siteAt, within } from "./mapschargers.js";
import { data } from "./mapsdata.js";
import { words, zonesNow } from "./mapsfind.js";
import * as G from "./shared/MapMath.js";

const KEEP = "nightdrive.maps.charging", EVERY_MS = 60000, SLOW_MS = 1000;
const OSM_KIND = "Charging station";        // the search's own, from OpenStreetMap: a site's mark is its too
export const points = { net: null, trouble: "", slow: false };
let tell = () => {}, wanted = false, asked = 0, timer = 0;

// A function's last answer, for the same things given
const last = fn => { let key = [], out; return (...now) => { if (now.length !== key.length || now.some((k, i) => k !== key[i])) { out = fn(...now); key = now; } return out; }; };

async function read(force = false) {
  asked = Date.now();
  const slow = setTimeout(() => { points.slow = true; tell(); }, SLOW_MS);
  try {
    await words();
    // Those on the device at once: the service may take its time
    if (!points.net && (points.net = await keptPoints())) tell();
    points.net = await charging(force);
    points.trouble = points.net.trouble;
  } catch (e) { points.trouble = e.message; }
  clearTimeout(slow);
  points.slow = false;
  tell();
}
const due = () => { if (wanted && document.visibilityState === "visible" && Date.now() - asked > EVERY_MS - 1000) read(); };
document.addEventListener("visibilitychange", due);
// Whether something on the page shows them now. then(): they have come, or changed
export function need(yes, then = tell) {
  tell = then;
  if (yes === wanted) return;
  wanted = yes;
  clearInterval(timer);
  if (yes) { timer = setInterval(due, EVERY_MS); due(); }
}
// Asked for by the user, or the connection is back: also what failed just now
export const again = () => { if (wanted) read(true); };

// MARK: Which of them show: as on the computer, until another is chosen here, which is then the device's own

const own = () => { try { return JSON.parse(localStorage.getItem(KEEP)) || {}; } catch { return {}; } };
let kept = own();
const valid = (all, v) => v !== undefined && Object.hasOwn(all, v);
const pickOf = last((k, s) => ({ plug: [k.plug, s?.plug].find(v => valid(PLUGS, v)) ?? "", power: +([k.power, s?.power].find(v => valid(POWERS, v)) ?? 0) }));
export const filter = () => pickOf(kept, data.settings);
const plugName = p => PLUGS[p] + (p && data.settings?.car === p ? " (your car)" : "");
export function filterHtml() {
  const f = filter(), one = (which, g, label, on) => `<button class="pill mn-opt${on ? " on" : ""}" data-near="${which}" aria-haspopup="dialog">${glyph(g)}<span>${label}</span></button>`;
  return `<div class="mn-opts">${one("power", "zap", f.power ? `${f.power} kW` : "Any power", f.power > 0)}${one("plug", "plug", PLUGS[f.plug], f.plug !== "")}</div>`;
}
export function choose(which) {
  const now = filter()[which], all = which === "plug" ? Object.keys(PLUGS).map(p => [p, plugName(p)]) : Object.entries(POWERS);
  const s = sheet(`<div class="row"><span class="sec">${which === "plug" ? "Plug type" : "Minimum power"}</span></div>
    ${all.map(([v, label]) => `<button class="pill mv-app${v === String(now) ? " main" : ""}" data-value="${v}"><span>${label}</span>${v === String(now) ? glyph("check") : ""}</button>`).join("")}`, { cls: "small" });
  s.el.addEventListener("click", e => {
    const v = e.target.closest("[data-value]")?.dataset.value;
    if (v === undefined) return;
    kept = { ...kept, [which]: which === "power" ? +v : v };
    try { localStorage.setItem(KEEP, JSON.stringify(kept)); } catch { /* private: until it is closed */ }
    s.close();
    tell();
  });
}

// MARK: The map's and the list's

export const isOne = p => p?.kind === KIND;
const layerOf = last((net, f) => net ? layer(net, f) : []);
export const marks = () => layerOf(points.net, filter());
const siteOf = last((net, lat, lng) => net && siteAt(net, { lat, lng }));
// The picked place's mark of the layer, or null: one the filter leaves out has all its points in it
export function markOf(p) {
  const site = p && (isOne(p) || p.kind === OSM_KIND) && siteOf(points.net, p.lat, p.lng);
  return site ? mark(fit(site, points.net.states, filter()) || fit(site, points.net.states)) : null;
}
export const placeAt = at => { const site = points.net && siteAt(points.net, at); return site ? named(site) : null; };
// The charger at a point as it is now, for a car's plug and from the least power: its place, state and price; null until they are read, or where there is none
const rowOf = last((net, lat, lng, plug, power) => {
  const site = net && siteAt(net, { lat, lng });
  if (!site) return null;
  const f = fit(site, net.states, { plug, power }) ? { plug, power } : { plug: "", power: 0 }, row = fit(site, net.states, f);
  return { ...named(site), ...row, price: priced(site, row, net, f, Date.now()) };
});
export const nowAt = (at, plug, power) => rowOf(points.net, at.lat, at.lng, plug, power);
const nearest = last((net, f, box, lat, lng, limit) => within(net, box.split(" ").map(Number), { lat, lng }, f, limit, Date.now()));
// Those in a view of wide x high px, nearest `at` first: { count, sites }, or null until they are read
export const inView = (view, wide, high, at, limit) => points.net && nearest(points.net, filter(), G.box(view, wide, high).join(" "), at.lat, at.lng, limit);
export const abroad = (view, wide, high) => G.outside(view, wide, high, OUTLINE) && `Charging points are shown only in ${COUNTRY}.`;

export function rowWords(p) {
  const free = p.state === "unknown" ? "availability unknown" : p.state === "broken" ? "out of order" : p.state === "taken" ? `${p.free}/${p.total} · all taken now` : `${p.free}/${p.total} free${p.kw_free && p.kw_free < p.kw ? ` (${p.kw_free} kW)` : ""}`;
  return `${p.kw} kW · <span class="mn-${p.state}">${free}</span> · ${esc(p.price || "price unknown")}`;
}

// MARK: The card

const cost = w => w ? [w.price, ...w.more].join(" · ") + (w.plan ? " · regular price" : "") : "Price unknown";
const free = n => n.free ? `${n.free} of ${n.total} free` : n.unknown ? "Availability unknown" : n.broken === n.total ? "Out of order" : "All taken now";
const small = (text, cls = "") => text ? `<p class="mc-small ${cls}">${esc(text)}</p>` : "";
const cardOf = last((net, lat, lng) => net && card(net, { lat, lng }, zonesNow(), Date.now()));

function operatorHtml(o, now, open) {
  const same = o.plugs.every(p => JSON.stringify(p.cost) === JSON.stringify(o.plugs[0].cost));       // one price for all is told once
  const plug = p => `<div class="mc-plug"><span>${esc(p.words)} · ${p.kw} kW</span><b class="mn-${p.free ? "free" : p.unknown ? "unknown" : p.taken ? "taken" : "broken"}">${free(p)}</b></div>
    ${small(p.broken > 0 && p.broken < p.total ? `${p.broken} out of order` : "")}${same ? "" : small(cost(p.cost))}`;
  const site = /^https?:\/\//i.test(o.website) ? o.website : "";
  return `<div class="mc-op">${o.name ? `<h4>${esc(o.name)}</h4>` : ""}${o.plugs.map(plug).join("")}
    ${same ? small(cost(o.plugs[0].cost), o.plugs[0].cost ? "mc-cost" : "") : ""}
    ${small(o.last ? (o.unknown === o.total ? "Last update " : "Status changed ") + G.ago(now - o.last) : "")}
    ${o.hours ? hoursHtml(o.hours, open) : small(o.hours_differ ? "Opening hours vary by charger" : "Opening hours unknown")}
    ${o.phone ? `<a class="mv-fact" href="tel:${esc(o.phone.replace(/[^\d+*#]/g, ""))}">${glyph("phone")}<span>Help: ${esc(o.phone)}</span></a>` : ""}
    ${site ? `<a class="mv-fact" href="${esc(site)}" target="_blank" rel="noopener noreferrer">${glyph("globe")}<span>${esc(site.replace(/^https?:\/\/(www\.)?/i, "").replace(/[/?#].*$/, ""))}</span></a>` : ""}</div>`;
}
export function factsHtml(p, open) {
  if (!isOne(p)) return "";
  const { net, trouble } = points, now = Date.now() / 1000;
  if (!net) return trouble ? `<p class="mv-trouble">${esc(trouble)}</p>` : small("Loading plugs and prices…");
  const c = cardOf(net, p.lat, p.lng);
  if (!c) return '<p class="mv-trouble">This charging point is no longer listed.</p>';
  return `${c.operators.map(o => operatorHtml(o, now, open)).join("")}${trouble ? `<p class="mv-trouble">${esc(trouble)}</p>` : ""}
    <p class="mc-credit">${creditHtml}${net.read ? `. Updated ${G.ago(now - net.read)}` : ""}, prices ${G.ago(now - net.pricesRead)}</p>`;
}
const link = (to, text) => `<a href="${to}" target="_blank" rel="noopener noreferrer">${text}</a>`;
export const creditHtml = `Charging points: ${link("https://www.digitraffic.fi/en/road-traffic/afir/", "Fintraffic / digitraffic.fi")}, ${link("https://creativecommons.org/licenses/by/4.0/", "CC BY 4.0")}`;
