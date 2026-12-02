// The Tasks view (#3401): Today, Upcoming and each project, beside Sessions in the page's left column (its tabs). A
// tap on the circle marks a task done (and again, not done); on the row, it opens to be edited (tasksheet.js); a
// task's count (2/5) shows its open tasks inside it under it. A task no computer has numbered yet (added on the phone)
// reads "new" until one does. In the app the tasks are its own copy, synced through the Hub (taskdata.js), so this
// view works with the computer off and with no network; its line at the top says how the sync stands.
import { ask, esc, toast } from "./api.js";
import { icon } from "./icons.js";
import { byDay, data, dayLabel, dueLabel, edit, inside, listName, load, onTasks, overdue, rows, ticked,
         todayCount } from "./taskdata.js";
import { openAdd, openEdit } from "./tasksheet.js";

const KEEP_TAB = "nightdrive.tab";            // localStorage: the left column's tab, sessions or tasks
const KEEP_VIEW = "nightdrive.tasks.view";    // today, upcoming or a list's id
const LOOK_MS = 3000;           // how often the open view asks again: a change from elsewhere shows within seconds
const LOOK_HIDDEN_MS = 60000;   // with Sessions in front, for the tab's count only

const tabs = document.querySelector(".tabs");
const box = document.querySelector("section.tasks");
box.innerHTML = `<div class="tk-head"><div class="tk-views"></div><span class="tk-sync"></span>
  <button class="pill main tk-add" aria-label="Add a task">${icon("plus", 18)}<span>Add</span></button></div>
  <div class="tk-list"></div>`;
const views = box.querySelector(".tk-views"), list = box.querySelector(".tk-list"), sync = box.querySelector(".tk-sync");
let tab = localStorage.getItem(KEEP_TAB) === "tasks" ? "tasks" : "sessions";
let view = localStorage.getItem(KEEP_VIEW) || "today";
const opened = new Set();       // tasks opened to show their tasks inside
let shown = { views: "", list: "", sync: "" };

function setTab(t, look = true) {
  tab = t;
  localStorage.setItem(KEEP_TAB, t);
  document.body.classList.toggle("tab-tasks", t === "tasks");
  for (const b of tabs.querySelectorAll("[data-tab]")) b.classList.toggle("on", b.dataset.tab === t);
  if (t === "tasks" && look) load();
}

function setView(v) {
  view = v;
  localStorage.setItem(KEEP_VIEW, v);
  ticked.clear();
  render();
  list.scrollTop = 0;
}

// "Synced 14:32", "2 to send", "Offline · 2 waiting", "No Hub": the app's sync; nothing in a browser
function syncLine() {
  if (data.error) return `<span class="bad">${esc(data.error)}</span>`;
  const s = data.sync;
  if (!s) return "";
  const time = s.last ? new Date(s.last).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
  const waiting = s.pending ? `${s.pending} waiting` : "";
  if (s.reach === "noHub") return `${icon("cloud-off", 15)}<span>No Hub set</span>`;
  if (s.reach === "offline") return `${icon("cloud-off", 15)}<span>Offline${waiting ? " · " + waiting : ""}</span>`;
  if (s.pending) return `${icon("cloud", 15)}<span>${s.pending} to send</span>`;
  return time ? `${icon("cloud", 15)}<span>Synced ${time}</span>` : "";
}

function row({ task: t, depth }) {
  const n = t.inner || { open: 0, done: 0 };
  const late = overdue(t);
  const meta = [
    t.number ? `<span class="tk-num">#${t.number}</span>` : `<span class="tk-new" title="Gets its number from the computer">new</span>`,
    // Upcoming's day is its heading: a row says its time alone
    view === "upcoming" && depth === 0 ? (t.due.length > 10 ? `<span class="tk-due">${t.due.slice(11, 16)}</span>` : "")
      : t.due ? `<span class="tk-due${late ? " late" : ""}">${esc(dueLabel(t.due))}</span>` : "",
    depth === 0 && (view === "today" || view === "upcoming") ? `<span class="tk-in">${esc(listName(t.list))}</span>` : "",
    t.kind ? `<span class="tk-kind ${esc(t.kind)}">${esc(t.kind)}</span>` : "",
    t.note ? `<span class="tk-noted" aria-label="Has a note">${icon("note", 13)}</span>` : "",
  ].join("");
  return `<div class="tk-row${t.done ? " done" : ""}" style="--depth:${depth}" data-uid="${esc(t.uid)}">
    <button class="tk-check" aria-label="${t.done ? "Mark not done" : "Mark done"}">${t.done ? icon("check", 14, 3) : ""}</button>
    <div class="tk-body"><div class="tk-title">${esc(t.title || "(no title)")}</div><div class="tk-meta">${meta}</div></div>
    ${n.open ? `<button class="tk-inner${opened.has(t.uid) ? " on" : ""}" aria-label="Tasks inside">${n.done}/${n.open + n.done}${icon("chevron-right", 15)}</button>` : ""}
  </div>`;
}

const EMPTY = { today: "Nothing due today", upcoming: "Nothing coming up" };

function render() {
  const count = todayCount();
  const badge = tabs.querySelector(".count");
  if (badge) badge.textContent = count || "";
  if (!data.lists.some(l => l.id === view) && view !== "today" && view !== "upcoming" && data.loaded) view = "today";
  const v = [["today", "Today", count], ["upcoming", "Upcoming", 0], ...data.lists.map(l => [l.id, l.name, 0])]
    .map(([id, name, c]) => `<button class="tk-view${id === view ? " on" : ""}" data-view="${esc(id)}">${esc(name)}${c ? `<b>${c}</b>` : ""}</button>`)
    .join("");
  const rs = rows(view, opened);
  let l;
  if (!data.loaded) l = data.error ? "" : `<div class="tk-empty">Loading…</div>`;
  else if (!rs.length) l = `<div class="tk-empty">${EMPTY[view] || "No open tasks"}</div>`;
  else if (view === "upcoming") l = byDay(rs).map(g => `<div class="tk-day">${esc(dayLabel(g.day))}</div>${g.rows.map(row).join("")}`).join("");
  else l = rs.map(row).join("");
  const s = syncLine();
  if (v !== shown.views) views.innerHTML = v;
  if (l !== shown.list) list.innerHTML = l;
  if (s !== shown.sync) sync.innerHTML = s;
  sync.classList.toggle("tappable", !!window.nightdrive?.settings && !!data.sync);
  shown = { views: v, list: l, sync: s };
}

async function tick(t) {
  const done = !t.done;
  const left = inside(t.uid).filter(x => !x.done);
  if (done && left.length && !await ask("Tasks inside", `"${t.title}" has ${left.length} open task${left.length === 1 ? "" : "s"} inside. Mark ${left.length === 1 ? "it" : "them"} done too?`, "All done")) return;
  if (done) ticked.add(t.uid);
  try {
    await edit(t.uid, { done });
  } catch (e) {
    toast(e.message, true);
  }
}

tabs.addEventListener("click", e => {
  const b = e.target.closest("[data-tab]");
  if (b) setTab(b.dataset.tab);
});
box.addEventListener("click", e => {
  const v = e.target.closest("[data-view]");
  if (v) return setView(v.dataset.view);
  if (e.target.closest(".tk-add")) {
    const into = data.lists.some(l => l.id === view) ? view : null;
    return openAdd({ list: into, due: view === "today" ? data.today : null });
  }
  if (e.target.closest(".tk-sync.app")) return window.nightdrive.settings();
  const r = e.target.closest(".tk-row");
  const t = r && data.tasks.find(x => x.uid === r.dataset.uid);
  if (!t) return;
  if (e.target.closest(".tk-check")) return tick(t);
  if (e.target.closest(".tk-inner")) {
    opened.has(t.uid) ? opened.delete(t.uid) : opened.add(t.uid);
    return render();
  }
  openEdit(t);
});

onTasks(render);
setTab(tab, false);
render();
load();
// The view asks again every few seconds while it is in front, and seldom behind Sessions (for its tab's count)
let lastLook = Date.now();
setInterval(() => {
  if (document.visibilityState !== "visible") return;
  const every = tab === "tasks" ? LOOK_MS : LOOK_HIDDEN_MS;
  if (Date.now() - lastLook >= every) { lastLook = Date.now(); load(); }
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && tab === "tasks") { lastLook = Date.now(); load(); }
});
