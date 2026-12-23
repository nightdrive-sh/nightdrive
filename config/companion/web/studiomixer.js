// Control's Mixer page (#5730): every track's column side by side, as Studio's own Mixer has them: Volume as an upright
// slider with the track's meter beside it, Pan as a knob, Mute and Solo; a tap on its name picks the track. The master's
// column is its meter and its effects' names, as the song has no volume of its own. Values and words are Studio's (mix.js).
// The levels come only while this page shows (studiocontrol.js, showMeters).
import { esc } from "./api.js";
import { knob, slider, tap } from "./studioknob.js";
import { act, heard, live, mix, setMix } from "./studiolive.js";
import { btn, div } from "./studioparts.js";
import { libs } from "./studiolibs.js";

const { Effects, Mix } = libs || {};

// Other tracks and the columns are made anew; anything else only moves what is in them
export const signature = () => JSON.stringify(live.parts.tracks.map(t => t.id));

// The columns into box: { draw(), lay() }. colour(id): a track's own
export function open(box, _picked, _again, colour) {
  const all = div("sc-mixer"), columns = live.parts.tracks.map(t => column(t.id, colour(t.id)));
  columns.push(master());
  all.append(...columns);
  box.append(all);
  return { lay() {}, draw() { const solo = live.parts.tracks.some(t => mix(t.id).solo); for (const c of columns) c.draw(solo); } };
}

// One of mix.js's controls, its value's own range as a finger's 0–1. A track removed under a finger stands at its reset
// until the columns are made anew
function control(make, id, k, colour) {
  const d = Mix.LIST.find(d => d.k === k), span = d.max - d.min;
  const now = () => mix(id)?.[k] ?? d.reset;
  return make({
    label: d.label, colour, centred: d.centred, get: () => (now() - d.min) / span, reset: () => (d.reset - d.min) / span,
    set: v => setMix(id, { [k]: d.min + v * span }), text: () => Mix.shown(k, now()),
  });
}

function column(id, colour) {
  const el = div("sc-col", `<button class="sc-mn"><i style="background:${colour}"></i><span></span></button>`);
  const name = el.firstChild, says = name.lastChild;
  const volume = control(slider, id, "volume", colour), pan = control(knob, id, "pan", "var(--muted)"), level = meter();
  const flip = k => () => setMix(id, { [k]: !mix(id)?.[k] });
  const mute = btn("Mute", flip("mute")), solo = btn("Solo", flip("solo"));
  volume.querySelector(".sc-groove").append(level);
  el.append(volume, pan, mute, solo);
  tap(name, () => act({ op: "pick", track: id }));
  el.draw = soloed => {
    const t = mix(id), on = live.parts.picked === id;
    if (says.textContent !== t.name) says.textContent = t.name;
    el.classList.toggle("on", on);
    name.setAttribute("aria-pressed", String(on));
    el.classList.toggle("quiet", t.mute || soloed && !t.solo);
    for (const [b, is] of [[mute, t.mute], [solo, t.solo]]) { b.classList.toggle("on", is); b.setAttribute("aria-pressed", String(is)); }
    volume.draw();
    pan.draw();
    level.draw(heard.levels[id]);
  };
  return el;
}

function master() {
  const el = div("sc-col master", `<div class="sc-mn"><span>Master</span></div><div class="sc-mm"></div><div class="sc-mfx"></div>`);
  const level = meter(), list = el.lastChild;
  let shown = null;
  el.children[1].append(level);
  el.draw = () => {
    level.draw(heard.peak);
    const html = live.parts.master.map(f => `<span${f.on === false ? ' class="off"' : ""}>${esc(Effects.byType(f.type)?.name || f.type)}</span>`).join("");
    if (html !== shown) list.innerHTML = shown = html;
  };
  return el;
}

// A level from −48 dB to 0 dB, its colours where Studio's meter changes: the top 6 dB, and 0 dB, where the sound clips
function meter() {
  const el = div("sc-meter", "<i></i>");
  el.draw = peak => { el.firstChild.style.clipPath = `inset(${(100 - Mix.meter(peak) * 100).toFixed(1)}% 0 0 0)`; };
  return el;
}
