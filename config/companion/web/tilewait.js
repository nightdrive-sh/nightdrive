// What a tile shows where its content goes while there is none (#6089): a quiet spinner until the first answer, a few
// words when there is nothing to list or no answer. A size with content has its app's icon and name where they are with
// the content from the start; before this they stood in the middle of the empty tile and jumped as it came.
// What the tile last showed is kept on the device and shown at once as the page opens, until the first answer: today's
// alone, as yesterday's "today" would be wrong. Today and Maps keep their own (todayevents.js, mapsdata.js).
import { esc } from "./api.js";
import { hostName } from "./off.js";
import { line, list } from "./tilefaces.js";

const KEEP = "nightdrive.home.faces";     // localStorage: { key: { day, at, what } }
const WAIT_MS = 12000;                    // no answer in this long: said so, rather than a spinner for good

let kept = {};
try { kept = JSON.parse(localStorage.getItem(KEEP) || "null") || {}; } catch { /* none kept */ }
const day = () => new Date().toDateString();

// what: anything JSON has; at: the size it was drawn for, when it depends on that
export function remember(key, what, at = 0) {
  const k = kept[key], now = day();
  if (k?.day === now && k.at === at && JSON.stringify(k.what) === JSON.stringify(what)) return;
  kept[key] = { day: now, at, what };
  try { localStorage.setItem(KEEP, JSON.stringify(kept)); } catch { /* private mode, full: this load alone has it */ }
}
export function recall(key, at = 0) {
  const k = kept[key];
  return k?.day === day() && k.at === at ? k.what : null;
}

const since = new Map();                  // a tile's id → when it began to wait
const listeners = [];
export function onWaited(fn) { listeners.push(fn); }
export const came = id => { since.delete(id); };

// { spin: true } or { text }. failed: its data says it got no answer
function waits(id, failed) {
  const off = document.body.classList.contains("machine-off");
  if (!since.has(id)) {
    since.set(id, Date.now());
    setTimeout(() => { for (const fn of listeners) fn(); }, WAIT_MS + 50);
  }
  if (!failed && Date.now() - since.get(id) < WAIT_MS) return { spin: true };
  return { text: off ? `${hostName()} is off` : "No answer yet" };
}
const SPIN = '<i class="tf-spin" aria-hidden="true"></i>';
const middle = w => `<div class="tf-wait">${w.spin ? SPIN : `<span>${esc(w.text)}</span>`}</div>`;
// A tall tile's body meanwhile (Tasks, Today)
export const waiting = (id, failed) => middle(waits(id, failed));

// The tile's head as its content has it (tilefaces.js), and in the content's place the spinner or the words
const BLANK = "\u00a0";      // a line's height, so the name above it stands where it will
function frame(t, at, w) {
  if (t.frame) return t.frame(at, w.spin ? BLANK : w.text, w.spin ? SPIN : "");
  const name = t.title?.(at) || t.name;
  if (at === 2) return `<div class="tf-blank">${line(t.icon, name, "", w.text || BLANK, t.oneLine ? "" : BLANK)}${w.spin ? middle(w) : ""}</div>`;
  return list(t.icon, name, "", [middle(w)]);
}

// A low tile's face at a size with content. t.status(), asked when t.face has none: { empty: words } when there is
// nothing to list, { failed } when no answer came, else it is on its way. t.keeps(): what it shows may be kept
export function faceOf(t, at) {
  if (!t.status) return t.face(at);
  const last = t.coming?.() && recall(t.id, at);
  if (last) return last;
  const face = t.face(at);
  const s = face ? null : t.status();
  if (!face && !s.empty) return recall(t.id, at) || frame(t, at, waits(t.id, s.failed || t.computer && document.body.classList.contains("machine-off")));
  came(t.id);
  const html = face || frame(t, at, { text: s.empty });
  if (t.keeps?.()) remember(t.id, html, at);
  return html;
}
