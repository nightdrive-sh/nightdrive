// A task's Done button (#3975, protocol.md › Tasks): on a Tasks run's own view (detail.js) and an Inbox message that
// names its task (inbox.js). A tap marks the task done in Tasks on the computer (`tasks done N`); then it reads Not done,
// and a tap on that takes it back (`tasks undone N`), so a slip is undone where it was made. Whether a task is done
// comes from the computer (GET /api/tasks/N) when the view opens: the window or Claude may have ticked it meanwhile.
// Pressed, it says how that goes (busypill.js, #6199). Its state is kept here, as the view may be drawn again meanwhile.
import { ask, esc, get, post, toast } from "./api.js";
import { busyPill } from "./busypill.js";
import { acting, begin, drop, went, working } from "./taskbusy.js";
import { icon } from "./icons.js";
import { load } from "./taskdata.js";

const known = new Map();     // number → done, as the computer said last (or as we made it)
const waits = new Map();     // number → what its Done asks about first (#4303): files uncommitted, why it waits

// Whether task N is done, as far as is known here
export const isDone = n => known.get(n) === true;

// The button's HTML, or "" until the task's state is known (fetch() first) or when it isn't a task of Tasks'
export function taskButtonHTML(n, cls = "") {
  if (!n || !known.has(n)) return "";
  const own = `data-task-done="${esc(n)}" data-cls="${esc(cls)}"`;       // its class too, to be drawn again by itself (paint)
  const what = ["done", "undone"].find(w => acting("#" + n, w));
  if (what) return busyPill(acting("#" + n, what), what, cls, ` ${own}`);
  return known.get(n)
    ? `<button class="pill quiet ${cls}" ${own} data-to="undone" aria-label="Mark #${esc(n)} not done">${icon("check", 16, 2.2)}<span>Not done</span></button>`
    : `<button class="pill ${cls}" ${own} data-to="done" aria-label="Mark #${esc(n)} done">${icon("circle-check-big", 16)}<span>Done</span></button>`;
}

// The button where it shows, drawn in its place: the view around it stays as it is
function paint(n) {
  for (const b of document.querySelectorAll(`button[data-task-done="${n}"]`)) b.outerHTML = taskButtonHTML(n, b.dataset.cls || "");
}

// Reads whether task N is done; then() redraws the view that shows its button. A task that isn't there stays unknown.
export async function fetchTask(n, then) {
  if (!n) return;
  try {
    const t = await get(`/api/tasks/${encodeURIComponent(n)}`);
    if (working("#" + n)) return;       // asked before the press
    if (t && typeof t.done === "boolean") { known.set(n, t.done); waits.set(n, t.waits || []); then?.(); }
  } catch { /* no connection: no button */ }
}

// A tap on a Done or Not done button: true when it was one (the caller's click handler stops there). What still
// waits (#4303) asks first, as Tasks' own Done does, and yes sends anyway
export function taskDoneClick(e, then) {
  const b = e.target.closest("button[data-task-done]");
  if (!b) return false;
  const n = Number(b.dataset.taskDone), done = b.dataset.to === "done";
  const held = done ? waits.get(n) || [] : [];
  const key = "#" + n, what = done ? "done" : "undone";
  let act = null;
  if (working(key)) return true;
  const asked = held.length
    ? ask(`#${n} still waits: ${held.join("; ")}. Done anyway?`, "Claude said it is done, but this isn't yet: Done leaves it as it is.", "Done anyway")
    : Promise.resolve(true);
  asked.then(yes => {
    if (!yes || working(key)) return null;
    act = begin(key, what);
    paint(n);
    return post(`/api/tasks/${n}/${what}`, held.length ? { anyway: true } : undefined);
  }).then(ok => {
    if (!act) return;
    if (!ok) { drop(key, what, act); return paint(n); }
    if (done) went(key, what, act, () => paint(n)); else drop(key, what, act);
    known.set(n, done);
    if (done) waits.delete(n);
    toast(done ? `#${n} is done in Tasks` : `#${n} is open again`);
    paint(n);
    load();            // the tasks read now: its #N in the conversation has its check at once (#6369)
    then?.();
  });
  return true;
}
