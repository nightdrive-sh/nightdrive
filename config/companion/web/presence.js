// At the computer or away (protocol.md › State, "presence"): the switch in the top bar, and what a tap on a session's
// tile does. Away (the computer locked, idle five minutes, or set here), a tap opens the session's own view on the page;
// at the computer it brings the window up there, where you are looking. A tap on the switch sets it the other way; the
// server keeps that until the computer sees a change of its own (you lock it, leave it, or come back to it).
import { post, store } from "./api.js";
import { icon } from "./icons.js";

const WHY = { locked: "The computer is locked", idle: "No input on the computer for a while", set: "Set here" };

export function away() {
  return !!store.state?.presence?.away;
}

// The button, for app.js's top bar: a moon left of the usage's gauge, lit in the caution colour while away (the tiles
// act differently), quiet while you're there. An icon, not a switch with its name: the bar's middle is the computer's
// alone (#4220, Jari 2.12.), and the button's title and aria-pressed say what it is.
export function presenceButton(state) {
  const p = state?.presence;
  if (!p) return "";
  const title = p.away ? `${WHY[p.why] || "Away"}: a tap on a session shows it here. Tap to say you're at the computer.`
                       : `${p.set ? "Set here" : "In use"}: a tap on a session brings its window up there. Tap to say you're away.`;
  return `<button class="presence${p.away ? " away" : ""}" title="${title}" aria-label="Away" aria-pressed="${p.away}">${icon("moon", 22)}</button>`;
}

export async function togglePresence(button) {
  button.disabled = true;
  await post("/api/presence", { away: !away() });
  button.disabled = false;
}
