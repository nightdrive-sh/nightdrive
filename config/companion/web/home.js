// The home (#4189): the page opens on a big card for each app (Sessions, Tasks, Inbox, Notes), each with
// its name, icon and one short state; a tap opens the app's view in the page's left column, and ← in the top bar's
// corner (app.js) or a swipe from the left edge goes back to the cards. The dictation's panel beside it stays as it was.
// Inbox's card (#4200) opens its view over the whole screen instead (inbox.js), as the top bar's mailbox did: the
// list and a message side by side want the width the dictation's panel takes. Notes' (#4074) does the same (notes.js).
// An app's view is a step in the browser's history, so Back (Safari's edge gesture in a tab) goes home too; a session's
// view (detail.js) and the Inbox (inbox.js) are steps on top of it.
// A card whose app needs the computer (Sessions) dims with the computer off, as its view does (off.js, #4071); Tasks,
// Inbox (#4075) and Notes work from the app's own copy then, so their cards don't.
import { esc, store, subscribe } from "./api.js";
import { icon } from "./icons.js";
import { data as tasks, onTasks, todayCount } from "./taskdata.js";
import { openInbox } from "./inbox.js";
import { data as inbox, onInbox } from "./inboxdata.js";
import { data as notes, onNotes } from "./notedata.js";
import { openNotes } from "./notes.js";
import { edgeSwipe } from "./swipe.js";

const left = document.querySelector(".left");
const box = left.querySelector("section.home");

// What needs you: one that asks you something (a PM's too), or one that finished while you were away, not done with ✅
// and not a PM (a project manager waits for you most of the time: it would always count). app.js's title counts it too.
export function needCount(list) {
  return list.filter(s => s.state === "permission" || s.asks || (s.wants && !s.done && !s.pm)).length;
}

function sessionsState() {
  const list = store.state?.sessions || [];
  if (store.state?.cached) return "";            // the app's kept page before the computer answers: not known
  const need = needCount(list), work = list.filter(s => s.state === "working").length;
  const parts = [];
  if (need) parts.push(`<span class="need"><i></i>${need} need${need === 1 ? "s" : ""} you</span>`);
  if (work) parts.push(`<span>${work} working</span>`);
  if (!parts.length) parts.push(`<span>${list.length ? `${list.length} session${list.length === 1 ? "" : "s"}` : "No sessions"}</span>`);
  return parts.join('<span class="sep">·</span>');
}

function tasksState() {
  if (!tasks.loaded) return "";
  const n = todayCount();
  return n ? `<span class="due"><b>${n}</b> due today</span>` : "<span>Nothing due today</span>";
}

// From the Inbox's own look (inboxdata.js: the app's copy, or the computer), else the state's count
function inboxState() {
  const n = inbox.loaded ? inbox.unread : store.state?.cached ? null : store.state?.inbox?.unread;
  if (n == null) return "";
  return n ? `<span class="due"><b>${n}</b> unread</span>` : "<span>All read</span>";
}

function notesState() {
  if (!notes.loaded) return "";
  const n = notes.notes.length;
  return `<span>${n ? `${n} note${n === 1 ? "" : "s"}` : "No notes yet"}</span>`;
}

// computer: the app needs the computer, so its card dims with it off (off.js); open: it opens over the page, not as a
// view in the left column
const APPS = [
  { id: "sessions", name: "Sessions", icon: "terminal", state: sessionsState, computer: true },
  { id: "tasks", name: "Tasks", icon: "list-checks", state: tasksState },
  { id: "inbox", name: "Inbox", icon: "inbox", state: inboxState, open: openInbox },
  { id: "notes", name: "Notes", icon: "note", state: notesState, open: openNotes },
];
const VIEWS = APPS.filter(a => !a.open);

box.innerHTML = APPS.map(a => `<div class="app-card${a.computer ? " needs-computer" : ""}" role="button" tabindex="0"
    data-app="${a.id}" aria-label="${esc(a.name)}">
    <div class="app-top"><span class="app-ic">${icon(a.icon, 30, 1.8)}</span><span class="spacer"></span>${icon("chevron-right", 22)}</div>
    <div class="app-name">${esc(a.name)}</div><div class="app-state"></div></div>`).join("");

const shown = {};
function render() {
  for (const a of APPS) {
    const s = a.state();
    if (shown[a.id] === s) continue;
    shown[a.id] = s;
    box.querySelector(`[data-app="${a.id}"] .app-state`).innerHTML = s;
  }
}

let current = "home";
const listeners = [];
export const app = () => current;
export function onApp(fn) { listeners.push(fn); }

function show(id) {
  if (id !== "home" && !VIEWS.some(a => a.id === id)) id = "home";
  if (id === current) return;
  current = id;
  document.body.classList.toggle("at-home", id === "home");
  for (const a of VIEWS) document.body.classList.toggle(`app-${a.id}`, a.id === id);
  for (const fn of listeners) fn(id);
}

export function openApp(id) {
  const own = APPS.find(a => a.id === id)?.open;
  if (own) return own();
  if (id === current) return;
  if (history.state?.app) history.replaceState({ app: id }, ""); else history.pushState({ app: id }, "");
  show(id);
}

// ← and the swipe: home at once, then the history's step taken back (popstate then finds home already shown)
export function goHome() {
  show("home");
  if (history.state?.app) history.back();
}

box.addEventListener("click", e => {
  const c = e.target.closest("[data-app]");
  if (c) openApp(c.dataset.app);
});
box.addEventListener("keydown", e => {
  const c = e.target.closest("[data-app]");
  if (c && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openApp(c.dataset.app); }
});
addEventListener("popstate", () => {
  // a session's view or the Inbox closing leaves the app's step: its view stays
  if (history.state?.detail || history.state?.inbox || history.state?.notes) return;
  show(history.state?.app || "home");
});
// A reload opens the home, as opening the app does: the app's step is left as nothing to go back to
if (history.state?.app) history.replaceState(null, "");

// The swipe from the body's left edge slides the open app's view off its column, the cards under it (app.css .peek);
// not one in a view or a box open over it, which has its own
// Sessions' view is the sessions' snapshot instead while the app shows one (snapshot.js, #4073: imported before this)
const swipe = (el, id, also = () => true) => edgeSwipe(el, () => { goHome(); el.style.transform = ""; },
  { from: document.body, when: e => current === id && also() && !e.target.closest(".detail, .scrim") });
const snapped = () => document.body.classList.contains("has-snap");
for (const a of VIEWS) swipe(left.querySelector(`section.${a.id}`), a.id, a.id === "sessions" ? () => !snapped() : undefined);
const snap = left.querySelector(".snap");
if (snap) swipe(snap, "sessions", snapped);

document.body.classList.add("at-home");
subscribe(render);
onTasks(render);
onNotes(render);
onInbox(render);
render();
