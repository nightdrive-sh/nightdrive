// A session's own view, over the whole screen: what it said and did lately (GET /api/sessions/ID/log: your prompts,
// Claude's texts, its tool calls), read again every REFRESH_MS while it is open, and the session's buttons below it.
// A tap on a tile opens it; ← in its head or Esc goes back. It stays at the end as new lines come, unless you scrolled up to read;
// a long answer is read from its start (toend.js, #5889).
// A question with choices shows whole above the buttons, to answer there (question.js). At the computer Answer is held
// to talk, as on a tile (let go and it is sent), and Write beside it, or a tap on Answer, opens a field under the
// conversation to type in, which scrolls while you write (writebar.js; keyboard.js keeps it above an on-screen
// keyboard). Away from it (presence.js) the field is always there instead, its microphone inside it (#4990).
// Its steps (tool calls) are kept quiet: a turn's work up to its newest text is one line that a tap opens (steps.js).
// The view is a step in the browser's history, so Back (Android's, Safari's edge gesture in a tab) closes it; in the
// app on the home screen a swipe from the left edge does (swipe.js).
import { esc, get, store, subscribe } from "./api.js";
import { rewrite } from "./keepplace.js";
import { icon } from "./icons.js";
import { act, ASKS } from "./act.js";
import { askHTML, drawAsk } from "./askcard.js";
import { send } from "./compose.js";
import { holdToTalk, Recognition } from "./speech.js";
import { line } from "./threadline.js";
import { toEnd } from "./toend.js";
import { logHTML } from "./steps.js";
import { questionClick } from "./question.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { pendingHTML, pendingClick } from "./pendingview.js";
import { onPending, reconcile } from "./pending.js";
import { writeBar } from "./writebar.js";
import { onViewport } from "./keyboard.js";
import { away } from "./presence.js";
import { fetchTask, taskButtonHTML, taskDoneClick } from "./taskdone.js";
import { backButton } from "./appframe.js";
import { linkMark } from "./viewhead.js";
import { workingLine } from "./working.js";

const REFRESH_MS = 2000;
let view = null;           // { id, el, timer, log, logSig, headSig, footSig, holding, open: runs of steps opened, bar }

export function openDetail(id) {
  // one step in the history however many views open one after another (a tile's Show over another's)
  if (history.state?.detail) history.replaceState({ detail: id }, ""); else history.pushState({ detail: id }, "");
  shut({ now: true });      // the one it takes the place of goes at once, the new one slides in over the page
  const el = document.createElement("div");
  el.className = "detail";
  el.setAttribute("role", "dialog");
  el.innerHTML = '<header class="dhead af-head"></header><div class="log"></div><div class="dbottom"><footer class="dfoot"></footer></div>';
  document.body.append(el);
  enter(el);       // slides in from the right, as an iPhone app's page (viewslide.js, #5480)
  view = { id, el, timer: setInterval(load, REFRESH_MS), log: [], logSig: "", headSig: "", footSig: "", holding: false,
           open: new Set() };
  const box = el.querySelector(".log");
  // the round ↓ while you read back (#4952), and the following: at the end, the log stays there through lines,
  // pictures, folds and a keyboard, and lets go only when scrolled up (#4992)
  const te = view.te = toEnd(box);
  view.working = workingLine(box.parentElement);
  view.bar = writeBar(el, id, { atEnd: te.following, toEnd: te.pin });
  el.addEventListener("click", e => {
    if (e.target.closest(".dhead [data-back]")) return close();
    if (questionClick(e)) return;
    if (taskDoneClick(e, () => frame(store.state))) return;
    if (pendingClick(e, view.id, send)) return;
    const run = e.target.closest("button[data-steps]");
    if (run) return toggle(run.dataset.steps);
    // An added task's card has buttons of its own (Open, Do task, Undo), which addedcard.js answers: not the session's (#5759)
    if (e.target.closest(".msg.added")) return;
    const b = e.target.closest("button[data-act]");
    if (b?.dataset.act === "write") return view.bar.open();
    if (b?.dataset.act === "answer") return Recognition || view.bar.open();    // held or tapped: talk() has it; no speech: write
    if (b) act(view.id, b.dataset.act, b).then(ok => { if (ok && b.dataset.act === "close") close(); });
  });
  edgeSwipe(el, close);
  el.addEventListener("leave", close);     // the top bar's ← (viewbar.js, #4984)
  frame(store.state);
  load();
  // a Tasks run's task: Done in its head, once the computer says whether it is done already (#3975)
  const s = store.state?.sessions?.find(x => x.id === id);
  if (s?.run && s.task) fetchTask(s.task, () => frame(store.state));
}

// ←, Esc, End and the swipe go back in the history; popstate then shuts the view, as it does for the browser's Back
function close() {
  if (history.state?.detail) history.back(); else shut();
}
addEventListener("popstate", () => { if (!history.state?.detail) shut(); });
// a reload with the view's step in the history opens the list: the step is left as nothing to go back to
if (history.state?.detail) history.replaceState(null, "");

function shut({ now = false } = {}) {
  if (!view) return;
  clearInterval(view.timer);
  leave(view.el, { now });
  view = null;
}
document.addEventListener("keydown", e => { if (e.key === "Escape" && !document.querySelector(".scrim")) close(); });

async function load() {
  // one at a time: on a slow connection the timer's next would race this one, and an older log could land last
  if (!view || view.loading) return;
  const mine = view, id = view.id;
  let log;
  mine.loading = true;
  try { log = await get(`/api/sessions/${encodeURIComponent(id)}/log`); } catch { return; }
  finally { mine.loading = false; }
  if (view !== mine || !Array.isArray(log)) return;     // closed meanwhile (or another opened), or the session is gone
  const settled = reconcile(id, log);     // words sent that the log has now, or that didn't get there (pending.js)
  const sig = JSON.stringify(log);
  if (sig === view.logSig) { if (settled) draw(false); return; }
  const first = !view.logSig;
  view.logSig = sig;
  view.log = log;
  draw(first);
}

// The newest step stays in sight while the session works or waits on a permission (steps.js)
function live() {
  const s = store.state?.sessions?.find(x => x.id === view.id);
  return s?.state === "working" || s?.state === "permission";
}

function draw(first) {
  const box = view.el.querySelector(".log");
  view.live = live();
  const sent = pendingHTML(view.id);       // your words on their way, after all the log has
  rewrite(box, (logHTML(view.log, { live: view.live, open: view.open, text: line }) + sent)
    || '<div class="msg tool">Nothing said yet</div>');
  if (first) view.te.follow(); else view.te.pin();
}

// A tap on a run's line opens its steps, another closes them; the log stays where it was scrolled
function toggle(k) {
  if (view.open.has(k)) view.open.delete(k); else view.open.add(k);
  const box = view.el.querySelector(".log"), top = box.scrollTop;
  draw(false);
  box.scrollTop = top;
  view.te.moved();
}

function label(s) {
  if (s.state === "permission") return ["Permission", "var(--caution)"];
  if (s.question) return ["Question", "var(--primary)"];
  if (s.state === "working") return ["", ""];       // the conversation's last line says it, as on the desktop (#5765)
  if (s.wants && !s.done) return ["Your turn", "var(--primary)"];
  return s.done ? ["Done", "var(--ok)"] : ["Waiting", "var(--dim)"];
}

// End first, apart from the rest: it ends the session (its request is close, protocol.md)
const END = `<button class="pill quiet danger" data-act="close">${icon("x", 16)}End</button>`;
// Stop inside the docked field's box, before its microphone or Send (writerow.js tools). End is in the head then: a bare ×
// in the field took the words' room and read as one that clears it (#5752)
const tools = s => s.state === "working"
  ? `<button data-act="stop" aria-label="Stop">${icon("square", 17, 2.2)}</button>` : "";

function buttons(s, docked) {
  const CLOSE = s.run ? "" : END;     // a Tasks run has no window to close (#3919)
  // its own answers in place of Answer: the terminal waits on it
  if (s.state === "permission" || s.question) return askHTML(s, CLOSE);
  // Away, the field is always there with its microphone (writebar.js docked, #4990), Stop inside it (tools()
  // above) and End in the head: no Write or Answer
  if (docked) return s.asks ? `<span class="meta">${ASKS}</span>` : "";
  // At work it still takes words, as its terminal does mid-turn: Stop beside Write and Answer. Four on a phone's row:
  // Stop and Write give up their words there (.squeeze, app.css)
  if (s.state === "working") {
    return `${CLOSE}<span class="spacer"></span>
      <button class="pill quiet squeeze" data-act="stop" aria-label="Stop">${icon("square", 14, 2.2)}<span>Stop</span></button>
      ${TALK.replace('class="pill"', 'class="pill squeeze"')}`;
  }
  return `${CLOSE}${s.asks ? `<span class="meta">${ASKS}</span>` : ""}<span class="spacer"></span>
    ${TALK}`;
}

const TALK = `<button class="pill" data-act="write" aria-label="Write">${icon("keyboard", 16)}<span>Write</span></button>
    <button class="pill main" data-act="answer">${icon("mic", 16)}Answer</button>`;

// The head and the buttons follow the state; the log has its own timer
function frame(state) {
  if (!view) return;
  const s = state?.sessions?.find(x => x.id === view.id);
  // Ended only once the computer's state says so: a tapped notification opens the view before the first one comes (#5034)
  const name = s ? s.name || s.project : state ? "The session has ended" : "Loading…";
  const [text, colour] = s ? label(s) : [state ? "Ended" : "", "var(--dim)"];
  // Under the name, after its project: what it waits for, or that it is done
  const what = text ? `<em style="color:${colour}">${esc(text)}</em>` : "";
  const under = [s?.name ? esc(s.project) : "", what].filter(Boolean).join(" · ");
  // Away from the computer (presence.js) the field is always there, at the computer behind Write (#4990); the change
  // comes as the switch does, the words written kept
  const docked = away();
  // the field for writing while the session takes words: not while a question or a permission waits on its answer
  const free = !!s && !s.question && s.state !== "permission";
  // The head as the apps' frame's (#4372, appframe.css .af-head): ← back where it was opened from (the home, Sessions,
  // a task's page), the name (the mark of a lost connection after it, a phone's) over its line, and a Tasks run's Done
  // (another's End, while the field is docked) at its end
  const head = `${backButton()}<div class="af-names"><div class="af-nm"><h2 class="af-name">${esc(name)}</h2>${linkMark()}</div>
    <div class="af-count">${under}</div></div>
    ${s?.run ? taskButtonHTML(s.task, "dtask") : docked && free ? END : ""}`;
  const foot = s ? buttons(s, docked) : "";
  view.working(s?.state === "working" && !s.question);
  view.bar.shown(free);
  view.bar.dock(docked);
  view.el.classList.toggle("dock-row", docked && free);
  view.bar.tools(docked && free ? tools(s) : "");
  // Gone, and its conversation with it (none came): said, as an empty box looks broken
  if (state && !s && !view.logSig) view.el.querySelector(".log").innerHTML =
    '<div class="msg tool">No longer running on the computer</div>';
  if (head !== view.headSig) { view.headSig = head; view.el.querySelector(".dhead").innerHTML = head; }
  if (view.logSig && live() !== view.live) draw(false);     // done now: its newest step goes into its run
  // the buttons stay as they are under a held Answer (not taken from under the finger), and when nothing changed
  if (view.holding || foot === view.footSig) return;
  view.footSig = foot;
  drawAsk(view.el.querySelector(".dfoot"), foot);
  talk();
}

// Answer held: the words show above the buttons as they come, and go into the session when you let go
function talk() {
  const b = view.el.querySelector('.dfoot button[data-act="answer"]');
  if (!b || !Recognition) return;
  const id = view.id;
  const heard = () => {
    let el = view?.el.querySelector(".dfoot .heard");
    if (view && !el) { el = document.createElement("div"); el.className = "heard"; view.el.querySelector(".dfoot").prepend(el); }
    return el;
  };
  const end = () => {
    if (!view) return;
    view.holding = false;
    view.el.querySelector(".dfoot .heard")?.remove();
    frame(store.state);
  };
  holdToTalk(b, {
    started: () => { view.holding = true; heard().textContent = "Listening…"; },
    heard: w => { const el = heard(); if (el) el.textContent = `“${w}”`; },
    tapped: () => { end(); view?.bar.open(); },
    done: w => { end(); if (w) send(id, w); },
  });
}

subscribe(frame);
// Words sent show at once at the end, following them down, as your own words do
onPending(id => { if (view?.id === id && view.logSig) draw(true); });
// The keyboard came or went (keyboard.js): the conversation's end stays in sight when it was
onViewport(() => view?.te.pin());
