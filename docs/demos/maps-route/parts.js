// The pieces the sidebars are put together from, as the apps' kit and Maps draw them (AppNavRow, AppSegments, AppButton,
// AppIconButton, RoutePlaces, ChargeProposal, RouteChargers, RouteSteps, RouteTraffic). What a click does is in data-act
// (app.js); data-row is a stop of j and k.
"use strict";
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const tip = (text, keys) => `data-tip="${esc(text)}"${keys ? ` data-keys="${esc(keys)}"` : ""}`;
const P = {
  icon: (glyph, act, text, keys, cls = "") => `<button class="ib ${cls}" data-act="${act}" ${tip(text, keys)}>${Desk.icon(glyph, 14)}</button>`,
  button: (glyph, label, act, text, keys, cls = "", cap = "") => `<button class="btn ${cls}" data-act="${act}" ${tip(text, keys)}>${glyph ? Desk.icon(glyph, 13) : ""}${label}${cap ? `<kbd>${cap}</kbd>` : ""}</button>`,
  // The red icon agreed in #6075, in place of "No charge" and "Not enough charge: …"
  red: (out, there) => `<i class="red" ${tip((there ? "Requires charging to get here" : "Requires charging") + (out ? `. This charge lasts about ${Math.round(out / 10) * 10} km` : ""))}>${Desk.icon("battery-warning", 16)}</i>`,
  title: items => `<div class="logo"><b>Maps</b><span></span>${items}</div>`,
  modes: (cls = "") => `<div class="segs ${cls}">${MODES.map(([id, name, glyph, text]) => `<button class="${S.mode === id ? "on" : ""}" data-act="mode:${id}" ${tip(text, "m")}>${Desk.icon(glyph, cls ? 15 : 13)}${cls ? "" : name}</button>`).join("")}</div>`,
  segs: (options, on) => `<div class="segs">${options.map(([act, name, glyph, mark, keys]) => `<button class="${act === on ? "on" : ""}" data-act="${act}" ${tip(name, keys)}>${glyph ? Desk.icon(glyph, 13) : ""}${name}${mark ? '<i class="dot"></i>' : ""}</button>`).join("")}</div>`,

  // The charge at a place: what comes in, and to what it is charged there
  at(n, i) {
    const c = n.charge; if (!c || !i) return "";
    if (c.at[i] === null) return P.red(c.out, true);
    return `<em class="${c.at[i] < LEAST ? "low" : ""}">${c.there[i] ? `${c.at[i]} → ${c.there[i].to} %` : `~${c.at[i]} %`}</em>`;
  },
  places: (n, side = P.at) => `<div class="places">${n.places.map((p, i) => `<div class="place" data-row="place:${i}" data-act="place:${i}"><u>${letter(i)}</u><span>${esc(p.name)}</span>${side(n, i)}${n.places.length > 2 ? P.icon("x", `remove:${i}`, "Remove from route", "d", "gone") : ""}</div>`).join("")}</div>`,
  // Where the charging stands, in a few words
  charging: n => n.needs ? n.plan.trouble ? "No stops to propose" : `${plural(n.plan.stops.length, "stop")}, ${time(n.plan.min)}` : n.added ? `${plural(n.added, "stop")}, ${time(n.charge.min)}` : `~${n.charge.end} % on arrival`,
  add: (n, cls = "", what = "") => n.plan && !n.plan.trouble ? P.button(n.added ? "check" : "plus", n.added ? "Update charging" : n.plan.stops.length === 1 ? `Add ${what}stop` : `Add ${what}stops`, "charging", "Add the charging stops proposed", "⇧N", "strong " + cls, cls ? "" : "⇧N") : "",
  start: (label = "Charge at start") => `<div class="start"><span ${tip(`${CAR.name}, ${CAR.usable} kWh, ${CAR.use} kWh/100 km`)}>${label}</span>${P.icon("minus", "start:-5", "Less charge at start", "<")}<b>${S.start} %</b>${P.icon("plus", "start:5", "More charge at start", ">")}${P.icon("snowflake", "winter", `In winter +${WINTER} %: ${S.winter ? "on" : "off"}`, "⇧W", S.winter ? "snow on" : "snow")}</div>`,
  // A row of two lines: a stop proposed, a charger, a disturbance
  two: (row, act, glyph, tone, name, far, line) => `<div class="two" data-row="${row}" data-act="${act}">${Desk.icon(glyph, 16).replace("<svg", `<svg data-tone="${tone}"`)}<div><b>${esc(name)}</b><em>${dist(far)}</em><p>${esc(line)}</p></div></div>`,
  stops: n => n.plan.trouble ? `<p class="words warn">${n.plan.trouble}</p>` : n.plan.stops.map((s, i) => P.two(`stop:${i}`, `spot:${s.f}`, "ev-charger", "ok", s.name, s.km, `${s.kw} kW · ${s.arrive} → ${s.leave} % · ${time(s.min)}`)).join(""),
  total: n => n.plan.trouble ? "" : `<p class="words">${time(n.picked.min + n.plan.min)} in all, about ${n.plan.end} % on arrival. Times are estimates.</p>`,
  chargers: n => `<p class="words">${n.chargers.length} · 150 kW or more, CCS, within 2.0 km of the route</p>` + n.chargers.map((c, i) => P.two(`charger:${i}`, `spot:${c.f}`, "ev-charger", c.free ? "ok" : "taken", c.name, c.km, `${c.kw} kW · ${c.free}/${c.total}${c.free ? " free" : " · all taken now"} · ${c.price || "price unknown"}`)).join(""),
  traffic: n => n.traffic.map((t, i) => P.two(`traffic:${i}`, `spot:${t.f}`, KINDS[t.kind][1], KINDS[t.kind][2], KINDS[t.kind][0], t.km, `${t.until} · ${t.title}`)).join(""),
  steps: n => Trip.steps(n.way).map((part, k) => `<h4>${part.from} → ${part.to}<em>${time(part.min)} · ${dist(part.km)}</em></h4>` + part.list.map((s, i) => {
    const c = s.place && n.charge ? n.charge.there[s.i] : null;
    return `<div class="step" data-row="step:${k}-${i}" data-act="step">${Desk.icon(s.glyph, 16)}<div>${esc(s.text)}${s.km ? `<p>${dist(s.km)}</p>` : ""}${c ? `<p class="to">Charge to ${c.to} %, about ${time(c.min)}</p>` : ""}</div></div>`;
  }).join("")).join(""),
  // A row that folds: closed it is one line that tells how things are, opened it has its parts under it
  fold(id, glyph, tone, name, value, body, { sub = "", extra = "", keys = "", inner = false } = {}) {
    const open = S.open === id || (inner ? false : S.open.startsWith(id + "/"));
    return `<div class="fold${open ? " open" : ""}${inner ? " inner" : ""}"><div class="frow${sub ? " tall" : ""}" data-row="fold:${id}" data-act="fold:${id}">${Desk.icon(glyph, 16).replace("<svg", `<svg data-tone="${tone}"`)}
      <div><b>${esc(name)}</b>${sub ? `<p>${esc(sub)}</p>` : ""}</div>${value ? `<em>${esc(value)}</em>` : ""}${extra}<i class="chev" ${tip(open ? "Close" : "Open", keys)}>${Desk.icon("chevron-right", 14)}</i></div>${open ? `<div class="body">${body()}</div>` : ""}</div>`;
  },
  // Add stop with everything that can be put on the way
  menu: n => `<div class="menu">${[["ask", "map-pin", "A place…", "n"], ...Object.entries(IDEAS).filter(([k]) => k !== "charge" || n.car).map(([k, v]) => [`idea:${k}`, v.glyph, k === "charge" ? "Charging on the way" : v.label + " on the way", v.key]), ...(Trip.returnable ? [["home", "undo-2", "Return to start", ""]] : [])]
    .map(([act, glyph, text, keys]) => `<div class="mi" data-row="menu:${act}" data-act="${act}">${Desk.icon(glyph, 15)}<span>${text}</span>${keys ? `<kbd>${keys}</kbd>` : ""}</div>`).join("")}</div>`,
  adder: n => `<div class="adder">${P.button("plus", "Add stop" + Desk.icon("chevron-down", 12), "more", "Add a place, charging, food or a cafe", "n", S.more ? "lit" : "")}${S.more ? P.menu(n) : ""}</div>`,
};
