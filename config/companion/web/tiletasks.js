// The home's Tasks tile (home.js, #4282): tall, with Needs you's rows inside (#4283) and the count of what is due today
// at its foot. The rows are the desktop's own (taskstatus.js needsRows: Status.js's needsYou and byArrival over the
// same rows the Tasks view draws), so the tile lists the same tasks in the same order as the window's Needs you. They
// come from the app's own copy too (taskdata.js), so with the computer off the tile still has what the tasks' files
// say (waiting for you, Ready, a plan); its sessions, replies and branches to land come with its live part
// (/api/tasks/live), which tasks.js asks for on the home too while the computer answers.
// A tap on a row opens its task's page (nightdrive:open-task, tasks.js); anywhere else, the Tasks view on Needs you.
import { esc } from "./api.js";
import { tallHtml, put } from "./tile.js";
import { data as tasks, onTasks, todayCount } from "./taskdata.js";
import { model, needsChip, needsRows, onLive, Status } from "./taskstatus.js";

function due() {
  if (!tasks.loaded) return "";
  const n = todayCount();
  return n ? `<span class="due"><b>${n}</b> due today</span>` : "<span>Nothing due today</span>";
}

// One row: its reason's chip, the title with its number, and the line under it the Tasks view's row has (Status.subline)
function row(t, st) {
  const chip = needsChip(t, st);
  const sub = Status.subline(t, st);
  return `<button class="nt-row" data-number="${t.number || ""}" aria-label="${esc(chip.word + ": " + t.title)}">
    <span class="nt-chip ${chip.tint}">${chip.word}</span>
    <span class="nt-text"><span class="nt-title">${esc(t.title)}</span> ${t.number ? `<span class="nt-num">#${t.number}</span>` : ""}
      ${sub ? `<span class="nt-sub">${esc(sub)}</span>` : ""}</span></button>`;
}

let count = "";
function body() {
  count = "";
  if (!tasks.loaded || !Status) return "";
  const m = model();
  const rows = needsRows(m);
  count = rows.length ? String(rows.length) : "";
  if (!rows.length) return `<div class="nt-empty">Nothing needs you</div>`;
  return `<div class="nt-rows">${rows.map(t => row(t, m.states[t.id] || {})).join("")}</div>`;
}

// A row's tap: its task's page in the Tasks view; a task no computer has numbered yet opens the view on Needs you
function tap(e) {
  const r = e.target.closest(".nt-row");
  const n = Number(r?.dataset.number);
  if (n) dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: n }, cancelable: true }));
  else dispatchEvent(new CustomEvent("nightdrive:tasks-view", { detail: { view: "needs" } }));
  return true;
}

// Only whole rows: one the body cuts off is hidden (the head's chip has the count of them all). Again on each render
// and when the tile's size changes (a turn of the iPad, the side panel)
function fit(bodyEl) {
  const rows = [...bodyEl.querySelectorAll(".nt-row")];
  for (const r of rows) r.hidden = false;
  const bottom = bodyEl.getBoundingClientRect().bottom;
  for (const r of rows) r.hidden = r.getBoundingClientRect().bottom > bottom + 1;
}
const watched = new WeakSet();

export const tasksTile = {
  id: "tasks", name: "Tasks", size: "tall", app: "tasks", on: [onTasks, onLive], tap,
  html: () => tallHtml("Tasks · Needs you"),
  render: el => {
    put(el, ".tile-body", body());
    put(el, ".tile-chip", count);
    put(el, ".tile-foot", due());
    const b = el.querySelector(".tile-body");
    fit(b);
    if (!watched.has(b)) { watched.add(b); new ResizeObserver(() => fit(b)).observe(b); }
  },
};
