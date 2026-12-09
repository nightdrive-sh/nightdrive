// The home's Tasks tile (home.js, #4282): tall, with Needs you's rows inside (#4283) and the count of what is due today
// at its foot. The rows are the desktop's own (taskstatus.js needsRows: Status.js's needsYou and byArrival over the
// same rows the Tasks view draws), so the tile lists the same tasks in the same order as the window's Needs you. They
// come from the app's own copy too (taskdata.js), so with the computer off the tile still has what the tasks' files
// say (waiting for you, Ready, a plan); its sessions, replies and branches to land come with its live part
// (/api/tasks/live), which tasks.js asks for on the home too while the computer answers. With the computer off and
// nothing to list (no copy, or nothing in it needs you), the tile has only a quiet icon (#4391).
// The rows are the Tasks view's own (taskrow.js, still: a tap only opens the task, no tick or Done), so they look as
// its Needs you does: the mark, the title, the line with the state's words and the number chip.
// A tap on a row opens its task's page (nightdrive:open-task, tasks.js); anywhere else, the Tasks view on Needs you.
// With nothing in Needs you the tile shows what comes next instead (#4418, Jari 4.12.: an empty tile said nothing):
// Upcoming's rows, the late ones first, each with its due, titled "Tasks · Up next", and a tap off them opens Upcoming.
// The head's chip counts only what needs you. "Nothing needs you" is left for a tile with nothing due either.
import { tallHtml, put, placeholder } from "./tile.js";
import { data as tasks, onTasks, todayCount } from "./taskdata.js";
import { model, needsRows, nextRows, onLive, Status } from "./taskstatus.js";
import { taskRow } from "./taskrow.js";

const off = () => document.body.classList.contains("machine-off");

function due() {
  if (!tasks.loaded) return "";
  const n = todayCount();
  return n ? `<span class="due"><b>${n}</b> due today</span>` : "<span>Nothing due today</span>";
}

let count = "", mode = "needs";
function body() {
  count = "";
  mode = "needs";
  if (!tasks.loaded || !Status) return off() ? placeholder("list-checks") : "";
  const m = model();
  let rows = needsRows(m);
  count = rows.length ? String(rows.length) : "";
  if (!rows.length) { rows = nextRows(m); if (rows.length) mode = "upcoming"; }
  if (!rows.length) return off() ? placeholder("list-checks") : `<div class="nt-empty">Nothing needs you</div>`;
  const lists = Object.fromEntries(m.lists.map(l => [l.id, l]));
  const now = Date.now();
  // kind "next" for Up next's rows: no day heading above them, so each says its whole due (Status.dueText)
  return `<div class="nt-rows">${rows.map(t => taskRow(t, m.states[t.id] || {},
    { kind: mode === "needs" ? "needs" : "next", showList: true, list: lists[t.list_id], now, still: true })).join("")}</div>`;
}

// A row's tap: its task's page in the Tasks view; a task no computer has numbered yet opens the view the tile shows
function tap(e) {
  const r = e.target.closest(".tk-row");
  const n = Number(tasks.tasks.find(t => t.uid === r?.dataset.uid)?.number);
  if (n) dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: n }, cancelable: true }));
  else dispatchEvent(new CustomEvent("nightdrive:tasks-view", { detail: { view: mode } }));
  return true;
}

// Only whole rows: one the body cuts off is hidden (the head's chip has the count of them all). Again on each render
// and when the tile's size changes (a turn of the iPad, the side panel)
function fit(bodyEl) {
  const rows = [...bodyEl.querySelectorAll(".tk-row")];
  for (const r of rows) r.hidden = false;
  const bottom = bodyEl.getBoundingClientRect().bottom;
  // the first cut off hides the rest too: a shorter row after it would move up into its room, out of order (#4418)
  let cut = false;
  for (const r of rows) r.hidden = cut = cut || r.getBoundingClientRect().bottom > bottom + 1;
}
// One observer on the newest tile body: home.js draws the tile anew when the tiles change (#4781)
let watched = null;
const resized = new ResizeObserver(() => watched && fit(watched));

export const tasksTile = {
  id: "tasks", name: "Tasks", size: "tall", app: "tasks", on: [onTasks, onLive], tap,
  html: () => tallHtml("Tasks · Needs you"),
  render: el => {
    put(el, ".tile-body", body());
    put(el, ".tile-title", mode === "needs" ? "Tasks · Needs you" : "Tasks · Up next");
    put(el, ".tile-chip", count);
    put(el, ".tile-foot", due());
    const b = el.querySelector(".tile-body");
    fit(b);
    if (watched !== b) { watched = b; resized.disconnect(); resized.observe(b); }
  },
};
