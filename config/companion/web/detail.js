// A session's own view, over the whole screen: what it said and did lately (GET /api/sessions/ID/log: your prompts,
// Claude's texts, its tool calls), read again every REFRESH_MS while it is open, and the field to write to it below it.
// A tap on a tile opens it; ← in its head or Esc goes back. It stays at the end as new lines come, unless you scrolled up to read;
// a long answer is read from its start (toend.js, #5889).
// The field is always there, its microphone and Stop inside it (writebar.js, #6027; keyboard.js keeps it above an
// on-screen keyboard); End is in the head. A question with choices, or a permission request, shows whole in the
// field's place, to answer there (askcard.js).
// Its steps (tool calls) are kept quiet: a turn's work up to its newest text is one line that a tap opens (steps.js).
// The view is a step in the browser's history, so Back (Android's, Safari's edge gesture in a tab) closes it; in the
// app on the home screen a swipe from the left edge does (swipe.js).
import { esc, get, sessionsKnown, store, subscribe } from "./api.js";
import { letGo } from "./keepselection.js";
import { icon } from "./icons.js";
import { act, ASKS } from "./act.js";
import { askHTML, drawAsk } from "./askcard.js";
import { send } from "./compose.js";
import { line, taskLine } from "./threadline.js";
import { isRun, refAt } from "./taskrefs.js";
import { toEnd } from "./toend.js";
import { logHTML } from "./steps.js";
import { keptLines } from "./keptlines.js";
import { questionClick } from "./question.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { pendingHTML, pendingClick } from "./pendingview.js";
import { onPending, reconcile } from "./pending.js";
import { writeBar } from "./writebar.js";
import { messageHint } from "./messagehint.js";
import { onViewport } from "./keyboard.js";
import { fetchTask, isDone, taskButtonHTML, taskDoneClick } from "./taskdone.js";
import { backButton } from "./appframe.js";
import { linkMark } from "./viewhead.js";
import { workingHTML } from "./working.js";
import { inFront } from "./front.js";
import { returning, until } from "./returnto.js";

const REFRESH_MS = 2000;
let view = null;           // { id, el, timer, log, logSig, headSig, footSig, open: runs of steps opened, bar }

// was: opened again after a task's page, where it was read (openRef)
export function openDetail(id, was = null) {
  // one step in the history however many views open one after another (a tile's Show over another's)
  if (history.state?.detail) history.replaceState({ detail: id }, ""); else history.pushState({ detail: id }, "");
  const before = view?.el;
  shut({ under: true });    // the one it takes the place of stays till the new one has slid in over it (#6135)
  const el = document.createElement("div");
  el.className = "detail";
  el.setAttribute("role", "dialog");
  el.innerHTML = '<header class="dhead af-head"></header><div class="log"></div><div class="dbottom"><footer class="dfoot"></footer></div>';
  document.body.append(el);
  // slides in from the right, as an iPhone app's page (viewslide.js, #5480); opened again it is what slides off that
  // brings it back into sight (viewcover.js)
  if (!was) enter(el, before); else before?.remove();
  view = { id, el, timer: setInterval(load, REFRESH_MS), log: [], logSig: "", headSig: "", footSig: "",
           open: new Set(was?.open), at: was?.top ?? null, kept: keptLines() };
  view.kept.put(was?.kept);
  const box = el.querySelector(".log");
  // the round ↓ while you read back (#4952), and the following: at the end, the log stays there through lines,
  // pictures, folds and a keyboard, and lets go only when scrolled up (#4992)
  const te = view.te = toEnd(box);
  view.bar = writeBar(el.querySelector(".dbottom"), id, { atEnd: te.following, toEnd: te.pin });
  box.addEventListener("nightdrive:unkept", () => { if (view?.el === el && view.logSig) draw(false, false, false); });
  el.addEventListener("click", e => {
    if (e.target.closest(".dhead [data-back]")) return close();
    const n = refAt(e);
    if (n) return openRef(n);
    if (questionClick(e)) return;
    if (taskDoneClick(e, () => frame(store.state))) return;
    if (pendingClick(e, view.id, send)) return;
    const run = e.target.closest("button[data-steps]");
    if (run) return toggle(run.dataset.steps);
    // An added task's card has buttons of its own (Open, Do task, Undo), which addedcard.js answers: not the session's (#5759)
    if (e.target.closest(".msg.added")) return;
    const b = e.target.closest("button[data-act]");
    if (b) act(view.id, b.dataset.act, b).then(ok => { if (ok && b.dataset.act === "close") close(); });
  });
  edgeSwipe(el, close);
  el.addEventListener("leave", close);     // the top bar's ← (viewbar.js, #4984)
  if (was?.log.length) { view.log = was.log; view.logSig = JSON.stringify(was.log); draw(true); }
  frame(store.state);
  load();
  // a Tasks run's task: Done in its head, once the computer says whether it is done already (#3975)
  const s = store.state?.sessions?.find(x => x.id === id);
  if (s?.run && s.task) fetchTask(s.task, () => frame(store.state));
}

// A #N tapped in a run's conversation: its task in Tasks (tasks.js), whose Back opens this view again where it was (#6058)
function openRef(n) {
  const { id, log, open, el, kept } = view, s = store.state?.sessions?.find(x => x.id === id);
  const was = { log, open: [...open], kept: kept.now(), top: el.querySelector(".log").scrollTop };
  dispatchEvent(new CustomEvent("nightdrive:open-task", { cancelable: true, detail: {
    number: n, from: s?.task ? "#" + s.task : s?.name || "Session", again: () => openDetail(id, was), session: id } }));
}

// ←, Esc, End and the swipe go back in the history; popstate then shuts the view, as it does for the browser's Back
function close() {
  if (history.state?.detail) history.back(); else shut();
}
addEventListener("popstate", () => { if (!history.state?.detail) shut(); });

// Over the page's own Reload (returnto.js), its steps unfolded as they were. One that ended meanwhile goes
// once the computer says which there are: to what it was opened over, or from the home to Sessions
returning("session", {
  on: s => !!s.detail,
  now: () => view && ({ id: view.id, open: [...view.open] }),
  async open({ id, open }) {
    openDetail(id, { log: [], open });
    await until(() => sessionsKnown(store.state) || store.failed);
    if (view?.id !== id || !sessionsKnown(store.state) || store.state.sessions.some(s => s.id === id)) return;
    close();
    if (await until(() => !view) && !history.state) (await import("./home.js")).openApp("sessions");
  },
});

function shut({ under = false } = {}) {
  if (!view) return;
  clearInterval(view.timer);
  leave(view.el, { under });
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
  return s?.state === "working" && !s.background || s?.state === "permission";
}

// Whether Working is the log's last line (working.js): not while it asks
function working() {
  const s = store.state?.sessions?.find(x => x.id === view.id);
  return s?.state === "working" && !s.question && !s.background;
}

// first: from its end, or where it was read (view.at); still: a fold opened in place; reading: what shows stays (keptlines.js)
function draw(first, still = false, reading = !first && view.te.reading()) {
  const box = view.el.querySelector(".log"), back = first && view.at !== null;
  view.live = live();
  view.working = working();
  const sent = pendingHTML(view.id);       // your words on their way, after all the log has
  const { log, held } = view.kept.of(view.log, back || reading);
  view.te.write(((logHTML(log, { live: view.live, open: view.open, held, text: isRun(view.id) ? taskLine : line }) + sent)
    || '<div class="msg tool">Nothing said yet</div>') + (view.working ? workingHTML() : ""), { still: first || still });
  if (back) { box.scrollTop = view.at; view.at = null; view.te.moved(); }
  else if (first) view.te.follow();
}

// A tap on a run's line opens its steps, another closes them; the log stays where it was scrolled
function toggle(k) {
  if (view.open.has(k)) view.open.delete(k); else view.open.add(k);
  draw(false, true);
}

function label(s) {
  if (s.state === "permission") return ["Permission", "var(--caution)"];
  if (s.question) return ["Question", "var(--primary)"];
  if (s.background) return [s.background, "var(--dim)"];     // its turn is over, its agent or command runs (#6345)
  if (s.state === "working") return ["", ""];       // the conversation's last line says it, as on the desktop (#5765)
  if (s.wants && !s.done) return ["Your turn", "var(--primary)"];
  return s.done ? ["Done", "var(--ok)"] : ["Waiting", "var(--dim)"];
}

// In the head: it ends the session (its request is close, protocol.md). A bare × in the field took the words' room and
// read as one that clears it (#5752)
const END = `<button class="pill quiet danger" data-act="close">${icon("x", 16)}End</button>`;
// Stop inside the field's box, before its microphone or Send (writerow.js tools)
const tools = s => s.state === "working"
  ? `<button data-act="stop" aria-label="Stop">${icon("square", 17, 2.2)}</button>` : "";

// Over the field: what it asks, with its answers (the field is hidden meanwhile: the terminal waits on them), or that it
// asks in its terminal
function asked(s) {
  if (s.state === "permission" || s.question) return askHTML(s);
  return s.asks ? `<span class="meta">${ASKS}</span>` : "";
}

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
  // the field for writing while the session takes words: not while a question or a permission waits on its answer
  const free = !!s && !s.question && s.state !== "permission";
  // The head as the apps' frame's (#4372, appframe.css .af-head): ← back where it was opened from (the home, Sessions,
  // a task's page), the name (the mark of a lost connection after it, a phone's) over its line, and a Tasks run's Done
  // (another's End) at its end
  const head = `${backButton()}<div class="af-names"><div class="af-nm"><h2 class="af-name">${esc(name)}</h2>${linkMark()}</div>
    <div class="af-count">${under}</div></div>
    ${s?.run ? taskButtonHTML(s.task, "dtask") : s ? END : ""}`;      // a Tasks run has no window to close (#3919)
  const foot = s ? asked(s) : "";
  view.bar.shown(free);
  view.bar.hint(messageHint({ pm: !!s?.pm, done: !!s?.run && isDone(s.task) }));
  view.bar.tools(free ? tools(s) : "");
  // Gone, and its conversation with it (none came): said, as an empty box looks broken
  if (state && !s && !view.logSig) view.te.write('<div class="msg tool">No longer running on the computer</div>');
  if (head !== view.headSig) { view.headSig = head; view.el.querySelector(".dhead").innerHTML = head; }
  // done now: its newest step goes into its run, and Working goes
  if (view.logSig && (live() !== view.live || working() !== view.working)) draw(false);
  if (foot === view.footSig) return;
  view.footSig = foot;
  drawAsk(view.el.querySelector(".dfoot"), foot);
}

// A run's shows its task's Ready too, in its last words
inFront(() => {
  if (!view) return null;
  const s = store.state?.sessions?.find(x => x.id === view.id);
  return { el: view.el, log: view.el.querySelector(".log"),
           keys: ["session:" + view.id, ...(s?.run && s.task ? ["task:" + s.task] : [])] };
});
subscribe(frame);
// Words sent show at once at the end, following them down, as your own words do
onPending(id => { if (view?.id === id && view.logSig) { letGo(); draw(true); } });
// The keyboard came or went (keyboard.js): the conversation's end stays in sight when it was
onViewport(() => view?.te.pin());
