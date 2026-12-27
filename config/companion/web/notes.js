// Nightdrive Notes on the page (#4074, protocol.md › The Notes view), drawn as the desktop's window: the folders and
// #tags (All notes first), the notes in the one picked newest first with the search over them, and the note picked
// beside them (notepage.js). Over the whole screen, as the Inbox: wide (an iPad on its side) the list and the note side
// by side, the folders too when there is room, else behind the button by the list's title; narrower, the list, and a
// note over it with Back. The home's Notes card (home.js) opens it and says how many there are.
// In Nightdrive's iOS app the notes are its own copy, synced through the Hub (notedata.js): the view works with the
// computer off and with no network, and its line under the title says how the sync stands.
// The view and an open note are steps in the browser's history, so Back and the edge swipe go back one.
import { esc } from "./api.js";
import { rewrite } from "./keepplace.js";
import { searchHtml, wireSearch } from "./floatsearch.js";
import { glyph } from "./glyph.js";
import { frame, frameHtml, setHead } from "./appframe.js";
import { linkTrouble, syncTrouble } from "./viewhead.js";
import { clock } from "./region.js";
import { data, hasTag, load, onNotes, search, under, when } from "./notedata.js";
import { busy, current, editOn, initNotePage, leave, newNote, openNote, render as renderNote, reread, unsaved } from "./notepage.js";
import { isKept, made } from "./notedraft.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave as slideOff } from "./viewslide.js";
import { pageTo } from "./pageslide.js";
import { onPanes, viewsWide } from "./sidepanel.js";
import { returning, until } from "./returnto.js";

const LOOK_MS = 3000;           // how often the open view asks again: a change from elsewhere shows within seconds
const SEARCH_MS = 250;
const NARROW_PX = 1100;         // the frame narrower than this: the folders a drawer (the list and the note need the rest)
let view = null;    // { el, scope: { kind: all|folder|tag, value }, query, found, drawer: open(on), shown: what its element has drawn }
let lastLook = 0;

// The list and what is open side by side: a landscape iPad with the side panel closed (sidepanel.js)
const wide = viewsWide;

export function openNotes() {
  if (view) return;
  history.pushState({ notes: true }, "");
  const el = document.createElement("div");
  el.className = "detail notes";
  el.setAttribute("role", "dialog");
  // The apps' frame (appframe.js, #4367): the folders and tags in the sidebar, the head with ← and the scope's name
  el.innerHTML = frameHtml({
    title: "Notes", label: "Folders and tags",
    actions: `<button class="pill main af-add nnew" aria-label="New note">${glyph("plus")}<span>New note</span></button>`,
    body: `<div class="af-split"><section class="nlist af-float">
        <div class="af-list nrows"></div>
        ${searchHtml({ cls: "nsearch", placeholder: "Search notes", label: "Search the notes" })}</section>
      <article class="af-pane nnote"></article></div>`,
  });
  document.body.append(el);
  enter(el);       // slides in from the right, as an iPhone app's page (viewslide.js, #5480)
  view = { el, scope: { kind: "all", value: "" }, query: "", found: null,
           drawer: frame(el.querySelector(".af-app"), { narrowPx: NARROW_PX }), shown: { side: "", rows: "" } };
  el.addEventListener("click", click);
  wireSearch(el, { find, delay: SEARCH_MS });
  initNotePage(el.querySelector(".nnote"), {
    back: () => closeNote(),
    saved: () => look(),
    gone: () => { setReading(false); if (history.state?.note) history.back(); look(); },
    tag: name => pick({ kind: "tag", value: name }),
  });
  edgeSwipe(el, back);
  el.addEventListener("leave", out);     // the top bar's ← (viewbar.js, #4984)
  render();
  look();
}

function back() {
  if (history.state?.notes) history.back(); else shut();
}

// Out of the view, the note open saved first: ← in its head, the top bar's
function out() {
  return leave().then(() => history.state?.note ? history.go(-2) : back());
}
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.notes) return shut();
  if (!history.state.note && !wide() && current()) closeNote({ step: false });
});
// Side by side no more (the side panel opened, Away, the screen turned) with a note open: the step Back closes it by,
// as one opened there has; side by side again, that step goes, so Back leaves the view at once as there
onPanes(wide => {
  if (!view || !current()) return;
  if (!wide && !history.state?.note) history.pushState({ notes: true, note: current().id || "" }, "");
  else if (wide && history.state?.note) history.back();
  // the note a page over the list now, or beside it no more: the swipe back follows (pageslide.js)
  pageTo(view.el.querySelector(".af-main"), true, () => {}, { swap: !wide });
});

// Over the page's own Reload (returnto.js). What was being written is saved by then, or kept as its draft (notepage.js);
// a new note with no words yet begins anew
returning("notes", {
  on: s => !!s.notes,
  now() {
    const c = current();
    return view && { scope: view.scope, note: c && { id: c.id, editing: c.editing, ...(c.id ? {} : unsaved()) } };
  },
  async open({ scope, note }) {
    openNotes();
    if (scope.kind !== "all") {
      if (!await until(() => data.loaded || data.error)) return;
      const there = scope.kind === "folder" ? data.folders.some(f => f.path === scope.value) : data.tags.some(t => t.name === scope.value);
      if (there && view) pick(scope);
    }
    if (!note || !view) return;
    if (!note.id && !note.words) return startNew();
    // one that had words and no answer to its save yet is saved by the new page first (notepage.js), then it has its id
    const id = note.id || await savedNew(note);
    if (!id || !view) return;
    await show(id);
    if (note.editing && current()?.id === id) editOn();
  },
});

async function savedNew({ key, folder, words }) {
  if (!await until(() => !isKept({ key }))) return "";
  try { return (await made(folder, [words]))?.id; } catch { return ""; }
}

async function shut() {
  if (!view) return;
  const v = view;
  view = null;
  await leave();
  slideOff(v.el);
  load();     // the home's card
}

// MARK: The list

function scoped() {
  const { kind, value } = view.scope;
  return n => kind === "folder" ? under(value, n.folder) : kind === "tag" ? hasTag(n, value) : true;
}

function scopeName() {
  const { kind, value } = view.scope;
  return kind === "folder" ? value.split("/").pop() : kind === "tag" ? `#${value}` : "All notes";
}

function sideHtml() {
  const { kind, value } = view.scope;
  const row = (scope, val, g, label, count, depth = 0) => {
    const on = kind === scope && value === val;
    return `<button class="af-row${on ? " on" : ""}" data-scope="${scope}" data-value="${esc(val)}" style="--depth:${depth}">
      ${glyph(scope === "folder" && on ? "folder-open" : g)}<span>${esc(label)}</span><b>${count || ""}</b></button>`;
  };
  return row("all", "", "notebook-pen", "All notes", data.notes.length) +
    (data.folders.length ? `<div class="af-sec">Folders</div>` +
      data.folders.map(f => row("folder", f.path, "folder", f.name, f.count, f.depth)).join("") : "") +
    (data.tags.length ? `<div class="af-sec">Tags</div>` + data.tags.map(t => row("tag", t.name, "hash", t.name, t.count)).join("") : "");
}

function rowsHtml() {
  if (!data.loaded) return `<div class="af-empty">${esc(data.error || "Loading…")}</div>`;
  const open = current()?.id;
  const list = (view.found || data.notes).filter(scoped());
  if (!list.length) {
    return `<div class="af-empty">${view.query ? `No note has ${esc(view.query)}` : view.scope.kind === "all"
      ? "No notes yet. New note writes one." : "Nothing here."}</div>`;
  }
  const showFolder = view.scope.kind !== "folder";
  return list.map(n => `<button class="af-item nrow${n.id === open ? " on" : ""}" data-id="${esc(n.id)}">
      <span class="af-t"><b>${esc(n.title)}</b><span>${esc((n.lines && n.lines[0]) || n.excerpt || " ")}</span>
      ${showFolder && n.folder ? `<span class="nfolder">${glyph("folder")}${esc(n.folder.split("/").pop())}</span>` : ""}</span>
      <span class="nwhen">${esc(when(n.modified))}</span>
    </button>`).join("");
}

// "Synced 14:32", "2 to send", "Offline · 2 waiting", "No Hub": the app's sync (as the Tasks view's); nothing in a browser
function syncLine() {
  if (data.error && data.loaded) return `<span class="bad">${esc(data.error)}</span>`;
  const s = data.sync;
  const count = data.loaded ? `${data.notes.length} note${data.notes.length === 1 ? "" : "s"}` : "";
  if (!s) return esc(count);
  const time = s.last ? clock(new Date(s.last)) : "";
  const sync = syncTrouble(s) || (s.syncing ? "Syncing…" : time ? `Synced ${time}` : "");   // syncing: synchold.js
  return [count, sync].filter(Boolean).map(esc).join(" · ");
}

// shown is the view's own: kept over a close, the next one's empty list was taken for drawn and stayed blank (#6028)
function render() {
  if (!view) return;
  const { el, shown } = view;
  const side = sideHtml(), rows = rowsHtml();
  if (side !== shown.side) rewrite(el.querySelector(".af-rows"), side);
  if (rows !== shown.rows) rewrite(el.querySelector(".nrows"), rows);
  view.shown = { side, rows };
  // the count and the sync under the scope's name
  setHead(el, esc(scopeName()), syncLine());
  // a phone's head has no such line (viewhead.css, #4432): its trouble shows as a mark, red for an error
  const bad = data.error && data.loaded, why = bad ? data.error : syncTrouble(data.sync);
  linkTrouble(el, why && `Notes: ${why}`, !!bad);
}

function pick(scope) {
  view.scope = scope;
  view.drawer(false);
  if (current() && !wide()) closeNote();
  render();
  view.el.querySelector(".nrows").scrollTop = 0;
}

async function find(q) {
  if (!view) return;
  view.query = q.trim();
  if (!view.query) { view.found = null; return render(); }
  try {
    const got = await search(view.query);
    if (view && got.query === view.query.split(/\s+/).join(" ")) { view.found = got.notes || []; render(); }
  } catch (e) {
    view.found = [];
    render();
  }
}

// MARK: A note

// A note over the list slides in as an iPhone app's page, and off again (pageslide.js, #5480)
function setReading(on) {
  if (!view) return;
  const { el } = view;
  pageTo(el.querySelector(".af-main"), on, () => el.classList.toggle("reading", on),
         { swap: !wide(), was: el.classList.contains("reading") });
}

async function show(id) {
  if (current()?.id === id) return;
  await leave();
  try {
    await openNote(id);
  } catch (e) {
    setReading(false);     // before the page is emptied: its picture slides off (pageslide.js)
    renderNote();
    return look();
  }
  if (!wide() && !history.state?.note) history.pushState({ notes: true, note: id }, "");
  setReading(true);
  render();
}

async function closeNote({ step = true } = {}) {
  await leave();
  setReading(false);     // before the page is emptied: its picture slides off (pageslide.js)
  renderNote();
  if (step && history.state?.note) history.back();
  look();
}

async function startNew() {
  await leave();
  newNote(view.scope.kind === "folder" ? view.scope.value : "");
  if (!wide() && !history.state?.note) history.pushState({ notes: true, note: "" }, "");
  setReading(true);
  render();
}

function click(e) {
  if (!view) return;
  if (e.target.closest(".af-head [data-back]")) return out();
  if (e.target.closest(".af-menu, .af-scrim")) return;     // the drawer's (appframe.js)
  if (e.target.closest(".nnew")) return startNew();
  const nav = e.target.closest(".af-row[data-scope]");
  if (nav) return pick({ kind: nav.dataset.scope, value: nav.dataset.value });
  const row = e.target.closest(".nrow");
  if (row) return show(row.dataset.id);
}

// MARK: Looking again

async function look() {
  lastLook = Date.now();
  await load();
  if (view?.query) await find(view.query);
  const c = current();
  if (!view || !c || c.isNew || busy()) return;
  const row = data.notes.find(n => n.id === c.id);
  if (row && row.modified !== c.modified) reread();
}

onNotes(render);
load();
setInterval(() => {
  if (view && document.visibilityState === "visible" && Date.now() - lastLook >= LOOK_MS) look();
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (view && document.visibilityState === "visible") look();
});
