// Nightdrive Inbox on the page (#3187, protocol.md › Inbox): the Inbox's messages, over the whole screen. Wide (an iPad
// on its side) the list and the message open side by side; narrower (a phone, an iPad upright) the list, and a message
// over it with Back. Opening a message marks it read, as the window does; Mark unread and Archive are under it, with
// Undo in the toast after an archive. The home's Inbox card (home.js, #4200) opens the view and shows how many are unread.
// In Nightdrive's iOS app the messages are its own copy, synced through the Hub (inboxdata.js, #4075): every computer's,
// each saying which it was left on, readable with the computer off; read and archived reach the computers when it
// syncs. The message's buttons are inboxbuttons.js's: those that act on the computer dim while it is off. They come
// first, under the title, as the desktop's MessageView has them (#4196): under a picture they were out of sight.
// The sidebar, as the window's (NavSidebar.qml, #4256): Inbox, Unread and Archive, the inbox's unread count by the
// first two; the search over the list (the window's: title, text, sender), in the list picked. The sidebar, the head
// (←, the list's name and the unread count) and the drawer are the apps' frame, as Tasks' (appframe.js, #4367).
// Unread is the inbox's list narrowed here; the archive and the search are the answerer's (inboxdata.js), the search
// the page's own over titles and senders where it doesn't know them.
// On a phone (#4411) the search floats at the list's foot, in the thumb's reach as iOS's own apps have it now, on the
// keyboard while it is up (keyboard.js), and the head's line under the name keeps only what needs a look (offline,
// waiting to send, no Hub): the unread count is in the title's menu, by Inbox and Unread.
// A picture in a message opens over the whole screen with a tap (lightbox.js, #4993): pinch zooms, a swipe goes to the
// message's other pictures, and closing it leaves the message where it was.
// The view and an open message are steps in the browser's history, so Back and the edge swipe (swipe.js) go back one.
// The list is looked at again every few seconds while the view is open, and when the state's inbox.stamp changes.
import { esc, store, subscribe, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { icon } from "./icons.js";
import { clock } from "./region.js";
import { holds } from "./keepselection.js";
import { markdown } from "./markdown.js";
import { isMedia, keepPlayers, playerFallback, players } from "./media.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { pageTo } from "./pageslide.js";
import { fetchTask, taskButtonHTML, taskDoneClick } from "./taskdone.js";
import { glyph } from "./glyph.js";
import { frame, frameHtml, setHead } from "./appframe.js";
import { linkTrouble, syncTrouble } from "./viewhead.js";
import { data, load as loadList, mark, onInbox, readMessage, senderLabel, senderShort, shownRows } from "./inboxdata.js";
import { buttonClick, buttonsHTML } from "./inboxbuttons.js";
import { openPictures, viewerPop } from "./lightbox.js";
import { onPanes, viewsWide } from "./sidepanel.js";
import { searchHtml, wireSearch } from "./floatsearch.js";
import { returning, until } from "./returnto.js";

const NARROW_PX = 1100;  // the frame narrower than this: the sidebar a drawer (the list and the message beside it need the rest)
const DAY_MS = 864e5;
const LOOK_MS = 5000;   // the list looked at again this often while the view is open (a ?since= look: small)
const SEARCH_MS = 250;  // typed words wait this long for the next key before the list is asked for them
// The sidebar's rows, as the window's NavSidebar.qml
const VIEWS = [
  { key: "inbox", glyph: "mailbox", label: "Inbox" },
  { key: "unread", glyph: "mail", label: "Unread" },
  { key: "archive", glyph: "archive", label: "Archive" },
];
let view = null;        // { el, msg: the one open, whole, or null, scope: inbox|unread|archive, drawer: open(on) }
let lastLook = 0, lastAsked = null;

// The list and what is open side by side: a landscape iPad with the side panel closed (sidepanel.js)
const wide = viewsWide;

// "13:31" today, "Yesterday", "Thu" this week, else "19 Nov"
export function when(iso) {
  const t = new Date(iso);
  if (isNaN(t)) return "";
  const today = new Date(); today.setHours(0, 0, 0, 0);
  if (t >= today) return clock(t);
  if (t >= today - DAY_MS) return "Yesterday";
  if (t >= today - 6 * DAY_MS) return t.toLocaleDateString("en-GB", { weekday: "short" });
  return t.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

// " · #3187" unless the sender's name has it already (a session named for its task)
const task = (m, who) => m.task && !String(who || "").includes(`#${m.task}`) ? ` · #${esc(m.task)}` : "";

// The message's own line: the day and time in full
function stamp(iso) {
  const t = new Date(iso);
  return isNaN(t) ? "" : `${t.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })} ${clock(t)}`;
}

// id: a message to open in it at once (a row of the Today view). Back from it goes straight there, not by the list
export function openInbox(id) {
  if (view) return;
  history.pushState({ inbox: true }, "");
  const el = document.createElement("div");
  el.className = "detail inbox";
  el.setAttribute("role", "dialog");
  // The apps' frame (appframe.js, #4367): the sidebar, the head with ← and the scope's name and count, the list
  el.innerHTML = frameHtml({
    title: "Inbox", label: "Inbox, unread and archive",
    body: `<div class="af-split"><section class="ilist af-float">
        <nav class="af-list irows" aria-label="Messages"></nav>
        ${searchHtml({ cls: "isearch", placeholder: "Search inbox", label: "Search the messages" })}</section>
      <article class="af-pane imsg"></article></div>`,
  });
  document.body.append(el);
  enter(el);       // slides in from the right, as an iPhone app's page (viewslide.js, #5480)
  view = { el, msg: null, scope: "inbox", drawer: frame(el.querySelector(".af-app"), { narrowPx: NARROW_PX }) };
  el.addEventListener("click", click);
  wireSearch(el, { find, delay: SEARCH_MS });
  playerFallback(el.querySelector(".imsg"));
  edgeSwipe(el, back);
  el.addEventListener("leave", () => closeView());     // the top bar's ← (viewbar.js, #4984)
  renderSide();
  load({ archived: false, query: "" });
  if (typeof id === "string") { view.straight = id; open(id); }
}

// A row of the sidebar picked: its list, the message open there closed (it may not be in the one picked)
function pick(key) {
  const v = view;
  v.drawer(false);
  if (key === v.scope) return renderSide();
  v.scope = key;
  if (v.msg) { v.msg = null; if (history.state?.msg) history.back(); }
  renderSide();
  renderList();
  renderMsg();
  load({ archived: key === "archive" });
}

// The search's words: the list asked for again with them (an empty field, the whole list)
function find(words) {
  if (!view || words.trim().replace(/\s+/g, " ") === data.scope.query) return;
  load({ query: words });
}

function renderSide() {
  const { el, scope } = view;
  const name = VIEWS.find(x => x.key === scope).label;
  headLine();
  el.querySelector(".isearch").placeholder = `Search ${name.toLowerCase()}`;
  // The inbox's unread count by Inbox and Unread; the archive has none to count (as the window's)
  rewrite(el.querySelector(".af-rows"), VIEWS.map(x => {
    const n = x.key !== "archive" && data.unread ? data.unread : "";
    return `<button class="af-row${x.key === scope ? " on" : ""}${n ? " needs" : ""}" data-scope="${x.key}">
      ${glyph(x.glyph)}<span>${x.label}</span><b>${n}</b></button>`;
  }).join(""));
}

// Back: from a message to the list on a narrow screen, else out of the view
function back() {
  if (history.state?.inbox) history.back(); else shut();
}
addEventListener("popstate", () => {
  if (!view || viewerPop()) return;     // a picture's viewer closing: the message stays (lightbox.js)
  if (!history.state?.inbox) return shut();
  if (!history.state.msg && !wide() && view.msg?.id && view.msg.id === view.straight) return history.back();
  if (!history.state.msg && !wide() && view.msg) { view.msg = null; renderList(); renderMsg(); }
});
// Side by side no more (the side panel opened, Away, the screen turned) with a message open: the step Back takes to
// the list by, as one opened there has; side by side again, that step goes, so Back leaves the view at once as there
onPanes(wide => {
  if (!view?.msg) return;
  if (!wide && !history.state?.msg) history.pushState({ inbox: true, msg: view.msg.id }, "");
  else if (wide && history.state?.msg) history.back();
  // the message a page over the list now, or beside it no more: the swipe back follows (pageslide.js)
  pageTo(view.el.querySelector(".af-main"), true, () => {}, { swap: !wide });
});

// Over the page's own Reload (returnto.js); straight: the message is one opened from the Today view
returning("inbox", {
  on: s => !!s.inbox,
  now: () => view && ({ scope: view.scope, msg: view.msg?.id, straight: !!view.msg && view.msg.id === view.straight }),
  async open({ scope, msg, straight }) {
    openInbox();
    pick(scope);
    if (msg && straight) view.straight = msg;
    if (msg) await open(msg);
  },
});

// Out of the view for something else to open (a task in Tasks): resolves once it is gone and its steps are undone
function closeView() {
  return new Promise(done => {
    if (!history.state?.inbox) { shut(); return done(); }
    addEventListener("popstate", () => setTimeout(done, 0), { once: true });
    if (history.state.msg) history.go(-2); else history.back();
  });
}

function shut() {
  if (!view) return;
  leave(view.el);
  view = null;
  loadList({ archived: false, query: "" });      // the home's card reads the inbox's list again
}

async function load(scope) {
  if (!view) return;
  const v = view;
  const mine = lastAsked = {};
  lastLook = Date.now();
  await loadList(scope);
  if (view !== v || mine !== lastAsked) return;      // a newer look, for another list: this one brought nothing (inboxdata.js)
  renderSide();
  renderList();
  // Nothing opens by itself, wide either: opening marks a message read, and only a look should. One the search left
  // out stays open, as the window's
  if (v.msg && !data.scope.query && !data.messages.some(m => m.id === v.msg.id)) { v.msg = null; renderMsg(); }    // archived elsewhere
  else if (v.msg && data.messages.find(m => m.id === v.msg.id)?.updated !== v.msg.updated) open(v.msg.id, { step: false });
  else if (!v.msg) renderMsg();
}

// "3 unread · Synced 14:32": the app's sync as the Tasks and Notes views say it; the unread alone in a browser. A
// phone's head hasn't this line (viewhead.css, #4432): the sync's trouble shows as a mark there instead (headLine)
function countLine() {
  if (data.error && !data.loaded) return "";
  const unread = data.unread ? `${data.unread} unread` : "All read";
  const s = data.sync;
  if (!s) return unread;
  const sync = syncTrouble(s) || (s.syncing ? "Syncing…" : s.last ? `Synced ${clock(new Date(s.last))}` : "");   // syncing: synchold.js
  return [unread, sync].filter(Boolean).join(" · ");
}

// The head's name, its line and the mark of the sync's trouble
function headLine() {
  const { el } = view;
  setHead(el, esc(VIEWS.find(x => x.key === view.scope).label), esc(countLine()));
  const why = data.loaded ? syncTrouble(data.sync) : "";
  linkTrouble(el, why && `Inbox: ${why}`);
}

// The list's empty words, as the window's MessageList.qml
function emptyLine() {
  if (data.noArchive) return "The archive opens here once the app is updated, or from the computer's own page.";
  if (data.scope.query) return `No message has ${data.scope.query}`;
  return view.scope === "archive" ? "Nothing archived yet." : view.scope === "unread" ? "Nothing unread."
    : "Nothing in the Inbox";
}

function renderList() {
  const { msg, el } = view;
  headLine();
  const rows = shownRows(view.scope, msg?.id);
  rewrite(el.querySelector(".irows"), !data.loaded ? `<div class="af-empty">${esc(data.error || "Loading…")}</div>`
    : rows.length ? rows.map(m => `
      <button class="af-item irow${m.read ? "" : " unread"}${msg?.id === m.id ? " on" : ""}" data-id="${esc(m.id)}">
        <i class="dot"></i>
        <span class="af-t"><b>${esc(m.title)}</b><span>${esc(senderShort(m))}${task(m, senderShort(m))}</span></span>
        <span class="iwhen"><span>${esc(when(m.at))}</span>
          ${m.attachments ? `<span class="ifiles">${icon("paperclip", 13)}${esc(m.attachments)}</span>` : ""}</span>
      </button>`).join("")
    : `<div class="af-empty">${esc(emptyLine())}</div>`);
}

function files(list) {
  const pics = list.filter(f => f.type.startsWith("image/"));
  const media = list.filter(isMedia);     // sound and video play here (media.js); what can't is a link
  const rest = list.filter(f => !f.type.startsWith("image/") && !isMedia(f));
  // a tap opens the pictures over the screen (lightbox.js); a link opened nothing in the iOS app (#4993)
  return (pics.length ? `<div class="ipics">${pics.map((f, i) => `<button class="ipic" data-pic="${i}"
      aria-label="${esc(f.name)}, larger"><img src="${esc(f.url)}" alt="${esc(f.name)}" loading="lazy"></button>`).join("")}
    </div>` : "") + players(media) +
    (rest.length ? `<div class="iattach">${rest.map(f => `<a class="pill quiet" href="${esc(f.url)}" target="_blank"
      rel="noopener">${icon("paperclip", 15)}<span>${esc(f.name)}</span></a>`).join("")}</div>` : "");
}

function renderMsg(top = true) {
  const { el, msg } = view;
  // drawn again as it is (its task's Done): not under a selection
  if (msg && !top && holds(el.querySelector(".ibody"), () => { if (view?.msg === msg) renderMsg(false); })) return;
  // a message over the list slides in as an iPhone app's page, and off again (pageslide.js, #5480)
  pageTo(el.querySelector(".af-main"), !!msg, () => el.classList.toggle("reading", !!msg),
         { swap: !wide(), was: el.classList.contains("reading") });
  const pane = el.querySelector(".imsg");
  if (!msg) {
    pane.innerHTML = shownRows(view.scope).length ? '<div class="af-empty">Pick a message</div>' : "";
    return;
  }
  const scroll = pane.querySelector(".ibody")?.scrollTop || 0;
  keepPlayers(pane, () => pane.innerHTML = `
    <div class="ihead">
      <button class="close iback" aria-label="Back to the list">${icon("chevron-left", 20)}</button>
      <div class="who"><b>${esc(msg.title)}</b>
        <span>${esc(senderLabel(msg))} · ${esc(stamp(msg.at))}${task(msg, senderLabel(msg))}</span></div>
    </div>
    <div class="ibody">
      ${buttonsHTML(msg)}
      ${msg.body ? `<div class="md">${markdown(msg.body)}</div>` : ""}
      ${files(msg.attachments || [])}
    </div>
    <div class="row ifoot">
      <button class="pill iread" data-do="${msg.read ? "unread" : "read"}" aria-label="${msg.read ? "Mark unread" : "Mark read"}">${icon("mail", 16)}<span>${msg.read ? "Mark unread" : "Mark read"}</span></button>
      <span class="spacer"></span>
      ${taskButtonHTML(Number(msg.task))}
      ${msg.archived_at
        ? `<button class="pill main" data-do="unarchive">${glyph("archive-restore")}<span>Back to Inbox</span></button>`
        : `<button class="pill main" data-do="archive">${icon("archive", 16)}<span>Archive</span></button>`}
    </div>`);
  if (!top) pane.querySelector(".ibody").scrollTop = scroll;
}

// The message whole; opening it marks it read (on the computer too). step: a step in the history, for Back (narrow)
async function open(id, { step = true } = {}) {
  const v = view;
  let msg;
  try {
    msg = await readMessage(id);
  } catch (e) {
    if (view !== v) return;
    if (e.status === 404 && v.msg?.id === id) { v.msg = null; renderMsg(); }    // archived or deleted meanwhile
    return toast(e.status ? e.message : "No connection to the computer", true);
  }
  if (view !== v) return;
  const was = v.msg?.id;
  v.msg = msg;
  if (step && !wide() && !history.state?.msg) history.pushState({ inbox: true, msg: id }, "");
  if (!msg.read && !msg.archived_at) {      // the archive's stay as they are, as in the window
    msg.read = true;
    mark(id, "read").catch(() => {});      // the list's dot goes at once (mark), the next look has it as it is
  }
  renderList();
  renderMsg(was !== id);
  // its task's Done beside Archive, once Tasks says whether it is done already (#3975)
  if (msg.task) fetchTask(Number(msg.task), () => { if (view === v && v.msg === msg) renderMsg(false); });
}

async function act(what) {
  const v = view, msg = v.msg;
  try {
    await mark(msg.id, what);
  } catch (e) {
    return toast(e.message || "It didn't work", true);
  }
  if (view !== v) return;
  if (what === "archive" || what === "unarchive") {
    const id = msg.id, undo = what === "archive" ? "unarchive" : "archive";
    toast(what === "archive" ? "Archived" : "Back in the Inbox", false,
          { label: "Undo", run: () => mark(id, undo).then(() => load(), e => toast(e.message, true)) });
    v.msg = null;
    if (history.state?.msg) history.back();
    return load();
  }
  msg.read = what === "read";
  renderList();
  renderMsg(false);
}

function click(e) {
  const side = e.target.closest("[data-scope]");
  if (side) return pick(side.dataset.scope);
  if (e.target.closest(".af-menu, .af-scrim")) return;     // the drawer's (appframe.js)
  if (e.target.closest(".iback")) return back();
  if (e.target.closest(".af-head [data-back]")) return history.state?.msg ? history.go(-2) : back();
  const row = e.target.closest(".irow");
  if (row) return open(row.dataset.id);
  const pic = e.target.closest(".ipic");
  if (pic && view.msg) {
    const list = (view.msg.attachments || []).filter(f => f.type.startsWith("image/"));
    return openPictures(list.map(f => ({ url: f.url, name: f.name })), Number(pic.dataset.pic));
  }
  if (taskDoneClick(e, () => view?.msg && renderMsg(false))) return;
  if (view.msg && buttonClick(e, view.msg, closeView)) return;
  const b = e.target.closest("button[data-do]");
  if (b) act(b.dataset.do);
}

// A message came, was read or archived anywhere (the window, Claude, another device): the computer's stamp says so at
// once (the home's card reads it too); the app's copy changes with its sync, looked at every LOOK_MS
let seenStamp = "";
subscribe(state => {
  const stamp = state?.inbox?.stamp || "";
  if (stamp && seenStamp && stamp !== seenStamp) view ? load() : loadList();
  seenStamp = stamp || seenStamp;
});
onInbox(() => { if (view) { renderSide(); renderList(); } });
setInterval(() => {
  if (view && document.visibilityState === "visible" && Date.now() - lastLook >= LOOK_MS) load();
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (view && document.visibilityState === "visible") load();
});
loadList();      // the home's card
