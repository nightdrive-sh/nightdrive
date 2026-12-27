// The home's tiles (home.js, #4282): what they share. A tile is a module's object:
//   id      its name, the card's data-tile; name: what a screen reader says
//   size    "tall" (content inside: Tasks, Today) or "low" (one row: Now playing, Sessions, Inbox, Notes)
//   plugin  the computer's plugin it shows (the state's `plugins`): without it the tile isn't drawn
//   app     the view a tap opens (home.js openApp), when it opens one
//   when    drawn only while it says so (Desktop: in the app, bridge 5)
//   computer  it needs the computer: it dims with it off (off.js, off.css), as Sessions' view does
//   on      the data's own listeners (onTasks …) it is drawn again on, besides the state
//   face(at)  what a low one shows larger than 2×1 (tilefaces.js, #5960): the HTML at homepack.js SIZES[at], "" for its
//           name and state alone; without it the tile stops at 2×1. tick(el): what moves in it by itself
//   status()  why face(at) is "": { empty: "Nothing new" }, { failed } or {} while it is on its way (tilewait.js, #6089, which
//           draws the tile's head and the spinner or the words then). With it: icon, title(at) when the head has more than
//           the name, oneLine when its 4×1 has no second line, frame(at, words, spin) a head of its own, keeps() whether
//           what it shows may be kept for the next opening
//   icon, brief()  a tall one's icon and state for when it is as small as the low ones (homelayout.js, #5960)
//   html()  its markup once; render(el) fills it, each time anything it reads may have changed
import { esc } from "./api.js";
import { icon } from "./icons.js";

// Sets a part's markup only when it changed: render runs on every state, and a rewrite would restart a tap's :active
export function put(el, sel, html) {
  const part = el.querySelector(sel);
  if (part && part.dataset.html !== html) { part.dataset.html = html; part.innerHTML = html; }
}

// A tall tile's head: its title in capitals (no dot before it, #4394), a chip at the right; its body and the line at
// its foot below
export const tallHtml = title => `<div class="tile-head"><span class="tile-title">${esc(title)}</span>
  <span class="spacer"></span><span class="tile-chip"></span></div><div class="tile-body"></div><div class="tile-foot"></div>`;

// A tall tile's body with nothing to show while the computer is off (#4391): the app's icon, quiet in the middle,
// in place of an empty box or a sentence (home.css .tile-none)
export const placeholder = ic => `<div class="tile-none" aria-hidden="true">${icon(ic, 32, 1.5)}</div>`;

// A low card: the app's icon in its box, its name and one short state beside it
export const lowHtml = (ic, name) => `<span class="tile-ic">${icon(ic, 24, 1.8)}</span>
  <div class="tile-text"><div class="tile-name">${esc(name)}</div><div class="tile-state"></div></div>`;
