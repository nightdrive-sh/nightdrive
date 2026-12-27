// The home (#4189, a grid of tiles since #4282): the page opens on a tile for each app, the tall ones with content
// inside (Tasks, Today) in a row of their own that fills what the column leaves, then low ones a row high (Now playing,
// Sessions, Inbox, Notes), two in a row past a phone's width; a phone has one column that scrolls (home.css). A tile is
// a module of its own (tile.js says what it has); this file draws them and keeps the routing: a tap opens the app's
// view in the page's left column, and ← in the top bar's corner (app.js) or a swipe from the left edge goes back.
// The dictation's panel beside it stays as it was.
// Inbox's card (#4200) opens its view over the whole screen instead (inbox.js), as the top bar's mailbox did: the
// list and a message side by side want the width the dictation's panel takes. Notes' (#4074) does the same (notes.js).
// An app's view is a step in the browser's history, so Back (Safari's edge gesture in a tab) goes home too; a session's
// view (detail.js) and the Inbox (inbox.js) are steps on top of it.
// A tile whose app needs the computer (Sessions, Now playing, Desktop) dims with the computer off, as its view does
// (off.js, #4071), with no words on it (#4391): a tap says "nightdrive is off" in a toast instead of opening an empty
// view (Sessions opens the sessions as they were when the app has them, snapshot.js). Tasks, Inbox (#4075) and Notes
// work from the app's own copy then, so theirs don't. A tile for a plugin the
// computer hasn't (Calendar, Deck: the state's `plugins`) isn't drawn, and the others close up. Ask Claude has no tile: its button
// is always over the home (askfab.js, #5960).
import { arranged, known, moved, order, setOrder, sizes } from "./homeorder.js";      // first: it hears the state before the home
import { esc, store, subscribe, toast } from "./api.js";
import { hostName, onOff } from "./off.js";
import { tasksTile } from "./tiletasks.js";
import { todayTile } from "./tiletoday.js";
import { deckTile } from "./tiledeck.js";
import { sessions, inboxCard, notesCard, desktopCard, studioCard, readerCard, forgeCard, recorderCard, podcastsCard, mapsCard, needCount } from "./tilecards.js";
import { edgeSwipe } from "./swipe.js";
import { arrange, doneEditing, editing, holding } from "./homeedit.js";
import { over, place } from "./homelayout.js";
import { lowHtml, put } from "./tile.js";
import { faceOf, onWaited } from "./tilewait.js";
import { keepPlace } from "./keepplace.js";
import { push, pop, PHONE, uaSlid } from "./viewslide.js";
import { deepPage } from "./pageslide.js";
import { cleared, coverColumn, coverWith, swiped, uncover, under as coverOpen } from "./viewcover.js";
import { returning, returningToo } from "./returnto.js";

export { needCount };

const left = document.querySelector(".left");
const box = left.querySelector("section.home");

// In order: the tall ones first, then the low ones. You may put them in another, each among its own (homeedit.js, #5945)
const TILES = [tasksTile, todayTile, deckTile, forgeCard, sessions, inboxCard, notesCard, recorderCard, podcastsCard, mapsCard, desktopCard, studioCard, readerCard];
const VIEWS = TILES.filter(t => t.app && !t.open);

// The tiles drawn: those whose plugin the computer has. Before the state says (no `plugins`: not heard yet, or an
// older server) a plugin's tile waits.
// `when`: a tile only some clients have (Desktop: the app's)
const present = () => TILES.filter(t => (!t.plugin || (store.state?.plugins || []).includes(t.plugin)) && (!t.when || t.when()));

// ... in the order they were put in (homeorder.js), the tall ones still first while they have no sizes
function ordered() {
  const list = arranged(present()), first = over(list, sizes());
  return [...first, ...list.filter(t => !first.includes(t))];
}

// Only the tiles that come or go are touched: the others stay the elements they were. Writing the whole home anew emptied
// its scroller, and Tasks' fit() measures before the rest is filled in: WebKit then put a phone's scrolled home back at
// its top each time a card came or went, as Forge's does with a print or a printer that stops answering (#5751)
let drawn = "", shown = [];      // the ids, and the tiles, on the page in order
function draw(list) {
  const had = new Map([...box.children].map(el => [el.dataset.tile, el]));
  for (const [id, el] of had) if (!list.some(t => t.id === id)) el.remove();
  let next = box.firstElementChild;
  for (const t of list) {
    const el = had.get(t.id) || create(t);
    // one already in its place isn't touched, only what was put elsewhere
    if (el === next) next = el.nextElementSibling; else box.insertBefore(el, next);
  }
  place(box, list, sizes());
}

function create(t) {
  const cls = ["tile", t.size, t.computer && "needs-computer", t.id === "deck" && "deck"].filter(Boolean).join(" ");
  const tap = t.app ? ` role="button" tabindex="0" data-app="${t.app}" aria-label="${esc(t.name)}"` : "";
  const made = document.createElement("template");
  made.innerHTML = `<div class="${cls}" data-tile="${t.id}"${tap}>${t.html()}${t.size === "tall" ? lowHtml(t.icon, t.name) : ""}${
    t.face ? '<div class="tile-face"></div>' : ""}<i class="tile-handle" aria-hidden="true"></i></div>`;
  return made.content.firstElementChild;
}

const keep = keepPlace(box, holding);        // the scroll stays where it was through each draw (#5890)
let late = false;       // something to draw came while a finger was on a tile (homeedit.js holding)
const render = () => {
  if (holding()) { late = true; return; }
  late = false;
  keep(write);
};
function write() {
  const list = ordered();
  const now = list.map(t => t.id).join(" ") + JSON.stringify(sizes());
  if (now !== drawn) { drawn = now; shown = list; draw(list); }
  list.forEach(fill);
}
// A tile's words, and past 2×1 what more it shows at the size it has (#5960, tilefaces.js)
function fill(t) {
  const el = box.querySelector(`[data-tile="${t.id}"]`), at = +(el.dataset.at || 1);
  t.render(el);
  if (t.brief) put(el, ".tile-state", t.brief());
  if (!t.face) return;
  // A picture of the kept look that didn't come (asked for before the computer was there) is tried again with the answer
  const part = el.querySelector(".tile-face");
  if (part.dataset.missed && t.status && !t.status().failed && t.face(at)) { delete part.dataset.missed; delete part.dataset.html; }
  put(el, ".tile-face", at > 1 && at < 5 ? faceOf(t, at) : "");
  t.tick?.(el);
}
// The home wider or narrower (the side panel, the iPad turned) has other cells; while a tile is up it waits
let wide = 0;
new ResizeObserver(() => {
  if (!box.clientWidth || box.clientWidth === wide) return;
  wide = box.clientWidth;
  if (holding()) { drawn = ""; late = true; return; }
  if (box.classList.contains("sized")) keep(() => place(box, shown, sizes()));
}).observe(box);
// A picture that doesn't come leaves the icon under it
box.addEventListener("error", e => { 
  if (!e.target.closest?.(".tf-pic")) return;
  const t = TILES.find(x => x.id === e.target.closest(".tile")?.dataset.tile), part = e.target.closest(".tile-face");
  if (part && t?.status && !t.face(+part.parentElement.dataset.at)) part.dataset.missed = "1";
  e.target.remove();
}, true);
arrange(box, {
  can: known, list: () => shown, place: list => place(box, list, sizes()),
  over: () => over(shown, sizes()),
  size(given, pinned) {
    const at = place(box, shown, { ...sizes(), ...given }, pinned);
    shown.filter(t => given[t.id]).forEach(fill);
    return at;
  },
  drop(ids, id, given) {
    // put back where it was: nothing to keep
    if (given || ids.join(" ") !== shown.map(t => t.id).join(" ")) {
      setOrder(moved(order(), ids, id), given && { ...sizes(), ...given });
    }
    drawn = "";       // tried in other places meanwhile
    render();
  },
  released: () => { if (late) render(); },
});

let current = "home";
const listeners = [];
export const app = () => current;
export function onApp(fn) { listeners.push(fn); }

// The home's scroll, kept while an app's view hides it (#4376): WebKit forgets a scroller's offset under display: none
// (Chromium keeps it), so ← came back to the top, and the app's edge swipe (WKWebView's own back gesture) showed its
// picture of the scrolled home, then the live one at the top. Put back as the home shows: on ←, popstate and the
// swipe's start (swipe.js start, where the home shows under the view sliding off).
let kept = 0;
const restore = () => { if (kept && box.scrollTop !== kept) box.scrollTop = kept; };

// An app's view in the column as it shows: its section (Sessions' snapshot instead while the app has one), and on a
// phone Sessions' head over it (viewhead.js)
function viewEls(id) {
  const snapped = id === "sessions" && document.body.classList.contains("has-snap");
  const els = [left.querySelector(snapped ? ".snap" : `section.${id}`)];
  const head = id === "sessions" && left.querySelector(".vhead");
  if (head && getComputedStyle(head).display !== "none") els.unshift(head);
  return els;
}
// What the column's view slides over (viewslide.js): the home's tiles, and on a phone its top bar, which shows there
// only (viewhead.css) and so goes with them while the view moves (home.css)
const under = () => PHONE.matches ? [box, document.querySelector(".top")] : box;

// The view leaving for home slides off over it (viewslide.js pop): its class stays until it has gone. A new show()
// meanwhile ends that at once
let leaving = null;      // the app's id while its view slides off
const settle = id => {
  for (const a of VIEWS) document.body.classList.toggle(`app-${a.id}`, a.id === id);
  leaving = null;
};

function show(id) {
  if (id !== "home" && !VIEWS.some(a => a.id === id)) id = "home";
  if (id === current) return;
  doneEditing();
  if (current === "home") kept = box.scrollTop;
  const was = current;
  current = id;
  if (leaving) for (const el of viewEls(leaving)) for (const a of el.getAnimations()) a.finish();
  document.body.classList.toggle("at-home", id === "home");
  if (way) {
    if (id === "home") { origin = null; restore(); }        // arrive() slides the view off
  } else if (id === "home") {
    origin = null;
    // displayed before its class goes: the view in the column over the home, sliding off (home.css .swiping)
    leaving = was;
    pop(viewEls(was), under(), () => { if (leaving === was) settle(current); });
    restore(); requestAnimationFrame(restore);
  } else {
    const before = was === "home" ? null : viewEls(was);
    const shown = () => { settle(id); return viewEls(id); };
    // over a view over the whole screen (viewcover.js), the home, or the column's view before it
    if (document.querySelector("body > .detail")) {
      const els = shown(), pic = coverWith(els);
      if (origin) origin.pic = pic?.today || null;
      if (!pic && !before) push(els, under());
    } else if (before) coverColumn(before, shown);
    else push(shown(), under());
    restore();
  }
  for (const fn of listeners) fn(id);
}

export function openApp(id) {
  const own = TILES.find(t => t.app === id)?.open;
  if (own) return own();
  if (id === current) return;
  if (history.state?.app) history.replaceState({ app: id }, "");
  else {
    origin = history.state?.today ? { pic: null } : null;
    history.pushState({ app: id }, "");
  }
  show(id);
}

// The view in the column in over what viewcover.js's hold() keeps, when it was in the column already
export const slideOver = () => coverWith(viewEls(current));

// Back to a view over the whole screen the column's was opened from (#6135): that shows under it first, then the column
// slides off it to the right. What was opened from Today has Today's step under its own, which opens it by itself (origin);
// a session's view is opened by open() (tasks.js), once the column's step is taken back
let origin = null;       // { pic: Today's picture, for the swipe back }
let way = null;          // a way back begun, till the slide does: { open, els, quick, stay }

// stay: the column's view stays as the current one, under what comes back (a task's page over another in Tasks)
function begin(open, pic, stay = false) {
  const els = viewEls(current);
  way = { open, els, stay, pic, quick: uaSlid() || swiped(els) };
  way.gone = new Promise(done => { way.done = done; });
  // the browser's own swipe has it off the screen: not back for the moment the steps take
  if (uaSlid() && pic?.ready()) pic.show(true, true);
  for (const el of els) el.classList.add("swiping");       // over what opens (viewcover.css)
  if (!stay) document.body.classList.add("at-home");       // Tasks' steps are over (taskstep.js)
  return way.gone;
}

function arrive() {
  if (!way) return;
  const { open, els, stay, pic, quick, done } = way, was = current;
  coverOpen();
  if (!stay) show("home");
  open?.();
  const off = held => {
    if (!held) cleared(els);
    pic?.show(false);
    if (!stay && leaving === was) settle(current);
    done();
  };
  if (!stay) leaving = was;
  if (!uncover(els, off, quick)) { if (stay) off(); else pop(els, under(), () => off(), quick); }
  way = null;
}

// For what the view shows while it slides off as it was (pageslide.js keepLook): over once it is gone
export const slidOff = () => way?.gone || Promise.resolve();
export const overPicture = () => origin?.pic || null;

// A session's view opened again under the column's, which slides off it and stays under it then
export function reveal(open, pic) {
  const gone = begin(open, pic, true);
  setTimeout(arrive, 0);       // once the step back is through: what opens has a step of its own
  return gone;
}

// ← and the swipe: home at once, then the history's step taken back (popstate then finds home already shown). Opened
// from a view over the whole screen, back to it: open() opens it, once the step is taken back; pic: its picture
export function goHome(open = null, pic = overPicture()) {
  if (way) return;
  if (open || origin) {
    begin(open, pic);
    if (history.state?.app) history.go(-1 - (history.state.at || 0)); else setTimeout(arrive, 0);
    return;
  }
  show("home");
  // with the steps of the pages open in Tasks (taskstep.js)
  if (history.state?.app) history.go(-1 - (history.state.at || 0));
}

// A dimmed tile (the computer off): only the toast, its own buttons (Deck's) left alone
const dimmed = c => c.classList.contains("needs-computer") && document.body.classList.contains("machine-off") &&
  !(c.dataset.tile === "sessions" && document.body.classList.contains("has-snap"));

// A tile with a tap of its own (tap: Tasks' rows, #4283) takes it first; true: it opened what it meant to
function tapped(e) {
  const c = e.target.closest("[data-app]");
  if (!c) return;
  if (dimmed(c)) return toast(`${hostName()} is off`);
  const own = TILES.find(t => t.id === c.dataset.tile)?.tap;
  if (!own || !own(e)) openApp(c.dataset.app);
}
box.addEventListener("click", tapped);
// before a tile's own listeners (Deck's buttons): a dimmed tile's tap is only the toast
box.addEventListener("click", e => {
  const c = e.target.closest(".tile.needs-computer[data-app]");
  if (c && dimmed(c)) { e.stopPropagation(); tapped(e); }
}, true);
box.addEventListener("keydown", e => {
  // (a link in a tile, Today's Join, opens by itself)
  if (!e.target.closest("a") && e.target.closest("[data-app]") && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tapped(e); }
});
addEventListener("popstate", () => {
  if (way) return void (way.stay || setTimeout(arrive, 0));      // once every view has heard it
  // a session's view or the Inbox closing leaves the app's step: its view stays
  if (history.state?.detail || history.state?.inbox || history.state?.notes || history.state?.ask || history.state?.studio
      || history.state?.reader || history.state?.forge || history.state?.recorder || history.state?.podcasts
      || history.state?.maps) return;
  // the browser's own Back from what Today opened
  if (origin && current !== "home" && !history.state?.app) { begin(null, origin.pic); return void setTimeout(arrive, 0); }
  show(history.state?.app || "home");
});

// Over the page's own Reload (returnto.js): the view in the column (Tasks says its own, tasks.js), and where the home was
// scrolled under it, which only this file knows while it is hidden
returning("app", { on: s => !!s.app && s.app !== "tasks", now: () => !["home", "tasks"].includes(current) && { id: current }, open: ({ id }) => openApp(id) });
returningToo("home", { now: () => current === "home" ? 0 : kept, after: true, open: top => { if (current !== "home") kept = top; } });

// The swipe from the body's left edge slides the open app's view off its column, the cards under it (app.css .peek);
// not one in a view or a box open over it, which has its own
// Sessions' view is the sessions' snapshot instead while the app shows one (snapshot.js, #4073: imported before this)
// What covers the home moves with it as on iOS (viewslide.js, #5480): Sessions' head on a phone, and what is under
const swipe = (el, id, also = () => true) => {
  const head = () => viewEls(id).filter(x => x !== el);
  // Opened from Today it goes off its picture (viewcover.js)
  const page = () => deepPage(el) || (origin?.pic?.ready() ? { whole: true, under: [origin.pic.el], show: on => origin.pic.show(on) } : null);
  edgeSwipe(el, () => { goHome(); if (!way) for (const x of [el, ...head()]) x.style.transform = x.style.clipPath = ""; },
    { page, from: document.body, when: e => current === id && also() && !e.target.closest(".detail, .scrim"), start: restore,
      also: head, under });
};
const snapped = () => document.body.classList.contains("has-snap");
for (const a of VIEWS) swipe(left.querySelector(`section.${a.id}`), a.id, a.id === "sessions" ? () => !snapped() : undefined);
const snap = left.querySelector(".snap");
if (snap) swipe(snap, "sessions", snapped);

document.body.classList.add("at-home");
subscribe(render);
onOff(render);          // the computer gone or back: Tasks' and Today's quiet icon, after off.js has set body.machine-off
onWaited(render);
for (const on of new Set(TILES.flatMap(t => t.on || []))) on(render);
render();
