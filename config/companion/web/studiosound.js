// Control's Sound page (#5727): the picked track's sound for fingers. A synth's rows one at a time, large, with the
// curve over their sliders; an FM synth's eight controls under its presets; a recorded instrument's list and six
// controls; a drum track's kits. Names, words, ranges and presets are Studio's own (studiolibs.js).
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { libs } from "./studiolibs.js";
import { act, live, set, values } from "./studiolive.js";
import { lay, slider, tap, touching } from "./studioknob.js";
import { scope } from "./studioscope.js";

const { Rows, Steps, Presets, Fm, Sampled, Words } = libs || {};
const SAY_MS = 1500;            // what was turned last stays large this long
const VARY = 0.1, FM_VARY = 0.12;      // as SynthRows.qml's and FmPanel.qml's Vary
const FM_KEYS = ["tone", "shape", "bell", "length", "bite", "width", "motion", "glide"];

// What the iPad has picked for itself, kept while the page is open; Studio's own panel doesn't follow it
const own = { row: "loud", presets: false, family: null };

const div = (cls, html = "") => { const e = document.createElement("div"); e.className = cls; e.innerHTML = html; return e; };
function btn(words, f, cls = "") {
  const b = document.createElement("button");
  b.className = "sc-btn" + (cls ? " " + cls : "");
  b.textContent = words;
  tap(b, f);
  return b;
}
// A list of names to pick from, the one in use lit (near: the closest to a sound turned since)
function names(cls, list, pick) {
  const box = div(cls);
  list.forEach((n, i) => box.append(btn(n, () => pick(i))));
  box.mark = (on, near = -1) => [...box.children].forEach((b, i) => {
    b.classList.toggle("on", i === on);
    b.classList.toggle("near", i === near);
    b.setAttribute("aria-pressed", String(i === on));
  });
  return box;
}

// What a page is drawn for: another of these and it is drawn anew, anything else only moves its controls
export function signature() {
  const { sound: s, instruments: i = {} } = live.parts;
  return JSON.stringify([s?.track, s?.kind, own.row, own.presets, s?.kind === "sampled" && family(s),
                         s?.kind === "drums" && i.kits, s?.kind === "sampled" && i.programs]);
}

// The family an instrument track shows: one opened here, only looked at, until another instrument is picked; else its own
const stands = s => `${s.track}:${s.program}`;
const family = s => own.family?.at === stands(s) ? own.family.i : Math.floor(s.program / Sampled.EACH);

// The picked track's page into box: { draw(now), lay() }. colour: the track's; again(): draws the page anew
export function open(box, colour, again) {
  const s = live.parts.sound;
  const page = { synth, fm, sampled, drums }[s?.kind];
  if (page) return page(box, s.track, colour, again);
  box.append(div("sc-none", !s ? "This song has no tracks"
    : s.kind === "audio" ? "An audio track has no sound to turn: its input is picked in Studio" : "This track is turned in Studio"));
  return { draw() {}, lay() {} };
}
const now = kind => live.parts.sound?.[kind];

function synth(box, id, _, again) {
  const s = () => values("synth", id, now("synth"));
  // Worked out once a drawing, not for each slider's words
  let m = null;
  const mapped = () => m ||= Rows.mapped(s());
  const put = changes => { set("synth", id, changes); m = null; };
  const row = Rows.ROWS.find(r => r.id === own.row);
  let said = -1e4;
  const pic = scope({ mapped, row: () => row, apply: o => put(Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Rows.keep(s(), k, v)]))) });
  pic.touched = words => { said = performance.now(); pic.say(words, true); };

  const head = div("sc-shead"), preset = btn("", () => { own.presets = !own.presets; again(); }, "sc-preset");
  preset.setAttribute("aria-label", "Preset");
  preset.setAttribute("aria-expanded", String(own.presets));
  const tabs = div("sc-rows");
  for (const r of Rows.ROWS) {
    const b = btn("", () => { own.row = r.id; again(); }, "sc-row" + (r === row ? " on" : ""));
    b.innerHTML = `<i></i>${esc(r.name)}`;
    b.style.setProperty("--c", r.colour);
    tabs.append(b);
  }
  // As Studio's: a small step from here, tried again and again by ear
  head.append(preset, btn("Vary", () => put(Rows.vary(s(), VARY))), tabs);

  const cells = div("sc-cells");
  for (const k of row.knobs) {
    const stepped = Steps.stepped(k.k);
    cells.append(slider({
      label: k.label, colour: row.colour, centred: k.centred && !stepped, stops: stepped ? Steps.count(k.k) : 0,
      get: () => stepped ? Steps.pos(s(), k.k) : Rows.value(s(), k.k),
      set: v => {
        if (!stepped) put({ [k.k]: Rows.keep(s(), k.k, v) });
        else if (Steps.fromPos(k.k, v) !== Steps.step(s(), k.k)) put(Steps.set(s(), k.k, Steps.fromPos(k.k, v)));
      },
      reset: () => stepped ? Steps.pos({}, k.k) : Rows.presetKnobs(s())[k.k],
      text: () => k.text(mapped()), touched: pic.touched,
    }));
  }
  box.append(head, pic, cells);

  // The presets lie over the curve and stay until closed, so one after another can be tried while playing
  const list = own.presets && names("sc-over", Presets.LIST.map(p => p.name), i => act({ op: "preset", track: id, name: Presets.LIST[i].name }));
  if (list) {
    list.addEventListener("pointerdown", e => e.stopPropagation());     // not the points of the curve under it
    pic.append(list);
  }
  let named = "";
  return {
    lay: () => lay(cells, box),
    draw(at) {
      m = null;
      const have = s(), near = Presets.nearest({ ...Rows.DEFAULTS, ...have }), exact = near.exact && !Rows.turned(have);
      const is = `<span class="${exact ? "" : "off"}">${esc(near.name)}</span>${glyph("chevron-down")}`;
      if (named !== is) preset.innerHTML = named = is;
      const i = Presets.LIST.findIndex(p => p.name === near.name);
      list && list.mark(exact ? i : -1, exact ? -1 : i);
      for (const c of cells.children) c.draw();
      if (at - said > SAY_MS && !touching()) pic.say(row.summary(mapped()));
      pic.draw();
    },
  };
}

// The controls of a sound with no picture: their values in Studio's words for a keyboard's display (knobwords.js)
function plain(kind, id, keys, defaults, colour) {
  const cells = div("sc-cells"), s = () => ({ ...defaults, ...values(kind, id, now(kind)) });
  const words = k => Words.words({ kind: kind === "sound" ? "sampled" : kind, k }, {}, s()[k], 0);
  for (const k of keys) {
    cells.append(slider({
      label: words(k).label, colour, centred: k === "tune", get: () => s()[k], set: v => set(kind, id, { [k]: v }),
      reset: () => defaults[k], text: () => words(k).value,
    }));
  }
  cells.s = s;
  cells.draw = () => { for (const c of cells.children) c.draw(); };
  return cells;
}

function fm(box, id, colour) {
  const cells = plain("fm", id, FM_KEYS, Fm.DEFAULTS, colour);
  const list = names("sc-names", Fm.LIST.map(p => p.name), i => act({ op: "preset", track: id, name: Fm.LIST[i].name }));
  const head = div("sc-shead");
  head.append(div("sc-cap", "Preset"), btn("Vary", () => {
    const next = Presets.vary(cells.s(), FM_VARY, Fm.MACROS);
    set("fm", id, Object.fromEntries(Fm.MACROS.map(k => [k, next[k]])));
  }));
  box.append(head, list, cells);
  return {
    lay: () => lay(cells, box),
    draw() {
      const near = Presets.nearest(cells.s(), Fm.LIST, Fm.MACROS, "fm"), i = Fm.LIST.findIndex(p => p.name === near.name);
      list.mark(near.exact ? i : -1, near.exact ? -1 : i);
      cells.draw();
    },
  };
}

function sampled(box, id, colour, again) {
  const all = live.parts.instruments?.programs || [], cells = plain("sound", id, Object.keys(Sampled.DEFAULTS), Sampled.DEFAULTS, colour);
  if (!all.length) {
    box.append(div("sc-none", "No SoundFont on the computer, so this track plays on the synth"));
    return { draw() {}, lay() {} };
  }
  const open = family(live.parts.sound), first = open * Sampled.EACH;
  const count = Math.ceil(all.length / Sampled.EACH);
  const families = names("sc-tabs", Sampled.FAMILIES.slice(0, count), i => { own.family = { at: stands(live.parts.sound), i }; again(); });
  families.mark(open);
  const list = names("sc-names", all.slice(first, first + Sampled.EACH), i => act({ op: "program", track: id, program: first + i }));
  box.append(families, list, cells);
  families.children[open]?.scrollIntoView({ block: "nearest", inline: "center" });
  return {
    lay: () => lay(cells, box),
    draw() {
      list.mark(now("program") - first);
      cells.draw();
      // Resonance rings at Brightness's cutoff: all the way open there is no filter to ring (SoundKnobs.qml)
      cells.children[1].classList.toggle("rest", cells.s().bright >= 1);
    },
  };
}

function drums(box, id) {
  const kits = live.parts.instruments?.kits || [];
  const list = names("sc-names", kits.map(k => k.name), i => act({ op: "kit", track: id, kit: kits[i].id }));
  box.append(div("sc-cap", "Kit"), list);
  return { lay() {}, draw: () => list.mark(kits.findIndex(k => k.id === now("kit"))) };
}
