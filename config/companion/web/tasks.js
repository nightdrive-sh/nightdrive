// The Tasks view (#3401), opened from its card on the home (home.js), drawn as the desktop window is (#4198): the
// sidebar (taskside.js: Needs you, Running, Today, Upcoming, the projects, Done) and the view's
// list under its name and count, rows as the window's (taskrow.js). What is in a view, in what order, and what a row
// says are the window's own Status.js, Kinds.js and NewTask.js (taskstatus.js). A tap on a row opens its page in the
// list's place (taskpage.js, #4199). Narrow, as on a phone, the sidebar's rows are the view's first page instead (#6030):
// the home's tile opens it, a tap on a row slides its list in over it, and ← or the swipe back comes back to it; on its mark it is ticked done (and again, not done); its count opens its open
// tasks inside under it. A project's head has its manager's robot, which opens it in the list's place (taskpm.js, #4982).
// A task no computer has numbered yet (added on the phone) reads "new" until one does. In the app the tasks are its
// own copy, synced through the Hub (taskdata.js), so this view works with the computer off and with no network; its
// head says how the sync stands. The computer adds its sessions' states while it answers (tasklive.py).
import { esc, subscribe, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { glyph } from "./glyph.js";
import { clock } from "./region.js";
import { data, edit, findTask, load, numbered, onTasks, ticked } from "./taskdata.js";
import { loadLive, model, quickRows, shown, sources, Status } from "./taskstatus.js";
import { askDone } from "./taskask.js";
import { acting } from "./taskbusy.js";
import { clearQuick, quickHtml, quickTask } from "./taskquick.js";
import { taskRow, projectTag } from "./taskrow.js";
import { ARCHIVED, archivedHtml, sideHtml } from "./taskside.js";
import { frame, frameHtml } from "./appframe.js";
import { dropPages, keepLook, marks, popPage, pushPage, underPage } from "./pageslide.js";
import { pageSteps } from "./taskstep.js";
import { openAdd } from "./tasknew.js";
import { done } from "./todaytask.js";
import { taskPage } from "./taskpage.js";
import { pmPage } from "./taskpm.js";
import { tasksReturn } from "./taskreturn.js";
import { app, goHome, onApp, openApp, overPicture, reveal, slideOver, slidOff } from "./home.js";
import { closeViews, hold, letGo } from "./viewcover.js";
import { homeButton, linkTrouble, syncTrouble } from "./viewhead.js";

const KEEP_VIEW = "nightdrive.tasks.view";    // needs, running, today, upcoming, done or a list's id
const KEEP_MORE = "nightdrive.tasks.more";    // More's projects shown
const LOOK_MS = 3000;           // how often the open view asks again: a change from elsewhere shows within seconds
const LOOK_HOME_MS = 5000;      // on the home: its Tasks tile has Needs you's rows, the computer's part too (#4283)
const LOOK_HIDDEN_MS = 60000;   // with another view in front
const SYNC_LOOK_MS = 1000;      // the copy alone, while the app's sync is at the tasks: drawn as soon as it is through
const NARROW_PX = 720;          // under this the sidebar is a page of its own, the first
const VIEWS = ["needs", "quick", "running", "today", "upcoming", "done"];
const viewOf = id => id === ARCHIVED ? { kind: "archived" } : VIEWS.includes(id) ? { kind: id } : { kind: "list", id };
const idOf = v => v.kind === "archived" ? ARCHIVED : v.kind === "list" ? v.id : v.kind;
const NewTask = await import("./shared/NewTask.js").catch(() => null);

const box = document.querySelector("section.tasks");
box.innerHTML = frameHtml({
  title: "Tasks", label: "Views and projects", cls: "tk-app", back: homeButton(glyph("chevron-left"))
    + `<button class="af-back tk-tofirst" aria-label="Back to Tasks' lists">${glyph("chevron-left")}</button>`,
  actions: `<button class="pill quiet tk-pmbtn" aria-label="Project Manager" title="Project Manager">${glyph("bot")}</button>`
    + `<button class="pill main af-add tk-add" aria-label="Add a task">${glyph("plus")}<span>New task</span></button>`,
  body: `<div class="tk-first"></div><div class="af-list"></div><div class="tk-page"></div><div class="tk-pm"></div>`,
});
const root = box.querySelector(".tk-app"), rowsBox = box.querySelector(".af-rows");
const list = box.querySelector(".af-list"), firstBox = box.querySelector(".tk-first"), main = box.querySelector(".af-main");
const nameBox = box.querySelector(".af-name"), countBox = box.querySelector(".af-count");
const steps = pageSteps(main);
const page = taskPage(box.querySelector(".tk-page"), {
  back: () => render(),
  tick: t => tick(t),
  finish: t => finish(t),
  openNumber: n => openNumber(n),
  reload: () => look(),
  model: () => model(),
  leave: steps.back, step: steps.follow,
  // Opened from the Today view or a session's: Back goes on there, not to a list it wasn't opened from. That one opens
  // under Tasks once the step back is through, and Tasks slides off it (home.js goHome). Home hears it closed (onApp)
  away: () => {
    if (!from) return false;
    if (reopen) goHome(reopen, reopen.pic); else goHome();
    return true;
  },
  reveal: then => reveal(then, then.pic),
});
const pm = pmPage(box.querySelector(".tk-pm"), { back: () => render(), leave: steps.back, step: steps.follow,
  openNumber: n => openNumber(n) });
const pmButton = box.querySelector(".tk-pmbtn");

// The view: {kind, id} as Status.js has it. One kept from before Needs you came (today, upcoming, a list) still opens
const kept = localStorage.getItem(KEEP_VIEW) || "needs";
let view = viewOf(kept);
const fold = { open: localStorage.getItem(KEEP_MORE) === "1", keep: "" };
const opened = {};              // tasks opened to show their tasks inside: {id: true}
let from = "";                  // the view a task was opened from ("Today"), which its ← goes back to; "" for these lists
let reopen = null;              // with it: opens again what the task was opened from, a session's view (detail.js)
let places = [];                // Needs you's rows as last shown, in their places while it stays open (#4195)
let shownHtml = { side: "", list: "", head: "" };

// Narrow, the sidebar's rows are a page and a view another over it (pageslide.js), as an iPhone app's; first: that page
// is what shows, or what a task's page is over. Its rows are the sidebar's own element, moved to where they show
let first = false;
const VIEW_PAGE = "view";       // whose pages the lists are (pageslide.js owner)
const narrow = () => root.classList.contains("narrow");
const setFirst = on => { first = on; root.classList.toggle("first", on); };
const toFirst = () => popPage(main, () => { setFirst(true); render(); });
const measure = frame(root, { narrowPx: NARROW_PX, onNarrow: on => {
  (on ? firstBox : box.querySelector(".af-side")).append(rowsBox);
  // Beside the list now, or a page again: the list that shows stays in sight either way
  if (!on) { setFirst(false); dropPages(main, VIEW_PAGE); }
  else if (!first) underPage(main, { back: steps.back, owner: VIEW_PAGE, pop: toFirst });
  render();
  steps.follow();
} }).measure;

function showView(id) {
  view = viewOf(id);
  localStorage.setItem(KEEP_VIEW, id);
  ticked.clear();
  places = [];
}

// A tap in the sidebar, on the first page or on Archived's: narrow, the view comes over what shows, and goes back to it
function setView(id) {
  page.close();
  pm.close();
  if (narrow()) {
    const was = { first, view, top: (first ? firstBox : list).scrollTop };
    pushPage(main, () => { setFirst(false); showView(id); render(); list.scrollTop = 0; }, { back: steps.back, owner: VIEW_PAGE, mark: first ? "" : idOf(view),
      pop: () => popPage(main, () => {
        view = was.view;
        places = [];
        setFirst(was.first);
        render();
        (first ? firstBox : list).scrollTop = was.top;      // WebKit forgets it while hidden (#4376)
      }) });
  } else {
    showView(id);
    render();
    list.scrollTop = 0;
  }
  steps.follow();
}

// In from the home: narrow, the first page with nothing over it, whatever was open when Tasks was left
function enter() {
  openApp("tasks");
  setFirst(true);         // before it is measured: turning narrow would put the list last open over the first page
  measure();
  if (!narrow()) return setFirst(false);
  page.close();
  pm.close();
  dropPages(main);
  setFirst(true);
  render();
  firstBox.scrollTop = 0;
  steps.follow();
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

// The project shown was removed: Needs you, or the first page where that is what it was over
function gone() {
  view = { kind: "needs" };
  if (!narrow() || first) return;
  dropPages(main, VIEW_PAGE);
  setFirst(true);
  steps.follow();
}

function render() {
  const m = model();
  if (!m) {
    list.innerHTML = `<div class="tk-empty">Tasks' code didn't come with the page: reload it.</div>`;
    return;
  }
  if (view.kind === "list" && data.loaded && !data.lists.some(l => l.id === view.id)) gone();
  // The last archived project brought back (#5910): an open task's page stays, as with a project gone
  if (view.kind === "archived" && data.loaded && !data.lists.some(l => l.archived)) gone();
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
  const head = first && narrow() ? "Tasks" : (theList ? projectTag(theList) : esc(here?.name || (view.kind === "quick" ? "Quick tasks" : "")));
  const l = archived?.length ? archivedHtml(archived) : view.kind !== "quick" ? listHtml(m, rows) : quick ? quickHtml(quick)
          : `<div class="tk-empty">Quick tasks are the computer's: they show while it answers.</div>`;
  const lists = first && narrow();       // the first page: no view is picked in it, nor counted over it
  const s = sideHtml(srcs, narrow() ? {} : view), y = syncLine();
  const count = [n && !lists ? n + noun + (n === 1 ? "" : "s") : "", y].filter(Boolean).join(" · ");
  if (s !== shownHtml.side) rewrite(rowsBox, s);
  if (head !== shownHtml.head) nameBox.innerHTML = head;
  if (count !== countBox.textContent) countBox.textContent = count;
  if (l !== shownHtml.list) rewrite(list, l);
  const why = data.error || syncTrouble(data.sync);
  linkTrouble(root, why && `Tasks: ${why}`, !!data.error);
  shownHtml = { side: s, list: l, head };
  pmButton.style.display = theList && !lists ? "" : "none";       // a project's own, as the desktop list's toggle
  if (page.isOpen()) page.render(m);
  if (pm.isOpen()) pm.render();
}

// Its mark or Done: ticked, it stays in the view struck through until that changes (taskdata.js ticked)
async function tick(t) {
  if (acting(t.uid, "done")?.did === false || acting(t.uid, "undone")) return;      // on its way: not back again by a second tap
  const change = t.done ? { done: false } : await askDone(t);
  if (!change) return;
  if (change.done) ticked.add(t.uid);
  try {
    await edit(t.uid, change);
  } catch (e) {
    toast(e.message, true);
  }
}

// Done on its own page: true once it went through, and the page goes back (#6198). Undo in the message, as the desktop's:
// the page it could be opened again on is gone. Kept in its list from the start, so it holds its place there
async function finish(t) {
  const was = ticked.has(t.uid);
  ticked.add(t.uid);
  const ok = await done({ ...t, id: t.uid });
  if (!ok && !was) ticked.delete(t.uid);
  return ok;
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
  if (e.target.closest(".tk-tofirst")) return steps.back();
  if (e.target.closest(".tk-pmbtn")) {
    const l = view.kind === "list" && model()?.lists.find(x => x.id === view.id);
    return l ? pm.open(l) : null;
  }
  if (e.target.closest(".tk-add")) return openAdd({ list: !first && view.kind === "list" ? view.id : null, due: newDue() });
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
// again: opens what it was opened from again after Back; with cameFrom that is over the view it goes home from
// here: from Tasks itself, or a session's view over it
function openPage(t, cameFrom = "", again = null, here = !!again) {
  const m = model();
  if (!m) return;
  // over a page that is open already, that one's way back stays as it was
  if (!page.isOpen()) { from = cameFrom; reopen = cameFrom ? again : null; }
  const name = first ? "Tasks" : view.kind === "list" ? m.lists.find(l => l.id === view.id)?.name : sources(m, fold).find(s => s.kind === view.kind)?.name;
  // An added task's card opens it over the PM's page it is on, as a #N there does
  const over = here && !cameFrom && pm.isOpen() ? pm.hold() : null;
  if (!over) pm.close();
  page.open(t.uid, from || name || "Tasks", m, { over, then: cameFrom ? null : again,
                                               view: again?.pic || (cameFrom ? overPicture() : null) });
}

// Task n, or null once a toast has said why not, as on the desktop
async function taskOf(n) {
  try {
    const t = await findTask(n);
    if (!t) toast(`No task #${n} here.`, true);
    return t;
  } catch (e) {
    toast(e.message, true);
    return null;
  }
}

// A #N tapped in a task's page or a project manager's conversation: its task's page over it, and Back comes to the
// same place in it (#6058)
async function openNumber(n) {
  const on = () => app() + page.uid() + pm.list(), was = on();
  const t = await taskOf(n), m = model();
  if (!t || !m || on() !== was) return;         // left meanwhile
  if (page.isOpen() || !pm.isOpen()) return page.open(t.uid, "Tasks", m);
  from = "";
  reopen = null;
  page.open(t.uid, pm.name(), m, { over: pm.hold() });
}

// A Tasks run's tile in the sessions' snapshot (snapshot.js, #4073): its task, opened here. The copy is read first
// when the task isn't in it yet (the app opened with the computer off a moment ago, or a run started after the last
// look), so the tap doesn't fall through to snapshot.js's "#N is in Tasks" (#4192)
addEventListener("nightdrive:open-task", async e => {
  const n = Number(e.detail?.number);
  if (!n) return;
  e.preventDefault();
  // A #N in a session's view: one there isn't leaves the view as it is
  const known = e.detail.again && await taskOf(n);
  if (e.detail.again && (!known || !history.state?.detail)) return;       // (or closed meanwhile)
  // It stays in sight, closed as it is next, till Tasks has slid in over it (viewcover.js, #6135)
  const pic = hold();
  // From a card in a session's view: that goes first, or the task would open unseen under it
  if (history.state?.detail) {
    await new Promise(done => { addEventListener("popstate", () => setTimeout(done, 0), { once: true }); history.back(); });
  }
  if (pic && !await closeViews()) {       // (none open: the page opens in the tap's own turn)
    letGo();
    return toast("Close the view that is open first", true);
  }
  // again: from a session's view (detail.js), opened again on Back, over the view it was opened from
  const was = app(), again = e.detail.again && Object.assign(
    () => { if (was !== "tasks" && was !== "home") openApp(was); e.detail.again(); }, { session: e.detail.session, over: was, pic });
  // from the home (or Inbox over it) the first page is under the task, not the list last open
  if (was !== "tasks") {
    enter();
    // Beside the list a page left open stays: under this one, Back would come to it instead of what opened this
    if (e.detail.from) { page.close(); pm.close(); }
  } else if (pic) slideOver();
  // at once where it is known: a tap opens its page in the same turn
  const t = known || numbered(n) || await taskOf(n);
  if (t) openPage(t, was === "tasks" && again ? "" : e.detail.from, again, was === "tasks");
});

// The home's Tasks tile, away from its rows (tiletasks.js, #4283): narrow, the first page (#6030); with the sidebar
// beside the list, the view the tile shows
addEventListener("nightdrive:tasks-view", e => {
  enter();
  if (!narrow() || e.detail?.from) setView(e.detail?.view || "needs");
});

// Over the page's own Reload (taskreturn.js). views: the lists under one another, "" the first page
tasksReturn({
  page, pm, enter, setView, openPage, model,
  now: () => ({ views: [...marks(main, VIEW_PAGE), first ? "" : idOf(view)], opened: Object.keys(opened), from,
                session: reopen?.session, over: reopen?.over }),
  unfold: ids => { for (const id of ids) opened[id] = true; },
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
onApp(id => {
  if (id === "home" && from) { from = ""; keepLook(main, () => page.close(), slidOff()); }     // back in the view it was opened from
  if (id === "tasks" || id === "home") look();
});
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
