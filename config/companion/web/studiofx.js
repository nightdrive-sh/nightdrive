// Control's Effects page (#5729): the picked track's chain in the order its sound goes through it, each effect with its
// switch, and under it the picked one's presets and knobs. Names, values and presets are Studio's own (effects.js).
// Which effect is picked is the iPad's, so Studio's panel and a keyboard's knobs stay where they are. Adding, removing
// and the order are done in Studio.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { libs } from "./studiolibs.js";
import { aim, effect, effectPreset, live, setEffect, switchEffect } from "./studiolive.js";
import { lay, slider, tap } from "./studioknob.js";
import { div, names } from "./studioparts.js";

const { Effects } = libs || {};
const NARROW = 110;             // a phone's cell at least: "-32 dB, 7.3:1" is Compressor's Amount
const own = {};                 // each track's picked effect, by the track's id

const chain = () => live.parts.effects || [];
// One Studio has taken away since leaves the pick on the last there is
const picked = () => Math.max(0, Math.min(own[live.parts.picked] || 0, chain().length - 1));

// What the page is drawn for: another chain or pick and it is drawn anew, anything else only moves its controls
export const signature = () => JSON.stringify([live.parts.picked, chain().map(f => f.type), picked()]);

// The picked track's effects into box: { draw(), lay() }. colour: the track's; again(): draws the page anew
export function open(box, colour, again) {
  if (!chain().length) {
    box.append(div("sc-none", live.parts.picked === null ? "This song has no tracks" : "No effects on this track. Add one in Studio"));
    return { draw() {}, lay() {} };
  }
  const at = picked(), fx = aim(at), kind = Effects.byType(fx.type);
  const row = div("sc-chain"), tiles = chain().map((f, i) => tile(f, i, i === at, again));
  tiles.forEach((t, i) => { if (i) row.append(div("sc-then", glyph("chevron-right"))); row.append(t); });
  box.append(row);
  tiles[at].scrollIntoView({ block: "nearest", inline: "nearest" });     // a phone's chain is a line to scroll
  const drawTiles = () => tiles.forEach(t => t.draw());
  if (!kind) {
    box.append(div("sc-none", "This effect is from a newer Studio than the computer's"));
    return { draw: drawTiles, lay() {} };
  }

  const first = kind.presets[0].params;
  // A knob the song doesn't have yet stands where Studio's panel shows it, at the first preset's place
  const now = () => { const f = effect(fx); return { ...f, params: { ...first, ...f.params } }; };
  const presets = names("sc-presets", kind.presets.map(p => p.name), i => effectPreset(fx, kind.presets[i].name));
  const cells = div("sc-cells");
  for (const { k, label } of kind.knobs) {
    cells.append(slider({
      label, colour, centred: kind.type === "eq" && k !== "focus", get: () => now().params[k],
      set: v => setEffect(fx, { [k]: v }), reset: () => first[k], text: () => Effects.show(kind.type, k, now().params[k]),
    }));
  }
  box.append(presets, cells);
  return {
    lay: () => lay(cells, box, NARROW),
    draw() {
      drawTiles();
      const f = effect(fx), i = Effects.presetIndex(f);
      presets.mark(i, i < 0 ? Effects.nearestPreset(f) : -1);
      for (const c of cells.children) c.draw();
      // Off it still turns, as in Studio: set up first, then switched in
      cells.classList.toggle("rest", !f.on);
    },
  };
}

// One effect of the chain: its name over its preset's, which picks it, and its switch, which doesn't
function tile(f, i, on, again) {
  const kind = Effects.byType(f.type), name = kind ? kind.name : f.type;
  const el = div("sc-fx" + (on ? " on" : ""), `<button class="sc-fn" aria-pressed="${on}"><b>${esc(name)}</b><span></span></button>`
    + (kind ? `<button class="sc-switch" role="switch" aria-label="${esc(name)}"><i></i></button>` : ""));
  const fx = aim(i);
  const [pick, power] = el.children, says = pick.querySelector("span");
  tap(pick, () => { own[live.parts.picked] = i; again(); });
  if (power) tap(power, () => switchEffect(fx, !effect(fx).on));
  el.draw = () => {
    const now = effect(fx), p = kind ? Effects.presetIndex(now) : -1;
    const words = !now.on ? "Off" : !kind ? "Unknown" : p >= 0 ? kind.presets[p].name : "Your own";
    if (says.textContent !== words) says.textContent = words;
    el.classList.toggle("quiet", !now.on);
    power?.setAttribute("aria-checked", String(now.on));
  };
  return el;
}
