// What this page has in front (#6092, protocol.md › What is in front). The computer asks before it sends a notification
// of an answer (event: front, lib/front.py), and one that is being read here isn't sent to this device. A view with a
// conversation says how to look at it (inFront), and it counts only when it can be seen: the page shown, the
// conversation in it, nothing over it. Anything unsure is not in front, as the notification then goes.
import { post } from "./api.js";

const views = [];
// look(): { el: the view's element, log: its conversation's, keys: what it shows, "ask:ID", "session:ID", "task:N",
// "card:ID" }, or null
export function inFront(look) { views.push(look); }

// The app's settings came over the page, which can't see them go: until it is touched again
let covered = false;
export function cover() { covered = true; }
addEventListener("pointerdown", () => { covered = false; }, true);

// Whether the middle of the conversation, of what is on the screen of it, is this view's own: not a drawer's, a sheet's
// or a picture's over it, nor a page's that slides away
function seen(el, log) {
  const r = log?.getBoundingClientRect();
  if (!r?.width || !r.height) return false;
  const top = Math.max(0, r.top), bottom = Math.min(innerHeight, r.bottom);
  const left = Math.max(0, r.left), right = Math.min(innerWidth, r.right);
  if (bottom <= top || right <= left) return false;
  return el.contains(document.elementFromPoint((left + right) / 2, (top + bottom) / 2));
}

export function front() {
  if (document.visibilityState !== "visible" || covered) return [];
  return views.map(look => look()).filter(v => v && seen(v.el, v.log)).flatMap(v => v.keys);
}

// A confirmation card is asked about as it comes, before the state has told this page of it (#6112): the answer waits
// for it to be on the screen, for a little less than the computer waits for the answer (lib/front.py WAIT). Not when
// the page can't be seen: no card shows there.
const SOON_MS = 2200;
const LOOK_MS = 100;
async function shownSoon(key) {
  const end = Date.now() + SOON_MS;
  let now = front();
  while (!now.includes(key) && Date.now() < end && document.visibilityState === "visible" && !covered) {
    await new Promise(r => setTimeout(r, LOOK_MS));
    now = front();
  }
  return now;
}

addEventListener("nightdrive:front", async e => {
  const { id, soon } = e.detail || {};
  if (!Number.isInteger(id)) return;
  post("/api/front", { id, front: typeof soon === "string" ? await shownSoon(soon) : front() }, { quiet: true });
});
