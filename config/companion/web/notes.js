// Nightdrive Notes on the page (#4074, protocol.md › The Notes view), drawn as the desktop's window: the folders and
// #tags (All notes first), the notes in the one picked newest first with the search over them, and the note picked
// beside them (notepage.js). Over the whole screen, as the Inbox: wide (an iPad on its side) the list and the note side
// by side, the folders too when there is room, else behind the button by the list's title; narrower, the list, and a
// note over it with Back. The home's Notes card (home.js) opens it and says how many there are.
// In Nightdrive's iOS app the notes are its own copy, synced through the Hub (notedata.js): the view works with the
// computer off and with no network, and its line under the title says how the sync stands.
// The view and an open note are steps in the browser's history, so Back and the edge swipe go back one.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { data, hasTag, load, onNotes, search, under, when } from "./notedata.js";
import { busy, current, initNotePage, leave, newNote, openNote, render as renderNote, reread } from "./notepage.js";
import { edgeSwipe } from "./swipe.js";

const WIDE = "(min-width: 900px) and (orientation: landscape)";
const LOOK_MS = 3000;           // how often the open view asks again: a change from elsewhere shows within seconds
const SEARCH_MS = 250;
let view = null;    // { el, scope: { kind: all|folder|tag, value }, query, found, drawer }
let lastLook = 0, searchTimer = 0;

const wide = () => matchMedia(WIDE).matches;

export function openNotes() {
  if (view) return;
  history.pushState({ notes: true }, "");
  const el = document.createElement("div");
  el.className = "detail notes";
  el.setAttribute("role", "dialog");
  el.innerHTML = `<header class="dhead"><div class="who"><b>Notes</b><span class="nsync"></span></div>
    <span class="spacer"></span>
    <button class="pill nnew">${glyph("plus")}<span>New</span></button>
    <button class="close" aria-label="Close">${icon("x", 18)}</button></header>
    <div class="nbox"><nav class="nside" aria-label="Folders and tags"></nav>
      <section class="nlist"><div class="nlhead">
          <button class="nfold" aria-label="Folders and tags">${glyph("folder-tree")}</button><b class="nscope"></b></div>
        <input class="nsearch" type="search" placeholder="Search" aria-label="Search the notes" autocomplete="off">
        <div class="nrows"></div></section>
      <article class="nnote"></article></div>`;
  document.body.append(el);
  view = { el, scope: { kind: "all", value: "" }, query: "", found: null, drawer: false };
  el.addEventListener("click", click);
  el.querySelector(".nsearch").addEventListener("input", e => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => find(e.target.value), SEARCH_MS);
  });
  initNotePage(el.querySelector(".nnote"), {
    back: () => closeNote(),
    saved: () => look(),
    gone: () => { setReading(false); if (history.state?.note) history.back(); look(); },
    tag: name => pick({ kind: "tag", value: name }),
  });
  edgeSwipe(el, back);
  render();
  look();
}

function back() {
  if (history.state?.notes) history.back(); else shut();
}
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.notes) return shut();
  if (!history.state.note && !wide() && current()) closeNote({ step: false });
});
if (history.state?.notes) history.replaceState(null, "");    // a reload opens the page, not the view

async function shut() {
  if (!view) return;
  const v = view;
  view = null;
  await leave();
  v.el.remove();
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
    return `<button class="nnav${on ? " on" : ""}" data-scope="${scope}" data-value="${esc(val)}" style="--depth:${depth}">
      ${glyph(scope === "folder" && on ? "folder-open" : g)}<span>${esc(label)}</span><em>${count || ""}</em></button>`;
  };
  return row("all", "", "notebook-pen", "All notes", data.notes.length) +
    (data.folders.length ? `<div class="nsec">Folders</div>` +
      data.folders.map(f => row("folder", f.path, "folder", f.name, f.count, f.depth)).join("") : "") +
    (data.tags.length ? `<div class="nsec">Tags</div>` + data.tags.map(t => row("tag", t.name, "hash", t.name, t.count)).join("") : "");
}

function rowsHtml() {
  if (!data.loaded) return data.error ? `<div class="empty">${esc(data.error)}</div>` : `<div class="empty">Loading…</div>`;
  const open = current()?.id;
  const list = (view.found || data.notes).filter(scoped());
  if (!list.length) {
    return `<div class="empty">${view.query ? `No note has ${esc(view.query)}` : view.scope.kind === "all"
      ? "No notes yet. New writes one." : "Nothing here."}</div>`;
  }
  const showFolder = view.scope.kind !== "folder";
  return list.map(n => `<button class="nrow${n.id === open ? " on" : ""}" data-id="${esc(n.id)}">
      <span class="ntitle">${esc(n.title)}</span><span class="nwhen">${esc(when(n.modified))}</span>
      <span class="nexc">${esc((n.lines && n.lines[0]) || n.excerpt || " ")}</span>
      ${showFolder && n.folder ? `<span class="nfolder">${glyph("folder")}${esc(n.folder.split("/").pop())}</span>` : ""}
    </button>`).join("");
}

// "Synced 14:32", "2 to send", "Offline · 2 waiting", "No Hub": the app's sync (as the Tasks view's); nothing in a browser
function syncLine() {
  if (data.error && data.loaded) return `<span class="bad">${esc(data.error)}</span>`;
  const s = data.sync;
  const count = data.loaded ? `${data.notes.length} note${data.notes.length === 1 ? "" : "s"}` : "";
  if (!s) return esc(count);
  const time = s.last ? new Date(s.last).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
  const waiting = s.pending ? `${s.pending} waiting` : "";
  const sync = s.reach === "noHub" ? "No Hub set" : s.reach === "offline" ? `Offline${waiting ? " · " + waiting : ""}`
    : s.pending ? `${s.pending} to send` : time ? `Synced ${time}` : "";
  return [count, sync].filter(Boolean).map(esc).join(" · ");
}

let shown = { side: "", rows: "", sync: "" };
function render() {
  if (!view) return;
  const { el } = view;
  const side = sideHtml(), rows = rowsHtml(), sync = syncLine();
  if (side !== shown.side) el.querySelector(".nside").innerHTML = side;
  if (rows !== shown.rows) el.querySelector(".nrows").innerHTML = rows;
  if (sync !== shown.sync) el.querySelector(".nsync").innerHTML = sync;
  shown = { side, rows, sync };
  el.querySelector(".nscope").textContent = scopeName();
  el.querySelector(".nsync").classList.toggle("tappable", !!window.nightdrive?.settings && !!data.sync);
  el.classList.toggle("drawer", view.drawer);
}

function pick(scope) {
  view.scope = scope;
  view.drawer = false;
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

function setReading(on) {
  view?.el.classList.toggle("reading", on);
}

async function show(id) {
  if (current()?.id === id) return;
  await leave();
  try {
    await openNote(id);
  } catch (e) {
    renderNote();
    setReading(false);
    return look();
  }
  if (!wide() && !history.state?.note) history.pushState({ notes: true, note: id }, "");
  setReading(true);
  render();
}

async function closeNote({ step = true } = {}) {
  await leave();
  renderNote();
  setReading(false);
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
  if (e.target.closest(".dhead .close")) return leave().then(() => history.state?.note ? history.go(-2) : back());
  if (e.target.closest(".nnew")) return startNew();
  if (e.target.closest(".nfold")) { view.drawer = !view.drawer; return render(); }
  if (e.target.closest(".nsync.tappable")) return window.nightdrive.settings();
  const nav = e.target.closest(".nnav");
  if (nav) return pick({ kind: nav.dataset.scope, value: nav.dataset.value });
  const row = e.target.closest(".nrow");
  if (row) return show(row.dataset.id);
  if (view.drawer && !e.target.closest(".nside")) { view.drawer = false; render(); }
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
