// Ask Claude's floating button (#5789): round, at the home's bottom right and on no other view (#5866: over a view it
// stood among its own write row and buttons, and was taken for one of them). A tap opens the drawer (ask.js); held it
// listens (speech.js), the words over it as they come, and let go they go to Claude as dictated, the drawer open with
// them. Where it shows is askfab.css's. With the computer off it is dimmed as a tile that needs it, and a tap says so,
// unless the app has the Hub's Ask Claude then (askdata.js onHub). None without the desktop's files.
import { store, toast } from "./api.js";
import { conv, onAsk, onHub, shared } from "./askdata.js";
import { openAsk, say } from "./ask.js";
import { icon } from "./icons.js";
import { hostName } from "./off.js";
import { holdToTalk, Recognition } from "./speech.js";

const HOLD_MS = 350;       // held this long it listens; a shorter press is a tap, which opens no microphone

const button = document.createElement("button");
button.className = "askfab";
button.setAttribute("aria-label", "Ask Claude");
button.innerHTML = icon("bot", 26, 1.8) + `<i class="askglow"></i>`;   // the light round it while Claude works
const heard = document.createElement("div");
heard.className = "askheard";
heard.setAttribute("aria-live", "polite");
heard.hidden = true;

const off = () => document.body.classList.contains("machine-off") && !onHub();

let held = false;          // the press that ends was a hold: its click isn't a tap
button.addEventListener("pointerdown", () => { held = false; }, true);
button.addEventListener("click", () => {
  if (held) { held = false; return; }
  if (off()) return toast(`${hostName()} is off`);
  openAsk();
});
if (Recognition) holdToTalk(button, {
  after: HOLD_MS,
  when: () => !off(),
  started: () => { held = true; heard.textContent = "Listening…"; heard.hidden = false; },
  heard: w => { heard.textContent = `“${w}”`; },
  done: w => {
    heard.hidden = true;
    if (w) say(w); else toast("Didn't hear anything");
  },
});

if (shared) {
  document.body.append(button, heard);
  document.body.classList.add("has-askfab");
  onAsk(() => button.classList.toggle("busy", conv.busy || !!store.state?.ask?.running));
}
