// A button whose action is on its way, or just went through (taskbusy.js, #6199): the same look for all of a task's, a
// turning mark and what is being done, then a check and what was. It takes no press in either.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";

const WORDS = { land: ["Landing…", "Landed"], accept: ["Accepting…", "Accepted"], later: ["Moving…", "Moved"],
                done: ["Saving…", "Done"], undone: ["Opening…", "Open"], look: ["Checking…", ""] };

// disabled alone isn't enough: WebKit sends a click on the words inside to what is around the button, whose handler
// would take it for a press (a Done just through opened its task again). So it stops before any of them
globalThis.document?.addEventListener("click", e => {
  if (e.target.closest?.(".pill:is(.busy, .did)")) { e.stopPropagation(); e.preventDefault(); }
}, true);

// act: taskbusy.js acting(); cls: the button's own classes; more: its attributes
export function busyPill(act, what, cls = "", more = "") {
  const word = WORDS[what][act.did ? 1 : 0];
  return `<button class="pill ${cls} ${act.did ? "did" : "busy"}" disabled${act.did ? "" : ' aria-busy="true"'}${more} aria-label="${esc(word)}">${
    glyph(act.did ? "check" : "loader-circle", act.did ? "" : "turn")}<span>${esc(word)}</span></button>`;
}
