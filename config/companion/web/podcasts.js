// Podcasts on the page (#5741, protocol.md › Podcasts), over the whole screen in the apps' frame (appframe.js), as the
// computer's Podcasts window has it; the home's Podcasts card (tilecards.js) opens it.
// - The sidebar (a phone's menu under the name): New episodes by day, Up Next (moved by its grips), the podcasts (a
//   grid on a phone, by name in the sidebar elsewhere), Search, For you (Claude's suggestions, podcastsuggest.js), Settings.
// - A podcast's and an episode's page open over the list, each a step in the history; ← and the swipe go back one.
// - In the iOS app the episodes play there, natively (podcastsdata.js, podcastplayer.js), the computer on or off. A
//   browser has no play buttons: it lists, reads and changes.
import { esc, toast } from "./api.js";
import { frame, frameHtml, setHead } from "./appframe.js";
import { glyph } from "./glyph.js";
import { rewrite } from "./keepplace.js";
import { morph } from "./morph.js";
import { linkTrouble, syncTrouble } from "./viewhead.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { dropPages, popPage, pushPage } from "./pageslide.js";
import { act, bridge, count, current, data, day, fresh, load, loadSoon, look, onPlace, onPodcasts, pages, podcastOf, search, showing, toggle } from "./podcastsdata.js";
import { coverHtml, episodeMenu, episodeRow, patch, podcastCard, tickRings, tickRows, unqueue } from "./podcastrows.js";
import { episodePage, podcastPage, searchPage, settingsPage } from "./podcastpages.js";
import { askFor, forYouPage, lastAsked, onSuggested, playSuggested, suggestedEpisode, suggestedPodcast } from "./podcastsuggest.js";
import { barHtml, letGo, nowHtml, playerAct, seekTo, seeking, tickPlayer } from "./podcastplayer.js";
import { moveRows } from "./podcastmove.js";
import { returning, until } from "./returnto.js";

const LOOK_MS = 60000;          // the open view asks again this often; the app says itself when something changed
const COMING_MS = 1500;         // … and while downloads or new episodes come
const NAMES = { new: "New episodes", queue: "Up Next", podcasts: "Podcasts", search: "Search", foryou: "For you", settings: "Settings" };
let view = null;                // { el, section, stack: [{ podcast } | { episode }], drawer, now }
const find = { words: "", found: null, busy: false, error: "" };
let lastLook = 0;

const top = () => view.stack.at(-1);

export function openPodcasts() {
  if (view) return;
  history.pushState({ podcasts: true }, "");
  const el = document.createElement("div");
  el.className = "detail podcasts";
  el.setAttribute("role", "dialog");
  el.innerHTML = frameHtml({ title: "Podcasts", label: "Podcasts",
    actions: `<button class="af-tool pd-fetch" data-act="fetch" aria-label="Look for new episodes">${glyph("refresh-cw")}</button>`,
    body: `<div class="af-list pd-list"></div>` }) + `<div class="pd-foot"></div><div class="pd-now" hidden></div>`;
  document.body.append(el);
  enter(el);
  view = { el, section: "new", stack: [], drawer: frame(el.querySelector(".af-app")), now: false };
  el.addEventListener("click", click);
  el.addEventListener("submit", submit);
  el.addEventListener("input", e => { if (e.target.matches(".pd-seek")) seeking(el); });
  el.addEventListener("change", e => { if (e.target.matches(".pd-seek")) seekTo(e.target); });
  el.addEventListener("error", e => { if (e.target.matches?.(".pd-cover img")) e.target.remove(); }, true);
  edgeSwipe(el, back);
  el.addEventListener("leave", () => {      // the top bar's ← (viewbar.js): out of the view, however deep
    const deep = (history.state?.pod || 0) + (history.state?.playing ? 1 : 0);
    if (history.state?.podcasts) history.go(-1 - deep); else shut();
  });
  moveRows(el, (id, at) => act("move", { episode: id, at }), render);
  section();
  ask();
}

function ask() { lastLook = Date.now(); load(); }

function back() { if (history.state?.podcasts) history.back(); else shut(); }
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.podcasts) return shut();
  const deep = history.state.pod || 0;
  // Forward (the app's swipe from the right edge): what was closed isn't opened again, and its step isn't left to be dead
  if (deep > view.stack.length || history.state.playing && !view.now) return history.back();
  if (!history.state.playing && view.now) showNow(false);
  if (view.stack.length > deep) {
    popPage(main(), () => { view.stack.length = deep; section(); if (!current(open())) loadSoon(); });
  }
});

// Over the page's own Reload (returnto.js); found: words searched with Enter (one being written is returnscroll.js's)
returning("podcasts", {
  on: s => !!s.podcasts,
  now: () => view && ({ section: view.section, stack: view.stack.map(p => p.podcast ? { podcast: p.podcast, all: p.all } : p),
                playing: view.now, found: view.section === "search" && find.found ? find.words : "" }),
  async open({ section: name, stack, playing, found }) {
    openPodcasts();
    if (name in NAMES) pick(name);
    if (found) searchFor(found);
    if (!await until(() => data.loaded) || !view) return;
    for (const p of stack) {
      if (p.episode) { openEpisode(p.episode); continue; }
      openPodcast(p.podcast);
      if (p.all) { top().all = true; render(); }
    }
    if (playing && data.now) openNow();
  },
});

function shut() {
  if (!view) return;
  letGo();
  showing("");
  leave(view.el);
  view = null;
}

// The podcast whose page comes with each look: the open one's, or the open episode's, which may be in no list
const open = () => top()?.podcast || (top()?.episode ? podcastOf(top().episode.id) : "");
const main = () => view.el.querySelector(".af-main");

// MARK: Pages

function openPage(page) {
  // From Now playing: its step in the history becomes the page's
  const state = { podcasts: true, pod: view.stack.length + 1 };
  if (view.now) { showNow(false); history.replaceState(state, ""); } else history.pushState(state, "");
  pushPage(main(), () => { view.stack.push(page); section(); });
}

// A podcast's page; feed: its address, for one that isn't known here yet
async function openPodcast(pid, feed = "") {
  if (top()?.podcast === pid) return view.now && back();
  const page = { podcast: pid };
  openPage(page);
  showing(pid);
  await load();
  if (view && !pages.has(pid)) {
    try {
      await look(feed || pid);
      if (top() === page) { showing(pid); await load(); }
    } catch (e) { page.error = e.message; }
    if (view && !pages.has(pid)) { page.error ||= "It couldn't be read."; render(); }
  }
}
function openEpisode(e) {
  if (top()?.episode?.id === e.id) return view.now && back();
  openPage({ episode: e });
  if (!current(open())) loadSoon();
}

// Another section, or a page over it: a box of its own for its rows, so the one under keeps where it was scrolled
function section() {
  const box = main().querySelector(".pd-list");
  const depth = view.stack.length, key = `${view.section}:${depth}`;
  view.scrolls ||= {};
  if (box.dataset.of) view.scrolls[box.dataset.of] = box.scrollTop;
  for (const k of Object.keys(view.scrolls)) if (+k.split(":")[1] > depth) delete view.scrolls[k];
  box.dataset.of = key;
  box.replaceChildren();
  showing(open());
  render();
  box.scrollTop = view.scrolls[key] || 0;
}

function pick(name) {
  const deep = view.stack.length;
  dropPages(main());
  view.stack = [];
  view.section = name;
  view.scrolls = {};
  if (name === "foryou") lastAsked();
  section();
  view.drawer(false);
  // Out of the pages in one step; popstate finds them closed already
  if (deep && history.state?.pod) history.go(-deep);
}

function openNow() {
  history.pushState({ podcasts: true, pod: view.stack.length, playing: true }, "");
  showNow(true);
}

function showNow(on) {
  view.now = on;
  const box = view.el.querySelector(".pd-now");
  if (on) { drawPlayer(); box.hidden = false; requestAnimationFrame(() => box.classList.add("up")); }
  else { letGo(); box.classList.remove("up"); setTimeout(() => { if (!view?.now) box.hidden = true; }, 260); }
}

// MARK: Drawing

function sideHtml() {
  const row = (key, g, n = "", cls = "") => `<button class="af-row${cls}${view.section === key && !view.stack.length ? " on" : ""}" data-section="${key}">
    ${glyph(g)}<span>${NAMES[key]}</span><b>${n || ""}</b></button>`;
  const open = top()?.podcast;
  return row("new", "podcast", data.new.length) + row("queue", "list-music", data.queue.length) + row("podcasts", "layout-grid", data.podcasts.length, " pd-grid-row")
    + row("search", "search") + row("foryou", "sparkles") + (bridge && data.settings ? row("settings", "settings-2") : "")
    + (data.podcasts.length ? `<div class="af-sec pd-names">Podcasts</div>` + data.podcasts.map(p => `<button class="af-row pd-names${open === p.id ? " on" : ""}" data-pod="${esc(p.id)}">
      ${coverHtml(p.image, "tiny")}<span>${esc(p.title)}</span>${p.error ? `<b class="bad">!</b>` : ""}</button>`).join("") : "");
}

const empty = text => [["empty", `<div class="af-empty">${esc(text)}</div>`]];

function listRows() {
  const p = top();
  if (p?.podcast) return podcastPage(p.podcast, p);
  if (p?.episode) return episodePage(p.episode = fresh(p.episode));
  if (view.section === "search") return searchPage(find);
  if (view.section === "foryou") return forYouPage();
  if (view.section === "settings") return settingsPage();
  if (!data.loaded) return empty("Loading…");
  if (data.error && !data.podcasts.length) return empty(data.error);
  if (view.section === "queue") {
    return data.queue.length ? data.queue.map(e => [e.id, episodeRow(e, { grip: data.queue.length > 1 })]) : empty("Nothing in Up Next. Add an episode from its ⋯.");
  }
  if (!data.podcasts.length) return empty("No podcasts yet. Find one in Search.");
  if (view.section === "podcasts") return [["grid", `<div class="pd-grid">${data.podcasts.map(podcastCard).join("")}</div>`]];
  if (!data.new.length) return empty("You have heard everything new.");
  const now = new Date(), out = [];
  let last = "";
  for (const e of data.new) {
    const d = day(e.published, now);
    if (d !== last) out.push([`day ${d}`, `<div class="af-day">${esc(d)}</div>`]);
    last = d;
    out.push([e.id, episodeRow(e)]);
  }
  return out;
}

function head() {
  const p = top();
  if (p?.podcast) return ["Podcast", ""];
  if (p?.episode) return ["Episode", ""];
  const s = view.section, n = s === "new" ? count(data.new.length, "episode") : s === "queue" ? count(data.queue.length, "episode")
    : s === "podcasts" ? count(data.podcasts.length, "podcast") : "";
  return [NAMES[s], !data.loaded ? "" : data.offline && s !== "settings" ? "Offline · the downloaded ones play" : esc(n)];
}

let side = "";
function render() {
  if (!view) return;
  const { el } = view, html = sideHtml(), rows = el.querySelector(".af-rows");
  if (side !== html || !rows.childElementCount) { rewrite(rows, html); side = html; }
  // Not under a finger that moves a row: podcastmove.js has it drawn once let go
  const list = el.querySelector(".pd-list");
  if (!list.classList.contains("moving")) patch(list, listRows());
  // On the frame too: its own ← shows then under the top bar as well (viewbar.css)
  for (const x of [el, el.querySelector(".af-app")]) x.classList.toggle("deep", !!view.stack.length);
  el.querySelector(".pd-fetch").classList.toggle("busy", data.fetching);
  setHead(el, ...head());
  const why = data.error ? `Podcasts: ${data.error}` : syncTrouble(data.sync);
  linkTrouble(el, why, !!data.error);
  drawPlayer();
  tickRings(el);
}

const drawn = { foot: "", now: "", id: "" };
function drawPlayer() {
  const { el } = view, foot = el.querySelector(".pd-foot"), box = el.querySelector(".pd-now");
  const bar = barHtml();
  if (drawn.id !== data.now?.id) { letGo(); drawn.id = data.now?.id; }     // a drag was the last episode's
  if (drawn.foot !== bar || !foot.childElementCount) { morph(foot, bar); drawn.foot = bar; }
  el.classList.toggle("has-bar", !!bar);
  if (view.now) {
    const html = nowHtml();
    if (!html) return back();           // nothing plays any more
    if (drawn.now !== html || !box.childElementCount) { morph(box, html); drawn.now = html; }
  }
  tickPlayer(el);
}
onPodcasts(render);
onSuggested(() => { if (view?.section === "foryou" && !view.stack.length) render(); });
onPlace(() => { if (view) { tickPlayer(view.el); tickRows(view.el); } });

// MARK: Taps

const undo = (text, fn) => toast(text, false, { label: "Undo", run: fn });

function submit(e) {
  e.preventDefault();
  const words = e.target.elements.q.value.trim();
  e.target.elements.q.blur();
  if (!words) return;
  if (e.target.matches(".pd-say")) return askFor(words);
  searchFor(words);
}

async function searchFor(words) {
  // An address is a podcast's own, or Apple's page of one: read, and its page opened
  const address = /^(https?|feed|podcast|pcast):\/\//i.test(words) || /^[\w-]+(\.[\w-]+)+\/\S+$/.test(words);
  Object.assign(find, { words, busy: true, error: "", found: null });
  render();
  try {
    if (address) {
      const pid = await look(words);
      find.busy = false;
      if (view?.section === "search" && !view.stack.length) openPodcast(pid);
    } else {
      const found = await search(words);
      if (find.words === words) find.found = found;
    }
  } catch (err) { if (find.words === words) find.error = err.message; }
  if (find.words === words) find.busy = false;
  render();
}

async function unsubscribe(p) {
  if (await act("unsubscribe", { podcast: p.id })) undo(`Unsubscribed from ${p.title}`, () => act("subscribe", { podcast: p.feed }));
}

function pressed(what, e, el) {
  if (playerAct(what)) return;
  if (what === "say") return askFor(el.textContent.trim());
  const sug = suggestedPodcast(el.closest("[data-sug]")?.dataset.sug);
  if (sug) {
    if (what === "play") return playSuggested(sug);
    if (what === "sug-all") return openPodcast(sug.id, sug.feed);
    if (what === "sug-subscribe") return act("subscribe", { podcast: sug.feed });
    if (what === "sug-unsubscribe") return unsubscribe(sug);
  }
  const p = top()?.podcast && pages.get(top().podcast);
  if (what === "open-now") return openNow();
  if (what === "close-now") return back();
  if (what === "now-queue") { back(); return addEventListener("popstate", () => setTimeout(() => view && pick("queue")), { once: true }); }
  if (what === "now-episode") return openEpisode(data.now);
  if (what === "now-podcast") return openPodcast(podcastOf(data.now.id), data.now.feed);
  if (what === "fetch") { toast("Looking for new episodes"); return act("fetch"); }
  if (what === "all") { top().all = true; return render(); }
  if (what === "subscribe") return act("subscribe", { podcast: p.feed });
  if (what === "unsubscribe") return unsubscribe(p);
  if (!e) return;
  const ref = { episode: e.id, ...(e.feed ? { feed: e.feed } : {}) };
  if (what === "play") return toggle(e);
  if (what === "more") return episodeMenu(e, { go: openPodcast, undo, inPodcast: !!top()?.podcast });
  if (what === "queued") return e.queued ? unqueue(e, undo) : act("queue", ref);
  if (what === "file") return act(data.downloads[e.id] != null || data.coming[e.id] != null ? "undownload" : "download", ref);
}

function click(ev) {
  if (!view) return;
  const t = ev.target;
  if (t.closest(".af-head [data-back]")) return back();
  if (t.closest(".af-menu, .af-scrim, .pd-grip")) return;       // the drawer's (appframe.js), a move's (podcastmove.js)
  const s = t.closest("[data-section]");
  if (s) return pick(s.dataset.section);
  const set = t.closest("[data-set]");
  if (set) return act("settings", { [set.dataset.set]: set.dataset.n ? +set.dataset.n : !data.settings.downloads });
  const row = t.closest("[data-ep]"), e = row && fresh({ id: row.dataset.ep, ...(top()?.episode?.id === row.dataset.ep ? top().episode : suggestedEpisode(row.dataset.ep)) });
  const a = t.closest("[data-act]");
  if (a) return pressed(a.dataset.act, e, a);
  const pod = t.closest("[data-pod]");
  if (pod) {
    if (pod.closest(".af-side")) { if (view.stack.length) pick(view.section); view.drawer(false); }
    return openPodcast(pod.dataset.pod, e?.feed);
  }
  const found = t.closest(".pd-found");
  if (found) return openPodcast(found.dataset.key, found.dataset.feed);
  if (row?.matches(".pd-row, .pd-try")) openEpisode(e);
}

setInterval(() => {
  if (!view || document.visibilityState !== "visible") return;
  if (Date.now() - lastLook >= (data.fetching || Object.keys(data.coming).length ? COMING_MS : LOOK_MS)) ask();
}, 500);
document.addEventListener("visibilitychange", () => { if (view && document.visibilityState === "visible") { bridge?.look(); ask(); } });
