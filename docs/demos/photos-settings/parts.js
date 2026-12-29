// The kit's parts as strings: AppButton, KeyCap, AppCheck's switch, AppSegments, AppNote, AppProgress, and the rows of ways a and c.
// data-act is what a click does (ACTS in app.js), data-cap the key that does the same
"use strict";
const cap = k => k ? `<kbd>${{ enter: "⏎", esc: "esc" }[k] || k.toUpperCase()}</kbd>` : "";
function button(label, act, key, o = {}) {
  return `<button class="btn ${o.kind || ""} ${o.busy ? "busy" : ""}" ${o.off || o.busy ? "disabled" : ""} data-act="${act}" ${key ? `data-cap="${key}"` : ""}>`
    + (o.busy ? `<i class="spin">${Desk.icon("loader-circle", 14)}</i>` : o.icon ? Desk.icon(o.icon, 14) : "") + `<span>${label}</span>${o.busy ? "" : cap(key)}</button>`;
}
const toggle = (on, act, key) => `<button class="switch" data-act="${act}" data-cap="${key}">${cap(key)}<i class="${on ? "on" : ""}"></i></button>`;
const segments = (options, on, act) => `<div class="segments">${options.map(([k, t]) => `<button class="${k === on ? "on" : ""}" data-act="${act}:${k}">${t}</button>`).join("")}</div>`;
const note = (text, tone = "warn") => `<div class="note ${tone}">${Desk.icon("triangle-alert", 13)}<span>${text}</span></div>`;
const progress = part => part === undefined ? "" : `<div class="progress ${part < 0 ? "any" : ""}"><i style="width:${part < 0 ? 30 : part}%"></i></div>`;
// A row: a glyph where it says how something stands, the words, and at its right what changes it; below: what opens in it; glyph: an icon that only way d shows
const row = r => `<div class="row ${r.tone || ""} ${r.act ? "opens" : ""}" ${r.act ? `data-act="${r.act}"` : ""}><div class="line">${r.icon ? Desk.icon(r.icon, 19) : r.glyph ? `<i class="glyph">${Desk.icon(r.glyph, 19)}</i>` : ""}<div class="words"><b>${r.title}</b>${r.note ? `<p>${r.note}</p>` : ""}</div>${r.end || ""}</div>${progress(r.part)}${r.below || ""}</div>`;
const group = (...rows) => `<div class="group">${rows.filter(Boolean).join("")}</div>`;
const heading = t => `<h4>${t}</h4>`;
const said = t => `<p class="said">${t}</p>`;
