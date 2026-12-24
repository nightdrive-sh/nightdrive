// The Tasks view (#3401), opened from its card on the home (home.js), drawn as the desktop window is (#4198): the
// sidebar (taskside.js: Needs you, Running, Today, Upcoming, the projects, Done; a drawer on a phone) and the view's
// list under its name and count, rows as the window's (taskrow.js). What is in a view, in what order, and what a row
// says are the window's own Status.js, Kinds.js and NewTask.js (taskstatus.js). A tap on a row opens its page in the
// list's place (taskpage.js, #4199); on its mark it is ticked done (and again, not done); its count opens its open
// tasks inside under it. A project's head has its manager's robot, which opens it in the list's place (taskpm.js, #4982).
// A task no computer has numbered yet (added on the phone) reads "new" until one does. In the app the tasks are its
// own copy, synced through the Hub (taskdata.js), so this view works with the computer off and with no network; its
// head says how the sync stands. The computer adds its sessions' states while it answers (tasklive.py).
import { ask, esc, subscribe, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { glyph } from "./glyph.js";
import { clock } from "./region.js";
import { data, edit, inside, load, onTasks, ticked } from "./taskdata.js";
import { live, loadLive, model, quickRows, shown, sources, Status } from "./taskstatus.js";
import { clearQuick, quickHtml, quickTask } from "./taskquick.js";
import { taskRow, projectTag } from "./taskrow.js";
import { ARCHIVED, archivedHtml, sideHtml } from "./taskside.js";
import { frame, frameHtml } from "./appframe.js";
import { openAdd } from "./tasknew.js";
import { taskPage } from "./taskpage.js";
import { pmPage } from "./taskpm.js";
import { app, onApp, openApp } from "./home.js";
import { homeButton, linkTrouble, syncTrouble } from "./viewhead.js";

const KEEP_VIEW = "nightdrive.tasks.view";    // needs, running, today, upcoming, done or a list's id
const KEEP_MORE = "nightdrive.tasks.more";    // More's projects shown
const LOOK_MS = 3000;           // how often the open view asks again: a change from elsewhere shows within seconds
const LOOK_HOME_MS = 5000;      // on the home: its Tasks tile has Needs you's rows, the computer's part too (#4283)
const LOOK_HIDDEN_MS = 60000;   // with another view in front
const SYNC_LOOK_MS = 1000;      // the copy alone, while the app's sync is at the tasks: drawn as soon as it is through
const NARROW_PX = 720;          // under this the sidebar is a drawer over the list
const VIEWS = ["needs", "quick", "running", "today", "upcoming", "done"];
const viewOf = id => id === ARCHIVED ? { kind: "archived" } : VIEWS.includes(id) ? { kind: id } : { kind: "list", id };
const NewTask = await import("./shared/NewTask.js").catch(() => null);

const box = document.querySelector("section.tasks");
box.innerHTML = frameHtml({
  title: "Tasks", label: "Views and projects", cls: "tk-app", back: homeButton(glyph("chevron-left")),
  actions: `<button class="pill quiet tk-pmbtn" aria-label="Project Manager" title="Project Manager">${glyph("bot")}</button>`
    + `<button class="pill main af-add tk-add" aria-label="Add a task">${glyph("plus")}<span>New task</span></button>`,
  body: `<div class="af-list"></div><div class="tk-page"></div><div class="tk-pm"></div>`,
});
const root = box.querySelector(".tk-app"), rowsBox = box.querySelector(".af-rows");
const list = box.querySelector(".af-list");
const nameBox = box.querySelector(".af-name"), countBox = box.querySelector(".af-count");
const showDrawer = frame(root, { narrowPx: NARROW_PX });
const page = taskPage(box.querySelector(".tk-page"), {
  back: () => render(),
  tick: t => tick(t),
  reload: () => look(),
  model: () => model(),
});
const pm = pmPage(box.querySelector(".tk-pm"), { back: () => render() });
const pmButton = box.querySelector(".tk-pmbtn");

// The view: {kind, id} as Status.js has it. One kept from before Needs you came (today, upcoming, a list) still opens
const kept = localStorage.getItem(KEEP_VIEW) || "needs";
let view = viewOf(kept);
const fold = { open: localStorage.getItem(KEEP_MORE) === "1", keep: "" };
const opened = {};              // tasks opened to show their tasks inside: {id: true}
let places = [];                // Needs you's rows as last shown, in their places while it stays open (#4195)
let shownHtml = { side: "", list: "", head: "" };

function setView(id) {
  view = viewOf(id);
  localStorage.setItem(KEEP_VIEW, id);
  ticked.clear();
  places = [];
  page.close();
  pm.close();
  showDrawer(false);
  render();
  list.scrollTop = 0;
}

// "Synced 14:32", "2 to send", "Offline · 2 waiting", "No Hub set": the app's sync, after the count under the view's name
// as in Notes and Inbox; nothing in a browser. A phone's head has no such line: what is wrong is a mark there (render)
function syncLine() {
  if (data.error) return data.error;
  const s = data.sync;
  // syncing: the copy is being brought up to date, and what shows waits for it (synchold.js, #5239)
  return s ? syncTrouble(s) || (s.syncing ? "Syncing…" : s.last ? `Synced ${clock(new Date(s.last))}` : "") : "";
}

// TaskList.qml's words for an empty view
const EMPTY = {
  needs: "Nothing waits for you. Claude's questions, its finished work and what a session waits on come here.",
  running: "No session runs now. A task whose session works or asks you something comes here, from every project.",
  today: "Nothing due today.", upcoming: "Nothing has a due.", done: "Nothing done in the last two days.",
};

function listHtml(m, rows) {
  if (!data.loaded) return data.error ? "" : `<div class="tk-empty">Loading…</div>`;
  if (!rows.length) return `<div class="tk-empty">${esc(EMPTY[view.kind] || "No open tasks.")}</div>`;
  const sections = view.kind === "upcoming" || view.kind === "list";
  const lists = Object.fromEntries(m.lists.map(l => [l.id, l]));
  const now = Date.now();
  let section = null;
  return rows.map(r => {
    const head = sections && r.section !== section && r.section
      ? `<div class="tk-day${r.section === "Overdue" ? " late" : ""}">${esc(r.section)}</div>` : "";
    section = r.section;
    return head + taskRow(r, m.states[r.id] || {}, { kind: view.kind, showList: view.kind !== "list", open: !!opened[r.id],
                                                     list: lists[r.list_id], now });
  }).join("");
}

function render() {
  const m = model();
  if (!m) {
    list.innerHTML = `<div class="tk-empty">Tasks' code didn't come with the page: reload it.</div>`;
    return;
  }
  if (view.kind === "list" && data.loaded && !data.lists.some(l => l.id === view.id)) view = { kind: "needs" };
  // The last archived project brought back (#5910): an open task's page stays, as with a project gone
  if (view.kind === "archived" && data.loaded && !data.lists.some(l => l.archived)) view = { kind: "needs" };
  // A project not pinned stays in sight under a closed More while it is shown
  fold.keep = view.kind === "list" ? view.id : view.kind === "archived" ? ARCHIVED : "";
  const srcs = sources(m, fold);
  const here = srcs.find(s => s.kind === view.kind && (s.kind !== "list" || s.id === view.id));
  const archived = view.kind === "archived" ? Status.archivedRows(m.lists, m.rows) : null;
  const theList = view.kind === "list" ? m.lists.find(l => l.id === view.id) : null;
  // Quick tasks (taskquick.js) are the computer's rows, not tasks; with the computer off it says so
  const quick = view.kind === "quick" ? quickRows() : null;
  const rows = quick ? [] : shown(m, { ...view, name: here?.name || theList?.name || "" }, opened, places);
  if (view.kind === "needs") places = rows.map(r => r.id);
  const n = quick ? quick.length : archived ? archived.length : rows.filter(r => !r.depth).length;
  const noun = quick ? " quick task" : archived ? " project" : " task";
  const head = (theList ? projectTag(theList) : esc(here?.name || (view.kind === "quick" ? "Quick tasks" : "")));
  const l = archived?.length ? archivedHtml(archived) : view.kind !== "quick" ? listHtml(m, rows) : quick ? quickHtml(quick)
          : `<div class="tk-empty">Quick tasks are the computer's: they show while it answers.</div>`;
  const s = sideHtml(srcs, view), y = syncLine();
  const count = [n ? n + noun + (n === 1 ? "" : "s") : "", y].filter(Boolean).join(" · ");
  if (s !== shownHtml.side) rewrite(rowsBox, s);
  if (head !== shownHtml.head) nameBox.innerHTML = head;
  if (count !== countBox.textContent) countBox.textContent = count;
  if (l !== shownHtml.list) rewrite(list, l);
  const why = data.error || syncTrouble(data.sync);
  linkTrouble(root, why && `Tasks: ${why}`, !!data.error);
  shownHtml = { side: s, list: l, head };
  pmButton.style.display = theList ? "" : "none";       // a project's own, as the desktop list's toggle
  if (page.isOpen()) page.render(m);
  if (pm.isOpen()) pm.render();
}

// The user's Done, as the desktop's (TaskEdits.toggleDone): steps of their own not ticked ask first (#4205), and yes
// ticks them in the same change; then open tasks inside, which go with it. First of all, what still waits (#4303): its
// run's files uncommitted on the computer (live), or the task's waiting; yes sends anyway
async function tick(t) {
  const done = !t.done;
  const held = done && Status ? Status.waitsStill({ ...t, uncommitted: live.uncommitted[t.uid] || null }) : [];
  if (held.length && !await ask(`${t.number ? "#" + t.number : "It"} still waits: ${held.join("; ")}. Done anyway?`, "Claude said it is done, but this isn't yet: Done leaves it as it is.", "Done anyway")) return;
  const todo = done ? (t.steps || []).filter(x => !x.done) : [];
  if (todo.length) {
    const names = todo.slice(0, 3).map(x => x.text).join("; ") + (todo.length > 3 ? ` and ${todo.length - 3} more` : "");
    const n = todo.length === 1 ? "1 step" : `${todo.length} steps`;
    if (!await ask(`${n} not ticked: ${names}. Done?`, `${t.number ? "#" + t.number : "It"} waits for ${todo.length === 1 ? "this step" : "these steps"} of yours: yes ticks ${todo.length === 1 ? "it" : "them"} with the Done.`, todo.length === 1 ? "Done it" : "Done them")) return;
  }
  const left = inside(t.uid).filter(x => !x.done);
  if (done && left.length && !await ask("Tasks inside", `"${t.title}" has ${left.length} open task${left.length === 1 ? "" : "s"} inside. Mark ${left.length === 1 ? "it" : "them"} done too?`, "All done")) return;
  if (done) ticked.add(t.uid);
  try {
    await edit(t.uid, { done, ...(todo.length ? { steps_done: true } : {}), ...(held.length ? { anyway: true } : {}) });
  } catch (e) {
    toast(e.message, true);
  }
}

// A new task's due as the window gives it (NewTask.due): today's, so it shows in Today at once
function newDue() {
  const d = NewTask?.due(view, data.today || "");
  return d ? d.day + (d.time ? "T" + d.time : "") : null;
}

box.addEventListener("click", e => {
  const v = e.target.closest("[data-view]");
  if (v) return setView(v.dataset.view);
  if (e.target.closest("[data-more]")) {
    fold.open = !fold.open;
    localStorage.setItem(KEEP_MORE, fold.open ? "1" : "");
    return render();
  }
  if (e.target.closest(".af-menu, .af-scrim")) return;     // appframe.js's
  if (e.target.closest(".tk-pmbtn")) {
    const l = view.kind === "list" && model()?.lists.find(x => x.id === view.id);
    return l ? pm.open(l) : null;
  }
  if (e.target.closest(".tk-add")) return openAdd({ list: view.kind === "list" ? view.id : null, due: newDue() });
  const q = e.target.closest(".tk-quick");
  if (q) return quickTap(q.dataset.quick, !!e.target.closest(".tk-quick-done"));
  const r = e.target.closest(".tk-row");
  const t = r && data.tasks.find(x => x.uid === r.dataset.uid);
  if (!t) return;
  if (e.target.closest(".tk-done, .tk-tick")) return tick(t);
  if (e.target.closest(".tk-inner")) {
    opened[t.uid] ? delete opened[t.uid] : opened[t.uid] = true;
    return render();
  }
  openPage(t);
});

// A quick task's ✓ clears it; a tap on a step's row opens its task (a notification's thing is the computer's to open)
async function quickTap(id, done) {
  if (done) {
    const p = clearQuick(id);       // takes it from the rows before it asks: drawn without it at once
    render();
    if (!await p) look();
    return;
  }
  const n = quickTask(id);
  const t = n && data.tasks.find(x => Number(x.number) === n);
  if (t) openPage(t);
}

// The view's name for the page's Back (the desktop's backTo): a project's, or Needs you, Today …
function openPage(t) {
  const m = model();
  if (!m) return;
  const name = view.kind === "list" ? m.lists.find(l => l.id === view.id)?.name : sources(m, fold).find(s => s.kind === view.kind)?.name;
  pm.close();          // a run's tile opens its task over the PM's page: one page at a time
  page.open(t.uid, name || "Tasks", m);
}

// A Tasks run's tile in the sessions' snapshot (snapshot.js, #4073): its task, opened here. The copy is read first
// when the task isn't in it yet (the app opened with the computer off a moment ago, or a run started after the last
// look), so the tap doesn't fall through to snapshot.js's "#N is in Tasks" (#4192)
addEventListener("nightdrive:open-task", async e => {
  const n = Number(e.detail?.number);
  if (!n) return;
  e.preventDefault();
  openApp("tasks");
  const find = () => data.tasks.find(x => x.number && Number(x.number) === n);
  if (!find()) { lastLook = Date.now(); await load(); }
  const t = find();
  if (t) openPage(t); else toast(`#${n} isn't in Tasks' copy`, true);
});

// The home's Tasks tile, away from its rows (tiletasks.js, #4283): the view on Needs you
addEventListener("nightdrive:tasks-view", e => {
  setView(e.detail?.view || "needs");
  openApp("tasks");
});

// The tasks (from the copy in the app) and the computer's part of them, asked for together
async function look() {
  lastLook = Date.now();
  await Promise.all([load(), loadLive()]);
  render();
}

// While the app's sync is at the tasks the page holds what it shows (synchold.js, #5239): it asks the copy alone each
// second then, so the synced tasks come as soon as the pull is through, without the computer's part each time (with
// the computer off the app holds that request until it knows, up to 6 s)
let copying = false, lastCopy = 0;
async function copyLook() {
  if (copying || Date.now() - lastCopy < SYNC_LOOK_MS) return;
  copying = true;
  lastCopy = Date.now();
  try { await load(); } finally { copying = false; }
}

onTasks(render);
// An open page shows what its session does and asks (taskthread.js): with the sessions' state as it comes, or an
// answered card would stay there, its buttons live, until the next look (#5765)
subscribe(() => {
  if (page.isOpen()) page.render(model());
  if (pm.isOpen()) pm.render();
});
onApp(id => { if (id === "tasks" || id === "home") look(); });
render();
let lastLook = 0;
look();
// The view asks again every few seconds while it is in front, the home's tile a little less often, seldom behind
// another view
setInterval(() => {
  if (document.visibilityState !== "visible") return;
  const every = app() === "tasks" ? LOOK_MS : app() === "home" ? LOOK_HOME_MS : LOOK_HIDDEN_MS;
  if (Date.now() - lastLook >= every) look();
  else if (data.sync?.syncing && every < LOOK_HIDDEN_MS) copyLook();
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && (app() === "tasks" || app() === "home")) look();
});
