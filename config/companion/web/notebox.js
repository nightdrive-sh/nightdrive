// A note's task boxes (- [ ] …) as buttons, for a task's page (tasknote.js) and the Notes view (notemd.js). A button says
// the line of the note it was drawn from (data-box), and a tap ticks that line: counting the boxes a second time in the
// source ticked another one wherever the two counts differed (a numbered list, a quote, a ~~~ block, #4778).
import { glyph } from "./glyph.js";

const BOX = /^((?:\s*>)*\s*(?:[-*+]|\d+[.)])\s+)\[([ xX])\](?=\s)/;

// html: markdown()'s, given its base
export const boxed = html => html.replace(/<li data-line="(\d+)">\[([ xX])\](\s)/g, (_, line, x, sp) => {
  const on = x !== " ";
  return `<li class="tp-boxed${on ? " on" : ""}"><button class="tp-box" data-box="${line}" aria-label="${on ? "Untick" : "Tick"}">${glyph(on ? "square-check" : "square")}</button>${sp}`;
});

// The note with the box on its line (from 0) ticked or unticked
export function toggledBox(note, line) {
  const lines = String(note || "").split("\n");
  if (line in lines) lines[line] = lines[line].replace(BOX, (_, a, x) => `${a}[${x === " " ? "x" : " "}]`);
  return lines.join("\n");
}
