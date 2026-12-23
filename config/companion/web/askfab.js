// Ask Claude's floating button (#5789): round, at the page's bottom right in every view, so Claude is asked from
// anywhere. A tap opens the drawer (ask.js); held it listens (speech.js), the words over it as they come, and let go
// they go to Claude as dictated, the drawer open with them. It stands above what a view has in that corner (a
// thread's write row, a view's buttons, a floating search, Deck's player: askplace.js), and it isn't there while a
// question's card leaves it no room, the keyboard is up, a menu or the side drawer is open, nor over Studio's
// Control, whose faders fill the screen (askfab.css). With the computer off it is dimmed as Ask Claude's card, and a
// tap says so, unless the app has the Hub's Ask Claude then (askdata.js onHub). None without the desktop's files, as
// the card.
import { store, toast } from "./api.js";
import { conv, onAsk, onHub, shared } from "./askdata.js";
import { openAsk, say } from "./ask.js";
import { clear } from "./askplace.js";
import { icon } from "./icons.js";
import { onViewport } from "./keyboard.js";
import { hostName } from "./off.js";
import { holdToTalk, Recognition } from "./speech.js";

const HOLD_MS = 350;       // held this long it listens; a shorter press is a tap, which opens no microphone
const GAP_PX = 10;         // over what it clears
const LOOK_MS = 120;       // the page changed: looked at this soon, however often it changes
const SETTLE_MS = 600;     // and once more when a view's slide has ended (viewslide.js MS)
// What stands at a view's bottom edge and is pressed
const BARS = ".dfoot, .wrow, .af-find, .dv-player, .ifoot, .tt-ask, .pd-mini, .pd-buttons";

const button = document.createElement("button");
button.className = "askfab";
button.setAttribute("aria-label", "Ask Claude");
button.innerHTML = icon("bot", 26, 1.8);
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

// The view on top: what is under it isn't in the button's way
const top = () => [...document.querySelectorAll("body > .detail:not(.leaving)")].at(-1) || document.querySelector(".left");

let lift = -1;
function place() {
  const view = top();
  // over a conversation smaller, whose end leaves it less room (askfab.css)
  document.body.classList.toggle("fab-small", [...view.querySelectorAll(".log, .tt-log")].some(l => l.offsetHeight));
  const css = getComputedStyle(button);
  if (css.display === "none") return;
  const h = button.offsetHeight, w = button.offsetWidth;
  const right = innerWidth - parseFloat(css.right), bottom = innerHeight - parseFloat(css.bottom);
  const spot = { left: right - w, right, top: bottom - h, bottom };
  const bars = [...view.querySelectorAll(BARS)].filter(b => !b.closest(".vs-ghost")).map(b => b.getBoundingClientRect());
  const to = clear(bars, spot, GAP_PX, innerHeight / 3);
  button.classList.toggle("noroom", to === null);
  if (to === null) return;
  const up = Math.round(spot.top - to);
  if (up === lift) return;
  lift = up;
  document.documentElement.style.setProperty("--asklift", `${up}px`);
}
let soon = null, settled = null;
function look() {
  soon ??= setTimeout(() => { soon = null; place(); }, LOOK_MS);
  clearTimeout(settled);
  settled = setTimeout(place, SETTLE_MS);
}

if (shared) {
  document.body.append(button, heard);
  document.body.classList.add("has-askfab");
  new MutationObserver(look).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "hidden"] });
  addEventListener("scroll", look, { capture: true, passive: true });     // a task's page scrolls its write row along
  addEventListener("input", look, { passive: true });                     // a field grows with its words
  addEventListener("resize", look);
  onViewport(look);
  onAsk(() => button.classList.toggle("busy", conv.busy || !!store.state?.ask?.running));
  look();
}
