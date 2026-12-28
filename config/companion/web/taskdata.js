// The Tasks view's data (#3401, protocol.md › The Tasks view): GET /api/tasks and POST /api/tasks/add|edit|attach. In
// Nightdrive's iOS app the app answers them itself, from its own copy of the tasks synced through the Hub, so they work
// with the computer off and with no network; in a browser the computer answers them from Tasks' files. Either way the
// same JSON, so this file doesn't know which.
// What the view shows is worked out here: Today (due today or before), Upcoming (later, by day), a project's (its open
// tasks), a task's open tasks inside it under it, and the due as a person reads it.

import { hhmm } from "./region.js";
import { holder } from "./synchold.js";
import { begin, drop, went } from "./taskbusy.js";
import { expired, find, forget, keep, keyOf, lay, saved } from "./stepticks.js";
export const data = { tasks: [], lists: [], today: "", version: "", sync: null, source: "", error: "", loaded: false };
const listeners = [];
export function onTasks(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(data); };

// Ticked here this load: they stay in their view, struck through, to be untouched (until the view changes)
export const ticked = new Set();

// The tasks ticked or moved here, by uid → when it was saved (0 while it is on its way): the Today view has them as they are
// here until the computer's review has the change too (todaydesk.js, #6026)
export const edited = new Map();

// ms: a change gives up after it, so its button doesn't turn for ever on a connection that hangs (#6199)
const EDIT_MS = 45000;
async function call(path, body, ms = 0) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" }, body: JSON.stringify(body),
    signal: ms && AbortSignal.timeout ? AbortSignal.timeout(ms) : undefined })
    .catch(e => { throw e.name === "TimeoutError" ? new Error("No answer: try again") : e; });
  const answer = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(answer.error || `It didn't work (${r.status})`),
                                 { clash: answer.conflict ? { note: answer.note, merged: answer.merged } : null });
  return answer;
}

// The app's copy half way through its sync isn't drawn (synchold.js, #5239)
const held = holder();

// A look whose answer crosses a change made here may be from before it, and showed the task as it was for a moment
// (#6199): it isn't drawn, and the tasks are read again. saving: the changes on their way; turns: those begun and ended
let saving = 0, turns = 0;
// The computer changed a task at this page's asking (Land, Accept plan, Later): a look from before that isn't drawn either
export function crossed() { turns++; data.version = ""; }

export async function load() {
  if (expired()) data.version = "";
  const started = Date.now(), turn = turns;
  try {
    const got = await call(`/api/tasks${data.version ? `?since=${encodeURIComponent(data.version)}` : ""}`);
    if (saving || turn !== turns) {
      data.version = "";
      return saving ? changed() : load();
    }
    if (held(got, data)) {
      data.sync = got.sync;
      return changed();
    }
    if (!got.same) {
      lay(got.tasks || [], { source: got.source, started });
      Object.assign(data, { tasks: got.tasks || [], lists: got.lists || [], today: got.today || "" });
    }
    Object.assign(data, { version: got.version || "", sync: got.sync || null, source: got.source || "", error: "",
                          loaded: true });
  } catch (e) {
    data.error = e.message || "No answer";
  }
  changed();
}

// Tasks done too long ago for the answer above, opened from a #N in a conversation (#6058): kept apart, as the views and
// their counts don't have them
export const old = [];

export const numbered = n => data.tasks.find(t => Number(t.number) === n);
// Task n, asked from the computer when the view hasn't it (just added, or done long ago); null when there is none.
// Throws when nobody can say: the computer is off
export async function findTask(n) {
  if (numbered(n)) return numbered(n);
  await load();
  if (numbered(n)) return numbered(n);
  const r = await fetch(`/api/tasks/${n}`).catch(() => null);
  if (r?.status === 404) return null;
  if (!r?.ok) throw new Error(`#${n} isn't in this device's copy, and the computer doesn't answer`);
  const { row } = await r.json();
  if (!row) return null;
  keepOld(row);
  return row;
}
function keepOld(task, only = false) {
  const i = old.findIndex(t => t.uid === task.uid);
  if (i >= 0) old[i] = task; else if (!only) old.push(task);
}

// A task as the answer has it now, in place of ours (a change made here, the copy's answer)
function put(task) {
  lay([task]);
  const i = data.tasks.findIndex(t => t.uid === task.uid);
  if (i < 0) data.tasks.push(task); else data.tasks[i] = task;
  keepOld(task, true);
  data.version = "";          // the next look reads it all again: our change made the copy newer
  changed();
}

export async function add(fields) {
  const { task } = await call("/api/tasks/add", fields);
  put(task);
  return task;
}

// A picture into the task's attachments (#4416): { name, data } as taskpics.js made it; the name Tasks gave it
export async function attach(uid, { name, data: picture }) {
  const got = await call("/api/tasks/attach", { uid, name, data: picture });
  put(got.task);
  return got.name;
}

// A change shown at once, and taken back when the answer says no. Notes go one at a time, as a second box's is written
// from the first's. A note goes with note_base, the one it was written from, and what changed elsewhere since is merged in; lines
// both changed save nothing, and the error's clash has the note now and both versions as one (#4778)
let turn = Promise.resolve();
export async function edit(uid, change) {
  const t = data.tasks.find(x => x.uid === uid);
  const before = t && { ...t };
  // (a Done closes the tasks inside it too)
  const moved = "done" in change || "due" in change ? [uid, ...(change.done ? openInside(uid) : [])] : [];
  const was = moved.map(u => [u, edited.get(u)]);
  for (const u of moved) edited.set(u, 0);
  // Its button's state (taskbusy.js): the opposite one's result says nothing any more
  const what = "done" in change ? (change.done ? "done" : "undone") : "", act = what && begin(uid, what);
  if (what) drop(uid, what === "done" ? "undone" : "done");
  saving++; turns++;
  if (t) {
    const { note_base: _, ...shown } = change;
    Object.assign(t, shown);
    changed();
  }
  const send = () => call("/api/tasks/edit", { uid, ...change }, EDIT_MS);
  const sent = "note" in change ? turn.then(send) : send();
  if ("note" in change) turn = sent.catch(() => {});
  try {
    const { task, undo } = await sent.finally(() => { saving--; turns++; });
    if (what === "done") went(uid, what, act, changed); else if (what) drop(uid, what, act);
    for (const u of moved) edited.set(u, Date.now());
    put(task);
    if (moved.length > 1) load();
    return { ...task, undo };          // undo: what undoEdit takes; an app from before #6034 gives none
  } catch (e) {
    for (const [u, at] of was) if (at === undefined) edited.delete(u); else edited.set(u, at);
    if (what) drop(uid, what, act);
    if (t) { Object.assign(t, before); changed(); }
    throw e;
  }
}

// A step of the user's own ticked, or opened again (#6032): drawn, it as the page shows it, at its place there, which
// may be older than the task's (a redraw waits while words are selected). Shown at once, taken back when the
// answer says no. The computer's alone, as the app's copy can't change one; one at a time, so the last tap is what stays.
// Its command is never run from here
let ticking = Promise.resolve();
export async function tickStep(uid, drawn, at, on) {
  const all = () => [data.tasks, old].map(l => l.find(t => t.uid === uid)).filter(Boolean);
  const key = keyOf(drawn, at), step = find(all()[0]?.steps || [], key);
  if (!step) throw new Error("That step isn't on the task any more");
  const entry = keep(uid, key, on, step.done);
  lay(all());
  changed();
  const sent = ticking.then(() => call("/api/tasks/step", { uid, step: key, on }));
  ticking = sent.catch(() => {});
  try {
    const { task } = await sent;
    saved(uid, entry);
    put(task);
  } catch (e) {
    forget(uid, entry);
    for (const t of all()) { const s = find(t.steps || [], key); if (s) s.done = entry.was; }
    lay(all());                  // a later tap on it still stands
    data.version = "";
    changed();
    throw e;
  }
}

// The open tasks inside a task, and inside those
export function openInside(uid, seen = new Set([uid])) {
  return inside(uid).filter(k => !k.done && !seen.has(k.uid)).flatMap(k => { seen.add(k.uid); return [k.uid, ...openInside(k.uid, seen)]; });
}

// A change taken back by its own undo: all it did is as before it, a repeat's next one, what waited, the tasks inside.
// uids: the tasks it changed
export async function undoEdit(undo, uids) {
  await call("/api/tasks/undo", { sids: undo });
  turns++;
  for (const u of uids) { edited.set(u, Date.now()); drop(u, "done"); }
  data.version = "";
  await load();
}

// MARK: Days

const pad = n => String(n).padStart(2, "0");
export const isoDay = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const dayOf = s => { const [y, m, d] = s.slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); };
export function addDays(day, n) { const d = dayOf(day); d.setDate(d.getDate() + n); return isoDay(d); }
const today = () => data.today && data.today === isoDay(new Date()) ? data.today : isoDay(new Date());

// Past its time, or a day before today: due today without a time isn't late until tomorrow
export function overdue(t) {
  if (!t.due || t.done) return false;
  if (t.due.length === 10) return t.due < today();
  const now = new Date();
  return t.due < `${isoDay(now)}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

// "Today", "Tomorrow 14:00", "Yesterday", "Fri", "4 Dec", "4 Dec 2027"
export function dayLabel(day) {
  const n = Math.round((dayOf(day) - dayOf(today())) / 86400000);
  if (n === 0) return "Today";
  if (n === 1) return "Tomorrow";
  if (n === -1) return "Yesterday";
  const d = dayOf(day);
  // In English as the rest of the page, not the locale's "su" (#4989); the dates below keep the region's order
  if (n > 1 && n < 7) return d.toLocaleDateString("en", { weekday: "short" });
  const opts = { day: "numeric", month: "short" };
  if (d.getFullYear() !== dayOf(today()).getFullYear()) opts.year = "numeric";
  return d.toLocaleDateString([], opts);
}
export const dueLabel = due => due ? dayLabel(due) + (due.length > 10 ? " " + hhmm(due.slice(11, 16)) : "") : "";

// MARK: Views

// The soonest due first, those without one last; the same due by priority, then in the user's order, a tie by number
// (Tasks' by_due, #4871). A copy from an app without rank (#4896) ranks by its priority, as no move placed it. Inside a
// task (ranked false) the order is a plan's steps' alone, as on the desktop
const rank = t => t.rank ?? (t.priority === "high" ? 0 : t.priority === "low" ? 2 : 1);
const byDue = (a, b, ranked = true) => (!a.due - !b.due) || (a.due || "").localeCompare(b.due || "") ||
  (ranked ? rank(a) - rank(b) : 0) ||
  (a.order - b.order) || ((a.number || 0) - (b.number || 0)) || (a.created || "").localeCompare(b.created || "") ||
  a.uid.localeCompare(b.uid);

const shownIn = t => !t.done || ticked.has(t.uid);

// The rows of a view: [{task, depth}], with a task's open tasks inside it under it (when opened: open, a Set of uids)
// and none twice: a task whose parent (or one further up, through open ones) is in the view goes under that one
export function rows(view, open) {
  const t0 = today();
  let picked;
  if (view === "today") picked = data.tasks.filter(t => shownIn(t) && t.due && t.due.slice(0, 10) <= t0);
  else if (view === "upcoming") picked = data.tasks.filter(t => shownIn(t) && t.due && t.due.slice(0, 10) > t0);
  else picked = data.tasks.filter(t => shownIn(t) && t.list === view);
  const byUid = new Map(data.tasks.map(t => [t.uid, t]));
  const inView = new Set(picked.map(t => t.uid));
  const upInView = t => {
    for (let p = byUid.get(t.parent), seen = 0; p && seen < 50; p = byUid.get(p.parent), seen++) {
      if (inView.has(p.uid)) return true;
      if (p.done) return false;
    }
    return false;
  };
  const top = picked.filter(t => !upInView(t)).sort(byDue);
  const out = [];
  const under = (t, depth) => {
    out.push({ task: t, depth });
    if (!open.has(t.uid) || depth > 4) return;
    const inside = data.tasks.filter(c => c.parent === t.uid && shownIn(c));
    for (const c of inside.sort((a, b) => byDue(a, b, false))) under(c, depth + 1);
  };
  for (const t of top) under(t, 0);
  return out;
}

// Upcoming's days: [{day, rows}] for its rows, by the day each top row is due
export function byDay(list) {
  const out = [];
  for (const r of list) {
    const day = r.depth === 0 ? r.task.due.slice(0, 10) : out.at(-1).day;
    if (!out.length || out.at(-1).day !== day) out.push({ day, rows: [] });
    out.at(-1).rows.push(r);
  }
  return out;
}

export const todayCount = () => data.tasks.filter(t => !t.done && t.due && t.due.slice(0, 10) <= today()).length;
export const inside = uid => data.tasks.filter(t => t.parent === uid);
export const listName = id => data.lists.find(l => l.id === id)?.name || id;
