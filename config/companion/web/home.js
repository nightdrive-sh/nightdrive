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
// computer hasn't (Calendar, Deck: the state's `plugins`) isn't drawn, and the others close up.
import { arranged, known, moved, order, setOrder } from "./homeorder.js";      // first: it hears the state before the home
import { esc, store, subscribe, toast } from "./api.js";
import { hostName, onOff } from "./off.js";
import { tasksTile } from "./tiletasks.js";
import { todayTile } from "./tiletoday.js";
import { deckTile } from "./tiledeck.js";
import { sessions, askCard, inboxCard, notesCard, desktopCard, studioCard, readerCard, forgeCard, recorderCard, podcastsCard, needCount } from "./tilecards.js";
import { edgeSwipe } from "./swipe.js";
import { arrange, doneEditing, holding } from "./homeedit.js";
import { keepPlace } from "./keepplace.js";
import { push, pop, PHONE } from "./viewslide.js";

export { needCount };

const left = document.querySelector(".left");
const box = left.querySelector("section.home");

// In order: the tall ones first, then the low ones. You may put them in another, each among its own (homeedit.js, #5945)
const TILES = [tasksTile, todayTile, deckTile, forgeCard, sessions, askCard, inboxCard, notesCard, recorderCard, podcastsCard, desktopCard, studioCard, readerCard];
const VIEWS = TILES.filter(t => t.app && !t.open);

// The tiles drawn: those whose plugin the computer has. Before the state says (no `plugins`: not heard yet, or an
// older server) a plugin's tile waits.
// `when`: a tile only some clients have (Desktop: the app's)
const present = () => TILES.filter(t => (!t.plugin || (store.state?.plugins || []).includes(t.plugin)) && (!t.when || t.when()));

// ... in the order they were put in (homeorder.js), the tall ones still first
function ordered() {
  const list = arranged(present());
  return [...list.filter(t => t.size === "tall"), ...list.filter(t => t.size === "low")];
}

// Each low card's span in the six columns where the home is wide (home.css): two in a row up to six cards, past that
// three in a row, the rows as even as they go and the shorter ones first, so Now playing (the first, with its
// buttons) keeps a half row: seven are 2 + 2 + 3, eight 2 + 3 + 3
export function lowSpans(n) {
  if (n <= 6) return Array(n).fill(3);
  const rows = Math.ceil(n / 3), out = [];
  for (let r = 0; r < rows; r++) {
    const k = Math.floor(n / rows) + (r >= rows - n % rows ? 1 : 0);
    for (let i = 0; i < k; i++) out.push(6 / k);
  }
  return out;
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
  place(list);
}

// Each tile's place in the grid for that order, which the others' coming and going changes; its other classes are its
// own (render)
function place(list) {
  const tall = list.filter(t => t.size === "tall"), low = list.filter(t => t.size === "low");
  // a lone tall tile takes the row; on a phone a lone last low card does (home.css .odd), Now playing always
  const rest = low.filter(t => t.id !== "deck");
  box.classList.toggle("has-tall", tall.length > 0);
  const spans = lowSpans(low.length);
  for (const t of list) {
    const el = box.querySelector(`[data-tile="${t.id}"]`);
    el.classList.toggle("lone", tall.length % 2 === 1 && t === tall.at(-1));
    el.classList.toggle("odd", rest.length % 2 === 1 && t === rest.at(-1));
    if (t.size === "low") el.style.setProperty("--wide", spans[low.indexOf(t)]);
  }
}

function create(t) {
  const cls = ["tile", t.size, t.computer && "needs-computer", t.id === "deck" && "deck"].filter(Boolean).join(" ");
  const tap = t.app ? ` role="button" tabindex="0" data-app="${t.app}" aria-label="${esc(t.name)}"` : "";
  const made = document.createElement("template");
  made.innerHTML = `<div class="${cls}" data-tile="${t.id}"${tap}>${t.html()}</div>`;
  return made.content.firstElementChild;
}

const keep = keepPlace(box);        // the scroll stays where it was through each draw (#5890)
let late = false;       // something to draw came while a finger was on a tile (homeedit.js holding)
const render = () => {
  if (holding()) { late = true; return; }
  late = false;
  keep(write);
};
function write() {
  const list = ordered();
  const ids = list.map(t => t.id).join(" ");
  if (ids !== drawn) { drawn = ids; shown = list; draw(list); }
  for (const t of list) t.render(box.querySelector(`[data-tile="${t.id}"]`));
}
arrange(box, {
  can: known, list: () => shown, place,
  drop(ids, id) {
    // put back where it was: nothing to keep
    if (ids.join(" ") !== drawn) setOrder(moved(order(), ids, id));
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
  if (id === "home") {
    // displayed before its class goes: the view in the column over the home, sliding off (home.css .swiping)
    leaving = was;
    pop(viewEls(was), under(), () => { if (leaving === was) settle(current); });
    restore(); requestAnimationFrame(restore);
  } else {
    settle(id);
    if (was === "home") { push(viewEls(id), under()); restore(); }
  }
  for (const fn of listeners) fn(id);
}

export function openApp(id) {
  const own = TILES.find(t => t.app === id)?.open;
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
  if (e.target.closest("[data-app]") && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tapped(e); }
});
addEventListener("popstate", () => {
  // a session's view or the Inbox closing leaves the app's step: its view stays
  if (history.state?.detail || history.state?.inbox || history.state?.notes || history.state?.ask || history.state?.studio
      || history.state?.reader || history.state?.forge || history.state?.recorder || history.state?.podcasts) return;
  show(history.state?.app || "home");
});
// A reload opens the home, as opening the app does: the app's step is left as nothing to go back to
if (history.state?.app) history.replaceState(null, "");

// The swipe from the body's left edge slides the open app's view off its column, the cards under it (app.css .peek);
// not one in a view or a box open over it, which has its own
// Sessions' view is the sessions' snapshot instead while the app shows one (snapshot.js, #4073: imported before this)
// What covers the home moves with it as on iOS (viewslide.js, #5480): Sessions' head on a phone, and what is under
const swipe = (el, id, also = () => true) => {
  const head = () => viewEls(id).filter(x => x !== el);
  edgeSwipe(el, () => { goHome(); for (const x of [el, ...head()]) x.style.transform = x.style.clipPath = ""; },
    { from: document.body, when: e => current === id && also() && !e.target.closest(".detail, .scrim"), start: restore,
      also: head, under });
};
const snapped = () => document.body.classList.contains("has-snap");
for (const a of VIEWS) swipe(left.querySelector(`section.${a.id}`), a.id, a.id === "sessions" ? () => !snapped() : undefined);
const snap = left.querySelector(".snap");
if (snap) swipe(snap, "sessions", snapped);

document.body.classList.add("at-home");
subscribe(render);
onOff(render);          // the computer gone or back: Tasks' and Today's quiet icon, after off.js has set body.machine-off
for (const on of new Set(TILES.flatMap(t => t.on || []))) on(render);
render();
