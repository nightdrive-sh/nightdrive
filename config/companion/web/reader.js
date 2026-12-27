// Nightdrive Reader on the page (#5420, protocol.md › Reader): the computer's Reader feeds, over the whole screen in the
// apps' frame (appframe.js), as the window has them. The sidebar: New, Read later, Saved, then the feeds in the
// window's order, each with its unread count (all of them: the page's sidebar scrolls, and has no library under it to
// keep in sight, which is why the window shows eight and More). The stories as a front page or a list, as the window's
// switch at the head's right (kept on the device):
// - the front page: cards in a grid, New's most important story with a picture the big one, a story with a picture a
//   card twice as tall as one without; a story opens over the whole view, ← or the edge swipe back to the cards;
// - the list: a row each, and where there is room (an iPad on its side) the story picked beside it, as Inbox's message;
//   narrower, the story over the list.
// A story opened is read (readerdata.js opened), in the window too. The stories and their marks are the computer's, so
// the view needs it on, as Studio's: the home's card dims with it off. Reader fetches only while its window is open;
// the view asks the computer for a fetch when the newest is older than the window's half hour, and the head's ↻ does now.
// The view and a story open over it are steps in the browser's history, so Back and the edge swipe go back one.
import { esc, store } from "./api.js";
import { rewrite } from "./keepplace.js";
import { frame, frameHtml, setHead } from "./appframe.js";
import { glyph } from "./glyph.js";
import { linkTrouble } from "./viewhead.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { pageTo } from "./pageslide.js";
import { onPanes, viewsWide } from "./sidepanel.js";
import { returning, until } from "./returnto.js";
import { data, feed, feedName, fetchNow, freshList, laterCount, leaveLater, load, newCount, onReader, opened, reset,
         savedCount, stale, stories } from "./readerdata.js";
import { ago, articleClick, showArticle, stop } from "./readerart.js";

const LOOK_MS = 30000;          // the open view asks again this often (a ?since= look: small)
const FETCHING_MS = 3000;       // … and this often while the computer fetches
const HOME_LOOK_MS = 5 * 60000; // the home's card's look, the view closed
const NARROW_PX = 1100;         // the frame narrower than this: the sidebar a drawer
const PAGE = 60;                // cards drawn at a time; more as the list scrolls to its end
const MODE_KEY = "reader-mode";
let view = null;                // { el, source, open: a story's id or null, limit, drawer, shown: what its element has drawn }
let lastLook = 0;
const wide = viewsWide;
const front = () => (localStorage.getItem(MODE_KEY) || "front") === "front";
const full = () => front() || !wide();      // the story open over the list, not beside it

export function openReader() {
  if (view) return;
  history.pushState({ reader: true }, "");
  const el = document.createElement("div");
  el.className = "detail reader";
  el.setAttribute("role", "dialog");
  el.innerHTML = frameHtml({
    title: "Reader", label: "Reader's stories",
    actions: `<button class="rd-tool rd-fetch" aria-label="Fetch now">${glyph("refresh-cw")}</button>
      <button class="rd-tool rd-mode"></button>`,
    body: `<div class="af-split"><section class="rd-col"><div class="af-list rd-list"></div></section>
      <article class="af-pane rd-pane"></article></div>`,
  });
  document.body.append(el);
  enter(el);       // slides in from the right, as an iPhone app's page (viewslide.js, #5480)
  view = { el, source: "new", open: null, limit: PAGE, drawer: frame(el.querySelector(".af-app"), { narrowPx: NARROW_PX }),
           shown: { side: "", list: "" } };
  freshList();      // the view opened anew is New picked anew: ranked by its scores, without the last visit's reads
  el.addEventListener("click", click);
  edgeSwipe(el, back);
  el.addEventListener("leave", () => history.state?.story ? history.go(-2) : back());   // the top bar's ← (viewbar.js)
  const list = el.querySelector(".rd-list");
  list.addEventListener("scroll", () => {
    if (list.scrollTop + list.clientHeight > list.scrollHeight - 600 && view.limit < stories(view.source).length) {
      view.limit += PAGE;
      render();
    }
  }, { passive: true });
  render();
  look(true);
}

async function look(opening = false) {
  lastLook = Date.now();
  await load();
  if (opening && view && stale() && !store.state?.demo) fetchNow({ quiet: true });
}

function back() {
  if (history.state?.reader) history.back(); else shut();
}
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.reader) return shut();
  if (!history.state.story && view.open && full()) close();
});
// Side by side no more, or again, with a story open in the list: its step Back closes it by, as Inbox's message
onPanes(isWide => {
  if (!view?.open || front()) return;
  if (!isWide && !history.state?.story) history.pushState({ reader: true, story: view.open }, "");
  else if (isWide && history.state?.story) history.back();
  render();
});

// Over the page's own Reload (returnto.js); limit: the cards drawn, or the list would end before where it was scrolled
returning("reader", {
  on: s => !!s.reader,
  now: () => view && ({ source: view.source, story: view.open, limit: view.limit }),
  async open({ source, story, limit }) {
    openReader();
    if (!await until(() => data.loaded) || !view) return;
    if (source !== view.source && (SOURCES.some(s => s.key === source) || feed(source))) pick(source);
    view.limit = limit;
    render();
    if (story && data.items.some(x => x.id === story)) open(story);
  },
});

function shut() {
  if (!view) return;
  stop();
  leave(view.el);
  view = null;
}

// MARK: The sidebar and the list

const SOURCES = [{ key: "new", name: "New", glyph: "newspaper", count: newCount },
                 { key: "later", name: "Read later", glyph: "clock", count: laterCount },
                 { key: "saved", name: "Saved", glyph: "bookmark", count: savedCount }];

function sideHtml() {
  const row = (key, g, label, count, bad) => `<button class="af-row${view.source === key ? " on" : ""}" data-source="${esc(key)}">
    ${glyph(g)}<span>${esc(label)}</span><b${bad ? ' class="bad"' : ""}>${count || ""}</b></button>`;
  const feeds = data.order.map(feed).filter(Boolean);
  return SOURCES.map(s => row(s.key, s.glyph, s.name, s.count())).join("") + (feeds.length ? `<div class="af-sec">Feeds</div>` +
    feeds.map(f => row(f.id, f.error ? "circle-alert" : "rss", f.title, f.error ? "!" : f.unread, !!f.error)).join("") : "");
}

// The head's line under the name, as the window's subtitle
function subtitle(list) {
  const s = view.source;
  if (s === "new") {
    const n = newCount();
    return new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" }) + (n ? ` · ${n} unread` : "");
  }
  if (s === "saved") return `${list.length} saved`;
  if (s === "later") return `${list.length} to read`;
  const f = feed(s);
  if (f?.error) return `Didn't load: ${f.error}`;
  return `${list.length} stories` + (f?.unread ? ` · ${f.unread} unread` : "");
}

function emptyHtml() {
  if (!data.loaded) return `<div class="af-empty">Loading…</div>`;
  if (data.error) return `<div class="af-empty">${esc(data.error)}<button class="pill rd-retry">Try again</button></div>`;
  if (!data.feeds.length) return `<div class="af-empty">No feeds yet. Add one in Reader on the computer (⌘V or ⌘N).</div>`;
  return `<div class="af-empty">${{ new: "Nothing new.", later: "Nothing to read later. A story's clock button puts it here.",
    saved: "Nothing saved. A story's bookmark button keeps it here." }[view.source] || "No stories."}</div>`;
}

const from = st => `${esc(feedName(st.feed))} · ${esc(ago(st.published))}`;
const tall = img => img && img.h > img.w * 1.1;

function cardsHtml(list) {
  // The big slot: New's most important story with a picture, among the first few (FrontLayout.js gives it the lead)
  const lead = view.source === "new" ? list.slice(0, 6).find(x => x.image)?.id : list.find(x => x.image)?.id;
  return `<div class="rd-cards">${list.slice(0, view.limit).map(st => {
    const cls = ["rd-card", st.image && "pic", tall(st.image) && "tall", st.id === lead && "lead", st.read && "read",
                 st.id === view.open && "on"].filter(Boolean).join(" ");
    return `<button class="${cls}" data-id="${esc(st.id)}">
      ${st.image ? `<img src="${esc(st.image.url)}" alt="" loading="lazy">` : ""}
      <span class="rd-from"><span>${from(st)}</span>${st.read ? glyph("check", "rd-check") : ""}</span>
      <b class="rd-title">${esc(st.title)}</b>
      ${st.summary && (!st.image || st.id === lead) ? `<span class="rd-sum">${esc(st.summary)}</span>` : ""}
    </button>`;
  }).join("")}</div>`;
}

function rowsHtml(list) {
  return list.slice(0, view.limit).map(st => `<button class="af-item rd-row${st.read ? " read" : ""}${st.id === view.open ? " on" : ""}" data-id="${esc(st.id)}">
      <span class="af-t"><b>${esc(st.title)}</b><span>${from(st)}</span></span>
      ${st.image ? `<img class="rd-thumb" src="${esc(st.image.url)}" alt="" loading="lazy">` : ""}
    </button>`).join("");
}

// shown is the view's own: kept over a close, the next one's empty list was taken for drawn and stayed blank (#6028)
function render() {
  if (!view) return;
  const { el, shown } = view;
  const list = stories(view.source);
  const isFront = front();
  el.classList.toggle("rd-front", isFront);
  // a story over the list slides in as an iPhone app's page, and off again (pageslide.js, #5480)
  pageTo(el.querySelector(".af-main"), !!view.open, () => el.classList.toggle("reading", !!view.open),
         { swap: full(), was: el.classList.contains("reading") });
  const side = sideHtml(), rows = !list.length ? emptyHtml() : isFront ? cardsHtml(list) : rowsHtml(list);
  if (side !== shown.side) rewrite(el.querySelector(".af-rows"), side);
  if (rows !== shown.list) rewrite(el.querySelector(".rd-list"), rows);
  view.shown = { side, list: rows };
  const name = SOURCES.find(s => s.key === view.source)?.name || feedName(view.source) || "Reader";
  // The computer's Reader reached no feed at its last fetch: its kept stories read as ever, and it fetches once back
  const sub = (data.offline ? "Offline · " : "") + subtitle(list);
  setHead(el, esc(name), data.loaded && !data.error ? esc(sub) : "");
  const mode = el.querySelector(".rd-mode");
  mode.innerHTML = glyph(isFront ? "list" : "layout-grid");
  mode.setAttribute("aria-label", isFront ? "As a list" : "As a front page");
  el.querySelector(".rd-fetch").classList.toggle("busy", data.fetching);
  linkTrouble(el, data.error && `Reader: ${data.error}`, !!data.error);
  const pane = el.querySelector(".rd-pane");
  const st = view.open && data.items.find(x => x.id === view.open);
  if (st) showArticle(pane, st, { full: full() });
  else { stop(); pane.innerHTML = !isFront && list.length ? '<div class="af-empty">Pick a story</div>' : ""; }
}
onReader(render);

function pick(source) {
  view.drawer(false);
  if (view.open) close({ step: true });
  view.source = source;
  view.limit = PAGE;
  freshList();
  view.el.querySelector(".rd-list").scrollTop = 0;
  render();
}

function open(id) {
  if (view.open === id) return;
  const step = full() && !history.state?.story;
  if (view.open && history.state?.story) history.replaceState({ reader: true, story: id }, "");
  else if (step) history.pushState({ reader: true, story: id }, "");
  view.open = id;
  opened(id);         // draws it (onReader)
}

// The story closed: its step in the history too, unless that is what closed it (popstate)
function close({ step = false } = {}) {
  view.open = null;
  stop();
  leaveLater();     // a story read to its end leaves Read later's list now; New keeps what was read, in its place
  if (step && history.state?.story) history.back();
  render();
}

function click(e) {
  if (!view) return;
  if (e.target.closest(".af-menu, .af-scrim")) return;      // the drawer's (appframe.js)
  if (e.target.closest(".ra-back")) return close({ step: true });
  if (e.target.closest(".af-head [data-back]")) return back();
  const st = view.open && data.items.find(x => x.id === view.open);
  if (st && e.target.closest(".rd-pane") && articleClick(e, st)) return;
  const nav = e.target.closest(".af-row[data-source]");
  if (nav) return pick(nav.dataset.source);
  if (e.target.closest(".rd-mode")) {
    localStorage.setItem(MODE_KEY, front() ? "list" : "front");
    if (view.open) close({ step: true });
    return render();
  }
  if (e.target.closest(".rd-fetch")) return fetchNow();
  if (e.target.closest(".rd-retry")) { reset(); return look(true); }
  const story = e.target.closest("[data-id]");
  if (story && e.target.closest(".rd-list")) open(story.dataset.id);
}

setInterval(() => {
  if (document.visibilityState !== "visible" || !(store.state?.plugins || []).includes("reader")) return;
  const every = view ? (data.fetching ? FETCHING_MS : LOOK_MS) : HOME_LOOK_MS;
  if (Date.now() - lastLook >= every) look();
}, 1000);
