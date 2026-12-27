// Ask Claude's view (#3184, #4397): the desktop's Ask Claude conversation in a drawer, as its toast shows it
// (docs/claude.md): your requests, each step Claude takes, its answer as it is written, and the cards of what it found.
// The same conversation as the desktop's, so one started here goes on there and the other way round (askdata.js).
// The field is always under it (writebar.js, #6027): its microphone held sends what was said as a dictated request when
// let go. Stop, inside it, ends a turn at work; New empties the view, and the next request starts a conversation.
// A dictated request's answer that Claude marked unsure (its question back), or an error, is shown large
// (#3122): you didn't see what was heard before it went.
// It is a drawer (#5789): it slides up from the bottom over whatever view is open, which stays as it was under it, from
// the floating button (askfab.js). A pull down (sheetdrag.js), its handle, the shade over it, Esc or
// Back close it (a step in the browser's history), and it opens again where the conversation was, words being written too.
// With the computer off, in the app, the conversation is the Hub's (#4422, askdata.js): a line at its top says Claude
// reaches only Tasks, Notes, Inbox and Podcasts there. The view shows the newer of the computer's and the Hub's conversations
// (#5105): when it is the other machine's, a line says a request starts a new one where it goes.
import { esc, store, subscribe, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { letGo } from "./keepselection.js";
import { icon } from "./icons.js";
import { glyph } from "./glyph.js";
import { markdown } from "./markdown.js";
import { atUnder, leave, moved, release, take } from "./drawerstep.js";
import { pullDown, rise, sink } from "./sheetdrag.js";
import { uaSlid } from "./viewslide.js";
import { writeBar } from "./writebar.js";
import { messageHint } from "./messagehint.js";
import { filesHTML } from "./sentpics.js";
import { namedHTML } from "./namedpics.js";
import { namedIn } from "./asknamed.js";
import { toEnd } from "./toend.js";
import { onViewport } from "./keyboard.js";
import { linkMark } from "./viewhead.js";
import { askClaude, conv, elsewhere, fileUrl, fresh, latestAt, onAsk, onHub, stop } from "./askdata.js";
import { players } from "./media.js";
import { when } from "./off.js";
import { inFront } from "./front.js";
import { returning } from "./returnto.js";

const Cards = await import("./shared/AskClaudeCards.js").catch(() => null);
let view = null;           // the drawer while it is open: { host, el, shade, bar, logSig, headSig, te, top, drawn, asked: a request going, or its conversation }
let made = null;           // the same, kept while it is closed
// Inside the field while Claude works, as a session's (detail.js)
const STOP = `<button data-ask="stop" aria-label="Stop">${icon("square", 17, 2.2)}</button>`;
let next = null;           // a notification's view to open once it has closed (its event's detail)

function make() {
  const host = document.createElement("div");
  host.className = "scrim askscrim";      // a sheet: the views under it leave Esc and their swipes to it
  host.innerHTML = `<div class="ask-shade"></div><div class="askview" role="dialog" aria-modal="true" aria-label="Ask Claude">
    <button class="ask-grab" data-ask="close" aria-label="Close"></button>
    <header class="dhead af-head"></header><div class="log"></div></div>`;
  const el = host.querySelector(".askview"), shade = host.querySelector(".ask-shade"), box = el.querySelector(".log");
  const v = { host, el, shade, logSig: "", headSig: "", top: 0, conv: "", drawn: "", asked: false };
  // the round ↓ while you read back, and the following, as every thread's; a long answer from its start (#5889)
  const te = v.te = toEnd(box);
  v.bar = writeBar(el, "", { atEnd: te.following, toEnd: te.pin,
                             to: (words, files, ctx, dictated) => !waits() && request(v, words, dictated, files.map(f => f.path)),
                             // pictures go with a request on the computer, not to the Hub's (#4793)
                             pictures: () => onHub() ? null : "ask" });
  v.bar.hint(messageHint());
  el.addEventListener("click", e => {
    const b = e.target.closest("button[data-ask]");
    if (!b) return;
    if (b.dataset.ask === "close") return close();
    if (b.dataset.ask === "new") return fresh();
    if (b.dataset.ask === "stop") return stop();
  });
  shade.addEventListener("click", close);
  pullDown(el, shade, { heads: [el.querySelector(".ask-grab"), el.querySelector(".dhead")], log: box, close });
  return v;
}

export function openAsk() {
  if (view) return;
  take();
  view = made ??= make();
  document.body.append(view.host);
  const box = view.el.querySelector(".log");
  if (view.conv !== conv.id) view.te.follow();      // another conversation since: from its end
  const following = view.te.following(), top = view.top;
  draw();
  if (following) view.te.pin();
  else { box.scrollTop = top; view.te.moved(); }
  rise(view.el, view.shade);
}

// Claude still on the last request: said, and what was to go stays in the field, as on the desktop
function waits() {
  if (conv.busy) toast("Claude is still on the last request");
  return conv.busy;
}

// A dictated request, from the floating button (askfab.js): it goes, the drawer showing it
export function say(words) {
  openAsk();
  // the words that can't go yet wait in the field, those that didn't get there too
  if (waits()) return view.bar.put(words);
  request(view, words, true).then(ok => { if (!ok) made.bar.put(words); });
}

// A request of yours goes: to the conversation's end, wherever it was read from. One that starts a new conversation is
// followed from its beginning (draw), so an answer that comes with its first lines is new and not one found there
async function request(v, words, dictated, files = []) {
  v.asked = true;
  letGo();       // your words and the answer show, whatever was selected (a held microphone's release is no click)
  v.te.follow();
  const ok = await askClaude(words, dictated, files);
  v.asked = ok && conv.id;
  return ok;
}

function close() {
  if (!leave()) shut();
}
// The drawer's step left: the views under it didn't change, so they don't hear of it (capture: before their listeners)
addEventListener("popstate", e => {
  if (!view) return;
  if (history.state?.ask) {      // the picture viewer's step over it: a notification's view takes the drawer's too
    if (next) leave();
    return;
  }
  if (moved()) return void setTimeout(() => { if (view) take(); }, 0);      // the view's own step: once it has heard
  const mine = atUnder();
  shut({ now: !!next || uaSlid() });
  if (mine) e.stopImmediatePropagation();
}, true);

returning("ask", { on: s => !!s.ask, now: () => view && {}, open: () => openAsk() });      // over the page's own Reload; its words are writebar.js's

function shut({ now = false } = {}) {
  if (!view) return;
  const v = view;
  v.top = v.el.querySelector(".log").scrollTop;
  v.conv = conv.id;
  v.bar.rest();
  view = null;
  release();
  sink(v.el, v.shade, () => { if (view !== v) v.host.remove(); }, { now });
  if (!next) return;
  const detail = next;
  next = null;
  setTimeout(() => dispatchEvent(new CustomEvent("nightdrive:open-session", { detail, cancelable: true })), 0);
}
document.addEventListener("keydown", e => {
  if (view && e.key === "Escape" && !document.querySelector(".scrim:not(.askscrim)")) close();
});

// One entry of the conversation (askdata.js) as HTML
function entry(e, i, list) {
  if (e.kind === "you") {
    return `<div class="msg you">${e.heard ? '<span class="heard-tag">Heard</span>' : ""}${esc(e.text)}${filesHTML(e.files)}</div>`;
  }
  if (e.kind === "step") {
    const mark = e.state === "error" ? icon("x", 14) : e.state === "run" ? `<span class="spin">${icon("loader", 14)}</span>` : "";
    return `<div class="ask-step ${e.state}">${glyph(e.glyph) || icon("zap", 14)}<span>${esc(e.text)}</span>${mark}</div>`;
  }
  if (e.kind === "text") {
    // the pictures it names, the computer's own conversation's while it answers: not the Hub's, nor a kept one's
    const pics = conv.source === "computer" && !elsewhere() ? namedIn(conv.id, i, e.text, draw) : [];
    return `<div class="msg claude md">${markdown(e.text)}${namedHTML(pics)}</div>`;
  }
  if (e.kind === "error") return `<div class="ask-error">${icon("x", 15)}<span>${esc(e.text)}</span></div>`;
  if (e.kind === "results" && Cards) return cardsHtml(Cards.during(conv.cards, e.from, e.to));
  return "";
}

// What Claude found (results_add, config/mcp/results.py): a sound plays, a picture shows, a page opens in the browser.
// Each says where it came from and its licence; Save is the desktop's (the file stays on the computer).
function cardsHtml(list) {
  if (!list.length) return "";
  const here = !elsewhere();     // the other machine's files aren't reachable where requests go: the cards' words only
  return `<div class="ask-cards">${list.map(c => {
    const src = c.url ? `<a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(Cards.domain(c.url) || "Open")}</a>` : "";
    const lic = `<span class="lic ${Cards.licenceTone(c.licence)}">${esc(c.licence || "Licence unknown")}</span>`;
    let body = "";
    if (c.type === "image" && c.file && here) body = `<a href="${esc(fileUrl(c.file))}" target="_blank" rel="noopener"><img src="${esc(fileUrl(c.file))}" alt="${esc(c.title)}"></a>`;
    if (c.type === "sound" && c.file && here) body = players([{ type: c.mime || "audio/mpeg", url: fileUrl(c.file), name: c.file }]);
    if (c.type === "file" && c.file && here) body = `<a class="file" href="${esc(fileUrl(c.file))}" target="_blank" rel="noopener">${icon("paperclip", 14)}${esc(c.file)}<span>${esc(Cards.size(c.size))}</span></a>`;
    return `<div class="ask-card"><div class="t">${esc(c.title)}</div>${body}<div class="src">${src}${lic}</div></div>`;
  }).join("")}</div>`;
}

function draw() {
  if (!view) return;
  const box = view.el.querySelector(".log");
  const look = conv.look();
  const parts = conv.entries.map(entry);
  // the answer that asks, or the error, outlined: the last of the latest turn's
  const last = conv.entries.findLastIndex(e => e.kind === "text" || e.kind === "error");
  if (look && last >= 0) parts[last] = parts[last].replace(/^<div class="(msg claude md|ask-error)/, '<div class="$1 looked');
  if (conv.live) parts.push(`<div class="msg claude md">${markdown(conv.live)}</div>`);
  else if (conv.busy) parts.push(`<div class="ask-step thinking">${icon("bot", 16)}<span>Claude is working…</span></div>`);
  // Claude wasn't sure what you meant, or the request failed: said large under its answer, over the field (#3122)
  if (look) parts.push(`<div class="ask-look">${look === "unsure" ? "Claude asks: answer it below" : "It didn't go through: say it again below"}</div>`);
  const host = esc(store.state?.host || "the computer");
  const other = elsewhere();
  const html = (onHub() ? `<div class="ask-hub">${icon("cloud", 14)}<span>On the Hub: Tasks, Notes, Inbox and Podcasts only</span></div>` : "") +
    (other === "hub" && conv.entries.length ? `<div class="ask-hub">${icon("cloud", 14)}<span>This one was on the Hub: a request starts a new one on ${host}</span></div>` : "") +
    (other === "computer" && conv.entries.length ? `<div class="ask-hub">${icon("monitor", 14)}<span>This one was on ${host}: a request starts a new one on the Hub</span></div>` : "") +
    (parts.join("") || (onHub()
      ? `<div class="ask-empty">${icon("bot", 32, 1.5)}
    <p>${esc(store.state?.host || "The computer")} is off, so Claude answers on the Hub: add a task, find a note, look through the Inbox…</p></div>`
      : `<div class="ask-empty">${icon("bot", 32, 1.5)}
    <p>Ask Claude to do something on ${esc(store.state?.host || "the computer")}: play an album, add a task, remind you…</p></div>`));
  const sig = html;
  if (sig !== view.logSig) {
    view.logSig = sig;
    rewrite(box, html);
    view.te.pin();
  }
  // a conversation read for the first time opens at its end; one your request started goes on being followed
  const key = `${conv.id}|${conv.loaded}`;
  if (key !== view.drawn && view.asked !== true && view.asked !== conv.id) view.te.follow();
  view.drawn = key;
  frame();
}

function frame() {
  if (!view) return;
  const at = latestAt();
  const state = conv.busy ? "Working…" : conv.entries.length && at ? `Answered ${when(at)}` : "";
  const head = `<div class="af-names"><div class="af-nm"><h2 class="af-name">Ask Claude</h2>${linkMark()}</div>
    <div class="af-count">${esc(state)}</div></div>
    <button class="af-tool" data-ask="new" aria-label="New chat">${glyph("plus")}<span>New</span></button>
    <button class="af-back" data-ask="close" aria-label="Close">${glyph("chevron-down")}</button>`;
  if (head !== view.headSig) { view.headSig = head; view.el.querySelector(".dhead").innerHTML = head; }
  view.bar.shown(true);       // and whether a picture can go now (the Hub's Ask Claude takes none)
  view.bar.tools(conv.busy ? STOP : "");
}

// The app's tapped notification of an Ask Claude answer (protocol.md › Push: its open is "ask")
addEventListener("nightdrive:open-session", e => {
  if (e.detail?.id === "ask") {
    e.preventDefault();
    return openAsk();
  }
  // Another notification's view opens in the drawer's place, once its step is taken back; a card comes over it (card.js)
  if (!view || e.detail?.id === "card") return;
  e.preventDefault();
  e.stopImmediatePropagation();
  next = e.detail;
  close();
}, true);

// Its answer being read here needs no notification: the computer's own conversation, as the Hub's sends none
inFront(() => view && conv.source === "computer" && conv.id && !conv.fresh && !elsewhere()
  ? { el: view.el, log: view.el.querySelector(".log"), keys: ["ask:" + conv.id] } : null);
onAsk(() => draw());
subscribe(() => frame());
onViewport(() => view?.te.pin());
