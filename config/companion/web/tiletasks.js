// The home's Tasks tile (home.js, #4282): tall, with the rows of Needs you (#4283) or of Today inside, as the switch at
// its head's right says (#4987, Jari 10.12.: the tile hopped between Needs you and what came next by itself, so what it
// showed changed under the eye). The switch stays where it was put, on this device over a restart too (localStorage),
// and each of its halves has its view's count, so both are seen without a tap; the line "29 due today" at the foot went
// with it. An empty view says so ("Nothing needs you") rather than showing the other.
// The rows are the desktop's own (taskstatus.js needsRows, todayRows: Status.js's shown over the same rows the Tasks
// view draws), so the tile lists the same tasks in the same order as the window's Needs you and Today. They come from
// the app's own copy too (taskdata.js), so with the computer off the tile still has what the tasks' files say (waiting
// for you, Ready, a plan; what is due); its sessions, replies and branches to land come with its live part
// (/api/tasks/live), which tasks.js asks for on the home too while the computer answers. With the computer off too
// an empty list says it is empty (#6089; a quiet icon before, #4391).
// The rows are the Tasks view's own (taskrow.js, still: a tap only opens the task, no tick or Done), so they look as
// its views do: the mark, the title, the line with the state's words and the number chip.
// A tap on a row opens its task's page (nightdrive:open-task, tasks.js); on the switch, its view here; anywhere else,
// the Tasks view on the tile's view.
import { esc } from "./api.js";
import { put } from "./tile.js";
import { load, data as tasks, onTasks } from "./taskdata.js";
import { model, needsRows, todayRows, liveComing, liveKnown, onLive, Status } from "./taskstatus.js";
import { taskRow } from "./taskrow.js";
import { by, line, list, row } from "./tilefaces.js";
import { came, recall, remember, waiting } from "./tilewait.js";

const KEEP = "nightdrive.home.tasks";      // localStorage: "needs" or "today", the switch's last place
const KEPT_ROWS = 12;                      // of the last look, for the next opening (tilewait.js): more than a tile has room for
const VIEWS = { needs: { name: "Needs you", empty: "Nothing needs you" }, today: { name: "Today", empty: "Nothing due today" } };

let mode = "needs";
try { if (VIEWS[localStorage.getItem(KEEP)]) mode = localStorage.getItem(KEEP); } catch { /* none kept */ }

// The switch: both views with their counts, the one shown lit. Counts only once the tasks are read
function segs(counts) {
  return Object.entries(VIEWS).map(([v, { name }]) => {
    const n = counts ? counts[v] : "";
    return `<button class="${v === mode ? "on" : ""}" data-view="${v}" role="tab" aria-selected="${v === mode}">${esc(name)}${
      n ? `<b>${n}</b>` : ""}</button>`;
  }).join("");
}

// The body and the switch's counts
function draw() {
  // The last look stays until the computer's part is in too: without it a row that a session put there went and came back
  const last = (!tasks.loaded || !Status || liveComing()) && recall(`tasks-${mode}`);
  if (last) return last;
  if (!tasks.loaded || !Status) return { body: waiting("tasks", tasks.error || !Status), counts: null };
  came("tasks");
  const m = model();
  const lists = { needs: needsRows(m), today: todayRows(m) };
  const counts = { needs: lists.needs.length, today: lists.today.length };
  const rows = lists[mode];
  if (!rows.length) {
    const none = { body: `<div class="nt-empty">${VIEWS[mode].empty}</div>`, counts };
    if (liveKnown()) remember(`tasks-${mode}`, none);
    return none;
  }
  const byId = Object.fromEntries(m.lists.map(l => [l.id, l]));
  const now = Date.now();
  // kind "today" for Today's rows: a time alone for what is due today, the whole due for a late one (Status.dueText)
  const html = rows.map(t => taskRow(t, m.states[t.id] || {},
    { kind: mode, showList: true, list: byId[t.list_id], now, still: true }));
  const body = some => `<div class="nt-rows">${some.join("")}</div>`;
  if (liveKnown()) remember(`tasks-${mode}`, { body: body(html.slice(0, KEPT_ROWS)), counts });
  return { body: body(html), counts };
}

// Smaller than its rows whole (#5960): what needs you, else what is due today, whichever has any; the switch isn't there
function small() {
  if (!tasks.loaded || !Status) return null;
  const m = model(), needs = needsRows(m), kind = needs.length ? "needs" : "today";
  return { rows: needs.length ? needs : todayRows(m), kind, words: needs.length ? "need you" : "today",
           listOf: t => m.lists.find(l => l.id === t.list_id)?.name || "" };
}
function brief() {
  const s = small();
  if (!s) return "";
  const n = s.rows.length;
  return n ? `<span class="due"><b>${n}</b> ${n === 1 && s.kind === "needs" ? "needs you" : s.words}</span>` : "<span>Nothing due</span>";
}
function face(at) {
  const s = small();
  if (!s?.rows.length) return "";
  const chip = `${s.rows.length} ${s.words}`, [t] = s.rows;
  // The day before the project on the second line, so the title has the row's whole width (#5996); a late one in the
  // Tasks view's colour for it (taskrow.js)
  const under = t => {
    const due = Status.dueText(t, s.kind);
    const html = by(due && (t.overdue ? `<i class="tf-late">${esc(due)}</i>` : esc(due)), esc(s.listOf(t)));
    return html && { html };
  };
  if (at === 2) return line("list-checks", "Tasks", chip, t.title, under(t));
  return list("list-checks", "Tasks", chip, s.rows.slice(0, at > 3 ? 4 : 3).map(t =>
    row("", t.title, under(t), "", ` data-uid="${esc(t.uid)}"`)));
}

const status = () => tasks.loaded && Status ? { empty: "Nothing due" } : { failed: tasks.error || !Status };

// A tap on the switch: its view here, kept; on a row: its task's page in the Tasks view; a task no computer has
// numbered yet, or the rest of the tile, opens the view the tile shows (false: home.js opens it)
function tap(e) {
  const seg = e.target.closest(".nt-segs [data-view]");
  if (seg) {
    mode = seg.dataset.view;
    try { localStorage.setItem(KEEP, mode); } catch { /* this page alone has it */ }
    const tile = seg.closest(".tile");
    if (tile) {
      tasksTile.render(tile);
      // the render drew the switch anew: a keyboard's focus goes to the half just picked, not off the page
      if (document.activeElement === document.body || !tile.contains(document.activeElement))
        tile.querySelector(`.nt-segs [data-view="${mode}"]`)?.focus({ preventScroll: true });
    }
    return true;
  }
  const r = e.target.closest("[data-uid]");
  // A row of the look kept from the last time, tapped before the tasks have come: its page once they have
  if (r?.dataset.uid && !tasks.loaded && !e.waited) {
    load().finally(() => tap({ target: r, waited: true }));
    return true;
  }
  const n = Number(tasks.tasks.find(t => t.uid === r?.dataset.uid)?.number);
  if (n) dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: n }, cancelable: true }));
  // (small it has no switch, and shows a list of its own choosing)
  else dispatchEvent(new CustomEvent("nightdrive:tasks-view", { detail: { view: e.target.closest(".tile.low") && small()?.kind || mode } }));
  return true;
}

// Only whole rows: one the body cuts off is hidden (the switch has the count of them all). Again on each render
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
  id: "tasks", name: "Tasks", size: "tall", icon: "list-checks", app: "tasks", on: [onTasks, onLive], tap, brief, face, status, keeps: liveKnown, coming: liveComing,
  // tile.js tallHtml's head with the switch in the chip's place, and no foot
  html: () => `<div class="tile-head"><span class="tile-title">Tasks</span><span class="spacer"></span>
    <div class="nt-segs" role="tablist" aria-label="Tasks shown"></div></div><div class="tile-body"></div>`,
  render: el => {
    const { body, counts } = draw();
    put(el, ".tile-body", body);
    put(el, ".nt-segs", segs(counts));
    const b = el.querySelector(".tile-body");
    fit(b);
    if (watched !== b) { watched = b; resized.disconnect(); resized.observe(b); }
  },
};
