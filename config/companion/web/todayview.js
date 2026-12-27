// The Today view (#6026): the desktop's Today on the phone and iPad, over the whole screen in the apps' frame (appframe.js),
// opened from the home's tile. Overview has a card for each part with something in it, two side by side where there is
// room, and the sidebar each part whole, as the window's. What is in them is todaydesk.js's and their look todaycards.js's.
// A row opens its own thing here: an event's sheet, a task in Tasks, a message in Inbox, a session's view. Inbox and a session
// open over this view, so Back comes back to it. Tasks opens in the page's column, under it: this one makes way, and its
// step in the browser's history stays, so Back from the task opens it again where it was.
import { esc, store } from "./api.js";
import { backButton, frame, frameHtml, setHead } from "./appframe.js";
import { glyph } from "./glyph.js";
import { app, onApp, openApp } from "./home.js";
import { openInbox } from "./inbox.js";
import { rewrite } from "./keepplace.js";
import { pageTo } from "./pageslide.js";
import { twelveHour } from "./region.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave, moves } from "./viewslide.js";
import { overviewHtml, partHtml } from "./todaycards.js";
import { dayName } from "./todaydata.js";
import { onDay, today, watch } from "./todaydesk.js";
import { openEvent } from "./todayevents.js";
import { done, pickDay, suggested, toToday } from "./todaytask.js";
import { returning } from "./returnto.js";

const NARROW_PX = 900;          // the frame narrower than this: the sidebar a drawer, so an upright iPad has two cards beside
const FADE_MS = 180;
const ALL = "all";
let view = null;                // { el, part, drawer, html, side, day: what is drawn }
let place = { top: 0, all: 0 }; // the scroll it was left at for a task, and Overview's under a part

// still: at once, without its slide, as Back uncovers it
export function openToday({ still = false, part = ALL } = {}) {
  if (view) return;
  hear();
  if (!still) { history.pushState({ today: true }, ""); place = { top: 0, all: 0 }; }
  const el = document.createElement("div");
  el.className = "detail today";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-label", "Today");
  el.innerHTML = frameHtml({ title: "Today", label: "The day's parts", back: backButton(), body: '<div class="af-list tv-list"></div>' });
  document.body.append(el);
  if (!still) enter(el);
  view = { el, part, drawer: frame(el.querySelector(".af-app"), { narrowPx: NARROW_PX }) };
  view.drawer.measure();     // at once: the scroll it is put back to is of rows in their own width
  el.addEventListener("click", click);
  el.addEventListener("keydown", e => {
    if (e.key !== "Enter" && e.key !== " " || !e.target.matches(".td-row")) return;
    e.preventDefault();
    click(e);
  });
  edgeSwipe(el, back);
  el.addEventListener("leave", () => history.state?.part ? history.go(-2) : back());      // the top bar's ← (viewbar.js)
  watch(true);
  render();
  // A part whole opened as Back left it: a page over Overview, as show() makes it
  if (part !== ALL) {
    el.querySelector(".af-app").classList.add("deep");
    pageTo(el.querySelector(".af-main"), true, () => {}, { was: true, back });
  }
  if (still) list().scrollTop = place.top;
}

const list = () => view.el.querySelector(".af-main:not(.vs-ghost) .tv-list");
const back = () => { if (history.state?.today) history.back(); else end(); };
addEventListener("popstate", () => {
  const s = history.state;
  if (s?.today) return view ? show(s.part || ALL) : openToday({ still: true, part: s.part || ALL });
  if (!s || s.app) end();         // another view's step over this one leaves it
});
// Over the page's own Reload (returnto.js). Gone for a task opened from it, only its steps are there: Back opens it
returning("today", {
  on: s => !!s.today,
  now: steps => (view || app() !== "home") && ({ part: steps.at(-1).part || ALL, away: !view, top: place.top, all: view?.part === ALL ? list().scrollTop : place.all }),
  open({ part, away, top, all }) {
    if (away) {
      hear();
      history.pushState({ today: true }, "");
      if (part !== ALL) history.pushState({ today: true, part }, "");
    } else {
      openToday();
      if (part !== ALL) pick(part);
    }
    place = { top, all };
  },
});
function end() {
  if (!view) return;
  leave(view.el);
  view = null;
  watch(false);
}
// Tasks or Sessions opened in the column under it. Heard from the first opening on: home.js imports this file by its tile,
// so its listeners aren't there yet while this one loads
let hears = false;
function hear() {
  if (hears) return;
  hears = true;
  onApp(away);
}
function away(id) {
  if (id === "home" || !view) return;
  const { el } = view;
  place.top = list().scrollTop;
  if (view.part === ALL) place.all = place.top;
  view = null;
  watch(false);
  el.classList.add("leaving");
  el.inert = true;
  if (!moves()) return el.remove();
  el.animate({ opacity: [1, 0] }, { duration: FADE_MS, fill: "forwards" }).finished.finally(() => el.remove());
}

// A part whole is a step in the history over Overview
function pick(part) {
  view.drawer(false);
  if (part === view.part) return;
  if (part === ALL) return history.back();
  history[history.state?.part ? "replaceState" : "pushState"]({ today: true, part }, "");
  show(part);
}
function show(part) {
  if (!view || part === view.part) return;
  const was = view.part !== ALL;
  if (!was) place.all = list().scrollTop;
  pageTo(view.el.querySelector(".af-main"), part !== ALL, () => {
    view.part = part;
    view.el.querySelector(".af-app").classList.toggle("deep", part !== ALL);
    render();
    list().scrollTop = part === ALL ? place.all : 0;
  }, { was, back });
}

function render() {
  if (!view) return;
  const { el } = view, d = view.day = today();
  // A part that went (its plugin off, the computer gone): its view is Overview's, its step in the history still there
  const p = d.list.find(x => x.key === view.part);
  const side = [{ key: ALL, name: "Overview", glyph: "sunrise", count: 0 }, ...d.list].map(x =>
    `<button class="af-row${x.key === (p?.key || ALL) ? " on" : ""}" data-show="${x.key}">${glyph(x.glyph)}<span>${x.name}</span><b>${x.count || ""}</b></button>`).join("");
  if (side !== view.side) rewrite(el.querySelector(".af-rows"), view.side = side);
  const now = new Date();
  setHead(el, p ? p.name : `Today · ${dayName(now)}`, p ? "" : esc(now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })));
  el.classList.toggle("td-12h", twelveHour());
  const html = p ? partHtml(d, p.key) : overviewHtml(d);
  if (html !== view.html || view.box !== list()) rewrite(view.box = list(), view.html = html);
}
onDay(render);

function click(e) {
  if (!view || e.target.closest("a, .af-menu, .af-scrim")) return;
  const at = name => e.target.closest(`[data-${name}]`)?.dataset;
  if (e.target.closest(".af-head [data-back]")) return back();
  if (at("show")) return pick(at("show").show);
  if (at("go")) return openInbox();
  const { day, list: parts } = view.day;
  const ev = e.target.closest(".td-row");
  if (ev) return openEvent([...day.today, ...day.tomorrow][ev.dataset.i]);
  const b = at("part"), row = b && parts.find(p => p.key === b.part)?.rows[b.i];
  if (!row) return;
  // A suggestion names its task only by its number
  const task = b.part === "suggest" ? { number: row.task, title: row.title, id: suggested(row.task)?.uid } : row;
  if (b.act === "done") return done(task);
  if (b.act === "move") return pickDay(task);
  if (b.act === "today") return toToday(task);
  OPEN[b.part]?.(row);
}

const tell = (what, detail) => dispatchEvent(new CustomEvent(what, { detail, cancelable: true }));
// (one no computer has numbered yet has no page to name: Tasks' Today has it)
const openTask = n => n ? tell("nightdrive:open-task", { number: Number(n), from: "Today" }) : tell("nightdrive:tasks-view", { view: "today", from: "Today" });
const OPEN = {
  tasks: t => openTask(t.number),
  needs: t => openTask(t.number),
  suggest: s => openTask(s.task),
  // A step's task; what a notification was about is the computer's to open, so its row in Tasks' Quick tasks, where it is cleared
  quick: q => { const n = q.kind === "step" && /^#(\d+)/.exec(q.source || "")?.[1]; if (n) openTask(n); else tell("nightdrive:tasks-view", { view: "quick", from: "Today" }); },
  inbox: m => openInbox(m.id),
  sessions(s) {
    const known = (store.state?.sessions || []).find(x => x.id === s.window || x.id === `run-${s.id}` || x.id === s.id);
    if (known) tell("nightdrive:open-session", { id: known.id }); else openApp("sessions");
  },
};
