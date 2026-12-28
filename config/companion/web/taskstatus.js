// What the Tasks view shows, worked out by the desktop's own Status.js and Kinds.js (#4198), shared as they are
// (shared/, lib/sharedjs.py): the sidebar's views and counts, Needs you's tasks and order, a row's state and words.
// This is the shim between them: the view's tasks (taskdata.js, GET /api/tasks: in the app its copy through the Hub)
// become rows as Tasks' `list --json` has them, with what only the computer knows (GET /api/tasks/live: its sessions,
// runs, replies read, branches to land, lib/tasklive.py) when it answers. With the computer off a task's own file
// still says why it waits, that Claude said it's ready, or that its plan is: Needs you has those.
import { acting } from "./taskbusy.js";
import { data, dueLabel, isoDay, old, overdue, ticked } from "./taskdata.js";

export const Status = await import("./shared/Status.js").catch(() => null);
// Tasks inside others as rows under them, and the tasks' order: files of their own beside it (#6197)
export const Nest = await import("./shared/Nest.js").catch(() => null);
export const Order = await import("./shared/Order.js").catch(() => null);
// A line's Markdown as plain words (#6200)
export const PlainLine = await import("./shared/PlainLine.js").catch(() => null);
export const Kinds = await import("./shared/Kinds.js").catch(() => null);

// The computer's part, kept from its last answer while it answers; empty when it doesn't (off, or a copy without it), once
// it hasn't for GONE_MS: one request that fails (the phone waking, the server starting again) took Needs you's rows away
// until the next, and a home scrolled down went up with them (#5890).
// No quick: Quick tasks (taskquick.js) is the computer's alone, a view only while it answers
const NONE = { sessions: [], runs: {}, seen: {}, last: {}, last_before: {}, lands: {}, uncommitted: {} };
const GONE_MS = 10000;     // as off.js: this long without an answer is the computer gone, not a blip
export let live = NONE;
let failing = 0;           // since when it hasn't answered (epoch ms); 0 while it does
// The time away isn't time it didn't answer: a look that failed as the phone locked would make the first after it the last
globalThis.document?.addEventListener("visibilitychange", () => { failing = 0; });
export let liveAt = 0;
const liveListeners = [];
// Drawn again when the computer's part comes (the home's Tasks tile, #4283: tasks.js asks for it on the home too)
export function onLive(fn) { liveListeners.push(fn); }

// Still on its first way: what needs you isn't whole without it (tiletasks.js keeps its last look meanwhile, #6089); not
// waited for past FIRST_MS. liveKnown: its last word holds
const FIRST_MS = 12000;
let tried = false;
let asked = 0, drawn = 0;     // an answer overtaken by a newer look's says how it was before: Land came back with it (#6199)
export const liveComing = () => !tried && performance.now() < FIRST_MS;
export const liveKnown = () => live !== NONE;
export async function loadLive() {
  const mine = ++asked;
  try {
    const r = await fetch("/api/tasks/live");
    if (!r.ok) throw new Error(String(r.status));
    const got = await r.json();
    if (mine < drawn) return;
    drawn = mine;
    live = { ...NONE, ...got };
    liveAt = Date.now();
    failing = 0;
  } catch {
    failing ||= Date.now();
    if (Date.now() - failing >= GONE_MS) live = NONE;
  }
  tried = true;
  for (const fn of liveListeners) fn(live);
}

const pad = n => String(n).padStart(2, "0");
// cli.py's now, "YYYY-MM-DDTHH:MM", local
export function nowText(d = new Date()) { return `${isoDay(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`; }
export const today = () => isoDay(new Date());

// The view's tasks as cli.py's rows (Status.js reads those). A task ticked here this look stays in its view, struck
// through, to be untouched: Status sees it open, the row draws it done (shownDone)
function row(t, open) {
  const land = live.lands[String(t.number)] || null;
  const name = data.lists.find(l => l.id === t.list)?.name || t.list;
  return {
    ...t, id: t.uid, list_id: t.list, list: name, title: t.title || "(no title)",
    done: t.done && !ticked.has(t.uid), shownDone: t.done,
    due_label: dueLabel(t.due), overdue: overdue(t),
    ready: !!t.ready_at && !t.done, plan_ready: !!t.plan_at && !t.done,
    // The tasks it waits for that are still open (#4369), as cli.py's: one not in the view is done long since
    waits_for: (t.waits_for || []).filter(n => open.has(n)),
    last: live.last[t.uid] || "", last_before: live.last_before[t.uid] || "", seen: live.seen[t.uid] || null,
    uncommitted: t.done ? null : live.uncommitted[t.uid] || null,     // its run's files waiting for a commit (#4303)
    to_land: land?.to_land || 0, land_word: land?.land_word || "", land_at: land?.land_at || 0, to_try: land?.to_try,
  };
}

// Everything the view draws from, worked out once per render: rows, their states, the lists, the inner tasks' counts
export function model() {
  if (!Status) return null;
  const open = new Set(data.tasks.filter(t => !t.done && t.number).map(t => t.number));
  const rows = data.tasks.map(t => row(t, open));
  // The count of a task's tasks inside, done ones of any age too (the answer's inner): Status.state reads {done, total}
  const counts = {};
  for (const t of data.tasks) if (t.inner && t.inner.open + t.inner.done) counts[t.uid] = { done: t.inner.done, total: t.inner.open + t.inner.done };
  // now: a task whose due is ahead waits out of Needs you, its label "Needs you at 18:00" (#4487)
  const states = {}, now = nowText();
  // Opened by its number though the views haven't it (taskdata.js old): its page's alone
  const past = old.filter(t => !data.tasks.some(x => x.uid === t.uid)).map(t => row(t, open));
  for (const t of old) if (t.inner && !counts[t.uid] && t.inner.open + t.inner.done) counts[t.uid] = { done: t.inner.done, total: t.inner.open + t.inner.done };
  for (const r of [...rows, ...past]) states[r.id] = Status.state(r, live.sessions, live.runs, counts, now);
  return { rows, past, states, lists: data.lists, today: today(), now };
}

// The sidebar's rows (Status.sources, which counts each project's as its page's heading, #5850): Needs you, Running, Today, Upcoming, the projects (More folds the rest), Done
// Quick tasks among them only while the computer says its quick tasks (quickRows, #4493)
export function sources(m, fold) {
  return Status.sources(m.rows, m.lists, m.states, m.today, m.now, fold, quickRows()?.length);
}

// The open ones, a step of a task due later held until its until passes (QuickData.qml's rows); null when the
// computer didn't say (off, or a Tasks without them): the sidebar then has no Quick tasks
export function quickRows() {
  if (!Array.isArray(live.quick)) return null;
  const now = nowText();
  return live.quick.filter(r => !r.until || r.until <= now);
}

// A view's rows, in its order and with its headings (section); a task's open tasks inside under it when opened
// (open: {id: true}). Needs you's keep their places while the view stays open (Status.keepPlaces, order: the ids)
export function shown(m, view, open, order) {
  let rs = Status.shown(view, m.rows, m.states, m.today, m.now, m.lists);
  if (view.kind === "needs") {
    // One whose Done was pressed here needs the user no more, but says how that went before it leaves (#6199)
    const going = m.rows.filter(r => order.includes(r.id) && acting(r.id, "done") && !rs.some(x => x.id === r.id));
    rs = Status.keepPlaces([...rs, ...going], order);
  }
  return Nest.nest(rs, view, m.rows, open);
}

// Needs you's rows as the desktop's view opens on them (Status.shown: needsYou, byArrival; the home's Tasks tile, #4283)
export function needsRows(m) {
  return Status.shown({ kind: "needs", name: "Needs you" }, m.rows, m.states, m.today, m.now, m.lists);
}

// Today's rows as the desktop's view has them (Status.shown: due today or late, by due; a task inside one of them goes
// under it, folded): the home's Tasks tile on Today (#4987). Its top rows only: the
// switch's count is what the window shows folded (the sidebar's ownRows may count a deeper one too)
export function todayRows(m) {
  const view = { kind: "today", name: "Today" };
  const rs = Status.shown(view, m.rows, m.states, m.today, m.now, m.lists);
  return Nest.nest(rs, view, m.rows, {}).filter(r => !r.depth);
}
