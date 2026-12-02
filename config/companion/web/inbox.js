// Nightdrive Inbox on the page (#3187, protocol.md › Inbox): the Inbox's messages, over the whole screen. Wide (an iPad
// on its side) the list and the message open side by side; narrower (a phone, an iPad upright) the list, and a message
// over it with Back. Opening a message marks it read, as the window does; Mark unread and Archive are under it, with
// Undo in the toast after an archive. The home's Inbox card (home.js, #4200) opens the view and shows how many are unread.
// In Nightdrive's iOS app the messages are its own copy, synced through the Hub (inboxdata.js, #4075): every computer's,
// each saying which it was left on, readable with the computer off; read and archived reach the computers when it
// syncs. The message's buttons are inboxbuttons.js's: those that act on the computer dim while it is off. They come
// first, under the title, as the desktop's MessageView has them (#4196): under a picture they were out of sight.
// The view and an open message are steps in the browser's history, so Back and the edge swipe (swipe.js) go back one.
// The list is looked at again every few seconds while the view is open, and when the state's inbox.stamp changes.
import { esc, store, subscribe, toast } from "./api.js";
import { icon } from "./icons.js";
import { markdown } from "./markdown.js";
import { isMedia, keepPlayers, playerFallback, players } from "./media.js";
import { edgeSwipe } from "./swipe.js";
import { fetchTask, taskButtonHTML, taskDoneClick } from "./taskdone.js";
import { data, load as loadList, mark, onInbox, readMessage, senderLabel, senderShort } from "./inboxdata.js";
import { buttonClick, buttonsHTML } from "./inboxbuttons.js";

const WIDE = "(min-width: 900px) and (orientation: landscape)";
const DAY_MS = 864e5;
const LOOK_MS = 5000;   // the list looked at again this often while the view is open (a ?since= look: small)
let view = null;        // { el, msg: the one open, whole, or null }
let lastLook = 0;

const wide = () => matchMedia(WIDE).matches;

// "13:31" today, "Yesterday", "Thu" this week, else "19 Nov"
function when(iso) {
  const t = new Date(iso);
  if (isNaN(t)) return "";
  const today = new Date(); today.setHours(0, 0, 0, 0);
  if (t >= today) return t.toTimeString().slice(0, 5);
  if (t >= today - DAY_MS) return "Yesterday";
  if (t >= today - 6 * DAY_MS) return t.toLocaleDateString("en-GB", { weekday: "short" });
  return t.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

// " · #3187" unless the sender's name has it already (a session named for its task)
const task = (m, who) => m.task && !String(who || "").includes(`#${m.task}`) ? ` · #${esc(m.task)}` : "";

// The message's own line: the day and time in full
function stamp(iso) {
  const t = new Date(iso);
  return isNaN(t) ? "" : t.toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short",
                                                     hour: "2-digit", minute: "2-digit" });
}

export function openInbox() {
  if (view) return;
  history.pushState({ inbox: true }, "");
  const el = document.createElement("div");
  el.className = "detail inbox";
  el.setAttribute("role", "dialog");
  // × in the top right corner, as on a sheet; Back (a message on a narrow screen) stays on the left
  el.innerHTML = `<header class="dhead"><div class="who"><b>Inbox</b><span class="count"></span></div>
    <span class="spacer"></span><button class="close" aria-label="Close">${icon("x", 18)}</button></header>
    <div class="ibox"><nav class="ilist" aria-label="Messages"></nav><article class="imsg"></article></div>`;
  document.body.append(el);
  view = { el, msg: null };
  el.addEventListener("click", click);
  playerFallback(el.querySelector(".imsg"));
  edgeSwipe(el, back);
  load();
}

// Back: from a message to the list on a narrow screen, else out of the view
function back() {
  if (history.state?.inbox) history.back(); else shut();
}
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.inbox) return shut();
  if (!history.state.msg && !wide() && view.msg) { view.msg = null; renderList(); renderMsg(); }
});
if (history.state?.inbox) history.replaceState(null, "");    // a reload opens the page, not the view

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
  view.el.remove();
  view = null;
}

async function load() {
  if (!view) return;
  const v = view;
  lastLook = Date.now();
  await loadList();
  if (view !== v) return;
  renderList();
  // Nothing opens by itself, wide either: opening marks a message read, and only a look should
  if (v.msg && !data.messages.some(m => m.id === v.msg.id)) { v.msg = null; renderMsg(); }    // archived elsewhere
  else if (v.msg && data.messages.find(m => m.id === v.msg.id)?.updated !== v.msg.updated) open(v.msg.id, { step: false });
  else if (!v.msg) renderMsg();
}

// "3 unread · Synced 14:32": the app's sync as the Tasks and Notes views say it; the unread alone in a browser
function countLine() {
  if (data.error && !data.loaded) return "";
  const unread = data.unread ? `${data.unread} unread` : "All read";
  const s = data.sync;
  if (!s) return unread;
  const time = s.last ? new Date(s.last).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
  const sync = s.reach === "noHub" ? "No Hub set" : s.reach === "offline" ? `Offline${s.pending ? ` · ${s.pending} waiting` : ""}`
    : s.pending ? `${s.pending} to send` : time ? `Synced ${time}` : "";
  return [unread, sync].filter(Boolean).join(" · ");
}

function renderList() {
  const { msg, el } = view;
  el.querySelector(".count").textContent = countLine();
  const rows = data.messages;
  el.querySelector(".ilist").innerHTML = !data.loaded ? `<div class="empty">${esc(data.error || "Loading…")}</div>`
    : rows.length ? rows.map(m => `
      <button class="irow${m.read ? "" : " unread"}${msg?.id === m.id ? " on" : ""}" data-id="${esc(m.id)}">
        <i class="dot"></i>
        <span class="ititle">${esc(m.title)}</span>
        <span class="iwhen">${esc(when(m.at))}</span>
        <span class="ifrom">${esc(senderShort(m))}${task(m, senderShort(m))}</span>
        ${m.attachments ? `<span class="ifiles">${icon("paperclip", 13)}${esc(m.attachments)}</span>` : ""}
      </button>`).join("")
    : '<div class="empty">Nothing in the Inbox</div>';
}

function files(list) {
  const pics = list.filter(f => f.type.startsWith("image/"));
  const media = list.filter(isMedia);     // sound and video play here (media.js); what can't is a link
  const rest = list.filter(f => !f.type.startsWith("image/") && !isMedia(f));
  return (pics.length ? `<div class="ipics">${pics.map(f => `<a href="${esc(f.url)}" target="_blank" rel="noopener">
      <img src="${esc(f.url)}" alt="${esc(f.name)}" loading="lazy"></a>`).join("")}</div>` : "") + players(media) +
    (rest.length ? `<div class="iattach">${rest.map(f => `<a class="pill quiet" href="${esc(f.url)}" target="_blank"
      rel="noopener">${icon("paperclip", 15)}<span>${esc(f.name)}</span></a>`).join("")}</div>` : "");
}

function renderMsg(top = true) {
  const { el, msg } = view;
  el.classList.toggle("reading", !!msg);
  const pane = el.querySelector(".imsg");
  if (!msg) {
    pane.innerHTML = data.messages.length ? '<div class="empty">Pick a message</div>' : "";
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
      <button class="pill main" data-do="archive">${icon("archive", 16)}<span>Archive</span></button>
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
  if (!msg.read) {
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
  if (what === "archive") {
    const id = msg.id;
    toast("Archived", false, { label: "Undo", run: () => mark(id, "unarchive").then(load, e => toast(e.message, true)) });
    v.msg = null;
    if (history.state?.msg) history.back();
    return load();
  }
  msg.read = what === "read";
  renderList();
  renderMsg(false);
}

function click(e) {
  if (e.target.closest(".iback")) return back();
  if (e.target.closest(".dhead .close")) return history.state?.msg ? history.go(-2) : back();
  const row = e.target.closest(".irow");
  if (row) return open(row.dataset.id);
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
onInbox(() => { if (view) renderList(); });
setInterval(() => {
  if (view && document.visibilityState === "visible" && Date.now() - lastLook >= LOOK_MS) load();
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (view && document.visibilityState === "visible") load();
});
loadList();      // the home's card
